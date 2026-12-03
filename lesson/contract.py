import hashlib
import json
import re
from contextlib import contextmanager
from dataclasses import dataclass


_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')


class BusinessError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code

    def payload(self) -> dict:
        return {'error': {'code': self.code, 'message': str(self)}}


def invalid(message: str) -> BusinessError:
    return BusinessError(400, 'invalid_request', message)


def fields(value, required, optional=()) -> dict:
    if not isinstance(value, dict):
        raise invalid('Expected a JSON object')
    missing = set(required).difference(value)
    unexpected = set(value).difference(required, optional)
    if missing or unexpected:
        raise invalid(f'Invalid fields (missing {sorted(missing)}, unexpected {sorted(unexpected)})')
    return value


def identifier(value, field: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise invalid(f'{field} must be an identifier')
    return value


def original_id(value) -> str:
    original = identifier(value, 'original')
    if original == '0':
        raise invalid('The original number 0 is reserved')
    return original


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def stable_id(prefix: str, value) -> str:
    digest = hashlib.sha256(canonical_json(value).encode('ascii')).hexdigest()
    return f'{prefix}-{digest}'


@dataclass(frozen=True)
class OriginalIdentity:
    lesson: str
    desk: str
    original: str

    @classmethod
    def from_wire(cls, value):
        payload = fields(value, ('lesson', 'desk', 'original'))
        return cls(
            identifier(payload['lesson'], 'lesson'),
            identifier(payload['desk'], 'desk'),
            original_id(payload['original']),
        )

    def key(self) -> tuple[str, str, str]:
        return self.lesson, self.desk, self.original

    def payload(self) -> dict:
        return {'lesson': self.lesson, 'desk': self.desk, 'original': self.original}


@contextmanager
def write_transaction(connection):
    connection.execute('BEGIN IMMEDIATE')
    with connection:
        yield
