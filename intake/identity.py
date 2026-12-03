from lesson.contract import OriginalIdentity, invalid
from lesson.register import LessonRecord, LessonRegistry


DeliveryIdentity = OriginalIdentity


def decode_identity(value) -> DeliveryIdentity:
    return DeliveryIdentity.from_wire(value)


def validate_identity(
    identity: DeliveryIdentity, lesson: LessonRecord, *, reference_from: str | None = None,
) -> None:
    if identity.lesson != lesson.lesson or identity.desk not in lesson.desks:
        raise invalid('The delivery identity is outside this lesson')
    if reference_from is not None and identity.desk != LessonRegistry.peer_of(lesson, reference_from):
        raise invalid('The delivery reference must identify the other desk')


def delivery_key(identity: DeliveryIdentity) -> tuple[str, str, str]:
    return identity.key()
