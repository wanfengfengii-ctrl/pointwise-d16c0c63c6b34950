import json
import sqlite3
from dataclasses import dataclass

from lesson.contract import BusinessError, canonical_json, invalid
from lesson.layout import Layout, parse_layout


SIDES = ('left', 'right')


@dataclass(frozen=True)
class LessonRecord:
    lesson: str
    desks: tuple[str, str]
    layout: Layout
    layout_id: str

    def payload(self) -> dict:
        return {
            'lesson': self.lesson,
            'desks': list(self.desks),
            'layout': self.layout.payload(),
            'layout_id': self.layout_id,
        }


class LessonRegistry:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS lessons (
                lesson TEXT PRIMARY KEY,
                left_desk TEXT NOT NULL,
                right_desk TEXT NOT NULL,
                layout_json TEXT NOT NULL,
                layout_id TEXT NOT NULL,
                CHECK (left_desk <> right_desk)
            )
        ''')

    def find(self, lesson: str) -> LessonRecord | None:
        row = self.connection.execute(
            'SELECT left_desk, right_desk, layout_json, layout_id FROM lessons WHERE lesson = ?',
            (lesson,),
        ).fetchone()
        if row is None:
            return None
        left, right, layout_json, layout_id = row
        return LessonRecord(lesson, (left, right), parse_layout(json.loads(layout_json)), layout_id)

    def require(self, lesson: str) -> LessonRecord:
        record = self.find(lesson)
        if record is None:
            raise BusinessError(404, 'lesson_not_found', f'Unknown lesson {lesson}')
        return record

    def insert(self, record: LessonRecord) -> None:
        self.connection.execute(
            'INSERT INTO lessons (lesson, left_desk, right_desk, layout_json, layout_id) VALUES (?, ?, ?, ?, ?)',
            (record.lesson, *record.desks, canonical_json(record.layout.payload()), record.layout_id),
        )

    @staticmethod
    def peer_of(record: LessonRecord, desk: str) -> str:
        left, right = record.desks
        if desk == left:
            return right
        if desk == right:
            return left
        raise invalid(f'Desk {desk} is outside lesson {record.lesson}')
