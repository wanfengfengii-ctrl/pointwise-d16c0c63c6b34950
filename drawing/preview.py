import sqlite3

from drawing.history import ConfirmedMark, MarkHistory
from lesson.contract import BusinessError, OriginalIdentity, invalid
from lesson.register import LessonRegistry


def find_confirmed_mark(connection: sqlite3.Connection, query: dict) -> ConfirmedMark:
    identity = OriginalIdentity.from_wire(query)
    lesson = LessonRegistry(connection).require(identity.lesson)
    if identity.desk not in lesson.desks:
        raise invalid('The desk is outside this lesson')
    mark = MarkHistory(connection, lesson.layout).find(identity)
    if mark is None:
        raise BusinessError(404, 'mark_not_found', 'No confirmed mark has that original number at this desk')
    return mark


def preview_mark(connection: sqlite3.Connection, query: dict) -> dict:
    return find_confirmed_mark(connection, query).payload()
