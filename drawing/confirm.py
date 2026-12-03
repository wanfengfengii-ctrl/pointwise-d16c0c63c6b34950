import sqlite3

from drawing.history import ConfirmedMark, MarkHistory
from drawing.references import resolve_peer_reference
from drawing.strokes import normalize_stroke
from joint.policy import RESERVE_FIRST_ACK, joint_policy
from joint.store import JointRegistry
from lesson.contract import BusinessError, OriginalIdentity, fields, invalid, stable_id, write_transaction
from lesson.register import LessonRegistry


def confirm_mark(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, ('lesson', 'desk', 'original', 'stroke'), ('reference',))
    identity = OriginalIdentity.from_wire({key: body[key] for key in ('lesson', 'desk', 'original')})

    with write_transaction(connection):
        lesson = LessonRegistry(connection).require(identity.lesson)
        if identity.desk not in lesson.desks:
            raise invalid('The desk is outside this lesson')
        history = MarkHistory(connection, lesson.layout)
        stroke = normalize_stroke(body['stroke'], lesson.layout)

        joint_registry = JointRegistry(connection)
        group = joint_registry.find_lesson_group(identity.lesson)
        if group is not None and group.slot_of(identity, lesson):
            current = history.find(identity)
            if current is not None and current.joint is not None:
                raise BusinessError(
                    409, 'joint_conflict',
                    f'Original {identity.original} is a member of formed joint group {group.joint}; '
                    'its stroke is confirmed through /joint-marks',
                )
            if current is None and joint_policy() == RESERVE_FIRST_ACK and joint_registry.list_acks(group, lesson):
                raise BusinessError(
                    409, 'joint_conflict',
                    f'Original {identity.original} is reserved by joint group {group.joint} '
                    'after its first acknowledgment',
                )

        reference = resolve_peer_reference(body.get('reference'), lesson, identity.desk, history)
        existing = history.find(identity)
        if existing is not None:
            if (existing.stroke, existing.reference) != (stroke, reference):
                raise BusinessError(409, 'confirmation_conflict', 'This original has a different confirmation')
            return existing.payload()

        mark = ConfirmedMark(
            identity, history.next_sequence(identity.lesson, identity.desk), stroke,
            reference, stable_id('confirm', identity.key()),
        )
        history.append(mark)
        return mark.payload()
