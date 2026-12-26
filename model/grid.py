# model/grid.py

from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Iterable, Iterator


class TerrainType(Enum):
    GRASS = auto()
    WATER = auto()
    ROCK = auto()
    FOREST = auto()


@dataclass
class Tile:
    terrain: TerrainType = TerrainType.GRASS
    buildable: bool = True
    walkable: bool = True

    building_id : int | None = None
    road_id : int | None = None


@dataclass
class Grid:
    x_size : int
    y_size : int
    _tiles: list[list[Tile]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.x_size <= 0 or self.y_size <= 0:
            raise ValueError("Grid x and y sizes must be positive")

        self.tiles = [
            [Tile() for _ in range(self.x_size)]
            for _ in range(self.y_size)
        ]

    def is_inside(self, x: int, y: int) -> bool:
        return 0 <= x < self.x_size and 0 <= y < self.y_size

    def require_inside(self, x: int, y: int) -> None:
        if not self.is_inside(x, y):
            raise IndexError(f"Tile ({x}, {y}) is outside the grid")

    def get_tile(self, x: int, y: int) -> Tile:
        self.require_inside(x, y)
        return self.tiles[y][x]

    def get_building_at_tile(self, x: int, y:int) -> int:
        return self.tiles[y][x].building_id
        

    def set_tile(self, x: int, y: int, tile: Tile) -> None:
        self.require_inside(x, y)
        self.tiles[y][x] = tile

    def is_area_inside(self, x: int, y: int, x_size: int, y_size: int) -> bool:
        if x_size <= 0 or y_size <= 0:
            return False

        return (
            x >= 0
            and y >= 0
            and x + x_size <= self.x_size
            and y + y_size <= self.y_size
        )

    def iter_area(self, x: int, y: int, x_size: int, y_size: int) -> Iterator[tuple[int, int, Tile]]:
        if not self.is_area_inside(x, y, x_size, y_size):
            raise ValueError(
                f"Area ({x}, {y}, {x_size}, {y_size}) is outside the grid"
            )

        for tile_y in range(y, y + y_size):
            for tile_x in range(x, x + x_size):
                yield tile_x, tile_y, self.tiles[tile_y][tile_x]

    def is_area_free_for_building(self, x: int, y: int, x_size: int, y_size: int) -> bool:
        if not self.is_area_inside(x, y, x_size, y_size):
            return False
    
        for tile_x, tile_y, tile in self.iter_area(x, y, x_size, y_size):
            if tile.building_id is not None or tile.road_id is not None:
                return False
    
        return True

    def is_area_walkable(self, x: int, y: int, x_size: int, y_size: int) -> bool:
        if not self.is_area_inside(x, y, x_size, y_size):
            return False

        return all(
            tile.walkable
            for _, _, tile in self.iter_area(x, y, x_size, y_size)
        )
    
    def mark_occupied_building(self, x: int, y: int, x_size: int, y_size: int, building_id: int):
        for _, _, tile in self.iter_area(x, y, x_size, y_size):
            tile.building_id = building_id

    def clear_building(self, x: int, y: int, x_size: int, y_size: int) -> None:
        for _, _, tile in self.iter_area(x, y, x_size, y_size):
            tile.building_id = None

    def road_neighbors(self, x: int, y: int) -> Iterator[tuple[int, int]]:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if self.is_inside(nx, ny) and self.tiles[ny][nx].road_id is not None:
                yield nx, ny

    def find_road_path(
        self,
        start_tiles: Iterable[tuple[int, int]],
        goal_tiles: Iterable[tuple[int, int]],
    ) -> list[tuple[int, int]] | None:
        """Shortest run of connected road tiles from any start tile to any
        goal tile, both included. start/goal tiles must themselves be road
        tiles. Returns None if unreachable."""
        goals = set(goal_tiles)
        # Each visited tile, with the tile it was reached from.
        visited = {tile: None for tile in start_tiles}
        frontier = deque(visited)

        while frontier:
            tile = frontier.popleft()
            if tile in goals:
                path = []
                while tile is not None:
                    path.append(tile)
                    tile = visited[tile]
                return path[::-1]

            for neighbor in self.road_neighbors(*tile):
                if neighbor not in visited:
                    visited[neighbor] = tile
                    frontier.append(neighbor)

        return None
