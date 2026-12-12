"""Pick and draw editable curve points and visible Bezier handles."""

from typing import NamedTuple

import bpy
from bpy.props import BoolProperty
from bpy.types import Macro, Operator
from bpy_extras.view3d_utils import (
    location_3d_to_region_2d,
    region_2d_to_origin_3d,
    region_2d_to_vector_3d,
)
from mathutils import Vector

from . import drag_feedback, mesh_hover


class CurveHit(NamedTuple):
    obj: bpy.types.Object
    spline: int
    point: int
    part: str

    def control(self):
        spline = self.obj.data.splines[self.spline]
        points = spline.bezier_points if spline.type == "BEZIER" else spline.points
        return points[self.point]

    def position(self):
        return self.obj.matrix_world @ getattr(self.control(), self.part).to_3d()

    def selected(self):
        control = self.control()
        if hasattr(control, "select_control_point"):
            field = {
                "co": "select_control_point",
                "handle_left": "select_left_handle",
                "handle_right": "select_right_handle",
            }[self.part]
            return getattr(control, field)
        return control.select


def set_selected(hit, selected):
    point = hit.control()
    if hasattr(point, "select_control_point"):
        if hit.part == "co":
            point.select_control_point = selected
            point.select_left_handle = selected
            point.select_right_handle = selected
        else:
            setattr(
                point,
                "select_left_handle"
                if hit.part == "handle_left"
                else "select_right_handle",
                selected,
            )
    else:
        point.select = selected
    bpy.context.view_layer.objects.active = hit.obj


class PowerSelectFinishCurveDrag(Operator):
    bl_idname = "power_select.finish_curve_drag"
    bl_label = "Finish Curve Move"
    clear_handles: BoolProperty(options={"HIDDEN"})

    def execute(self, context):
        if self.clear_handles:
            for obj in context.objects_in_mode:
                if obj.type not in {"CURVE", "SURFACE"}:
                    continue
                for spline in obj.data.splines:
                    for point in spline.bezier_points:
                        if point.select_control_point:
                            point.select_left_handle = False
                            point.select_right_handle = False
        if context.area:
            context.area.tag_redraw()
        return {"FINISHED"}


class PowerSelectCurveTranslate(Macro):
    bl_idname = "power_select.curve_translate"
    bl_label = "Move Curve Point"
    bl_options = {"REGISTER", "UNDO"}


classes = (PowerSelectFinishCurveDrag, PowerSelectCurveTranslate)


def pick_element(context, xy, *, merge_source=None):
    region, view = context.region, context.region_data
    radius = context.preferences.addons[
        "power_select"
    ].preferences.ps_vertex_pick_radius
    radius *= context.preferences.system.ui_scale
    mouse = Vector(xy)
    candidates = []
    display = context.space_data.overlay.display_handle
    for obj in context.objects_in_mode:
        if obj.type not in {"CURVE", "SURFACE"} or not obj.visible_get(
            view_layer=context.view_layer, viewport=context.space_data
        ):
            continue
        for spline_index, spline in enumerate(obj.data.splines):
            if merge_source and (obj != merge_source.obj or spline.hide):
                continue
            bezier = spline.type == "BEZIER"
            controls = spline.bezier_points if bezier else spline.points
            for point_index, point in enumerate(controls):
                if point.hide or (
                    merge_source
                    and (spline_index, point_index)
                    == (merge_source.spline, merge_source.point)
                ):
                    continue
                parts = ["co"]
                if (
                    not merge_source
                    and bezier
                    and display != "NONE"
                    and (
                        display == "ALL"
                        or point.select_control_point
                        or point.select_left_handle
                        or point.select_right_handle
                    )
                ):
                    parts.extend(("handle_left", "handle_right"))
                for part in parts:
                    hit = CurveHit(obj, spline_index, point_index, part)
                    world = hit.position()
                    screen = location_3d_to_region_2d(region, view, world)
                    if screen is not None and (screen - mouse).length <= radius:
                        candidates.append(((screen - mouse).length, hit, world, screen))
    xray = context.space_data.shading.show_xray
    if context.space_data.shading.type == "WIREFRAME":
        xray = context.space_data.shading.show_xray_wireframe
    for _, hit, world, screen in sorted(candidates, key=lambda item: item[0]):
        origin = region_2d_to_origin_3d(
            region, view, screen, clamp=context.space_data.clip_end
        )
        direction = region_2d_to_vector_3d(region, view, screen)
        if xray or not mesh_hover.blocked_by_object(
            context, origin, direction, (world - origin).dot(direction)
        ):
            return hit
    return None


def draw_hit(context, hit, color, offset=(0, 0)):
    screen = location_3d_to_region_2d(
        context.region, context.region_data, hit.position()
    )
    if screen is not None:
        kind = "VERT" if hit.part == "co" else "HANDLE"
        drag_feedback.draw_element(context, kind, [screen + Vector(offset)], color)


def draw_hover(context, xy, color, *, on_empty=None):
    if drag_feedback.drag_highlight(context.window) or drag_feedback.transform_active(
        context.window
    ):
        return
    region = context.region
    hit = pick_element(context, (xy[0] - region.x, xy[1] - region.y))
    if hit:
        draw_hit(context, hit, color, (region.x, region.y))
    elif on_empty is not None:
        on_empty(context, xy, color)


def draw_drag_highlight():
    context = bpy.context
    if context.mode not in {"EDIT_CURVE", "EDIT_SURFACE"} or not context.region_data:
        return
    if not context.space_data.overlay.show_overlays:
        return
    highlight = drag_feedback.drag_highlight(context.window)
    if not highlight or highlight.region != context.region.as_pointer():
        return
    hit = highlight.hit
    if not isinstance(hit, CurveHit) or hit.obj not in context.objects_in_mode:
        return
    addon = context.preferences.addons.get("power_select")
    tool = context.workspace.tools.from_space_view3d_mode(context.mode)
    if (
        addon
        and addon.preferences.ps_show_hover_highlight
        and tool
        and tool.idname == "power_select.select"
    ):
        draw_hit(context, hit, tuple(addon.preferences.ps_hover_color))


draw_handler = None


def register():
    global draw_handler
    PowerSelectCurveTranslate.define("TRANSFORM_OT_translate")
    PowerSelectCurveTranslate.define("POWER_SELECT_OT_finish_point_merge")
    PowerSelectCurveTranslate.define("POWER_SELECT_OT_finish_curve_drag")
    if not bpy.app.background:
        draw_handler = bpy.types.SpaceView3D.draw_handler_add(
            draw_drag_highlight, (), "WINDOW", "POST_PIXEL"
        )


def unregister():
    global draw_handler
    if draw_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(draw_handler, "WINDOW")
        draw_handler = None
