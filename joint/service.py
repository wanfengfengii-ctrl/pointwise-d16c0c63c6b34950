"""HTTP actions for ``POST/GET /joint-marks``.

Registration records one joint group per lesson.  Each desk acknowledges its own
stroke independently.  The two formal marks (with in-desk sequence positions)
are created atomically only when both acknowledgments are present.
"""
import sqlite3

from drawing.history import ConfirmedMark, MarkHistory
from drawing.strokes import normalize_stroke
from joint.binding import JointBinding
from joint.policy import CLAIM_AT_FORMATION, joint_policy
from joint.store import JointAck, JointGroup, JointRegistry
from lesson.contract import (
    BusinessError,
    OriginalIdentity,
    fields,
    identifier,
    invalid,
    original_id,
    stable_id,
    write_transaction,
)
from lesson.register import LessonRecord, LessonRegistry


REGISTER_FIELDS = ('lesson', 'joint', 'left', 'right')
ACK_FIELDS = ('lesson', 'joint', 'left', 'right', 'desk', 'stroke')


def _load_lesson(connection: sqlite3.Connection, payload: dict) -> tuple[str, LessonRecord]:
    lesson_id = identifier(payload['lesson'], 'lesson')
    lesson = LessonRegistry(connection).require(lesson_id)
    return lesson_id, lesson


def _group_view(
    registry: JointRegistry,
    lesson: LessonRecord,
    group: JointGroup,
) -> dict:
    acks = registry.list_acks(group, lesson)
    acknowledged = [ack.desk for ack in acks]
    formed = len(acks) == 2
    view = {
        'lesson': group.lesson,
        'joint': group.joint,
        'left': group.left_original,
        'right': group.right_original,
        'desks': list(lesson.desks),
        'occupancy': joint_policy(),
        'status': 'formed' if formed else 'pending',
        'acknowledged': acknowledged,
        'acks': [ack.payload(group, lesson) for ack in acks],
    }
    if formed:
        history = MarkHistory(registry.connection, lesson.layout)
        members = []
        for desk, original in zip(lesson.desks, (group.left_original, group.right_original), strict=True):
            mark = history.find(OriginalIdentity(lesson.lesson, desk, original))
            if mark is None:
                view['status'] = 'pending'
                view['acknowledged'] = acknowledged
                break
            members.append({
                'identity': mark.identity.payload(),
                'sequence': mark.sequence,
                'confirmation_id': mark.confirmation_id,
            })
        else:
            view['members'] = members
    return view


def get_joint_marks(connection: sqlite3.Connection, query: dict) -> dict:
    body = fields(query, ('lesson', 'joint'))
    lesson_id, lesson = _load_lesson(connection, body)
    joint = identifier(body['joint'], 'joint')
    group = JointRegistry(connection).find_group(lesson_id, joint)
    if group is None:
        raise BusinessError(404, 'joint_not_found', f'No joint group {joint} in lesson {lesson_id}')
    return _group_view(JointRegistry(connection), lesson, group)


def register_joint(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, REGISTER_FIELDS)
    lesson_id, lesson = _load_lesson(connection, body)
    joint = identifier(body['joint'], 'joint')
    left = original_id(body['left'])
    right = original_id(body['right'])

    with write_transaction(connection):
        registry = JointRegistry(connection)
        existing = registry.find_group(lesson_id, joint)
        if existing is not None:
            if (existing.left_original, existing.right_original) != (left, right):
                raise BusinessError(
                    409, 'joint_conflict',
                    f'Joint {joint} was registered with different member originals',
                )
            return _group_view(registry, lesson, existing)

        other = registry.find_lesson_group(lesson_id)
        if other is not None:
            raise BusinessError(
                409, 'joint_conflict',
                f'Lesson {lesson_id} already has joint group {other.joint}',
            )

        history = MarkHistory(connection, lesson.layout)
        for desk, original in zip(lesson.desks, (left, right), strict=True):
            identity = OriginalIdentity(lesson_id, desk, original)
            if history.find(identity) is not None:
                raise BusinessError(
                    409, 'joint_occupied',
                    f'Original {original} at desk {desk} already has a formal confirmation',
                )

        group = JointGroup(lesson_id, joint, left, right)
        registry.insert_group(group)
        return _group_view(registry, lesson, group)


