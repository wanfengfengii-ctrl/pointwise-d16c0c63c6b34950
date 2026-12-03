import json
import sqlite3
from dataclasses import dataclass

from drawing.strokes import Stroke, normalize_stroke
from joint.binding import JointBinding, load_joint_binding
from lesson.contract import OriginalIdentity, canonical_json
from lesson.layout import Layout


@dataclass(frozen=True)
class ConfirmedMark:
    identity: OriginalIdentity
    sequence: int
    stroke: Stroke
    reference: OriginalIdentity | None
    confirmation_id: str
    joint: JointBinding | None = None

    def payload(self) -> dict:
        return {
            'identity': self.identity.payload(),
            'sequence': self.sequence,
            'stroke': self.stroke.payload(),
            'reference': self.reference.payload() if self.reference is not None else None,
            'confirmation_id': self.confirmation_id,
        }


class MarkHistory:
    def __init__(self, connection: sqlite3.Connection, layout: Layout):
        self.connection = connection
        self.layout = layout

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS confirmed_marks (
                lesson TEXT NOT NULL REFERENCES lessons(lesson),
                desk TEXT NOT NULL,
                original TEXT NOT NULL,
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                stroke_json TEXT NOT NULL,
                reference_json TEXT,
                joint_json TEXT,
                confirmation_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY (lesson, desk, original),
                UNIQUE (lesson, desk, sequence)
            )
        ''')
        columns = {row[1] for row in connection.execute('PRAGMA table_info(confirmed_marks)')}
        if 'joint_json' not in columns:
            connection.execute('ALTER TABLE confirmed_marks ADD COLUMN joint_json TEXT')

    def find(self, identity: OriginalIdentity) -> ConfirmedMark | None:
        row = self.connection.execute('''
            SELECT sequence, stroke_json, reference_json, joint_json, confirmation_id
            FROM confirmed_marks WHERE lesson = ? AND desk = ? AND original = ?
        ''', identity.key()).fetchone()
        if row is None:
            return None
        sequence, stroke_json, reference_json, joint_json, confirmation_id = row
        reference = None
        if reference_json is not None:
            reference = OriginalIdentity.from_wire(json.loads(reference_json))
        joint = load_joint_binding(json.loads(joint_json)) if joint_json is not None else None
        stroke = normalize_stroke(json.loads(stroke_json), self.layout)
        return ConfirmedMark(identity, sequence, stroke, reference, confirmation_id, joint)

    def next_sequence(self, lesson: str, desk: str) -> int:
        last, = self.connection.execute('''
            SELECT COALESCE(MAX(sequence), 0) FROM confirmed_marks WHERE lesson = ? AND desk = ?
        ''', (lesson, desk)).fetchone()
        return last + 1

    def append(self, mark: ConfirmedMark) -> None:
        reference_json = None
        if mark.reference is not None:
            reference_json = canonical_json(mark.reference.payload())
        joint_json = None
        if mark.joint is not None:
            joint_json = canonical_json(mark.joint.payload())
        self.connection.execute('''
            INSERT INTO confirmed_marks
                (lesson, desk, original, sequence, stroke_json, reference_json, joint_json, confirmation_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            *mark.identity.key(), mark.sequence, canonical_json(mark.stroke.payload()),
            reference_json, joint_json, mark.confirmation_id,
        ))
