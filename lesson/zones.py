from dataclasses import dataclass

from lesson.contract import fields, identifier, invalid


@dataclass(frozen=True)
class Zone:
    name: str
    bounds: tuple[int, int, int, int]

    def payload(self) -> dict:
        return {'id': self.name, 'bounds': list(self.bounds)}


def parse_zones(value, width: int, height: int) -> tuple[Zone, ...]:
    if not isinstance(value, list):
        raise invalid('zones must be an array in declaration order')

    zones = []
    used_names = set()
    for raw_zone in value:
        item = fields(raw_zone, ('id', 'bounds'))
        name = identifier(item['id'], 'zone id')
        if name in used_names:
            raise invalid(f'Duplicate teaching zone {name}')
        bounds = item['bounds']
        if not isinstance(bounds, list) or len(bounds) != 4:
            raise invalid(f'Zone {name} needs four bounds')
        if any(type(bound) is not int for bound in bounds):
            raise invalid(f'Zone {name} bounds must be integers')
        left, top, right, bottom = bounds
        if not (0 <= left <= right < width and 0 <= top <= bottom < height):
            raise invalid(f'Zone {name} is outside the grid or has inverted bounds')
        zones.append(Zone(name, (left, top, right, bottom)))
        used_names.add(name)
    return tuple(zones)
