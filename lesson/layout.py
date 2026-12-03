from dataclasses import dataclass

from lesson.contract import fields, invalid, stable_id
from lesson.zones import Zone, parse_zones


@dataclass(frozen=True)
class Layout:
    width: int
    height: int
    zones: tuple[Zone, ...]

    def contains_point(self, x: int, y: int) -> bool:
        return type(x) is int and type(y) is int and 0 <= x < self.width and 0 <= y < self.height

    def payload(self) -> dict:
        return {
            'width': self.width,
            'height': self.height,
            'zones': [zone.payload() for zone in self.zones],
        }


def parse_layout(value) -> Layout:
    config = fields(value, ('width', 'height', 'zones'))
    width, height = config['width'], config['height']
    if any(type(size) is not int or size < 1 for size in (width, height)):
        raise invalid('Grid dimensions must be positive integers')
    return Layout(width, height, parse_zones(config['zones'], width, height))


def layout_identity(layout: Layout) -> str:
    return stable_id('layout', layout.payload())
