import sqlite3

from intake.edition import DELIVERY_FIELDS, decode_delivery
from intake.identity import decode_identity, delivery_key
from intake.receipts import Receipt, ReceiptLedger
from lesson.contract import BusinessError, fields, stable_id, write_transaction
from lesson.register import LessonRegistry


def receive_delivery(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, DELIVERY_FIELDS)
    identity = decode_identity(body['identity'])

    with write_transaction(connection):
        lesson = LessonRegistry(connection).require(identity.lesson)
        delivery = decode_delivery(body, lesson)
        ledger = ReceiptLedger(connection, lesson)
        existing = ledger.by_original(identity)
        if existing is not None:
            if existing.delivery != delivery:
                raise BusinessError(409, 'delivery_conflict', 'This original was received with different content')
            return existing.payload()

        if ledger.by_sequence(identity.desk, delivery.sequence) is not None:
            raise BusinessError(409, 'sequence_conflict', 'Another original occupies the desk sequence')
        receipt = Receipt(delivery, stable_id('receipt', delivery_key(identity)))
        ledger.insert(receipt)
        return receipt.payload()
