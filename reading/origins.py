from intake.edition import Delivery
from lesson.register import SIDES


def build_origins(records: tuple[tuple[Delivery, ...], ...]) -> list[dict]:
    return [
        {'side': side, 'sequence': delivery.sequence, 'identity': delivery.identity.payload()}
        for side, entries in zip(SIDES, records, strict=True)
        for delivery in entries
    ]
