# model/road.py

from dataclasses import dataclass, field


@dataclass
class Road:
    id: int
    tiles: list[tuple[int, int]] = field(default_factory=list)
