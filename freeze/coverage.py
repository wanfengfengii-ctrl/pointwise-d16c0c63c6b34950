from dataclasses import dataclass

from freeze.availability import find_received_original, load_received_prefix
from freeze.selection import Selection
from intake.edition import Delivery
from intake.receipts import ReceiptLedger


@dataclass(frozen=True)
class CoverageResult:
    ends: tuple[str | int, str | int] | None
    records: tuple[tuple[Delivery, ...], tuple[Delivery, ...]] = ((), ())


def resolve_coverage(ledger: ReceiptLedger, selection: Selection) -> CoverageResult:
    lesson = ledger.lesson
    required = [0, 0]
    for side, selected in enumerate(selection.identities(lesson)):
        if selected is None:
            continue
        received = find_received_original(ledger, selected)
        if received is None:
            return CoverageResult(None)
        required[side] = received.sequence

    prefixes = ([], [])
    while [len(prefix) for prefix in prefixes] != required:
        for side, desk in enumerate(lesson.desks):
            prefix = prefixes[side]
            additions = load_received_prefix(ledger, desk, len(prefix) + 1, required[side])
            if additions is None:
                return CoverageResult(None)
            for delivery in additions:
                if delivery.reference is None:
                    continue
                target = find_received_original(ledger, delivery.reference)
                if target is None:
                    return CoverageResult(None)
                peer = 1 - side
                required[peer] = max(required[peer], target.sequence)
            prefix.extend(additions)

    left, right = prefixes
    ends = (
        left[-1].identity.original if left else 0,
        right[-1].identity.original if right else 0,
    )
    return CoverageResult(ends, (tuple(left), tuple(right)))
