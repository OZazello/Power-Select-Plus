"""Insert an editable vertex at the projected position on a picked edge."""

from typing import NamedTuple

import bmesh
import bpy
from bpy.props import FloatProperty, IntProperty, StringProperty
from bpy.types import Macro, Operator
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_location_3d
from mathutils import Vector

from . import curve_insert, drag_feedback, mesh_hover, viewport_bar


class Insertion(NamedTuple):
    hit: mesh_hover.MeshHit
    fraction: float
    position: Vector

    def properties(self):
        return {
            "object_name": self.hit.obj.name,
            "edge_index": self.hit.index,
            "first_vertex": self.hit.vertex_indices[0],
            "fraction": self.fraction,
        }


def from_hit(context, hit, xy):
    if hit is None or hit.kind != "EDGE":
        return None
    region, view = context.region, context.region_data
    first, second = hit.points
    start = location_3d_to_region_2d(region, view, first)
    end = location_3d_to_region_2d(region, view, second)
    if start is None or end is None:
        return None
    edge = end - start
    if not edge.length_squared:
        return None
    screen_fraction = (Vector(xy) - start).dot(edge) / edge.length_squared
    if not 1e-5 < screen_fraction < 1 - 1e-5:
        return None
    # Undo the perspective division to get a fraction on the actual edge.
    a = (view.perspective_matrix @ Vector((*first, 1.0))).w
    b = (view.perspective_matrix @ Vector((*second, 1.0))).w
    fraction = screen_fraction * a / ((1 - screen_fraction) * b + screen_fraction * a)
    return Insertion(hit, fraction, first.lerp(second, fraction))


def insert(insertion):
    return bpy.ops.power_select.insert_edge_vertex(
        "EXEC_DEFAULT", **insertion.properties()
    )


def insert_and_move(context, insertion, start, end):
    region, view = context.region, context.region_data
    depth = insertion.position
    start_3d = region_2d_to_location_3d(region, view, start, depth)
    end_3d = region_2d_to_location_3d(region, view, end, depth)

    def highlight_vertex(pointer):
        obj = insertion.hit.obj
        mesh = bmesh.from_edit_mesh(obj.data)
        vertex = mesh.select_history.active
        if isinstance(vertex, bmesh.types.BMVert):
            hit = mesh_hover.MeshHit(
                obj,
                "VERT",
                vertex.index,
                (depth,),
                (vertex.index,),
                insertion.hit.on_cage,
            )
            drag_feedback.lock_drag_highlight(context, pointer, hit)

    return drag_feedback.invoke_drag(
        context,
        None,
        bpy.ops.power_select.insert_and_move_vertex,
        on_start=highlight_vertex,
        POWER_SELECT_OT_insert_edge_vertex=insertion.properties(),
        TRANSFORM_OT_translate={"value": end_3d - start_3d, "release_confirm": True},
    )


class PowerSelectInsertEdgeVertex(Operator):
    bl_idname = "power_select.insert_edge_vertex"
    bl_label = "Insert Vertex on Edge"
    bl_options = {"UNDO", "INTERNAL"}

    object_name: StringProperty()
    edge_index: IntProperty(min=0)
    first_vertex: IntProperty(min=0)
    fraction: FloatProperty(min=0, max=1)

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        obj = context.view_layer.objects.get(self.object_name)
        if obj is None or obj.mode != "EDIT" or not 1e-5 < self.fraction < 1 - 1e-5:
            return {"CANCELLED"}
        mesh = bmesh.from_edit_mesh(obj.data)
        mesh.edges.ensure_lookup_table()
        if self.edge_index >= len(mesh.edges):
            return {"CANCELLED"}
        edge = mesh.edges[self.edge_index]
        mesh.verts.index_update()
        first = next((v for v in edge.verts if v.index == self.first_vertex), None)
        if first is None or edge.hide:
            return {"CANCELLED"}

        context.view_layer.objects.active = obj
        tools = context.tool_settings
        if not tools.mesh_select_mode[0]:
            tools.mesh_select_mode = (True, *tuple(tools.mesh_select_mode)[1:])
        bpy.ops.mesh.select_all("EXEC_DEFAULT", False, action="DESELECT")
        _, vertex = bmesh.utils.edge_split(edge, first, self.fraction)
        vertex.select_set(True)
        mesh.select_history.add(vertex)
        mesh.verts.index_update()
        mesh.select_flush_mode()
        if tools.use_uv_select_sync and mesh.loops.layers.uv.active:
            mesh.uv_select_sync_from_mesh()
        bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
        return {"FINISHED"}


class PowerSelectInsertAndMoveVertex(Macro):
    bl_idname = "power_select.insert_and_move_vertex"
    bl_label = "Insert and Move Vertex"
    bl_options = {"UNDO", "INTERNAL"}


class PowerSelectInsertVertexAtPointer(Operator):
    bl_idname = "power_select.insert_vertex_at_pointer"
    bl_label = "Insert Point at Pointer"
    bl_options = {"UNDO", "INTERNAL"}

    @classmethod
    def poll(cls, context):
        return (
            context.mode in {"EDIT_MESH", "EDIT_CURVE"}
            and context.area is not None
            and context.area.type == "VIEW_3D"
            and context.region_data is not None
        )

    def invoke(self, context, event):
        position = (event.mouse_region_x, event.mouse_region_y)
        layout = viewport_bar.layout_for(context)
        if layout and (
            layout.panel.contains(*position)
            or layout.drawer
            and layout.drawer.contains(*position)
        ):
            return {"PASS_THROUGH"}
        if context.mode == "EDIT_CURVE":
            target = curve_insert.pick_segment(context, position)
            return curve_insert.insert(target) if target else {"PASS_THROUGH"}
        target = from_hit(context, mesh_hover.pick_element(context, position), position)
        return insert(target) if target else {"PASS_THROUGH"}


classes = (
    PowerSelectInsertEdgeVertex,
    PowerSelectInsertAndMoveVertex,
    PowerSelectInsertVertexAtPointer,
)


def register():
    PowerSelectInsertAndMoveVertex.define("POWER_SELECT_OT_insert_edge_vertex")
    PowerSelectInsertAndMoveVertex.define("TRANSFORM_OT_translate")
    PowerSelectInsertAndMoveVertex.define("POWER_SELECT_OT_finish_point_merge")
