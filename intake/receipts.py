import json
import sqlite3
from dataclasses import dataclass

from intake.edition import Delivery, decode_delivery
from intake.identity import DeliveryIdentity, delivery_key
from joint.binding import JointBinding
from lesson.contract import canonical_json
from lesson.register import LessonRecord


@dataclass(frozen=True)
class Receipt:
    delivery: Delivery
    receipt_id: str

    def payload(self) -> dict:
        return {
            'identity': self.delivery.identity.payload(),
            'sequence': self.delivery.sequence,
            'receipt_id': self.receipt_id,
        }


class ReceiptLedger:
    def __init__(self, connection: sqlite3.Connection, lesson: LessonRecord):
        self.connection = connection
        self.lesson = lesson

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS received_deliveries (
                lesson TEXT NOT NULL REFERENCES lessons(lesson),
                desk TEXT NOT NULL,
                original TEXT NOT NULL,
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                delivery_json TEXT NOT NULL,
                receipt_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY (lesson, desk, original),
                UNIQUE (lesson, desk, sequence)
            )
        ''')
        connection.execute('''
            CREATE TABLE IF NOT EXISTS received_joint_claims (
                lesson TEXT NOT NULL,
                joint TEXT NOT NULL,
                desk TEXT NOT NULL,
                original TEXT NOT NULL,
                companion_desk TEXT NOT NULL,
                companion_original TEXT NOT NULL,
                receipt_id TEXT NOT NULL,
                PRIMARY KEY (lesson, desk, original)
            )
        ''')

    def _load(self, row) -> Receipt | None:
        if row is None:
            return None
        delivery_json, receipt_id = row
        return Receipt(decode_delivery(json.loads(delivery_json), self.lesson), receipt_id)

    def by_original(self, identity: DeliveryIdentity) -> Receipt | None:
        row = self.connection.execute('''
            SELECT delivery_json, receipt_id FROM received_deliveries
            WHERE lesson = ? AND desk = ? AND original = ?
        ''', delivery_key(identity)).fetchone()
        return self._load(row)

    def by_sequence(self, desk: str, sequence: int) -> Receipt | None:
        row = self.connection.execute('''
            SELECT delivery_json, receipt_id FROM received_deliveries
            WHERE lesson = ? AND desk = ? AND sequence = ?
        ''', (self.lesson.lesson, desk, sequence)).fetchone()
        return self._load(row)

    def joint_claim(self, identity: DeliveryIdentity) -> dict | None:
        row = self.connection.execute('''
            SELECT joint, companion_desk, companion_original, receipt_id
            FROM received_joint_claims
            WHERE lesson = ? AND desk = ? AND original = ?
        ''', delivery_key(identity)).fetchone()
        if row is None:
            return None
        return {
            'joint': row[0],
            'companion_desk': row[1],
            'companion_original': row[2],
            'receipt_id': row[3],
        }

    def record_joint_claims(self, binding: JointBinding, receipt_id: str) -> None:
        for member in binding.members:
            companion = binding.companion_of(member)
            self.connection.execute('''
                INSERT OR IGNORE INTO received_joint_claims
                    (lesson, joint, desk, original, companion_desk, companion_original, receipt_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                self.lesson.lesson, binding.joint, member.desk, member.original,
                companion.desk, companion.original, receipt_id,
            ))

    def insert(self, receipt: Receipt) -> None:
        delivery = receipt.delivery
        self.connection.execute('''
            INSERT INTO received_deliveries
                (lesson, desk, original, sequence, delivery_json, receipt_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            *delivery_key(delivery.identity), delivery.sequence,
            canonical_json(delivery.payload()), receipt.receipt_id,
        ))
