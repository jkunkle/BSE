import logging

from model.transport_job import TransportJob, TransportJobState, path_length
from model.worker import WorkerState, NeedType

logger = logging.getLogger(__name__)


class TransportSystem:
    def __init__(
        self,
        transport_speed_tiles_per_second: float = 3.0,
        rest_need_threshold: float = 0.95,
    ):
        if transport_speed_tiles_per_second <= 0:
            raise ValueError("transport_speed_tiles_per_second must be positive")

        self.transport_speed_tiles_per_second = transport_speed_tiles_per_second
        self.rest_need_threshold = rest_need_threshold
        self.food_need_per_vegetable = 0.5

    def update(self, world, dt: float) -> None:
        self.complete_finished_jobs(world)
        self.create_jobs_for_worker_activities(world)
        self.create_jobs_from_supply_links(world)

    def complete_finished_jobs(self, world) -> None:
        for job_id, job in list(world.transport_jobs.items()):
            if job.state != TransportJobState.IN_TRANSIT:
                continue

            if world.time < job.finish_time:
                continue

            self._complete_job(world, job_id)

    def create_jobs_for_worker_activities(self, world) -> None:

        for worker in world.workers.values():
            self._try_eat(world, worker)

            if worker.state == WorkerState.RESTING:
                self._try_finish_resting(world, worker)
                continue

            if worker.state == WorkerState.IDLE:
                went_to_market = False
                if worker.needs[NeedType.FOOD] < 0.5:
                    went_to_market = self._try_create_market_job(world, worker)
                if not went_to_market and worker.located_building_id != worker.home_building_id:
                    self._try_create_return_home_job(world, worker)
                continue

            if worker.state != WorkerState.ASSIGNED:
                continue

            if self._is_mid_production(world, worker):
                continue

            if worker.needs[NeedType.FOOD] < 0.5:
                if self._try_create_market_job(world, worker):
                    continue
                # Already at an empty market -- standing here won't feed
                # anyone. Fall through so the worker can still be useful
                # (and, if they're the one restocking it, actually able to).
            if worker.needs[NeedType.SLEEP] < 0.5:
                self._try_create_return_home_job(world, worker)
                continue
            if worker.needs[NeedType.RECREATION] < 0.5:
                self._try_create_return_home_job(world, worker)
                continue

            self._try_create_job_to_assigned_building(world, worker)

    def _is_mid_production(self, world, worker) -> bool:
        building = world.buildings.get(worker.assigned_building_id)
        if building is None:
            return False

        # Only the building's own production staff should be held in place
        # for an in-progress cycle -- a supply-link courier can share the
        # same assigned_building_id (its source) without being the one
        # actually doing the production there.
        if worker.id not in building.worker_ids:
            return False

        # A replacement for a worker who left mid-cycle still has to walk there.
        if worker.located_building_id != building.id:
            return False

        return building.production_end_time is not None

    def _try_create_job_to_assigned_building(self, world, worker) -> None:
        if worker.assigned_building_id is None:
            return

        if worker.located_building_id == worker.assigned_building_id:
            return

        origin = world.buildings[worker.located_building_id]
        destination = world.buildings[worker.assigned_building_id]
        if self.create_empty_transport_job(world, worker, origin, destination):
            return

        # No road to work -- wait at home rather than wherever they are now.
        if worker.located_building_id != worker.home_building_id:
            self._try_create_return_home_job(world, worker)

    def _try_finish_resting(self, world, worker) -> None:
        if worker.needs[NeedType.SLEEP] < self.rest_need_threshold:
            return
        if worker.needs[NeedType.RECREATION] < self.rest_need_threshold:
            return

        if worker.needs[NeedType.FOOD] < 0.5:
            # Already home -- grab food before heading back to work instead
            # of walking to work and immediately being pulled back out.
            if self._try_create_market_job(world, worker):
                return
            # Market has nothing to offer right now -- don't stay parked
            # here forever; head back to work instead.

        if worker.assigned_building_id is None:
            # No job to head back to -- an unemployed worker is already home.
            worker.state = WorkerState.IDLE
            return

        origin = world.buildings[worker.home_building_id]
        destination = world.buildings[worker.assigned_building_id]
        self.create_empty_transport_job(world, worker, origin, destination)


    def create_jobs_from_supply_links(self, world) -> None:
        for supply_link in world.supply_links.values():
            self._try_create_job_for_supply_link(world, supply_link)

    def _try_create_return_home_job(self, world, worker) -> None:
        if worker.located_building_id == worker.home_building_id:
            # Already home -- no need to step out onto the road and back.
            worker.state = WorkerState.RESTING
            return

        origin = world.buildings[worker.located_building_id]
        destination = world.buildings[worker.home_building_id]
        self.create_empty_transport_job(world, worker, origin, destination)

    def _try_eat(self, world, worker) -> None:
        """Feed a hungry worker who is at a market that has food."""
        if worker.needs[NeedType.FOOD] >= 0.5:
            return

        building = world.buildings.get(worker.located_building_id)
        if building is None or building.building_type_key != 'market':
            return

        # FIXME -- only one type of food consumed
        while (
            worker.needs[NeedType.FOOD] < 0.5
            and building.inventory.can_remove('vegetables', 1)
        ):
            building.inventory.remove('vegetables', 1)
            worker.needs[NeedType.FOOD] = min(
                1.0, worker.needs[NeedType.FOOD] + self.food_need_per_vegetable
            )
            world.changed_buildings.add(building.id)

    def _try_create_market_job(self, world, worker) -> bool:

        # FIXME -- may need to update to handle multiple markets
        market = None
        for b in world.buildings.values():
            if b.building_type_key == 'market':
                market = b
                break

        if market is None:
            logger.warning('Market not found!')
            return False

        if worker.located_building_id == market.id:
            return False

        if not market.inventory.can_remove('vegetables', 1):
            # Nothing to eat there right now -- don't send anyone on a
            # pointless trip, especially a worker whose job is the only
            # thing that could ever restock it.
            return False

        origin = world.buildings[worker.located_building_id]
        destination = market

        return self.create_empty_transport_job(world, worker, origin, destination)


    def _try_create_job_for_supply_link(self, world, supply_link) -> None:

        source = world.buildings[supply_link.source_building_id]
        target = world.buildings[supply_link.target_building_id]

        item_key = supply_link.item_key
        amount = supply_link.amount_per_job

        if not source.inventory.can_remove(item_key, amount):
            return

        # Leave room for what is already on its way, or the last couriers to
        # arrive are stuck at a full building.
        incoming = sum(
            job.amount
            for job in world.transport_jobs.values()
            if job.target_building_id == target.id and job.item_key == item_key
        )
        if not target.inventory.can_add(item_key, incoming + amount):
            return

        if not supply_link.worker_ids:
            # Its worker left, and nobody has been free to take over yet.
            return

        
        chosen_worker = None
        for wid in supply_link.worker_ids:
            worker = world.workers[wid]

            if worker.located_building_id == supply_link.source_building_id:
                chosen_worker = wid
                break

        if chosen_worker is None:
            return

        path = world.get_road_path(source, target)
        if path is None:
            logger.warning(
                "No road connects building %s to building %s -- supply link blocked",
                source.id,
                target.id,
            )
            return

        # Important: reserve by removing from source immediately.
        # This prevents the same item being assigned to many jobs.
        source.inventory.remove(item_key, amount)

        job_id = world.get_next_transport_job_id()

        world.workers[chosen_worker].assigned_job_id = job_id
        world.workers[chosen_worker].located_building_id = None
        world.workers[chosen_worker].state = WorkerState.MOVING

        job = TransportJob(
            job_id=job_id,
            source_building_id=source.id,
            target_building_id=target.id,
            item_key=item_key,
            amount=amount,
            worker_id=chosen_worker,
            start_time=world.time,
            finish_time=world.time + self._calculate_transport_duration(path),
            path=path,
        )

        world.transport_jobs[job_id] = job

        world.changed_buildings.add(source.id)
        world.changed_transport_jobs.add(job_id)

        logger.info(
            "Created transport job %s: %s x%s from building %s to building %s, finish_time=%.2f",
            job_id,
            item_key,
            amount,
            source.id,
            target.id,
            job.finish_time,
             
        )

    def create_empty_transport_job(self, world, worker, origin, destination) -> bool:

        path = world.get_road_path(origin, destination)
        if path is None:
            logger.warning(
                "No road connects building %s to building %s -- worker %s can't travel",
                origin.id,
                destination.id,
                worker.id,
            )
            return False

        job_id = world.get_next_transport_job_id()

        job = TransportJob(
            job_id=job_id,
            source_building_id=origin.id,
            target_building_id=destination.id,
            item_key=None,
            amount=0,
            worker_id=worker.id,
            start_time=world.time,
            finish_time=world.time + self._calculate_transport_duration(path),
            path=path,
        )

        world.transport_jobs[job_id] = job

        worker.state = WorkerState.MOVING
        worker.located_building_id = None
        worker.assigned_job_id = job_id

        world.changed_transport_jobs.add(job_id)

        logger.info(
            "Created Empty job %s from building %s to building %s, finish_time=%.2f",
            job_id,
            origin.id,
            destination.id,
            job.finish_time,
        )

        return True

    def _complete_job(self, world, job_id: int) -> None:
        job = world.transport_jobs[job_id]
        target = world.buildings[job.target_building_id]

        if job.amount > 0:
            if not target.inventory.can_add(job.item_key, job.amount):
                # In the first design this should rarely happen, because we checked target space
                # before creating the job. But it may happen if other systems add items meanwhile.
                logger.warning(
                    "Transport job %s arrived, but target building %s has no space for %s x%s",
                    job_id,
                    target.id,
                    job.item_key,
                    job.amount,
                )
                return

            target.inventory.add(job.item_key, job.amount)

        job.state = TransportJobState.COMPLETED

        worker = world.workers[job.worker_id]
        worker.located_building_id = target.id

        if target.id == worker.home_building_id and (
            worker.needs[NeedType.SLEEP] < self.rest_need_threshold
            or worker.needs[NeedType.RECREATION] < self.rest_need_threshold
        ):
            worker.state = WorkerState.RESTING
        elif worker.assigned_building_id is not None:
            worker.state = WorkerState.ASSIGNED
        else:
            worker.state = WorkerState.IDLE

        world.changed_buildings.add(target.id)
        world.changed_transport_jobs.add(job_id)

        logger.info(
            "Completed transport job %s: delivered %s x%s to building %s",
            job_id,
            job.item_key,
            job.amount,
            target.id,
        )

        # For now, remove completed jobs from active world state.
        del world.transport_jobs[job_id]

    def _calculate_transport_duration(self, path) -> float:
        return path_length(path) / self.transport_speed_tiles_per_second
