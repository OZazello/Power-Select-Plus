from ..preferences import ADDON_ID
from functools import partial

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.view3d_utils import region_2d_to_location_3d
from mathutils import Vector

from ..modules import sfu
from . import (
    curve_hover,
    curve_insert,
    drag_feedback,
    edge_insert,
    laser,
    laser_hit,
    laser_preview,
    mesh_hover,
    object_hover,
    uv_brush,
    uv_hover,
    viewport_bar,
)

MODIFIED_SELECTION = {"SHIFT", "CTRL", "CTRL_SHIFT"}


LASER_RADIUS = 15


def selection_recipe(modifier, on_element, invert_shift=False):
    """Choose the selection shape from the point where the gesture began."""
    shape = "BOX"
    if "CTRL" in modifier:
        shape = "CIRCLE" if on_element else "LASSO"
    mode = ("SUB" if invert_shift else "ADD") if "SHIFT" in modifier else "SET"
    return shape, mode


class POWERTOOLS_transform(Operator):
    bl_idname = "power_select.transform"
    bl_label = "Power Transform"
    bl_description = "Move, rotate, or scale the selection"
    op: StringProperty()

    def invoke(self, context, event):
        if self.op == "TRANSLATE":
            result = bpy.ops.transform.translate("INVOKE_DEFAULT")
        elif self.op == "ROTATE":
            result = bpy.ops.transform.rotate("INVOKE_DEFAULT")
        elif self.op == "SCALE":
            if (
                context.mode == "EDIT_MESH"
                and context.tool_settings.mesh_select_mode[0]
                and "SKIN" in sfu.ObjectTools.modifier_types()
            ):
                result = bpy.ops.transform.skin_resize("INVOKE_DEFAULT")
            else:
                result = bpy.ops.transform.resize("INVOKE_DEFAULT")
        else:
            return {"CANCELLED"}

        # Blender's transform operator owns the modal interaction.
        return {"FINISHED"} if "RUNNING_MODAL" in result else result


