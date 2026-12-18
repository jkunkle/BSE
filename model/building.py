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

    rotation : int = 0 #0 = 0, 1 = 90, 2 = 180, 3 = 270, 
    editing : bool = False


