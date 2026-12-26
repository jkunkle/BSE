from dataclasses import dataclass
from typing import Dict, List, Optional
from model.inventory import Inventory
from model.worker import WorkerState


@dataclass
class Door:
    """A door on the outer wall of one tile, relative to the building's top
    left corner."""
    x: int
    y: int
    outward: tuple[int, int]  # step to the tile in front of the door

    @classmethod
    def for_building(
        cls, building_type: BuildingTypeDefinition, rotation: int
    ) -> list[Door]:
        """All doors of a building after `rotation` clockwise quarter turns."""
        x_size, y_size = building_type.x_size, building_type.y_size
        return [
            cls.on_wall(x, y, x_size, y_size).rotated(rotation, x_size, y_size)
            for x, y in building_type.doors
        ]

    @classmethod
    def on_wall(cls, x: int, y: int, x_size: int, y_size: int) -> Door:
        """A door on tile (x, y) of an x_size by y_size building. A corner
        tile touches two walls; the left or right wall wins."""
        if x == 0:
            outward = (-1, 0)
        elif x == x_size - 1:
            outward = (1, 0)
        elif y == 0:
            outward = (0, -1)
        else:
            outward = (0, 1)
        return cls(x, y, outward)

    def rotated(self, rotation: int, x_size: int, y_size: int) -> Door:
        """This door after its x_size by y_size building makes `rotation`
        clockwise quarter turns. It stays on the same wall as it turns."""
        door = self
        for _ in range(rotation % 4):
            out_x, out_y = door.outward
            door = Door(y_size - 1 - door.y, door.x, (-out_y, out_x))
            x_size, y_size = y_size, x_size
        return door

    @property
    def threshold(self) -> tuple[float, float]:
        """The middle of the doorway, where workers enter and exit."""
        out_x, out_y = self.outward
        return self.x + 0.5 + out_x / 2, self.y + 0.5 + out_y / 2


@dataclass(frozen=True)
class BuildingTypeDefinition:
    key: str
    name: str
    x_size: int
    y_size: int
    workers: int
    capabilities: List[str]
    doors : int
    cost : float
    recipe_keys: List[str]
    storage_limits: Dict[str, int]
    color : List[int]
    key_code : str

    def rotated_size(self, rotation: int) -> tuple[int, int]:
        """(x_size, y_size) after `rotation` clockwise quarter turns."""
        if rotation % 2 == 1:
            return self.y_size, self.x_size
        return self.x_size, self.y_size

@dataclass
class Building:
    id: int
    building_type_key: str
    x: int
    y: int
    x_size : int 
    y_size : int


    doors : List[Door] 
    inventory: Inventory
    worker_ids: List[int]

    recipe_keys: List[str] 
    current_recipe_key : str | None = None

    production_start_time : float | None = None
    production_end_time : float | None = None

    rotation : int = 0 # clockwise: 0 = 0, 1 = 90, 2 = 180, 3 = 270
    editing : bool = False


