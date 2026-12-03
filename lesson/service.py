import argparse
import json
import logging
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from drawing.confirm import confirm_mark
from drawing.history import MarkHistory
from drawing.preview import preview_mark
from freeze.publish import finalize_handout
from freeze.requests import HandoutRequests
from intake.edition import export_delivery
from intake.receipts import ReceiptLedger
from intake.receive import receive_delivery
from joint.policy import DEFAULT_POLICY, set_joint_policy
from joint.service import get_joint_marks, joint_mark_endpoint
from joint.store import JointRegistry
from lesson.contract import BusinessError, canonical_json, fields, invalid, write_transaction
from lesson.opening import open_lesson
from lesson.register import LessonRegistry
from reading.lookup import read_handout
from reading.snapshot import SnapshotStore


def readiness(_connection, query):
    fields(query, ())
    return {"status": "ready"}


POST_ROUTES = {
    '/lessons': open_lesson,
    '/marks': confirm_mark,
    '/receipts': receive_delivery,
    '/handouts': finalize_handout,
    '/joint-marks': joint_mark_endpoint,
}
GET_ROUTES = {
    '/marks': preview_mark,
    '/deliveries': export_delivery,
    '/handouts': read_handout,
    '/joint-marks': get_joint_marks,
    "/health": readiness,
}
MAX_BODY = 1024 * 1024


def connect_database(database) -> sqlite3.Connection:
    connection = sqlite3.connect(database, timeout=5)
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def initialize_database(database) -> None:
    with closing(connect_database(database)) as connection, write_transaction(connection):
        for owner in (LessonRegistry, MarkHistory, ReceiptLedger, HandoutRequests, SnapshotStore, JointRegistry):
            owner.initialize(connection)


def _unique_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise invalid('Duplicate JSON fields are ambiguous')
    return values


def _invalid_constant(value):
    raise invalid(f'Invalid JSON number {value}')


class MuralRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._dispatch(GET_ROUTES, from_body=False)

    def do_POST(self):
        self._dispatch(POST_ROUTES, from_body=True)

    def _read_json(self):
        if self.headers.get_content_type() != 'application/json':
            raise BusinessError(415, 'media_type', 'Send application/json')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1:
            raise invalid('Send one Content-Length header')
        try:
            size = int(lengths[0])
        except ValueError:
            raise invalid('Invalid Content-Length') from None
        if size <= 0:
            raise invalid('A JSON body is required')
        if size > MAX_BODY:
            raise BusinessError(413, 'body_too_large', 'The JSON body exceeds 1 MiB')
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise invalid('Incomplete JSON body')
        try:
            return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            raise invalid('Invalid UTF-8 JSON body') from None

    @staticmethod
    def _read_query(query: str) -> dict:
        try:
            pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, errors='strict')
        except ValueError:
            raise invalid('Invalid query string') from None
        values = dict(pairs)
        if len(values) != len(pairs):
            raise invalid('Duplicate query fields are ambiguous')
        return values

    def _dispatch(self, routes, *, from_body: bool):
        try:
            try:
                target = urlsplit(self.path)
            except ValueError:
                raise invalid('Invalid request target') from None
            action = routes.get(target.path)
            if action is None:
                raise BusinessError(404, 'route_not_found', 'Unknown endpoint')
            if from_body and target.query:
                raise invalid('POST input belongs in the JSON body')
            payload = self._read_json() if from_body else self._read_query(target.query)
            set_joint_policy(getattr(self.server, 'joint_policy', DEFAULT_POLICY))
            with closing(connect_database(self.server.database)) as connection:
                result = action(connection, payload)
        except BusinessError as error:
            self._write_json(error.status, error.payload())
            return
        except sqlite3.OperationalError as error:
            code = getattr(error, 'sqlite_errorcode', 0) & 0xff
            if code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            busy = BusinessError(503, 'database_busy', 'Retry the same request when the database is available')
            self._write_json(busy.status, busy.payload())
            return
        self._write_json(200, result)

    def _write_json(self, status: int, result: dict):
        encoded = canonical_json(result).encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format, *args):
        logging.getLogger(__name__).debug(format, *args)


class MuralHTTPServer(ThreadingHTTPServer):
    def __init__(self, database, port: int, joint_policy: str = DEFAULT_POLICY):
        self.database = database
        self.joint_policy = joint_policy
        super().__init__(('127.0.0.1', port), MuralRequestHandler)


def run_server(database, port: int = 8000, joint_policy: str = DEFAULT_POLICY) -> None:
    initialize_database(database)
    with MuralHTTPServer(database, port, joint_policy) as server:
        server.serve_forever()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description='Serve dual-desk mural lessons on the local machine')
    parser.add_argument('--db', required=True, help='SQLite database path')
    parser.add_argument('--port', type=int, default=8000, help='Loopback port')
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1", help="Loopback host")
    parser.add_argument(
        '--joint-policy', choices=('reserve_first_ack', 'claim_at_formation'),
        default=DEFAULT_POLICY,
        help='Unified joint number-occupancy convention published by this hall',
    )
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error('--port must be between 0 and 65535')
    try:
        run_server(args.db, args.port, args.joint_policy)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
