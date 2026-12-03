import json
import sqlite3
from dataclasses import dataclass

from intake.edition import Delivery, decode_delivery
from intake.identity import DeliveryIdentity, delivery_key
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
