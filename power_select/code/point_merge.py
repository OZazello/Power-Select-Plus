"""Merge a single point after a confirmed insertion-mode translation."""

import bmesh
import bpy
from bpy.props import BoolProperty
from bpy.types import Macro, Operator
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from . import curve_hover, mesh_hover


def merge_mesh(context):
    obj = context.edit_object
    if (
        sum(item.data.total_vert_sel for item in context.objects_in_mode_unique_data)
        != 1
    ):
        return
    mesh = bmesh.from_edit_mesh(obj.data)
    source = mesh.select_history.active
    if not isinstance(source, bmesh.types.BMVert) or not source.select:
        return
    mesh.verts.index_update()
    world = obj.matrix_world @ source.co
    if any(
        m.show_viewport and m.show_in_editmode and m.show_on_cage for m in obj.modifiers
    ):
        coords = mesh_hover.cage_vertices(context, obj, mesh)
        if coords is None:
            return
        world = obj.matrix_world @ Vector(coords[source.index])
    screen = location_3d_to_region_2d(context.region, context.region_data, world)
    if screen is None:
        return
    hit = mesh_hover.pick_element(context, screen, merge_source=(obj, source.index))
    if not hit:
        return
    mesh.verts.ensure_lookup_table()
    target = mesh.verts[hit.index]
    bmesh.ops.weld_verts(mesh, targetmap={source: target})
    target.select_set(True)
    mesh.select_history.clear()
    mesh.select_history.add(target)
    mesh.select_flush_mode()
    if context.tool_settings.use_uv_select_sync and mesh.loops.layers.uv.active:
        mesh.uv_select_sync_from_mesh()
    bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)


def controls(spline):
    return spline.bezier_points if spline.type == "BEZIER" else spline.points


def single_control(context):
    selected = None
    for obj in context.objects_in_mode_unique_data:
        for i, spline in enumerate(obj.data.splines):
            for j, point in enumerate(controls(spline)):
                if point.hide:
                    continue
                if spline.type == "BEZIER":
                    if not point.select_control_point:
                        if point.select_left_handle or point.select_right_handle:
                            return None
                        continue
                elif not point.select:
                    continue
                if selected:
                    return None
                selected = curve_hover.CurveHit(obj, i, j, "co")
    return selected


def is_end(spline, index):
    return not spline.use_cyclic_u and index in (0, len(controls(spline)) - 1)


def merge_curve(context):
    source = single_control(context)
    if not source:
        return
    screen = location_3d_to_region_2d(
        context.region, context.region_data, source.position()
    )
    if screen is None:
        return
    target = curve_hover.pick_element(context, screen, merge_source=source)
    if not target:
        return
    splines = source.obj.data.splines
    spline = splines[source.spline]
    other = splines[target.spline]
    if spline.type not in {"BEZIER", "POLY"} or other.type != spline.type:
        return
    count = len(controls(spline))
    adjacent = abs(source.point - target.point) == 1
    ends = is_end(spline, source.point) and is_end(other, target.point)
    if source.spline == target.spline:
        if count <= 2:
            return
        closing = abs(source.point - target.point) == count - 1
        if not adjacent and not closing:
            return
        bpy.ops.curve.delete("EXEC_DEFAULT", False, type="VERT")
        spline = splines[source.spline]
        if closing and ends:
            spline.use_cyclic_u = True
        index = target.point - int(source.point < target.point)
        curve_hover.set_selected(
            curve_hover.CurveHit(source.obj, source.spline, index, "co"), True
        )
    elif ends and count >= 2 and len(controls(other)) >= 2:
        # Delete only the dragged end, then join the surviving endpoints.
        bpy.ops.curve.delete("EXEC_DEFAULT", False, type="VERT")
        index = 0 if source.point == 0 else count - 2
        curve_hover.set_selected(
            curve_hover.CurveHit(source.obj, source.spline, index, "co"), True
        )
        curve_hover.set_selected(target, True)
        bpy.ops.curve.make_segment("EXEC_DEFAULT", False)


class PowerSelectFinishPointMerge(Operator):
    bl_idname = "power_select.finish_point_merge"
    bl_label = "Merge Nearby Point"
    bl_options = {"INTERNAL"}
    enabled: BoolProperty(default=True, options={"HIDDEN"})

    def execute(self, context):
        if self.enabled and context.window_manager.power_select.insert_edge_vertex:
            if context.mode == "EDIT_MESH":
                merge_mesh(context)
            elif context.mode == "EDIT_CURVE":
                merge_curve(context)
        return {"FINISHED"}


class PowerSelectMoveAndMerge(Macro):
    bl_idname = "power_select.move_and_merge"
    bl_label = "Move and Merge Vertex"
    bl_options = {"UNDO", "INTERNAL"}


classes = (PowerSelectFinishPointMerge, PowerSelectMoveAndMerge)


def register():
    PowerSelectMoveAndMerge.define("TRANSFORM_OT_translate")
    PowerSelectMoveAndMerge.define("POWER_SELECT_OT_finish_point_merge")
