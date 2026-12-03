from drawing.history import MarkHistory
from lesson.contract import OriginalIdentity, invalid
from lesson.register import LessonRecord, LessonRegistry


def resolve_peer_reference(
    value, lesson: LessonRecord, desk: str, history: MarkHistory,
) -> OriginalIdentity | None:
    if value is None:
        return None
    target = OriginalIdentity.from_wire(value)
    if target.lesson != lesson.lesson or target.desk != LessonRegistry.peer_of(lesson, desk):
        raise invalid('A reference must identify the other desk in this lesson')
    mark = history.find(target)
    if mark is None:
        raise invalid('The referenced original has not been confirmed at the other desk')
    return mark.identity
