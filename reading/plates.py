from intake.edition import Delivery
from lesson.register import SIDES, LessonRecord


def render_plates(lesson: LessonRecord, records: tuple[tuple[Delivery, ...], ...]) -> list[dict]:
    plates = []
    for side, desk, entries in zip(SIDES, lesson.desks, records, strict=True):
        marks = []
        for delivery in entries:
            marks.append({
                'sequence': delivery.sequence,
                'original': delivery.identity.original,
                'stroke': delivery.stroke.payload(),
                'reference': delivery.reference.payload() if delivery.reference is not None else None,
            })
        plates.append({'side': side, 'desk': desk, 'marks': marks})
    return plates
