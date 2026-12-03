from intake.edition import Delivery
from intake.identity import DeliveryIdentity
from intake.receipts import ReceiptLedger


def find_received_original(ledger: ReceiptLedger, identity: DeliveryIdentity) -> Delivery | None:
    receipt = ledger.by_original(identity)
    return receipt.delivery if receipt is not None else None


def load_received_prefix(
    ledger: ReceiptLedger, desk: str, first: int, last: int,
) -> tuple[Delivery, ...] | None:
    records = []
    for sequence in range(first, last + 1):
        receipt = ledger.by_sequence(desk, sequence)
        if receipt is None:
            return None
        records.append(receipt.delivery)
    return tuple(records)
