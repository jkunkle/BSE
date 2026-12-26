import random

from utils.error import Error
from utils.error_type import PlacementError

from model.grid import Grid
from model.building import Building, Door
from model.inventory import Inventory
from model.supply_link import SupplyLink
from model.worker import Worker, WorkerState, NeedType
from model.contract import Contract
from model.bill import BillItem
from model.road import Road


class World():

    def __init__(self, config_store, x=50, y=50, money=1000):

        self._x_max = x
        self._y_max = y


        self.grid = Grid(x, y)
        self.config = config_store

        self.buildings : dict[int, Building] = {}
        self.transport_jobs = {}
        self.supply_links: dict[int, SupplyLink] = {}
        self.workers : dict[int, Worker] = {}
        self.contracts : dict[int, Contract] = {}
        self.bill : list[BillItem] = []
        self.roads : dict[int, Road] = {}

        self._next_building_id: int = 0
        self._next_supply_link_id: int = 0
        self._next_transport_job_id: int = 0
        self._next_worker_id: int = 0
        self._next_contract_id: int = 0
        self._next_road_id: int = 0

        self.changed_buildings = set()
        self.changed_transport_jobs = set()
        self.changed_contracts: set[int] = set()
        self.changed_grid = False
        self.day = 0
        self.day_time = 0
        self.time = 0
        self.money = money
        self.speed = 500

        self.minutes_in_day = 200
        self.export_day_time = 100
        # FIXME -- needs to be configurable
        self.export_completed = False

        self._init_contracts()
        self.contract_list_order : List[int] = []
        self.contract_item_key = None

    def __repr__(self):

        info_str = ''
        for building in self.buildings:
            info_str += building.__repr__() + '\n'

        return info_str

    def _init_contracts(self):

        for ikey, item in self.config.items.items():

            cid = self.get_next_contract_id()

            self.contracts[cid] = Contract(
                id = cid,
                item_key=ikey,
                amount=0,
                price=item.price
            )
    def get_contract_ids_sorted_by_price(self) -> list[int]:
        return sorted(
            self.contracts.keys(),
            key=lambda contract_id: (
                -self.contracts[contract_id].price,
                self.contracts[contract_id].item_key,
            ),
        )

    def get_export_hub(self):
        for b in self.buildings.values():
            if b.building_type_key == 'export':
                return b

        return None

    def increase_contract_amount(self, contract_id: int) -> None:
        self.contracts[contract_id].increase_amount()
        self._sync_export_hub_limits()

    def decrease_contract_amount(self, contract_id: int) -> None:
        self.contracts[contract_id].decrease_amount()
        self._sync_export_hub_limits()

    def _sync_export_hub_limits(self) -> None:
        # The export hub isn't general storage: it should only ever hold as
        # much of an item as is currently contracted to be sold, so it can't
        # be used to stockpile goods that aren't actually being exported.
        export_hub = self.get_export_hub()
        if export_hub is None:
            return

        for contract in self.contracts.values():
            export_hub.inventory.limits[contract.item_key] = contract.amount

    def get_n_idle_workers(self):
        
        return len(list(filter(
            lambda w: w.state == WorkerState.IDLE,
            self.workers.values()
        )))

    def increase_speed(self):
        if self.speed < 100:
            self.speed *= 2
        else:
            self.speed += 100

    def decrease_speed(self):
        if self.speed > 100:
            self.speed -= 100

        else:
            self.speed = self.speed/2.
            

    def advance_time(self, dt: float) -> None:
        if dt <= 0:
            raise ValueError("dt must be positive")

        self.time += dt
        self.day_time += dt

        for w in self.workers.values():
            wtypekey = w.type_key

            wtype = self.config.worker_types[wtypekey]

            w.needs[NeedType.FOOD] = (
                w.needs[NeedType.FOOD] 
                + wtype.need_rates[NeedType.FOOD]*dt
            )
            if w.state == WorkerState.RESTING:
                w.needs[NeedType.RECREATION] = min(1.0,
                    w.needs[NeedType.RECREATION]
                    - wtype.need_rates[NeedType.RECREATION]*dt
                )
                w.needs[NeedType.SLEEP] = min(1.0,
                    w.needs[NeedType.SLEEP]
                    - wtype.need_rates[NeedType.SLEEP]*dt
                )
            elif w.state != WorkerState.IDLE:
                w.needs[NeedType.RECREATION] = (
                    w.needs[NeedType.RECREATION]
                    + wtype.need_rates[NeedType.RECREATION]*dt
                )
                w.needs[NeedType.SLEEP] = (
                    w.needs[NeedType.SLEEP]
                    + wtype.need_rates[NeedType.SLEEP]*dt
                )
            


        if self.day_time >= self.minutes_in_day:
            self.day += 1
            self.day_time = 0
            self.export_completed = False
            self.bill = []

        if self.day_time >= self.export_day_time and not self.export_completed:

            self.bill = []

            n_workers = len(self.workers)
            avg_salary = sum(w.salary for w in self.workers.values()) / n_workers if n_workers else 0

            self.bill.append(BillItem(
                name='workers',
                amount=n_workers,
                price=-1*avg_salary
            ))

            export_hub = self.get_export_hub()

            if export_hub is not None:
                for contract in self.contracts.values():
                    if contract.amount > 0:
                        stored = export_hub.inventory.get_amount(contract.item_key)
                        to_sell = min(contract.amount, stored)
                        if to_sell > 0:
                            self.bill.append(BillItem(
                                name=contract.item_key,
                                amount=to_sell,
                                price=contract.price
                            ))
                            export_hub.inventory.remove(contract.item_key, to_sell)

            for b in self.bill:
                self.money += b.get_total()

            self.export_completed = True


    def get_next_building_id(self):

        self._next_building_id +=1 

        return self._next_building_id - 1

    def get_next_supply_link_id(self) -> int:
    
        self._next_supply_link_id += 1
    
        return self._next_supply_link_id - 1

    def get_next_transport_job_id(self) -> int:
    
        self._next_transport_job_id += 1
    
        return self._next_transport_job_id - 1

    def get_next_worker_id(self) -> int:
    
        self._next_worker_id += 1
    
        return self._next_worker_id - 1

    def get_next_contract_id(self) -> int:

        self._next_contract_id += 1

        return self._next_contract_id - 1

    def get_next_road_id(self) -> int:

        self._next_road_id += 1

        return self._next_road_id - 1

    def get_building_cost(self, building_type_key: str) -> float:
        # The first export hub is free.
        if building_type_key == 'export' and self.get_export_hub() is None:
            return 0

        return self.config.building_types[building_type_key].cost

    def get_placement_error(
        self, building_type_key: str, x: int, y: int, rotation: int = 0
    ) -> Error | None:
        """Why the building cannot be placed here, or None if it can."""
        building_type = self.config.building_types[building_type_key]
        x_size, y_size = building_type.rotated_size(rotation)

        if not self.grid.is_area_free_for_building(x, y, x_size, y_size):
            return Error(PlacementError.AREA_OCCUPIED, 'Area occupied')

        if 'housing' not in building_type.capabilities:
            n_available = self.get_n_idle_workers()
            if building_type.workers > n_available:
                return Error(
                    PlacementError.LACKING_WORKERS,
                    f'Building requires {building_type.workers}, '
                    f'but only {n_available} available'
                )

        cost = self.get_building_cost(building_type_key)
        if cost > self.money:
            return Error(
                PlacementError.LACKING_FUNDING,
                f'Building cost {cost}, exceeds available funds!'
            )

        return None

    def add_building(self, building_type_key: str, x: int, y: int, rotation: int = 0):

        if building_type_key not in self.config.building_types:
            raise ValueError(f"Unknown building type: {building_type_key}")

        error = self.get_placement_error(building_type_key, x, y, rotation)
        if error is not None:
            return error

        building_type = self.config.building_types[building_type_key]
        x_size, y_size = building_type.rotated_size(rotation)
        cost = self.get_building_cost(building_type_key)

        building_id = self.get_next_building_id()

        doors = Door.for_building(building_type, rotation)

        inventory = Inventory(limits=building_type.storage_limits)

        self.money -= cost

        worker_ids = []
        if 'housing' in building_type.capabilities:
            worker_ids = self.create_idle_workers(
                building_type.workers,
                'standard',
                building_id
            )
        else:
            for iw in range(0, building_type.workers):
                wid = self.get_next_idle_worker_id()
                worker_ids.append(wid)
                if wid is None:
                    raise ValueError('Failed to find idle worker!')

                self.workers[wid].assigned_building_id=building_id
                self.workers[wid].state = WorkerState.ASSIGNED

        curr_recipe_key = None
        if building_type.recipe_keys:
            curr_recipe_key = building_type.recipe_keys[0]

        building = Building(
            id=building_id,
            building_type_key=building_type_key,
            x=x,
            y=y,
            x_size=x_size,
            y_size=y_size,
            rotation=rotation % 4,
            doors = doors,
            worker_ids = worker_ids,
            inventory = inventory,
            recipe_keys = building_type.recipe_keys,
            current_recipe_key = curr_recipe_key
        )

        self.buildings[building_id] = building

        if building_type_key == 'export':
            self._sync_export_hub_limits()

        self.grid.mark_occupied_building(
            x=x,
            y=y,
            x_size=x_size,
            y_size=y_size,
            building_id=building_id,
        )
    
        self.changed_buildings.add(building_id)
        self.changed_grid = True
    
        return building_id

    def delete_building(self, building_id: int) -> None:
        """Delete a building and everything that depends on it."""
        building = self.buildings.pop(building_id)
        self.grid.clear_building(
            building.x, building.y, building.x_size, building.y_size
        )
        self.changed_grid = True

        # Residents leave first, so every worker left after this has a home.
        for worker in list(self.workers.values()):
            if worker.home_building_id == building_id:
                self._remove_worker(worker)

        for link in list(self.supply_links.values()):
            if link.uses_building(building_id):
                self.delete_supply_link(link.id)

        for job in list(self.transport_jobs.values()):
            if job.uses_building(building_id):
                self._cancel_transport_job(job.job_id)

        for worker in self.workers.values():
            if worker.assigned_building_id == building_id:
                self.free_worker(worker.id)
            if worker.located_building_id == building_id:
                self._relocate_worker(worker, worker.home_building_id)

    def _cancel_transport_job(self, job_id: int) -> None:
        """Stop a job partway. The worker turns back to the source with the
        goods, or goes home if the source is gone."""
        job = self.transport_jobs.pop(job_id)
        worker = self.workers[job.worker_id]
        source = self.buildings.get(job.source_building_id)

        if source is None:
            self._relocate_worker(worker, worker.home_building_id)
            return

        if job.amount > 0 and source.inventory.can_add(job.item_key, job.amount):
            source.inventory.add(job.item_key, job.amount)
        self._relocate_worker(worker, source.id)

    def _remove_worker(self, worker: Worker) -> None:
        """Take a worker out of the game, leaving their job vacant."""
        if worker.state == WorkerState.MOVING:
            self._cancel_transport_job(worker.assigned_job_id)

        for employer in (*self.buildings.values(), *self.supply_links.values()):
            if worker.id in employer.worker_ids:
                employer.worker_ids.remove(worker.id)

        del self.workers[worker.id]

    def fill_open_positions(self) -> None:
        """Give idle workers the positions nobody holds, in random order."""
        positions = self._get_open_positions()
        idle_workers = [
            w for w in self.workers.values() if w.state == WorkerState.IDLE
        ]
        random.shuffle(positions)
        random.shuffle(idle_workers)

        # Many workers wait in the same place, so look up each trip only once.
        can_reach: dict[tuple[int, int], bool] = {}

        for employer, building_id, supply_id in positions:
            for worker in idle_workers:
                trip = (worker.located_building_id, building_id)
                if trip not in can_reach:
                    can_reach[trip] = self._can_reach(*trip)
                if can_reach[trip]:
                    employer.worker_ids.append(worker.id)
                    worker.assigned_building_id = building_id
                    worker.assigned_supply_id = supply_id
                    worker.state = WorkerState.ASSIGNED
                    idle_workers.remove(worker)
                    break

    def _get_open_positions(
        self,
    ) -> list[tuple[Building | SupplyLink, int, int | None]]:
        """Each open position as (employer, building to work at, supply link id).
        An employer that lacks several workers is listed once for each."""
        positions = []

        for building in self.buildings.values():
            building_type = self.config.building_types[building.building_type_key]
            if 'housing' not in building_type.capabilities:
                n_open = building_type.workers - len(building.worker_ids)
                positions += [(building, building.id, None)] * n_open

        for link in self.supply_links.values():
            n_open = link.required_workers - len(link.worker_ids)
            positions += [(link, link.source_building_id, link.id)] * n_open

        return positions

    def _can_reach(self, origin_id: int, target_id: int) -> bool:
        return origin_id == target_id or self.get_road_path(
            self.buildings[origin_id], self.buildings[target_id]
        ) is not None

    def _relocate_worker(self, worker: Worker, building_id: int) -> None:
        """Put a worker straight into a building, without walking there."""
        worker.located_building_id = building_id
        worker.assigned_job_id = None
        if worker.assigned_building_id is None:
            worker.state = WorkerState.IDLE
        else:
            worker.state = WorkerState.ASSIGNED

    def add_road(self, x1: int, y1: int, x2: int, y2: int) -> int:
        self.grid.require_inside(x1, y1)
        self.grid.require_inside(x2, y2)

        path = self._compute_road_path(x1, y1, x2, y2)

        new_tiles = []
        for tx, ty in path:
            tile = self.grid.get_tile(tx, ty)
            if tile.building_id is not None:
                raise ValueError(f"Cannot build a road through a building at ({tx}, {ty})")
            if tile.road_id is None:
                new_tiles.append((tx, ty))
            # Tiles that are already road are left alone -- this lets a new
            # segment connect to (or branch off) an existing road network
            # without taking over its tiles.

        if not new_tiles:
            raise ValueError("Road already exists along this path")

        road_id = self.get_next_road_id()
        self.roads[road_id] = Road(id=road_id, tiles=new_tiles)

        for tx, ty in new_tiles:
            self.grid.get_tile(tx, ty).road_id = road_id

        self.changed_grid = True

        return road_id

    def delete_road(self, road_id: int) -> None:
        road = self.roads[road_id]

        for tx, ty in road.tiles:
            self.grid.get_tile(tx, ty).road_id = None

        del self.roads[road_id]

        self.changed_grid = True

    def _compute_road_path(self, x1: int, y1: int, x2: int, y2: int) -> list[tuple[int, int]]:
        # Simple L-shaped path: horizontal leg first, then vertical.
        tiles = [(x1, y1)]

        x, y = x1, y1
        while x != x2:
            x += 1 if x2 > x else -1
            tiles.append((x, y))
        while y != y2:
            y += 1 if y2 > y else -1
            tiles.append((x, y))

        return tiles

    def get_road_path(
        self, source: Building, target: Building
    ) -> list[tuple[float, float]] | None:
        """Shortest way along the roads from a door of `source` to a door of
        `target`, or None if no road connects them. The points are in tiles:
        the door, the center of each road tile, and the other door."""
        exits = self._doors_by_road_tile(source)
        entrances = self._doors_by_road_tile(target)

        road_tiles = self.grid.find_road_path(exits, entrances)
        if road_tiles is None:
            return None

        return [
            exits[road_tiles[0]],
            *((x + 0.5, y + 0.5) for x, y in road_tiles),
            entrances[road_tiles[-1]],
        ]

    def _doors_by_road_tile(
        self, building: Building
    ) -> dict[tuple[int, int], tuple[float, float]]:
        """Where each door with a road in front of it is, by that road tile."""
        doors = {}

        for door in building.doors:
            road_x = building.x + door.x + door.outward[0]
            road_y = building.y + door.y + door.outward[1]
            if (
                self.grid.is_inside(road_x, road_y)
                and self.grid.get_tile(road_x, road_y).road_id is not None
            ):
                door_x, door_y = door.threshold
                doors[road_x, road_y] = (building.x + door_x, building.y + door_y)

        return doors

    def delete_supply_link(self, link_id):

        supply_link = self.supply_links[link_id]

        for wid in list(supply_link.worker_ids):
            self.free_worker(wid)

        del self.supply_links[link_id]

    def free_worker(self, wid):
        """Take a worker off their job, which leaves the position open."""
        worker = self.workers[wid]

        if worker.assigned_supply_id is not None:
            employer = self.supply_links.get(worker.assigned_supply_id)
        else:
            employer = self.buildings.get(worker.assigned_building_id)
        if employer is not None and wid in employer.worker_ids:
            employer.worker_ids.remove(wid)

        worker.assigned_building_id = None
        worker.assigned_supply_id = None

        # A worker on the road finishes the trip first, and one at home
        # finishes resting. Both turn idle after that.
        if worker.state == WorkerState.ASSIGNED:
            worker.assigned_job_id = None
            worker.state = WorkerState.IDLE

    def add_supply_link(
        self,
        source_building_id: int,
        target_building_id: int,
        item_key: str,
        required_workers : int,
        amount_per_job: int = 1,
    ) -> int:
        if amount_per_job <= 0:
            raise ValueError("amount_per_job must be positive")

        if source_building_id not in self.buildings:
            raise ValueError(f"Unknown source building: {source_building_id}")
    
        if target_building_id not in self.buildings:
            raise ValueError(f"Unknown target building: {target_building_id}")

        if self.buildings[source_building_id].building_type_key == 'market':
            raise ValueError("A market cannot be a supply link source; items may only flow into it")

        n_available = self.get_n_idle_workers()
        if required_workers > n_available:
            return Error(
                PlacementError.LACKING_WORKERS,
                f'Supply link requires {required_workers} workers, '
                'but only {n_available} available'
            )
    
        supply_link_id = self.get_next_supply_link_id()

        worker_ids = []
        for iw in range(0, required_workers):
            wid = self.get_next_idle_worker_id()
            if wid is None:
                raise ValueError('Failed to find idle worker!')

            worker_ids.append(wid)

            self.workers[wid].assigned_supply_id=supply_link_id
            self.workers[wid].assigned_building_id=source_building_id
            self.workers[wid].state = WorkerState.ASSIGNED

        self.supply_links[supply_link_id] = SupplyLink(
            id=supply_link_id,
            source_building_id=source_building_id,
            target_building_id=target_building_id,
            item_key=item_key,
            amount_per_job=amount_per_job,
            worker_ids = worker_ids,
            required_workers=required_workers,
        )

        return supply_link_id

    def get_next_idle_worker_id(self):

        for wid, wkr in self.workers.items():
            if wkr.state == WorkerState.IDLE:
                return wid

        return None

    def create_idle_workers(
        self,
        n_workers: int,
        type_key: str,
        home_building_id: int
        ):

        worker_ids = []
        for w in range(0, n_workers):
            wid = self.get_next_worker_id()
            worker_ids.append(wid)
            wkr = Worker(
                id=wid,
                type_key=type_key,
                home_building_id=home_building_id,
                located_building_id=home_building_id,
                state=WorkerState.IDLE,
            )
            self.workers[wid] = wkr

        return worker_ids



