from dataclasses import dataclass

from freeze.availability import find_received_original, load_received_prefix
from freeze.selection import Selection
from intake.edition import Delivery
from intake.receipts import ReceiptLedger


@dataclass(frozen=True)
class CoverageResult:
    ends: tuple[str | int, str | int] | None
    records: tuple[tuple[Delivery, ...], tuple[Delivery, ...]] = ((), ())
    joint_steps: tuple[dict, ...] = ()


def _joint_steps(ledger: ReceiptLedger, records) -> tuple[dict, ...] | None:
    bindings = {}
    order = []
    for entries in records:
        for delivery in entries:
            binding = delivery.joint
            if binding is None or binding.joint in bindings:
                continue
            bindings[binding.joint] = binding
            order.append(binding.joint)

    steps = []
    for joint_id in sorted(order):
        binding = bindings[joint_id]
        members = []
        for member in binding.members:
            receipt = ledger.by_original(member)
            if receipt is None:
                return None
            members.append({
                'identity': member.payload(),
                'receipt_id': receipt.receipt_id,
            })
        steps.append({'joint': joint_id, 'members': members})
    return tuple(steps)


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
                if delivery.reference is not None:
                    target = find_received_original(ledger, delivery.reference)
                    if target is None:
                        return CoverageResult(None)
                    peer = 1 - side
                    required[peer] = max(required[peer], target.sequence)
                if delivery.joint is not None:
                    for member in delivery.joint.members:
                        if member.key() == delivery.identity.key():
                            continue
                        target = find_received_original(ledger, member)
                        if target is None:
                            return CoverageResult(None)
                        peer = lesson.desks.index(member.desk)
                        required[peer] = max(required[peer], target.sequence)
            prefix.extend(additions)

    left, right = prefixes
    ends = (
        left[-1].identity.original if left else 0,
        right[-1].identity.original if right else 0,
    )
    joint_steps = _joint_steps(ledger, (tuple(left), tuple(right)))
    if joint_steps is None:
        return CoverageResult(None)
    return CoverageResult(ends, (tuple(left), tuple(right)), joint_steps)
