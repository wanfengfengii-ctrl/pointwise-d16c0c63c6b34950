import sqlite3
from dataclasses import dataclass

from drawing.preview import find_confirmed_mark
from drawing.strokes import Stroke, normalize_stroke
from intake.identity import DeliveryIdentity, decode_identity, validate_identity
from lesson.contract import fields, invalid
from lesson.register import LessonRecord


DELIVERY_FIELDS = ('version', 'identity', 'sequence', 'stroke', 'reference')


@dataclass(frozen=True)
class Delivery:
    identity: DeliveryIdentity
    sequence: int
    stroke: Stroke
    reference: DeliveryIdentity | None

    def payload(self) -> dict:
        return {
            'version': 1,
            'identity': self.identity.payload(),
            'sequence': self.sequence,
            'stroke': self.stroke.payload(),
            'reference': self.reference.payload() if self.reference is not None else None,
        }


def export_delivery(connection: sqlite3.Connection, query: dict) -> dict:
    mark = find_confirmed_mark(connection, query)
    return Delivery(mark.identity, mark.sequence, mark.stroke, mark.reference).payload()


def decode_delivery(value, lesson: LessonRecord) -> Delivery:
    body = fields(value, DELIVERY_FIELDS)
    if type(body['version']) is not int or body['version'] != 1:
        raise invalid('Unsupported delivery version')
    sequence = body['sequence']
    if type(sequence) is not int or not 1 <= sequence <= 2**63 - 1:
        raise invalid('sequence must be a positive SQLite integer')

    identity = decode_identity(body['identity'])
    validate_identity(identity, lesson)
    stroke = normalize_stroke(body['stroke'], lesson.layout)
    reference = None
    if body['reference'] is not None:
        reference = decode_identity(body['reference'])
        validate_identity(reference, lesson, reference_from=identity.desk)
    return Delivery(identity, sequence, stroke, reference)
