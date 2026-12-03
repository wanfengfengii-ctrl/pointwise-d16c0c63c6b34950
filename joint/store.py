"""Persistence for joint group registrations and per-desk acknowledgments."""
import json
import sqlite3
from dataclasses import dataclass

from drawing.strokes import Stroke, normalize_stroke
from lesson.contract import OriginalIdentity, canonical_json, stable_id
from lesson.layout import Layout
from lesson.register import LessonRecord


@dataclass(frozen=True)
class JointGroup:
    lesson: str
    joint: str
    left_original: str
    right_original: str

    def member_original(self, desk: str, lesson: LessonRecord) -> str:
        if desk == lesson.desks[0]:
            return self.left_original
        if desk == lesson.desks[1]:
            return self.right_original
        raise ValueError(f'Desk {desk} is outside lesson {lesson.lesson}')

    def slot_of(self, identity: OriginalIdentity, lesson: LessonRecord) -> bool:
        expected = self.member_original(identity.desk, lesson)
        return identity.lesson == self.lesson and identity.original == expected


@dataclass(frozen=True)
class JointAck:
    lesson: str
    joint: str
    desk: str
    stroke: Stroke
    ack_id: str

    def identity(self, group: JointGroup, lesson: LessonRecord) -> OriginalIdentity:
        return OriginalIdentity(
            lesson.lesson, desk=self.desk, original=group.member_original(self.desk, lesson),
        )

    def payload(self, group: JointGroup, lesson: LessonRecord) -> dict:
        return {
            'ack_id': self.ack_id,
            'lesson': self.lesson,
            'joint': self.joint,
            'desk': self.desk,
            'identity': self.identity(group, lesson).payload(),
            'stroke': self.stroke.payload(),
        }


class JointRegistry:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS joint_groups (
                lesson TEXT NOT NULL REFERENCES lessons(lesson),
                joint TEXT NOT NULL,
                left_original TEXT NOT NULL,
                right_original TEXT NOT NULL,
                PRIMARY KEY (lesson, joint),
                UNIQUE (lesson)
            )
        ''')
        connection.execute('''
            CREATE TABLE IF NOT EXISTS joint_acks (
                lesson TEXT NOT NULL,
                joint TEXT NOT NULL,
                desk TEXT NOT NULL,
                stroke_json TEXT NOT NULL,
                ack_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY (lesson, joint, desk),
                FOREIGN KEY (lesson, joint) REFERENCES joint_groups(lesson, joint)
            )
        ''')

    def find_group(self, lesson: str, joint: str) -> JointGroup | None:
        row = self.connection.execute('''
            SELECT left_original, right_original
            FROM joint_groups WHERE lesson = ? AND joint = ?
        ''', (lesson, joint)).fetchone()
        if row is None:
            return None
        return JointGroup(lesson, joint, row[0], row[1])

    def find_lesson_group(self, lesson: str) -> JointGroup | None:
        row = self.connection.execute('''
            SELECT joint, left_original, right_original
            FROM joint_groups WHERE lesson = ?
        ''', (lesson,)).fetchone()
        if row is None:
            return None
        return JointGroup(lesson, row[0], row[1], row[2])

    def insert_group(self, group: JointGroup) -> None:
        self.connection.execute('''
            INSERT INTO joint_groups (lesson, joint, left_original, right_original)
            VALUES (?, ?, ?, ?)
        ''', (group.lesson, group.joint, group.left_original, group.right_original))

    def find_ack(self, group: JointGroup, desk: str, layout: Layout) -> JointAck | None:
        row = self.connection.execute('''
            SELECT stroke_json, ack_id FROM joint_acks
            WHERE lesson = ? AND joint = ? AND desk = ?
        ''', (group.lesson, group.joint, desk)).fetchone()
        if row is None:
            return None
        stroke = normalize_stroke(json.loads(row[0]), layout)
        return JointAck(group.lesson, group.joint, desk, stroke, row[1])

    def list_acks(self, group: JointGroup, lesson: LessonRecord) -> tuple[JointAck, ...]:
        acks = []
        for desk in lesson.desks:
            ack = self.find_ack(group, desk, lesson.layout)
            if ack is not None:
                acks.append(ack)
        return tuple(acks)

    def insert_ack(self, ack: JointAck) -> None:
        self.connection.execute('''
            INSERT INTO joint_acks (lesson, joint, desk, stroke_json, ack_id)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            ack.lesson, ack.joint, ack.desk,
            canonical_json(ack.stroke.payload()), ack.ack_id,
        ))

    @staticmethod
    def ack_identity(lesson: str, joint: str, desk: str) -> str:
        return stable_id('joint-ack', (lesson, joint, desk))
