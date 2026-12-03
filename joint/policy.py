"""Unified occupancy conventions for joint mark groups.

The hall publishes exactly one convention per running service (the default is
``reserve_first_ack``).  The alternate ``claim_at_formation`` mode exists so the
workday fixture can replay the occupancy race described in JOINT_MARKS.md over
real HTTP on an isolated service.
"""
import threading

RESERVE_FIRST_ACK = 'reserve_first_ack'
CLAIM_AT_FORMATION = 'claim_at_formation'

POLICIES = (RESERVE_FIRST_ACK, CLAIM_AT_FORMATION)
DEFAULT_POLICY = RESERVE_FIRST_ACK

_state = threading.local()


def set_joint_policy(policy: str) -> None:
    if policy not in POLICIES:
        raise ValueError(f'Unknown joint occupancy policy {policy!r}')
    _state.policy = policy


def joint_policy() -> str:
    return getattr(_state, 'policy', DEFAULT_POLICY)
