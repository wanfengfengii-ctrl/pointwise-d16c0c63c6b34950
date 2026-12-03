import json
import sqlite3
from dataclasses import dataclass

from intake.edition import Delivery
from lesson.contract import canonical_json, stable_id
from lesson.register import SIDES, LessonRecord
from reading.legends import build_legend
from reading.origins import build_origins
from reading.plates import render_plates


@dataclass(frozen=True)
class HandoutSnapshot:
    issue_id: str
    lesson: str
    handout: str
    ends: dict[str, str | int]
    plates: list[dict]
    legend: dict
    origins: list[dict]
    joint_steps: tuple[dict, ...] = ()

    def payload(self) -> dict:
        return {
            'issue_id': self.issue_id,
            'lesson': self.lesson,
            'handout': self.handout,
            'ends': self.ends,
            'plates': self.plates,
            'legend': self.legend,
            'origins': self.origins,
            'joint_steps': [dict(step) for step in self.joint_steps],
        }


class SnapshotStore:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS handout_snapshots (
                issue_id TEXT PRIMARY KEY,
                lesson TEXT NOT NULL,
                handout TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                UNIQUE (lesson, handout),
                FOREIGN KEY (lesson, handout) REFERENCES handout_requests(lesson, handout)
            )
        ''')

    def save(self, snapshot: HandoutSnapshot) -> None:
        self.connection.execute('''
            INSERT INTO handout_snapshots (issue_id, lesson, handout, snapshot_json) VALUES (?, ?, ?, ?)
        ''', (snapshot.issue_id, snapshot.lesson, snapshot.handout, canonical_json(snapshot.payload())))

    def find(self, issue_id: str) -> HandoutSnapshot | None:
        row = self.connection.execute(
            'SELECT snapshot_json FROM handout_snapshots WHERE issue_id = ?', (issue_id,),
        ).fetchone()
        if row is None:
            return None
        return HandoutSnapshot(**json.loads(row[0]))


def build_snapshot(
    lesson: LessonRecord,
    handout: str,
    last_originals: tuple[str | int, str | int],
    records: tuple[tuple[Delivery, ...], ...],
    joint_steps: tuple[dict, ...] = (),
) -> HandoutSnapshot:
    ends = dict(zip(SIDES, last_originals, strict=True))
    return HandoutSnapshot(
        stable_id('issue', (lesson.lesson, handout)), lesson.lesson, handout, ends,
        render_plates(lesson, records), build_legend(lesson, ends), build_origins(records),
        joint_steps,
    )
