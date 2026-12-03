import sqlite3

from intake.edition import DELIVERY_FIELDS, decode_delivery
from intake.identity import decode_identity, delivery_key
from intake.receipts import Receipt, ReceiptLedger
from lesson.contract import BusinessError, fields, stable_id, write_transaction
from lesson.register import LessonRegistry


def _check_joint_consistency(ledger: ReceiptLedger, delivery) -> None:
    """Reject cross-group mixing and ordinary same-number substitutes.

    The first received half records a claim for both member slots, so a plain
    delivery for the companion original cannot later masquerade as the mate.
    """
    identity = delivery.identity
    if delivery.joint is None:
        claim = ledger.joint_claim(identity)
        if claim is not None:
            raise BusinessError(
                409, 'joint_cross_group',
                f'Original {identity.original} at desk {identity.desk} is claimed by joint '
                f'{claim["joint"]}; an ordinary same-number delivery cannot complete the group',
            )
        return

    binding = delivery.joint
    for member in binding.members:
        claim = ledger.joint_claim(member)
        if claim is not None and claim['joint'] != binding.joint:
            raise BusinessError(
                409, 'joint_cross_group',
                f'Original {member.original} at desk {member.desk} belongs to a different joint group',
            )
        receipt = ledger.by_original(member)
        if receipt is not None and receipt.delivery.joint != binding:
            raise BusinessError(
                409, 'joint_cross_group',
                f'Original {member.original} at desk {member.desk} was already received under a '
                'different or ordinary binding',
            )


def receive_delivery(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, DELIVERY_FIELDS, ('joint',))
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

        _check_joint_consistency(ledger, delivery)

        receipt = Receipt(delivery, stable_id('receipt', delivery_key(identity)))
        ledger.insert(receipt)
        if delivery.joint is not None:
            ledger.record_joint_claims(delivery.joint, receipt.receipt_id)
        return receipt.payload()
