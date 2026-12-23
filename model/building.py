from dataclasses import dataclass
from typing import Dict, List, Optional
from model.inventory import Inventory
from model.worker import WorkerState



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

    def rotated_doors(self, rotation: int) -> list[tuple[int, int]]:
        """Door tiles after `rotation` clockwise quarter turns."""
        doors = [(x, y) for x, y in self.doors]
        for turn in range(rotation % 4):
            height = self.rotated_size(turn)[1]
            doors = [(height - 1 - y, x) for x, y in doors]
        return doors

@dataclass
class Door:
    x: int
    y: int
    direction : str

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


