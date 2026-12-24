import logging

from model.transport_job import TransportJob, TransportJobState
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
            if worker.state == WorkerState.RESTING:
                self._try_finish_resting(world, worker)
                continue

            if worker.state == WorkerState.IDLE:
                went_to_market = False
                if worker.needs[NeedType.FOOD] < 0.5:
                    went_to_market = self._try_create_market_job(world, worker)
                if (
                    not went_to_market
                    and worker.home_building_id is not None
                    and worker.located_building_id != worker.home_building_id
                ):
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
            # Workers whose housing was deleted have nowhere to rest.
            if worker.home_building_id is not None:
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

        return building.production_end_time is not None

    def _try_create_job_to_assigned_building(self, world, worker) -> None:
        if worker.assigned_building_id is None:
            return

        if worker.located_building_id == worker.assigned_building_id:
            return

        if worker.located_building_id is None:
            # Lost both home and location to deletions, so there is no
            # building to walk from.
            worker.located_building_id = worker.assigned_building_id
            return

        origin = world.buildings[worker.located_building_id]
        destination = world.buildings[worker.assigned_building_id]
        self.create_empty_transport_job(world, worker, origin, destination)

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
        origin = world.buildings[worker.located_building_id]
        destination = world.buildings[worker.home_building_id]
        self.create_empty_transport_job(world, worker, origin, destination)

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

        if worker.located_building_id is None or worker.located_building_id == market.id:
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

        if not target.inventory.can_add(item_key, amount):
            return

        if not supply_link.worker_ids:
            raise ValueError('Supply Link must provide workers')
            return

        
        chosen_worker = None
        for wid in supply_link.worker_ids:
            worker = world.workers[wid]

            if worker.located_building_id == supply_link.source_building_id:
                chosen_worker = wid
                break

        if chosen_worker is None:
            return

        duration = self._calculate_transport_duration(world, source, target)
        if duration is None:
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
            finish_time=world.time + duration,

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

        duration = self._calculate_transport_duration(world, origin, destination)
        if duration is None:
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
            finish_time=world.time + duration,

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

        if target.building_type_key == 'market':
            eating_worker = world.workers[job.worker_id]
            if eating_worker.needs[NeedType.FOOD] < 0.5:
                #FIXME -- only one type of food consumed
                if target.inventory.can_remove('vegetables', 1):
                    target.inventory.remove('vegetables', 1)
                    eating_worker.needs[NeedType.FOOD] = min(
                        1.0, eating_worker.needs[NeedType.FOOD] + self.food_need_per_vegetable
                    )
                else:
                    logger.warning(
                        "Transport job %s arrived, but market building %s has no supply",
                        job_id,
                        target.id,
                    )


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

    def _calculate_transport_duration(self, world, source, target) -> float | None:
        distance = world.get_road_distance(source, target)
        if distance is None:
            return None

        return distance / self.transport_speed_tiles_per_second
