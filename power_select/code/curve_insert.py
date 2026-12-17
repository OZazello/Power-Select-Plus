"""Insert a point on a Bézier or poly spline in Edit Mode."""

from ..preferences import ADDON_ID
from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Macro, Operator
from bpy_extras.view3d_utils import (
    location_3d_to_region_2d,
    region_2d_to_location_3d,
    region_2d_to_origin_3d,
    region_2d_to_vector_3d,
)
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

from . import curve_hover, drag_feedback, mesh_hover


class Insertion(NamedTuple):
    obj: bpy.types.Object
    spline: int
    segment: int
    fraction: float
    position: Vector

    def properties(self):
        return {
            "object_name": self.obj.name,
            "spline_index": self.spline,
            "segment": self.segment,
            "fraction": self.fraction,
        }


def subdivide_bezier(points, factor):
    a, b, c, d = points
    ab, bc, cd = a.lerp(b, factor), b.lerp(c, factor), c.lerp(d, factor)
    left, right = ab.lerp(bc, factor), bc.lerp(cd, factor)
    return ab, left, left.lerp(right, factor), right, cd


def nearest_on_segment(context, mouse, controls, radius):
    region, view = context.region, context.region_data

    def project(point):
        return location_3d_to_region_2d(region, view, point)

    screen_controls = tuple(project(point) for point in controls)
    if all(point is not None for point in screen_controls) and any(
        mouse[axis] < min(point[axis] for point in screen_controls) - radius
        or mouse[axis] > max(point[axis] for point in screen_controls) + radius
        for axis in (0, 1)
    ):
        return None

    bezier = len(controls) == 4
    steps = 24 if bezier else 1
    screen = (
        tuple(project(point) for point in interpolate_bezier(*controls, steps + 1))
        if bezier
        else screen_controls
    )
    nearest = None
    for i, (start, end) in enumerate(zip(screen, screen[1:])):
        if start is None or end is None:
            continue
        direction = end - start
        if not direction.length_squared:
            continue
        fraction = min(
            1.0, max(0.0, (mouse - start).dot(direction) / direction.length_squared)
        )
        distance = (mouse - start - fraction * direction).length_squared
        if nearest is None or distance < nearest[0]:
            nearest = distance, i, fraction
    if nearest is None or nearest[0] > (radius + 1) ** 2:
        return None

    _, i, fraction = nearest
    if bezier:

        def distance_at(t):
            point = project(subdivide_bezier(controls, t)[2])
            return (point - mouse).length_squared if point is not None else float("inf")

        # Refine the closest sampled span on the actual projected cubic.
        left, right = max(0, i - 1) / steps, min(steps, i + 2) / steps
        for _ in range(12):
            a, b = (2 * left + right) / 3, (left + 2 * right) / 3
            if distance_at(a) <= distance_at(b):
                right = b
            else:
                left = a
        fraction = (left + right) / 2
        world = subdivide_bezier(controls, fraction)[2]
    else:
        w1, w2 = [
            (view.perspective_matrix @ Vector((*point, 1))).w for point in controls
        ]
        fraction = fraction * w1 / ((1 - fraction) * w2 + fraction * w1)
        world = controls[0].lerp(controls[1], fraction)
    screen_point = project(world)
    if screen_point is None or not 1e-4 < fraction < 1 - 1e-4:
        return None
    # Avoid adding coincident knots when the cursor is on an existing endpoint.
    if any(
        point is not None and (point - screen_point).length < 2
        for point in (screen_controls[0], screen_controls[-1])
    ):
        return None
    distance = (screen_point - mouse).length
    return (distance, fraction, world, screen_point) if distance <= radius else None


