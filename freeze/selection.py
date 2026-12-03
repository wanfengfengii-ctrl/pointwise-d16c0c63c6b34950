from dataclasses import dataclass

from lesson.contract import OriginalIdentity, fields, invalid, original_id
from lesson.register import SIDES, LessonRecord


@dataclass(frozen=True)
class Selection:
    left: str | int
    right: str | int

    def payload(self) -> dict:
        return {'left': self.left, 'right': self.right}

    def identities(self, lesson: LessonRecord):
        for desk, original in zip(lesson.desks, (self.left, self.right), strict=True):
            if original == 0:
                yield None
            else:
                yield OriginalIdentity(lesson.lesson, desk, original)


def _parse_point(value, lesson: LessonRecord, desk: str) -> str | int:
    if type(value) is int and value == 0:
        return 0
    if isinstance(value, dict):
        point = OriginalIdentity.from_wire(value)
        if point.lesson != lesson.lesson or point.desk != desk:
            raise invalid('The selected original must belong to this lesson and desk')
        return point.original
    return original_id(value)


def parse_selection(value, lesson: LessonRecord) -> Selection:
    body = fields(value, SIDES)
    left, right = lesson.desks
    return Selection(_parse_point(body['left'], lesson, left), _parse_point(body['right'], lesson, right))
