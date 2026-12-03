import sqlite3

from freeze.requests import HandoutRequest, HandoutRequests
from lesson.contract import BusinessError, fields, identifier
from reading.snapshot import SnapshotStore


def read_request(request: HandoutRequest, snapshots: SnapshotStore) -> dict:
    if request.issue_id is None:
        return request.payload()
    snapshot = snapshots.find(request.issue_id)
    if snapshot is None or (snapshot.lesson, snapshot.handout) != (request.lesson, request.handout):
        raise RuntimeError('An issued handout must have its own fixed snapshot')
    return {**request.payload(), **snapshot.payload()}


def read_handout(connection: sqlite3.Connection, query: dict) -> dict:
    body = fields(query, ('lesson', 'handout'))
    lesson = identifier(body['lesson'], 'lesson')
    handout = identifier(body['handout'], 'handout')
    request = HandoutRequests(connection).find(lesson, handout)
    if request is None:
        raise BusinessError(404, 'handout_not_found', 'No handout has that number in this lesson')
    return read_request(request, SnapshotStore(connection))