def pick_segment(context, xy):
    if context.mode != "EDIT_CURVE":
        return None
    prefs = context.preferences.addons[ADDON_ID].preferences
    radius = prefs.ps_edge_pick_radius * context.preferences.system.ui_scale
    mouse = Vector(xy)
    region, view = context.region, context.region_data
    shading = context.space_data.shading
    xray = (
        shading.show_xray_wireframe
        if shading.type == "WIREFRAME"
        else shading.show_xray
    )
    check_occlusion = not xray and mesh_hover.has_external_occluders(context)
    nearest = None
    for obj in context.objects_in_mode:
        if obj.type != "CURVE" or not obj.visible_get(
            view_layer=context.view_layer, viewport=context.space_data
        ):
            continue
        matrix = obj.matrix_world
        for index, spline in enumerate(obj.data.splines):
            if spline.type not in {"BEZIER", "POLY"}:
                continue
            bezier = spline.type == "BEZIER"
            points = spline.bezier_points if bezier else spline.points
            if len(points) < 2 or spline.hide:
                continue
            count = len(points) if spline.use_cyclic_u else len(points) - 1
            for segment in range(count):
                first, second = points[segment], points[(segment + 1) % len(points)]
                if first.hide or second.hide:
                    continue
                controls = (
                    (first.co, first.handle_right, second.handle_left, second.co)
                    if bezier
                    else (first.co.to_3d(), second.co.to_3d())
                )
                result = nearest_on_segment(
                    context, mouse, tuple(matrix @ point for point in controls), radius
                )
                if result is None or (nearest and result[0] >= nearest[0]):
                    continue
                distance, fraction, world, screen = result
                if check_occlusion:
                    origin = region_2d_to_origin_3d(
                        region, view, screen, clamp=context.space_data.clip_end
                    )
                    direction = region_2d_to_vector_3d(region, view, screen)
                    if mesh_hover.blocked_by_object(
                        context, origin, direction, (world - origin).dot(direction)
                    ):
                        continue
                nearest = distance, Insertion(obj, index, segment, fraction, world)
    return nearest[1] if nearest else None


def draw_hover(context, xy, color):
    region = context.region
    insertion = pick_segment(context, (xy[0] - region.x, xy[1] - region.y))
    if insertion:
        screen = location_3d_to_region_2d(
            region, context.region_data, insertion.position
        )
        if screen is not None:
            drag_feedback.draw_element(
                context, "VERT", [screen + Vector((region.x, region.y))], color
            )


def insert(insertion):
    return bpy.ops.power_select.insert_spline_point(
        "EXEC_DEFAULT", **insertion.properties()
    )


def insert_and_move(context, insertion, start, end):
    region, view = context.region, context.region_data
    depth = insertion.position
    start_3d = region_2d_to_location_3d(region, view, start, depth)
    end_3d = region_2d_to_location_3d(region, view, end, depth)

    def highlight_point(pointer):
        hit = curve_hover.CurveHit(
            insertion.obj, insertion.spline, insertion.segment + 1, "co"
        )
        drag_feedback.lock_drag_highlight(context, pointer, hit)

    return drag_feedback.invoke_drag(
        context,
        None,
        bpy.ops.power_select.insert_and_move_spline_point,
        on_start=highlight_point,
        POWER_SELECT_OT_insert_spline_point={
            **insertion.properties(),
            "prepare_move": True,
        },
        TRANSFORM_OT_translate={"value": end_3d - start_3d, "release_confirm": True},
        POWER_SELECT_OT_finish_curve_drag={"clear_handles": True},
    )