def _binding_for(group: JointGroup, lesson: LessonRecord) -> JointBinding:
    return JointBinding(
        group.joint,
        (
            OriginalIdentity(lesson.lesson, lesson.desks[0], group.left_original),
            OriginalIdentity(lesson.lesson, lesson.desks[1], group.right_original),
        ),
    )


def _form_group(
    connection: sqlite3.Connection,
    lesson: LessonRecord,
    group: JointGroup,
    registry: JointRegistry,
) -> None:
    """Create both formal marks atomically. Caller holds the write transaction."""
    acks = registry.list_acks(group, lesson)
    if len(acks) != 2:
        return
    history = MarkHistory(connection, lesson.layout)
    binding = _binding_for(group, lesson)
    for desk, original, ack in zip(
        lesson.desks, (group.left_original, group.right_original), acks_in_desk_order(acks, lesson),
        strict=True,
    ):
        identity = OriginalIdentity(lesson.lesson, desk, original)
        if history.find(identity) is not None:
            raise BusinessError(
                409, 'joint_disqualified',
                f'Joint {group.joint} cannot form: {original} at desk {desk} '
                'is already occupied by a formal mark',
            )
        sequence = history.next_sequence(lesson.lesson, desk)
        mark = ConfirmedMark(
            identity, sequence, ack.stroke, None,
            stable_id('confirm', identity.key()), binding,
        )
        history.append(mark)


def acks_in_desk_order(acks: tuple[JointAck, ...], lesson: LessonRecord) -> tuple[JointAck, ...]:
    by_desk = {ack.desk: ack for ack in acks}
    return tuple(by_desk[desk] for desk in lesson.desks)


def ack_joint(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, ACK_FIELDS)
    lesson_id, lesson = _load_lesson(connection, body)
    joint = identifier(body['joint'], 'joint')
    left = original_id(body['left'])
    right = original_id(body['right'])
    desk = identifier(body['desk'], 'desk')
    if desk not in lesson.desks:
        raise invalid('The desk is outside this lesson')
    stroke = normalize_stroke(body['stroke'], lesson.layout)

    with write_transaction(connection):
        registry = JointRegistry(connection)
        group = registry.find_group(lesson_id, joint)
        if group is None:
            raise BusinessError(404, 'joint_not_found', f'No joint group {joint} in lesson {lesson_id}')
        if (group.left_original, group.right_original) != (left, right):
            raise BusinessError(
                409, 'joint_conflict',
                'The acknowledgment parameters do not match the registered joint group',
            )

        existing_ack = registry.find_ack(group, desk, lesson.layout)
        if existing_ack is not None:
            if existing_ack.stroke != stroke:
                raise BusinessError(
                    409, 'joint_ack_conflict',
                    f'Desk {desk} already acknowledged joint {joint} with different stroke text',
                )
            return existing_ack.payload(group, lesson)

        # A first acknowledgment under the reserve convention claims both numbers
        # immediately.  If either slot was taken by an ordinary confirmation in
        # the registration-to-first-ack window, the group is disqualified.
        if joint_policy() != CLAIM_AT_FORMATION:
            has_other_ack = any(
                registry.find_ack(group, peer, lesson.layout) is not None
                for peer in lesson.desks if peer != desk
            )
            if not has_other_ack:
                history = MarkHistory(connection, lesson.layout)
                for slot_desk, original in zip(lesson.desks, (group.left_original, group.right_original), strict=True):
                    identity = OriginalIdentity(lesson_id, slot_desk, original)
                    if history.find(identity) is not None:
                        raise BusinessError(
                            409, 'joint_disqualified',
                            f'Joint {joint} cannot reserve {original} at desk {slot_desk}: '
                            'a formal mark already occupies the number',
                        )

        ack = JointAck(
            lesson_id, joint, desk, stroke,
            JointRegistry.ack_identity(lesson_id, joint, desk),
        )
        registry.insert_ack(ack)

        # When the second desk acknowledges, both halves become formal together.
        # A disqualifying occupation raises inside this transaction and rolls
        # back the just-recorded second acknowledgment.
        _form_group(connection, lesson, group, registry)
        return ack.payload(group, lesson)


def joint_mark_endpoint(connection: sqlite3.Connection, payload: dict) -> dict:
    if not isinstance(payload, dict) or 'desk' in payload or 'stroke' in payload:
        return ack_joint(connection, payload)
    return register_joint(connection, payload)
