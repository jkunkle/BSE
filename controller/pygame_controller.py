import logging

import pygame
from model.ui_state import GhostBuilding, UITab
from utils.error import Error

logger = logging.getLogger(__name__)


class PygameController:
    def __init__(self, tile_size: int = 32):
        self.tile_size = tile_size
        self.selected_building_type_key = "lumber_camp"
        self.make_building = False
        self.building_rotation = 0
        self.make_supply_link = False
        self.link_source_id = None
        self.link_dest_id = None
        self.make_road = False
        self.road_start = None
        self.delete_item = False
        self.edit_building_id = None

    def handle_event(self, event: pygame.event.Event, world, ui_state, view) -> None:


        if event.type == pygame.KEYDOWN:
            if ui_state.choosing_link_item:
                return

            handled_contract_keydown = False
            if ui_state.current_info_tab == UITab.CONTRACTS:
                handled_contract_keydown = self._handle_contract_keydown(event, world, ui_state)

            if not handled_contract_keydown:
                self._handle_keydown(event, world, ui_state, view)

        elif event.type == pygame.MOUSEBUTTONDOWN:
            self._handle_mouse_button(event, world, ui_state, view)

    def update_ghost_building(self, mouse_pos, world, ui_state) -> None:
        """Point the placement preview at the tile under the mouse."""
        ui_state.ghost_building = None

        # The other modes take the click before building placement does.
        if (
            not self.make_building
            or self.delete_item
            or self.make_road
            or self.make_supply_link
            or ui_state.choosing_link_item
        ):
            return

        tile_x = mouse_pos[0] // self.tile_size
        tile_y = mouse_pos[1] // self.tile_size
        if not world.grid.is_inside(tile_x, tile_y):
            return

        error = world.get_placement_error(
            self.selected_building_type_key, tile_x, tile_y, self.building_rotation
        )
        ui_state.ghost_building = GhostBuilding(
            building_type_key=self.selected_building_type_key,
            x=tile_x,
            y=tile_y,
            rotation=self.building_rotation,
            can_place=error is None,
        )

    def _handle_keydown(self, event: pygame.event.Event, world, ui_state, view) -> None:

        building_types = world.config.building_types.values()
        if event.key == pygame.K_s:
            self.make_supply_link = True
        elif event.key == pygame.K_p:
            self.make_road = True
        elif event.key == pygame.K_LEFTBRACKET:
            ui_state.previous_info_tab()
            if ui_state.info_tab_options[ui_state.info_tab_idx] != UITab.CONTRACTS:
                ui_state.deselect_contract_id()
        elif event.key == pygame.K_RIGHTBRACKET:
            ui_state.next_info_tab()
            if ui_state.info_tab_options[ui_state.info_tab_idx] != UITab.CONTRACTS:
                ui_state.deselect_contract_id()
        elif event.key == pygame.K_d:
            self.delete_item = True
        elif event.key == pygame.K_r:
            if self.make_building:
                self.building_rotation = (self.building_rotation + 1) % 4
        elif event.key == pygame.K_ESCAPE:
            self.make_building = False
        elif event.key == pygame.K_PLUS or event.key == pygame.K_KP_PLUS or event.key == pygame.K_EQUALS:
            world.increase_speed()
        elif event.key == pygame.K_MINUS:
            world.decrease_speed()

        else:
            for btype in building_types:
                if event.key == pygame.key.key_code(btype.key_code):
                    self.make_building = True
                    self.selected_building_type_key = btype.key

    def _handle_contract_keydown(self, event, world, ui_state):

        sorted_contract_ids = world.get_contract_ids_sorted_by_price()

        if event.key == pygame.K_DOWN:
            if ui_state.selected_contract_id is None:
                ui_state.selected_contract_id = sorted_contract_ids[0]
            else:
                cur_idx = sorted_contract_ids.index(ui_state.selected_contract_id)
                if cur_idx == len(sorted_contract_ids) - 1:
                    ui_state.selected_contract_id = sorted_contract_ids[0]
                else:
                    ui_state.selected_contract_id = sorted_contract_ids[cur_idx+1]

            return True
        if event.key == pygame.K_UP:
            if ui_state.selected_contract_id is None:
                ui_state.selected_contract_id = sorted_contract_ids[-1]
            else:
                cur_idx = sorted_contract_ids.index(ui_state.selected_contract_id)
                if cur_idx == 0:
                    ui_state.selected_contract_id = sorted_contract_ids[-1]
                else:
                    ui_state.selected_contract_id = sorted_contract_ids[cur_idx-1]

            return True

        if event.key == pygame.K_RIGHT:
            if ui_state.selected_contract_id is None:
                return False
            world.increase_contract_amount(ui_state.selected_contract_id)
            return True
        if event.key == pygame.K_LEFT:
            if ui_state.selected_contract_id is None:
                return False
            world.decrease_contract_amount(ui_state.selected_contract_id)
            return True

        return False
    def _handle_mouse_button(self, event: pygame.event.Event, world, ui_state, view) -> None:
        if event.button != 1:
            return

        if ui_state.choosing_link_item:
            self._handle_item_choice_click(event.pos, world, ui_state, view)
            return

        mouse_x, mouse_y = event.pos

        tile_x = mouse_x // self.tile_size
        tile_y = mouse_y // self.tile_size

        if not world.grid.is_inside(tile_x, tile_y):
            return

        if self.delete_item:
            tile = world.grid.get_tile(tile_x, tile_y)
            if tile.building_id is not None:
                building_id = tile.building_id
                world.delete_building(building_id)
                if self.edit_building_id == building_id:
                    self.edit_building_id = None
                if self.link_source_id == building_id:
                    self.link_source_id = None
            elif tile.road_id is not None:
                world.delete_road(tile.road_id)
            self.delete_item = False

        elif self.make_road:
            if self.road_start is None:
                self.road_start = (tile_x, tile_y)
            else:
                x1, y1 = self.road_start
                try:
                    world.add_road(x1, y1, tile_x, tile_y)
                except ValueError as error:
                    logger.warning('Could not build road: %s', error)

                self.make_road = False
                self.road_start = None

        elif self.make_supply_link:
            if self.link_source_id is None:
                self.link_source_id = world.grid.get_tile(tile_x, tile_y).building_id
                if self.link_source_id is None:
                    logger.warning('No source building found!')
                    return
                logger.info('Source building id = %s', self.link_source_id)
            else:
                if self.link_dest_id is None:
                    self.link_dest_id =  world.grid.get_tile(tile_x, tile_y).building_id
                    if self.link_dest_id is None:
                        logger.warning('No destination building found!')
                        return
                    logger.info('Destination building id = %s', self.link_dest_id)
            
                    source_bldg = world.buildings[self.link_source_id]
                    dest_bldg = world.buildings[self.link_dest_id]

                    # only items the source can hold AND the destination can accept
                    possible_items = {
                        key: limit for key, limit in source_bldg.inventory.limits.items()
                        if dest_bldg.inventory.accepts_item(key)
                    }

                    # do not take inputs from the source building
                    for key in source_bldg.recipe_keys:
                        for item in world.config.recipes[key].inputs.keys():
                            possible_items.pop(item, None)

                    item_key = None
                    # prioritize items the destination needs as a recipe input
                    for key in dest_bldg.recipe_keys:
                        for item in world.config.recipes[key].inputs.keys():
                            if item in possible_items:
                                item_key = item
                                break
                        if item_key is not None:
                            break

                    if item_key is None and len(possible_items) > 1:
                        # Genuinely ambiguous -- let the user pick.
                        ui_state.start_link_item_choice(
                            self.link_source_id, self.link_dest_id, sorted(possible_items)
                        )
                        self.make_supply_link = False
                        self.link_source_id = None
                        self.link_dest_id = None
                        return

                    if item_key is None and possible_items:
                        item_key = next(iter(possible_items))

                    if item_key is None:
                        logger.warning('No transferable item found between buildings %s and %s', self.link_source_id, self.link_dest_id)
                    else:
                        self._create_supply_link(world, self.link_source_id, self.link_dest_id, item_key)

                    self.make_supply_link = False
                    self.link_source_id = None
                    self.link_dest_id = None
        elif self.make_building:
            try:
                result = world.add_building(
                    self.selected_building_type_key,
                    tile_x,
                    tile_y,
                    self.building_rotation,
                )

                if isinstance(result, Error):
                    logger.warning('Could not place building: %s', result)
                    # Stay in placement mode so another spot can be tried.
                    return

                logger.info(
                    "Added building %s: %s at (%s, %s)",
                    result,
                    self.selected_building_type_key,
                    tile_x,
                    tile_y,
                )

                self.make_building = False


            except ValueError as error:
                logger.warning('Could not place building: %s', error)

        elif self.edit_building_id is not None:
            world.buildings[self.edit_building_id].editing=False
            self.edit_building_id=None
        else:
            building_id = world.grid.get_building_at_tile(tile_x, tile_y)
            if building_id is not None:
                self.edit_building_id=building_id
                print (self.edit_building_id)
                world.buildings[building_id].editing=True


    def _handle_item_choice_click(self, pos, world, ui_state, view) -> None:
        source_id = ui_state.pending_link_source_id
        dest_id = ui_state.pending_link_dest_id

        for item_key, rect in view.get_item_choice_rects(ui_state):
            if rect.collidepoint(pos):
                ui_state.clear_link_item_choice()
                self._create_supply_link(world, source_id, dest_id, item_key)
                return

        # Click missed every option -- treat it as cancelling the link.
        logger.info('Supply link item choice cancelled')
        ui_state.clear_link_item_choice()

    def _create_supply_link(self, world, source_id: int, dest_id: int, item_key: str) -> None:
        try:
            world.add_supply_link(
                source_building_id=source_id,
                target_building_id=dest_id,
                item_key=item_key,
                required_workers=1,
                amount_per_job=1,
            )
        except ValueError as error:
            logger.warning('Could not create supply link: %s', error)
