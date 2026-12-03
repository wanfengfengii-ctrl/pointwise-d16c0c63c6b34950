import json
import sqlite3
from dataclasses import dataclass

from freeze.selection import Selection
from lesson.contract import canonical_json


@dataclass(frozen=True)
class HandoutRequest:
    lesson: str
    handout: str
    selected: Selection
    status: str
    issue_id: str | None = None

    def payload(self) -> dict:
        return {
            'lesson': self.lesson,
            'handout': self.handout,
            'selected': self.selected.payload(),
            'status': self.status,
        }


class HandoutRequests:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS handout_requests (
                lesson TEXT NOT NULL REFERENCES lessons(lesson),
                handout TEXT NOT NULL,
                selection_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending', 'issued')),
                issue_id TEXT UNIQUE,
                CHECK ((status = 'pending' AND issue_id IS NULL)
                    OR (status = 'issued' AND issue_id IS NOT NULL)),
                PRIMARY KEY (lesson, handout)
            )
        ''')

    def find(self, lesson: str, handout: str) -> HandoutRequest | None:
        row = self.connection.execute('''
            SELECT selection_json, status, issue_id FROM handout_requests WHERE lesson = ? AND handout = ?
        ''', (lesson, handout)).fetchone()
        if row is None:
            return None
        selection_json, status, issue_id = row
        return HandoutRequest(lesson, handout, Selection(**json.loads(selection_json)), status, issue_id)

    def record_pending(self, lesson: str, handout: str, selected: Selection) -> HandoutRequest:
        self.connection.execute('''
            INSERT INTO handout_requests (lesson, handout, selection_json, status) VALUES (?, ?, ?, 'pending')
        ''', (lesson, handout, canonical_json(selected.payload())))
        return HandoutRequest(lesson, handout, selected, 'pending')

    def record_issued(self, request: HandoutRequest, issue_id: str) -> HandoutRequest:
        updated = self.connection.execute('''
            UPDATE handout_requests SET status = 'issued', issue_id = ?
            WHERE lesson = ? AND handout = ? AND status = 'pending'
        ''', (issue_id, request.lesson, request.handout))
        if updated.rowcount != 1:
            raise RuntimeError('The handout was no longer pending within its issue transaction')
        return HandoutRequest(request.lesson, request.handout, request.selected, 'issued', issue_id)
