import sqlite3

from freeze.coverage import resolve_coverage
from freeze.requests import HandoutRequests
from freeze.selection import parse_selection
from intake.receipts import ReceiptLedger
from lesson.contract import BusinessError, fields, identifier, write_transaction
from lesson.register import LessonRegistry
from reading.lookup import read_request
from reading.snapshot import SnapshotStore, build_snapshot


def finalize_handout(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, ('lesson', 'handout', 'selected'))
    lesson_id = identifier(body['lesson'], 'lesson')
    handout = identifier(body['handout'], 'handout')

    with write_transaction(connection):
        lesson = LessonRegistry(connection).require(lesson_id)
        selected = parse_selection(body['selected'], lesson)
        requests = HandoutRequests(connection)
        snapshots = SnapshotStore(connection)
        request = requests.find(lesson_id, handout)
        if request is None:
            request = requests.record_pending(lesson_id, handout, selected)
        else:
            if request.selected != selected:
                raise BusinessError(409, 'selection_conflict', 'This handout number has different original selections')
            if request.status == 'issued':
                return read_request(request, snapshots)

        coverage = resolve_coverage(ReceiptLedger(connection, lesson), request.selected)
        if coverage.ends is None:
            return request.payload()
        snapshot = build_snapshot(
            lesson, handout, coverage.ends, coverage.records, coverage.joint_steps,
        )
        snapshots.save(snapshot)
        issued = requests.record_issued(request, snapshot.issue_id)
        return {**issued.payload(), **snapshot.payload()}
