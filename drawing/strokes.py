from dataclasses import dataclass

from lesson.contract import fields, invalid
from lesson.layout import Layout


@dataclass(frozen=True)
class Stroke:
    kind: str
    points: tuple[tuple[int, int], ...]
    text: str | None

    def payload(self) -> dict:
        result = {'kind': self.kind, 'points': [list(point) for point in self.points]}
        if self.text is not None:
            result['text'] = self.text
        return result


def normalize_stroke(value, layout: Layout) -> Stroke:
    body = fields(value, ('kind', 'points'), ('text',))
    kind = body['kind']
    if kind not in ('line', 'note'):
        raise invalid('stroke kind must be line or note')

    raw_points = body['points']
    if not isinstance(raw_points, list):
        raise invalid('stroke points must be an array')
    if kind == 'line' and len(raw_points) < 2:
        raise invalid('A line needs at least two points')
    if kind == 'note' and len(raw_points) != 1:
        raise invalid('A note needs exactly one point')

    points = []
    for index, point in enumerate(raw_points, start=1):
        if not isinstance(point, list) or len(point) != 2 or not layout.contains_point(*point):
            raise invalid(f'Stroke point {index} must be an integer pair within the lesson grid')
        points.append((point[0], point[1]))

    text = body.get('text')
    if 'text' in body and (not isinstance(text, str) or not text.strip()):
        raise invalid('stroke text must be a non-empty string')
    if kind == 'note' and text is None:
        raise invalid('A note needs text')
    return Stroke(kind, tuple(points), text)
