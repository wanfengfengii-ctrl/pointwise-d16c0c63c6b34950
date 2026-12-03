"""Self-contained proof that two delivered originals belong to one joint group.

The printing office runs an independent database and never sees the drawing
station's joint registry, so every joint-member delivery carries this binding
along with the exported delivery JSON.
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lesson.contract import OriginalIdentity, fields, identifier, invalid

if TYPE_CHECKING:
    from lesson.register import LessonRecord


@dataclass(frozen=True)
class JointBinding:
    joint: str
    members: tuple[OriginalIdentity, OriginalIdentity]

    def payload(self) -> dict:
        return {
            'joint': self.joint,
            'members': [member.payload() for member in self.members],
        }

    def companion_of(self, identity: OriginalIdentity) -> OriginalIdentity:
        for member in self.members:
            if member.key() != identity.key():
                return member
        raise invalid('The joint binding does not contain the delivery identity')


def load_joint_binding(value) -> JointBinding:
    """Parse a binding previously written by this service (structure only)."""
    body = fields(value, ('joint', 'members'))
    joint = identifier(body['joint'], 'joint')
    raw_members = body['members']
    if not isinstance(raw_members, list) or len(raw_members) != 2:
        raise invalid('A joint binding needs exactly two member identities')
    members = tuple(OriginalIdentity.from_wire(raw) for raw in raw_members)
    if len({member.desk for member in members}) != 2:
        raise invalid('A joint group has one member at each lesson desk')
    return JointBinding(joint, members)


def parse_joint_binding(value, lesson: 'LessonRecord') -> JointBinding:
    """Validate a wire-supplied binding against the opened lesson."""
    binding = load_joint_binding(value)
    for member in binding.members:
        if member.lesson != lesson.lesson or member.desk not in lesson.desks:
            raise invalid('A joint member must belong to this lesson and one of its desks')
    ordered = tuple(
        next(member for member in binding.members if member.desk == desk)
        for desk in lesson.desks
    )
    return JointBinding(binding.joint, ordered)
