import sqlite3

from lesson.contract import BusinessError, fields, identifier, invalid, write_transaction
from lesson.layout import layout_identity, parse_layout
from lesson.register import LessonRecord, LessonRegistry


def open_lesson(connection: sqlite3.Connection, payload: dict) -> dict:
    body = fields(payload, ('lesson', 'desks', 'layout'))
    lesson = identifier(body['lesson'], 'lesson')
    raw_desks = body['desks']
    if not isinstance(raw_desks, list) or len(raw_desks) != 2:
        raise invalid('desks must contain the left and right desk identifiers')
    left = identifier(raw_desks[0], 'left desk')
    right = identifier(raw_desks[1], 'right desk')
    if left == right:
        raise invalid('The two desks must be different')
    layout = parse_layout(body['layout'])
    requested = LessonRecord(lesson, (left, right), layout, layout_identity(layout))

    with write_transaction(connection):
        registry = LessonRegistry(connection)
        existing = registry.find(lesson)
        if existing is None:
            registry.insert(requested)
            return requested.payload()
        if existing != requested:
            raise BusinessError(409, 'lesson_conflict', 'This lesson already has a different configuration')
        return existing.payload()
