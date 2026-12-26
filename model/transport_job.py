# model/transport_job.py

from dataclasses import dataclass
from enum import Enum, auto
from itertools import pairwise
from math import dist
from model.worker import WorkerState


class TransportJobState(Enum):
    IN_TRANSIT = auto()
    COMPLETED = auto()
    CANCELLED = auto()

def path_length(path: list[tuple[float, float]]) -> float:
    return sum(dist(a, b) for a, b in pairwise(path))


@dataclass
class TransportJob:
    job_id: int

    source_building_id: int
    target_building_id: int

    item_key: str
    amount: int

    start_time: float
    finish_time: float

    worker_id : int 

    path: list[tuple[float, float]]  # door to door, in tiles

    state: TransportJobState = TransportJobState.IN_TRANSIT
    
    def uses_building(self, building_id: int) -> bool:
        return building_id in (self.source_building_id, self.target_building_id)

    def progress(self, world_time: float) -> float:
        duration = self.finish_time - self.start_time

        if duration <= 0:
            return 1.0

        value = (world_time - self.start_time) / duration
        return max(0.0, min(1.0, value))

    def position(self, world_time: float) -> tuple[float, float]:
        """Where the worker is along the path, in tiles."""
        remaining = self.progress(world_time) * path_length(self.path)

        for (x1, y1), (x2, y2) in pairwise(self.path):
            step = dist((x1, y1), (x2, y2))
            if remaining < step:
                part = remaining / step
                return x1 + (x2 - x1) * part, y1 + (y2 - y1) * part
            remaining -= step

        return self.path[-1]