class POWERTOOLS_select_move(Operator):
    bl_idname = "power_select.select_move"
    bl_label = "Select And Move"
    bl_description = "Select and move or box select when nothing to click"
    bl_options = {"REGISTER", "UNDO"}
    key_modifier: StringProperty()
    key_value: StringProperty()
    drag_count: IntProperty()
    drag_max: IntProperty(default=0)
    safety: IntProperty()
    exec_action: BoolProperty()
    use_pressure: BoolProperty()
    mx: IntProperty()
    my: IntProperty()

    def modal(self, context, event):
        area = context.area
        if area.type != "IMAGE_EDITOR" and self.key_value == "DOUBLE_CLICK":
            return {"FINISHED"}
        if self.uv_brush is not None:
            return self.modal_uv_brush(context, event)
        if self.object_laser or self.circle_laser:
            return self.modal_laser(context, event)
        if event.type == "ESC":
            return {"FINISHED"}
        if self.modified_selection:
            return self.modal_modified_selection(context, event)
        if self.curve_drag:
            if event.type == "RIGHTMOUSE":
                return {"CANCELLED"}
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                if self.curve_insertion:
                    return curve_insert.insert(self.curve_insertion)
                bpy.ops.view3d.select(
                    "EXEC_DEFAULT",
                    location=self.press_location(context),
                    deselect_all=True,
                )
                return {"FINISHED"}
            if (
                event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}
                and sfu.ModalTools.drag_distance(event, self.mx, self.my) > 1
            ):
                if self.curve_insertion:
                    result = curve_insert.insert_and_move(
                        context,
                        self.curve_insertion,
                        self.press_location(context),
                        (event.mouse_region_x, event.mouse_region_y),
                    )
                    return {"CANCELLED"} if "RUNNING_MODAL" in result else result
                hit = self.curve_pick
                if hit is None:
                    drag_feedback.invoke_drag(
                        context,
                        None,
                        bpy.ops.view3d.select_box,
                        wait_for_input=False,
                        mode="SET",
                    )
                else:
                    if not hit.selected():
                        bpy.ops.curve.select_all(action="DESELECT")
                        curve_hover.set_selected(hit, True)
                    self.translate_drag(context, event, hit.position(), mesh_hit=hit)
                    return {"CANCELLED"}
                return {"FINISHED"}
            return {"RUNNING_MODAL"}
        if self.mesh_drag or self.uv_drag:
            if event.type == "RIGHTMOUSE":
                return {"CANCELLED"}
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                if self.uv_drag:
                    self.select_uv_on_click(context)
                    return {"FINISHED"}
                if self.edge_insertion:
                    return edge_insert.insert(self.edge_insertion)
                result = bpy.ops.view3d.select(
                    "EXEC_DEFAULT",
                    location=self.press_location(context),
                    deselect_all=True,
                )
                obj = context.active_object
                picked = (
                    "FINISHED" in result
                    and bmesh.from_edit_mesh(obj.data).select_history.active
                )
                context.window_manager.power_select.select_last_mob = (
                    obj.name if picked else ""
                )
                return {"FINISHED"}
            if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
                if (
                    sfu.ModalTools.drag_distance(event, self.mx, self.my)
                    > self.drag_max
                ):
                    if self.uv_drag:
                        result = self.start_uv_drag(context, event)
                        # The native UV operator owns the undo step during the gesture.
                        return {"CANCELLED"} if "RUNNING_MODAL" in result else result
                    if self.edge_insertion:
                        result = edge_insert.insert_and_move(
                            context,
                            self.edge_insertion,
                            self.press_location(context),
                            (event.mouse_region_x, event.mouse_region_y),
                        )
                        return {"CANCELLED"} if "RUNNING_MODAL" in result else result
                    self.start_mesh_drag(context, event)
                    if (
                        self.mesh_pick
                        and self.mesh_pick.kind == "VERT"
                        and context.window_manager.power_select.insert_edge_vertex
                    ):
                        # The move-and-merge macro owns the entire undo step.
                        return {"CANCELLED"}
                    return {"FINISHED"}
            return {"RUNNING_MODAL"}
        if self.use_pressure:
            event_tester = event.pressure
        else:
            event_tester = bool(event.value == "PRESS")
        test_set = {"NONE", "MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}
        if event_tester or event.type in test_set:
            if self.drag_depth is not None:
                if (
                    sfu.ModalTools.drag_distance(event, self.mx, self.my)
                    > self.drag_max
                ):
                    self.translate_drag(context, event, self.drag_depth)
                    return {"FINISHED"}
                return {"RUNNING_MODAL"}
            if self.drag_count > self.drag_max:
                for action in self.drag_action:
                    action()
                return {"FINISHED"}
            self.drag_count = sfu.ModalTools.drag_distance(event, self.mx, self.my)
            return {"RUNNING_MODAL"}
        else:
            if event.value != "NOTHING":
                if not self.exec_action:
                    self.exec_action = True
                    for action in self.click_action:
                        action()
        if "TIMER" not in event.type and event.value != "PRESS":
            return {"FINISHED"}
        else:
            if self.safety > 500:
                return {"FINISHED"}
            self.safety += 1
        return {"RUNNING_MODAL"}

    def toggle_instance_edit(self, context):
        view_layer = bpy.context.view_layer
        ob = context.object
        instance_coll = ob.instance_collection
        ob_collections = ob.users_collection
        if not (instance_coll and ob_collections):
            return
        if not sfu.CollectionTools.objects_in_scene(instance_coll):
            sfu.CollectionTools.make_instance_real()
            self.report(
                {"INFO"},
                (
                    "Converted instanced collection into "
                    "regular collection (so you can access its objects)."
                ),
            )
            return
        o_coll = sfu.CollectionTools.get_outliner(instance_coll)
        occupied = sfu.CollectionTools.instance_occupied(instance_coll)
        msg = (
            "Instance's collection objects displayed for editing. "
            "Double-click to hide again."
        )
        show_main_coll = False
        if occupied:
            if o_coll.exclude:
                show_main_coll = True
                occupied.hide_set(True)
        elif o_coll.exclude:
            show_main_coll = True
        if show_main_coll:
            self.report({"INFO"}, msg)
            o_coll.exclude = False
            sfu.ObjectSelection.deselect()
            for obj in instance_coll.objects:
                obj.select_set(True)
            view_layer.objects.active = instance_coll.objects[0]
        else:
            o_coll.exclude = True
            sfu.CollectionTools.instances_hide(instance_coll, hide=False)

    def instance_edit_off(self, context):
        ob = context.object
        if not ob:
            return
        for coll in ob.users_collection:
            if coll.name not in ["Scene Collection", "Collection"]:
                for obj in bpy.data.objects:
                    if obj.instance_collection:
                        if obj.instance_collection == coll:
                            sfu.CollectionTools.instances_hide(coll, hide=False)
                            o_coll = sfu.CollectionTools.get_outliner(coll)
                            o_coll.exclude = True
                            return

    def press_location(self, context):
        return self.mx - context.region.x, self.my - context.region.y

    def select_uv_on_click(self, context):
        position = context.region.view2d.region_to_view(*self.press_location(context))
        bpy.ops.uv.select("EXEC_DEFAULT", location=position, deselect_all=True)

    def start_uv_drag(self, context, event):
        hit = self.uv_pick
        if hit is None:
            return drag_feedback.invoke_drag(
                context,
                None,
                bpy.ops.uv.select_box,
                wait_for_input=False,
                mode="SET",
            )

        selected = uv_hover.is_selected(context, hit)
        if not selected:
            bpy.ops.uv.select_all(action="DESELECT")
            uv_hover.set_selected(context, hit, True)
        view = context.region.view2d
        start = Vector(view.region_to_view(*self.press_location(context)))
        current = Vector(
            view.region_to_view(event.mouse_region_x, event.mouse_region_y)
        )
        shift_uv = current - start
        image = context.space_data.image
        if image and all(image.size):
            aspect = Vector(
                (
                    image.size[0] * image.display_aspect[0],
                    image.size[1] * image.display_aspect[1],
                )
            )
            shift_uv = Vector((shift_uv.x * aspect.x, shift_uv.y * aspect.y)) / min(
                aspect
            )
        return drag_feedback.invoke_drag(
            context,
            uv_hover.pin_hit(hit),
            bpy.ops.transform.translate,
            value=shift_uv.to_3d(),
            release_confirm=True,
        )

    def translate_drag(self, context, event, depth, mesh_hit=None):
        region = context.region
        view = context.region_data
        start = region_2d_to_location_3d(
            region, view, self.press_location(context), depth
        )
        current = region_2d_to_location_3d(
            region, view, (event.mouse_region_x, event.mouse_region_y), depth
        )
        if isinstance(mesh_hit, curve_hover.CurveHit):
            drag_feedback.invoke_drag(
                context,
                mesh_hit,
                bpy.ops.power_select.curve_translate,
                TRANSFORM_OT_translate={
                    "value": current - start,
                    "release_confirm": True,
                },
                POWER_SELECT_OT_finish_curve_drag={
                    "clear_handles": mesh_hit.part == "co"
                },
                POWER_SELECT_OT_finish_point_merge={"enabled": mesh_hit.part == "co"},
            )
        elif (
            mesh_hit is not None
            and mesh_hit.kind == "VERT"
            and context.window_manager.power_select.insert_edge_vertex
        ):
            drag_feedback.invoke_drag(
                context,
                mesh_hit,
                bpy.ops.power_select.move_and_merge,
                TRANSFORM_OT_translate={
                    "value": current - start,
                    "release_confirm": True,
                },
            )
        elif mesh_hit is not None:
            drag_feedback.invoke_drag(
                context,
                mesh_hit,
                bpy.ops.transform.translate,
                value=current - start,
                release_confirm=True,
            )
        else:
            bpy.ops.transform.translate(
                "INVOKE_DEFAULT", value=current - start, release_confirm=True
            )

    @staticmethod
    def mesh_element(hit):
        mesh = bmesh.from_edit_mesh(hit.obj.data)
        elements = {"VERT": mesh.verts, "EDGE": mesh.edges, "FACE": mesh.faces}[
            hit.kind
        ]
        elements.ensure_lookup_table()
        return mesh, elements[hit.index]

    def enable_mesh_type(self, context, hit):
        tools = context.tool_settings
        pick_mode = {"VERT": 0, "EDGE": 1, "FACE": 2}[hit.kind]
        enabled_modes = tuple(tools.mesh_select_mode)
        if enabled_modes[pick_mode]:
            return

        tools.mesh_select_mode = tuple(
            enabled or index == pick_mode for index, enabled in enumerate(enabled_modes)
        )

    def probe_object_selection(self, context, location=None):
        return laser_hit.object_under_pointer(
            context, location or self.press_location(context)
        )

    def selection_pick(self, context, event):
        position = self.press_location(context)
        if self.uv_view:
            if "CTRL" in self.key_modifier:
                return uv_hover.pick_element(
                    context,
                    position,
                    prefer_face=uv_hover.face_selection_active(context.tool_settings),
                )
            return uv_hover.pin_hit(uv_hover.pick_element(context, position))
        if context.mode == "EDIT_MESH":
            if "CTRL" in self.key_modifier:
                return laser_hit.edit_surface(context, position)
            return mesh_hover.pick_element(context, position)
        if context.mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
            return curve_hover.pick_element(context, position)
        if context.mode == "OBJECT":
            if "CTRL" in self.key_modifier:
                target = object_hover.pick_object(context, position)
                if target is not None:
                    return target
            return self.probe_object_selection(context)
        if "CTRL" not in self.key_modifier:
            return None
        return sfu.ViewportTools.mouse_over_ob(event, get_object=True)

    def modal_modified_selection(self, context, event):
        if event.type == "RIGHTMOUSE":
            return {"CANCELLED"}
        if event.type == "LEFTMOUSE" and event.value == "RELEASE":
            self.finish_modified_click(context)
            return {"FINISHED"}
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"} and (
            sfu.ModalTools.drag_distance(event, self.mx, self.my) > 1
        ):
            result = self.start_modified_selection(context, event)
            if self.uv_brush is not None:
                return {"RUNNING_MODAL"}
            if self.object_laser or self.circle_laser:
                paint = self.paint_objects if self.object_laser else self.paint_circle
                paint(context, (event.mouse_region_x, event.mouse_region_y))
                return {"RUNNING_MODAL"}
            return {"CANCELLED"} if "RUNNING_MODAL" in result else result
        return {"RUNNING_MODAL"}

    def finish_modified_click(self, context):
        hit = self.modified_hit
        if self.key_modifier == "SHIFT":
            selected = not self.invert_shift
            if self.uv_view:
                if hit:
                    uv_hover.set_selected(
                        context,
                        hit,
                        selected and not uv_hover.is_selected(context, hit),
                    )
            elif context.mode == "EDIT_MESH":
                if hit:
                    mesh, element = self.mesh_element(hit)
                    selected = selected and not element.select
                    self.enable_mesh_type(context, hit)
                    self.set_mesh_pick_selection(context, hit, selected)
                else:
                    context.window_manager.power_select.select_last_mob = ""
            elif context.mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
                if hit:
                    curve_hover.set_selected(hit, selected and not hit.selected())
            elif context.mode == "OBJECT":
                if hit:
                    hit.select_set(selected and not hit.select_get())
                    context.view_layer.objects.active = hit
                context.window_manager.power_select.select_last_mob = (
                    hit.name if hit else ""
                )
            else:
                result = bpy.ops.view3d.select(
                    "EXEC_DEFAULT",
                    location=self.press_location(context),
                    toggle=selected,
                    extend=False,
                    deselect=not selected,
                )
                active = context.active_object
                context.window_manager.power_select.select_last_mob = (
                    active.name if active and "FINISHED" in result else ""
                )
            return
        if hit is None or self.uv_view:
            return
        mode = context.mode
        if mode == "EDIT_MESH":
            bpy.ops.mesh.shortest_path_pick("INVOKE_DEFAULT", edge_mode="SELECT")
        elif mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
            bpy.ops.curve.shortest_path_pick("INVOKE_DEFAULT")
        elif mode == "EDIT_ARMATURE":
            bpy.ops.armature.shortest_path_pick("INVOKE_DEFAULT")
        elif mode == "POSE":
            bpy.ops.view3d.select("INVOKE_DEFAULT", extend=True)

    def uv_circle_start_mode(self, context, event, hit, mode):
        if hit.kind != "FACE" or not uv_hover.face_selection_active(
            context.tool_settings
        ):
            return mode
        center = uv_hover.face_center(hit)
        if center is None:
            return mode
        pixel = Vector(context.region.view2d.view_to_region(*center, clip=False))
        pointer = Vector((event.mouse_region_x, event.mouse_region_y))
        if (pixel - pointer).length <= LASER_RADIUS:
            return mode
        # Circle Select tests face centers. If the first dab misses the center
        # of the clicked face, let Blender select that face before painting.
        result = bpy.ops.uv.select(
            "EXEC_DEFAULT",
            False,
            location=center,
            extend=mode == "ADD",
            deselect=mode == "SUB",
            deselect_all=False,
        )
        return "ADD" if mode == "SET" and "FINISHED" in result else mode

    def start_modified_selection(self, context, event):
        hit = self.modified_hit
        shape, mode = selection_recipe(self.key_modifier, bool(hit), self.invert_shift)
        operators = bpy.ops.uv if self.uv_view else bpy.ops.view3d
        if shape == "BOX":
            return drag_feedback.invoke_drag(
                context, None, operators.select_box, wait_for_input=False, mode=mode
            )
        if shape == "LASSO":
            return drag_feedback.invoke_drag(
                context, None, operators.select_lasso, mode=mode
            )
        if (
            self.uv_view
            and context.tool_settings.use_uv_select_sync
            and not context.tool_settings.use_uv_select_island
        ):
            self.uv_brush = uv_brush.SyncedUVStroke(
                context, self.press_location(context), hit, mode, LASER_RADIUS
            )
            self.uv_brush.add((event.mouse_region_x, event.mouse_region_y))
            drag_feedback.lock_drag_highlight(context, self.as_pointer(), None)
            self.laser_cursor = laser.start_cursor(
                context, self.as_pointer(), mode, image="brush_preview"
            )
            self.laser_cursor.update(True)
            return {"RUNNING_MODAL"}
        if self.uv_view or context.mode == "EDIT_MESH":
            brush_mode = (
                self.uv_circle_start_mode(context, event, hit, mode)
                if self.uv_view
                else mode
            )
            laser.clear_cursor(context.window)
            return drag_feedback.invoke_drag(
                context,
                None,
                operators.select_circle,
                on_start=lambda pointer: laser.start_cursor(
                    context, pointer, mode, image="brush_center"
                ).update(True),
                wait_for_input=False,
                radius=LASER_RADIUS,
                mode=brush_mode,
            )
        drag_feedback.lock_drag_highlight(context, self.as_pointer(), None)
        image = "cross" if context.mode == "OBJECT" else "brush_preview"
        self.laser_cursor = laser.start_cursor(
            context, self.as_pointer(), mode, image=image
        )
        self.laser_last = Vector(self.press_location(context))
        if context.mode == "OBJECT":
            self.object_laser = True
            self.laser_selection = tuple(context.selected_objects)
            self.laser_active = context.view_layer.objects.active
            self.laser_mode = mode
            if mode == "SET":
                bpy.ops.object.select_all(action="DESELECT")
            hit.select_set(mode != "SUB")
            context.view_layer.objects.active = hit
            self.laser_cursor.update(True)
            return {"RUNNING_MODAL"}

        self.circle_laser = True
        self.laser_snapshot = laser.SelectionSnapshot(context)
        self.laser_mode = mode
        # Include the element under the initial press, even if the pointer has
        # already moved past it when circle painting begins.
        if context.mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
            if mode == "SET":
                bpy.ops.curve.select_all(action="DESELECT")
            curve_hover.set_selected(hit, mode != "SUB")

        self.circle_mode = "SUB" if mode == "SUB" else "ADD"
        if context.mode not in {"EDIT_CURVE", "EDIT_SURFACE"}:
            self.circle_mode = mode
        return {"RUNNING_MODAL"}

    def paint_objects(self, context, position):
        end = Vector(position)
        distance = (end - self.laser_last).length
        count = max(1, int(distance / 6) + 1)
        depsgraph = context.evaluated_depsgraph_get()
        targets = set()
        last_target = None
        hit = None
        for index in range(1, count + 1):
            location = self.laser_last.lerp(end, index / count)
            if not laser_hit.inside_region(context, location):
                continue
            hit = object_hover.pick_object(context, location, depsgraph)
            if hit is not None:
                targets.add(hit)
                last_target = hit
        selected = self.laser_mode != "SUB"
        for target in targets:
            if target.select_get() != selected:
                target.select_set(selected)
        if last_target and context.view_layer.objects.active != last_target:
            context.view_layer.objects.active = last_target
        self.laser_last = end
        self.laser_cursor.update(
            self.laser_cursor_enabled
            and laser_hit.inside_region(context, end)
            and hit is not None
        )
        context.area.tag_redraw()

    def paint_circle(self, context, position):
        end = Vector(position)
        distance = (end - self.laser_last).length
        count = int(distance / 6) + 1
        for index in range(1, count + 1):
            point = self.laser_last.lerp(end, index / count)
            bpy.ops.view3d.select_circle(
                "EXEC_DEFAULT",
                False,
                x=round(point.x),
                y=round(point.y),
                radius=LASER_RADIUS,
                wait_for_input=False,
                mode=self.circle_mode,
            )
            if self.circle_mode == "SET":
                self.circle_mode = "ADD"
        self.laser_last = end
        self.laser_cursor.update(
            self.laser_cursor_enabled and laser_hit.over_target(context, end)
        )

    def cancel_object_laser(self, context):
        bpy.ops.object.select_all(action="DESELECT")
        for obj in self.laser_selection:
            obj.select_set(True)
        context.view_layer.objects.active = self.laser_active

    def finish_laser(self, context, *, cancelled):
        try:
            if cancelled:
                if self.object_laser:
                    self.cancel_object_laser(context)
                else:
                    self.laser_snapshot.restore(context)
        finally:
            laser.clear_cursor(context.window)
            self.object_laser = self.circle_laser = False
            self.laser_snapshot = None
            self.laser_cursor = None
            self.laser_selection = ()

    def modal_laser(self, context, event):
        self.laser_cursor_enabled = event.ctrl and not event.alt
        if event.type in {"RIGHTMOUSE", "ESC", "WINDOW_DEACTIVATE"}:
            self.finish_laser(context, cancelled=True)
            if event.type != "WINDOW_DEACTIVATE":
                laser_preview.refresh(context, event)
            return {"CANCELLED"}
        paint = self.paint_objects if self.object_laser else self.paint_circle
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
            paint(context, (event.mouse_region_x, event.mouse_region_y))
        if event.type == "LEFTMOUSE" and event.value == "RELEASE":
            position = (event.mouse_region_x, event.mouse_region_y)
            if tuple(self.laser_last) != position:
                paint(context, position)
            self.finish_laser(context, cancelled=False)
            laser_preview.refresh(context, event)
            return {"FINISHED"}
        if event.type in {"LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT", "RIGHT_ALT"}:
            position = (event.mouse_region_x, event.mouse_region_y)
            self.laser_cursor.update(
                self.laser_cursor_enabled and laser_hit.over_target(context, position),
            )
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        if getattr(self, "uv_brush", None) is not None:
            self.uv_brush.close(context.window_manager)
            self.uv_brush = None
            laser.clear_cursor(context.window)
            if context.area:
                context.area.tag_redraw()
        if getattr(self, "object_laser", False) or getattr(self, "circle_laser", False):
            self.finish_laser(context, cancelled=True)

    def modal_uv_brush(self, context, event):
        if event.type in {"ESC", "RIGHTMOUSE", "WINDOW_DEACTIVATE"}:
            self.cancel(context)
            return {"CANCELLED"}
        position = (event.mouse_region_x, event.mouse_region_y)
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}:
            if laser_hit.inside_region(context, position):
                self.uv_brush.add(position)
            self.laser_cursor.update(laser_hit.inside_region(context, position))
        if event.type == "TIMER":
            self.uv_brush.update()
            if self.uv_brush.dirty:
                context.area.tag_redraw()
        if event.type == "LEFTMOUSE" and event.value == "RELEASE":
            if laser_hit.inside_region(context, position):
                self.uv_brush.add(position)
            try:
                self.uv_brush.apply(context)
            finally:
                self.uv_brush.close(context.window_manager)
                self.uv_brush = None
                laser.clear_cursor(context.window)
            context.area.tag_redraw()
            return {"FINISHED"}
        return {"RUNNING_MODAL"}

    def set_mesh_pick_selection(self, context, hit, selected):
        mesh, element = self.mesh_element(hit)
        element.select_set(selected)
        mesh.select_history.discard(element)
        if element.select:
            mesh.select_history.add(element)
            if hit.kind == "FACE":
                mesh.faces.active = element
        elif hit.kind == "FACE" and mesh.faces.active == element:
            mesh.faces.active = None
        mesh.select_flush_mode()
        if context.tool_settings.use_uv_select_sync and mesh.loops.layers.uv.active:
            mesh.uv_select_sync_from_mesh()
        bmesh.update_edit_mesh(hit.obj.data, loop_triangles=False, destructive=False)
        context.view_layer.objects.active = hit.obj
        context.window_manager.power_select.select_last_mob = hit.obj.name

    def start_mesh_drag(self, context, event):
        tools = context.tool_settings
        original_mode = tuple(tools.mesh_select_mode)
        all_types = (True, True, True)
        props = context.window_manager.power_select
        hit = self.mesh_pick
        if hit is None:
            props.select_last_mob = ""
            drag_feedback.invoke_drag(
                context,
                None,
                bpy.ops.view3d.select_box,
                wait_for_input=False,
                mode="SET",
            )
            return

        # Capture the transform from the picked elements, then restore the user's select mode.
        try:
            if original_mode != all_types:
                tools.mesh_select_mode = all_types
            bm, element = self.mesh_element(hit)
            if not element.select:
                bpy.ops.mesh.select_all(action="DESELECT")
                element.select_set(True)
            if hit.kind == "FACE":
                bm.faces.active = element
            bm.select_history.discard(element)
            bm.select_history.add(element)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(
                hit.obj.data, loop_triangles=False, destructive=False
            )
            context.view_layer.objects.active = hit.obj
            props.select_last_mob = hit.obj.name
            depth = sum(hit.points, Vector((0, 0, 0))) / len(hit.points)
            self.translate_drag(context, event, depth, mesh_hit=hit)
        finally:
            if original_mode != all_types:
                tools.mesh_select_mode = original_mode

    def invoke(self, context, event):
        modifier, key_value = self.key_modifier, self.key_value
        if event.alt or "ALT" in modifier:
            return {"PASS_THROUGH"}
        if event.type == "LEFTMOUSE" and viewport_bar.handle_click(
            context, event, activate=True
        ):
            return {"CANCELLED"}

        area = context.area
        self.uv_view = area.type == "IMAGE_EDITOR" and uv_hover.uv_view(context)
        if area.type == "IMAGE_EDITOR" and not self.uv_view:
            return {"PASS_THROUGH"}

        wm = context.window_manager
        wm.modal_handler_add(self)
        wprops = wm.power_select
        prefs = context.preferences.addons[ADDON_ID].preferences
        mode = context.mode
        self.invert_shift = prefs.ps_invert_shift
        self.use_pressure = event.is_tablet
        self.mx, self.my = event.mouse_x, event.mouse_y
        self.drag_action, self.click_action = [], []
        self.drag_depth = None
        self.mesh_drag = self.uv_drag = False
        self.edge_insertion = None
        self.curve_insertion = None
        self.object_laser = False
        self.circle_laser = False
        self.uv_brush = None
        self.laser_cursor_enabled = True
        self.curve_drag = False
        self.modified_selection = (
            key_value == "PRESS" and modifier in MODIFIED_SELECTION
        )
        if self.modified_selection:
            self.modified_hit = self.selection_pick(context, event)
            if self.uv_view or (mode == "EDIT_MESH" and "CTRL" not in modifier):
                drag_feedback.lock_drag_highlight(
                    context, self.as_pointer(), self.modified_hit
                )
            return {"RUNNING_MODAL"}

        if self.uv_view:
            if key_value == "PRESS":
                self.uv_drag = True
                self.drag_max = 1
                self.uv_pick = uv_hover.pin_hit(
                    uv_hover.pick_element(context, self.press_location(context))
                )
                drag_feedback.lock_drag_highlight(
                    context, self.as_pointer(), self.uv_pick
                )
            elif key_value == "DOUBLE_CLICK":
                self.drag_max = 3
                if modifier == "SHIFT":
                    bpy.ops.uv.select_linked("INVOKE_DEFAULT")
                else:
                    self.click_action.append(
                        partial(bpy.ops.uv.select_linked, "INVOKE_DEFAULT")
                    )
            return {"RUNNING_MODAL"}

        if mode == "EDIT_MESH" and key_value == "PRESS":
            self.mesh_drag = True
            self.drag_max = 1
            self.mesh_pick = mesh_hover.pick_element(
                context, self.press_location(context)
            )
            if wprops.insert_edge_vertex:
                self.edge_insertion = edge_insert.from_hit(
                    context, self.mesh_pick, self.press_location(context)
                )
            drag_feedback.lock_drag_highlight(
                context, self.as_pointer(), self.mesh_pick
            )
            return {"RUNNING_MODAL"}

        if mode in {"EDIT_CURVE", "EDIT_SURFACE"} and key_value == "PRESS":
            self.curve_drag = True
            self.curve_pick = curve_hover.pick_element(
                context, self.press_location(context)
            )
            if (
                mode == "EDIT_CURVE"
                and not self.curve_pick
                and wprops.insert_edge_vertex
            ):
                self.curve_insertion = curve_insert.pick_segment(
                    context, self.press_location(context)
                )
            drag_feedback.lock_drag_highlight(
                context, self.as_pointer(), self.curve_pick
            )
            return {"RUNNING_MODAL"}

        obj = context.object
        last_pick = bpy.data.objects.get(wprops.select_last_mob)
        already_selected = False
        if key_value == "DOUBLE_CLICK" and last_pick:
            picked = last_pick
            if mode == "OBJECT" and obj and obj != picked:
                context.view_layer.objects.active = picked
                picked.select_set(True)
                obj.select_set(False)
        else:
            picked, already_selected = sfu.ViewportTools.mouse_over_ob(
                event, get_object=True, repeat_sel=True
            )
            wprops.select_last_mob = picked.name if picked else ""

        if picked or event.is_tablet:
            self.drag_max = 1
        if key_value == "PRESS":
            self.prepare_selection_drag(context, picked, already_selected)
        elif key_value == "DOUBLE_CLICK":
            self.handle_double_click(context, event, prefs, picked, obj)
        return {"RUNNING_MODAL"}

    def prepare_selection_drag(self, context, picked, already_selected):
        mode = context.mode
        if mode == "OBJECT" and picked:
            if already_selected:
                self.use_pressure = False
                self.click_action.append(
                    partial(bpy.ops.view3d.select, "INVOKE_DEFAULT")
                )
            else:
                for selected in context.selected_objects:
                    selected.select_set(False)
                context.view_layer.objects.active = picked
                picked.select_set(True)
            self.drag_depth = picked.matrix_world.translation
            return

        editable_modes = {
            "EDIT_CURVE",
            "EDIT_SURFACE",
            "EDIT_LATTICE",
            "EDIT_METABALL",
            "EDIT_ARMATURE",
            "POSE",
        }
        if not picked:
            if mode == "OBJECT" or mode in editable_modes:
                self.click_action.append(
                    partial(bpy.ops.view3d.select, "INVOKE_DEFAULT", deselect_all=True)
                )
                self.drag_action.append(
                    partial(
                        bpy.ops.view3d.select_box,
                        "INVOKE_DEFAULT",
                        wait_for_input=False,
                        mode="SET",
                    )
                )
            return
        if mode not in editable_modes:
            return
        if mode == "POSE" and picked.data.pose_position == "REST":
            self.report({"INFO"}, "Pose cannot be moved while in Rest Position")
            return
        if already_selected:
            self.use_pressure = False
            self.click_action.append(partial(bpy.ops.view3d.select, "INVOKE_DEFAULT"))
        else:
            bpy.ops.view3d.select("INVOKE_DEFAULT")
        self.drag_action.append(
            partial(bpy.ops.power_select.transform, "INVOKE_DEFAULT", op="TRANSLATE")
        )

    def handle_double_click(self, context, event, prefs, mob, ob):
        mode = context.mode
        if mob and hasattr(mob, "library") and mob.library:
            return
        if event.shift:
            return
        if prefs.ps_toggle_editmode:
            if mob and mob.instance_type == "COLLECTION" and mode == "OBJECT":
                self.toggle_instance_edit(context)
            elif not mob and mode == "OBJECT":
                self.instance_edit_off(context)
            elif mob and mode == "OBJECT" or not mob and mode != "OBJECT":
                if mode == "POSE":
                    sfu.ObjectTools.mode_set("OBJECT")
                if ob and ob.type in sfu.ObjectTools.editmode_types():
                    sfu.ObjectTools.editmode_toggle()
                    if context.mode == "EDIT_MESH":
                        space = context.space_data
                        if prefs.ps_disable_face_highlight and ob.active_material:
                            if space.shading.type in ["MATERIAL", "RENDERED"]:
                                space.overlay.show_faces = False
                            else:
                                space.overlay.show_faces = True
                        else:
                            space.overlay.show_faces = True
                bpy.ops.wm.tool_set_by_id(name="power_select.select")
                if prefs.ps_auto_enable_cage_edit:
                    sfu.ModifierTools.show_edit_views()
        if mob and mode == "EDIT_MESH":
            bpy.ops.mesh.select_linked_pick("INVOKE_DEFAULT", deselect=False)
        elif mob and mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
            bpy.ops.curve.select_linked("INVOKE_DEFAULT")


classes = (
    POWERTOOLS_transform,
    POWERTOOLS_select_move,
)
