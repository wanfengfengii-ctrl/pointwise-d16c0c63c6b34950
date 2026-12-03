from lesson.register import LessonRecord


def build_legend(lesson: LessonRecord, ends: dict[str, str | int]) -> dict:
    return {
        'layout_id': lesson.layout_id,
        'layout': lesson.layout.payload(),
        'ends': dict(ends),
    }