class PowerSelectInsertSplinePoint(Operator):
    bl_idname = "power_select.insert_spline_point"
    bl_label = "Insert Point on Curve"
    bl_options = {"UNDO", "INTERNAL"}

    object_name: StringProperty()
    spline_index: IntProperty(min=0)
    segment: IntProperty(min=0)
    fraction: FloatProperty(min=0, max=1)
    prepare_move: BoolProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_CURVE"

    def execute(self, context):
        obj = context.view_layer.objects.get(self.object_name)
        if (
            obj is None
            or obj.type != "CURVE"
            or obj.mode != "EDIT"
            or not 0 < self.fraction < 1
        ):
            return {"CANCELLED"}
        if self.spline_index >= len(obj.data.splines):
            return {"CANCELLED"}
        spline = obj.data.splines[self.spline_index]
        if spline.hide or spline.type not in {"BEZIER", "POLY"}:
            return {"CANCELLED"}
        bezier = spline.type == "BEZIER"
        points = spline.bezier_points if bezier else spline.points
        count = len(points)
        i = self.segment
        if count < 2 or i >= count or (i == count - 1 and not spline.use_cyclic_u):
            return {"CANCELLED"}
        j = (i + 1) % count
        first, second = points[i], points[j]
        if first.hide or second.hide:
            return {"CANCELLED"}
        factor = self.fraction
        attributes = {
            name: getattr(first, name) * (1 - factor) + getattr(second, name) * factor
            for name in ("radius", "tilt", "weight_softbody")
        }
        double_cut = count == 2 and spline.use_cyclic_u
        if bezier:
            outside_left, outside_right = (
                first.handle_left.copy(),
                second.handle_right.copy(),
            )
            adjacent_left, handle_left, position, handle_right, adjacent_right = (
                subdivide_bezier(
                    (
                        first.co.copy(),
                        first.handle_right.copy(),
                        second.handle_left.copy(),
                        second.co.copy(),
                    ),
                    factor,
                )
            )
            # Automatic handles would recalculate when their neighbors change.
            # Keep the original curve by writing the exact subdivided handles.
            for point in (first, second):
                point.handle_left_type = point.handle_right_type = "FREE"
        else:
            position = first.co.lerp(second.co, factor)

        bpy.ops.curve.select_all("EXEC_DEFAULT", False, action="DESELECT")
        curve_hover.set_selected(
            curve_hover.CurveHit(obj, self.spline_index, i, "co"), True
        )
        curve_hover.set_selected(
            curve_hover.CurveHit(obj, self.spline_index, j, "co"), True
        )
        if "FINISHED" not in bpy.ops.curve.subdivide(
            "EXEC_DEFAULT", False, number_cuts=1
        ):
            return {"CANCELLED"}

        if double_cut:
            # Both spans share the same endpoints on a two-point cyclic spline.
            bpy.ops.curve.select_all("EXEC_DEFAULT", False, action="DESELECT")
            other_cut = 3 if i == 0 else 1
            curve_hover.set_selected(
                curve_hover.CurveHit(obj, self.spline_index, other_cut, "co"), True
            )
            bpy.ops.curve.delete("EXEC_DEFAULT", False, type="VERT")

        spline = obj.data.splines[self.spline_index]
        points = spline.bezier_points if bezier else spline.points
        if len(points) != count + 1:
            return {"CANCELLED"}
        new_index = i + 1
        new_point = points[new_index]
        new_point.co = position
        for name, value in attributes.items():
            setattr(new_point, name, value)
        if bezier:
            first, second = points[i], points[(new_index + 1) % len(points)]
            new_point.handle_left_type = new_point.handle_right_type = "FREE"
            new_point.handle_left, new_point.handle_right = handle_left, handle_right
            first.handle_left, first.handle_right = outside_left, adjacent_left
            second.handle_left, second.handle_right = adjacent_right, outside_right
        bpy.ops.curve.select_all("EXEC_DEFAULT", False, action="DESELECT")
        if bezier:
            new_point.select_control_point = True
            new_point.select_left_handle = new_point.select_right_handle = (
                self.prepare_move
            )
        else:
            new_point.select = True
        obj.data.splines.active = spline
        return {"FINISHED"}


class PowerSelectInsertAndMoveSplinePoint(Macro):
    bl_idname = "power_select.insert_and_move_spline_point"
    bl_label = "Insert and Move Curve Point"
    bl_options = {"UNDO", "INTERNAL"}


classes = (PowerSelectInsertSplinePoint, PowerSelectInsertAndMoveSplinePoint)


def register():
    PowerSelectInsertAndMoveSplinePoint.define("POWER_SELECT_OT_insert_spline_point")
    PowerSelectInsertAndMoveSplinePoint.define("TRANSFORM_OT_translate")
    PowerSelectInsertAndMoveSplinePoint.define("POWER_SELECT_OT_finish_point_merge")
    PowerSelectInsertAndMoveSplinePoint.define("POWER_SELECT_OT_finish_curve_drag")
