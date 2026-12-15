from .. import ADDON_ID
from typing import NamedTuple

import bmesh
import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.types import Operator
from mathutils import Vector

from . import drag_feedback
from .pick_width import within_face_margin


class UVPin(NamedTuple):
    mesh: bmesh.types.BMesh
    layer: bmesh.types.BMLayerItem
    loops: tuple


class UVHit(NamedTuple):
    obj: bpy.types.Object
    face: int
    kind: str
    corner: int = 0
    pin: UVPin | None = None

    @property
    def live_points(self):
        if (
            self.pin
            and self.pin.mesh.is_valid
            and all(loop.is_valid for loop in self.pin.loops)
        ):
            return tuple(loop[self.pin.layer].uv.copy() for loop in self.pin.loops)
        return ()


class UVGeometry:
    def __init__(self, layer_name, offsets, coordinates, visible, selected):
        self.layer_name = layer_name
        self.offsets = offsets
        self.starts = coordinates
        counts = np.diff(offsets)
        self.faces = np.repeat(np.arange(len(counts)), counts)
        indices = np.arange(len(coordinates))
        self.corners = indices - offsets[self.faces]
        next_indices = np.where(
            indices + 1 < offsets[self.faces + 1], indices + 1, offsets[self.faces]
        )
        self.ends = coordinates[next_indices]
        self.minimum = np.minimum.reduceat(coordinates, offsets[:-1], axis=0)
        self.maximum = np.maximum.reduceat(coordinates, offsets[:-1], axis=0)
        self.visible = visible
        self.selected = selected

    def polygon(self, face):
        start, stop = self.offsets[face : face + 2]
        return self.starts[start:stop]


def read_uv_arrays(context, obj, mesh, layer):
    # The evaluated copy of an unmodified Edit Mesh includes the live UV layer.
    # The original Mesh datablock still contains the coordinates from Object Mode.
    if not any(mod.show_viewport and mod.show_in_editmode for mod in obj.modifiers):
        evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
        snapshot = evaluated.to_mesh()
        try:
            if snapshot is not None and len(snapshot.polygons) == len(mesh.faces):
                uv = snapshot.uv_layers.get(layer.name)
                if uv is not None and len(uv.uv) == len(snapshot.loops):
                    offsets = np.empty(len(snapshot.polygons) + 1, dtype=np.int32)
                    snapshot.polygons.foreach_get("loop_start", offsets[:-1])
                    offsets[-1] = len(snapshot.loops)
                    coordinates = np.empty((len(snapshot.loops), 2), dtype=np.float32)
                    uv.uv.foreach_get("vector", coordinates.ravel())
                    hidden = np.zeros(len(snapshot.polygons), dtype=bool)
                    selected = np.zeros(len(snapshot.polygons), dtype=bool)
                    for name, flags in (
                        (".hide_poly", hidden),
                        (".select_poly", selected),
                    ):
                        attribute = snapshot.attributes.get(name)
                        if attribute is not None:
                            attribute.data.foreach_get("value", flags)
                    return offsets, coordinates, ~hidden, selected
        finally:
            evaluated.to_mesh_clear()

    # A modifier can change the evaluated topology or UVs. Read the actual
    # editable loops for those meshes and keep the same compact array layout.
    offsets = np.empty(len(mesh.faces) + 1, dtype=np.intp)
    offsets[0] = 0
    coordinates = []
    visible = np.empty(len(mesh.faces), dtype=bool)
    selected = np.empty(len(mesh.faces), dtype=bool)
    for index, face in enumerate(mesh.faces, 1):
        coordinates.extend(tuple(loop[layer].uv) for loop in face.loops)
        offsets[index] = len(coordinates)
        visible[index - 1] = not face.hide
        selected[index - 1] = face.select
    return (
        offsets,
        np.asarray(coordinates, dtype=np.float32).reshape(-1, 2),
        visible,
        selected,
    )


geometry_cache = {}
preview_cache = {}
drag_draw_handler = None


@persistent
def clear_geometry(*args):
    geometry_cache.clear()
    preview_cache.clear()


@persistent
def geometry_updated(scene, depsgraph):
    if any(update.is_updated_geometry for update in depsgraph.updates):
        # The last display snapshot is safe to read while Ctrl is held.
        # A click must still rebuild the current geometry when necessary.
        geometry_cache.clear()


def register():
    global drag_draw_handler
    bpy.app.handlers.depsgraph_update_post.append(geometry_updated)
    bpy.app.handlers.load_pre.append(clear_geometry)
    if not bpy.app.background:
        drag_draw_handler = bpy.types.SpaceImageEditor.draw_handler_add(
            draw_drag_highlight, (), "WINDOW", "POST_PIXEL"
        )


def unregister():
    global drag_draw_handler
    if drag_draw_handler is not None:
        bpy.types.SpaceImageEditor.draw_handler_remove(drag_draw_handler, "WINDOW")
        drag_draw_handler = None
    for handlers, callback in (
        (bpy.app.handlers.depsgraph_update_post, geometry_updated),
        (bpy.app.handlers.load_pre, clear_geometry),
    ):
        if callback in handlers:
            handlers.remove(callback)
    clear_geometry()


def uv_view(context):
    return context.mode == "EDIT_MESH" and context.space_data.show_uvedit


def inside_polygon(point, polygon):
    x, y = point
    inside = False
    previous_x, previous_y = polygon[-1]
    for current_x, current_y in polygon:
        if (current_y > y) != (previous_y > y):
            crossing = (previous_x - current_x) * (y - current_y) / (
                previous_y - current_y
            ) + current_x
            if x < crossing:
                inside = not inside
        previous_x, previous_y = current_x, current_y
    return inside


def geometry_for(context, obj, mesh):
    layer = mesh.loops.layers.uv.active
    if layer is None or not mesh.faces:
        return None
    key = obj.data.as_pointer()
    geo = geometry_cache.get(key)
    if (
        geo is None
        or geo.layer_name != layer.name
        or len(geo.offsets) != len(mesh.faces) + 1
    ):
        mesh.faces.index_update()
        geo = UVGeometry(layer.name, *read_uv_arrays(context, obj, mesh, layer))
        geometry_cache[key] = geo
        if key not in preview_cache and preview_cache:
            edit_keys = {
                item.data.as_pointer()
                for item in context.objects_in_mode_unique_data
                if item.type == "MESH"
            }
            for old_key in preview_cache.keys() - edit_keys:
                del preview_cache[old_key]
        preview_cache[key] = geo
    return geo


def face_selection_active(tools):
    if tools.use_uv_select_sync:
        return tuple(tools.mesh_select_mode) == (False, False, True)
    return tools.uv_select_mode == "FACE"


def cached_surface_at(context, position):
    """Check the UV cursor using only geometry already read for this editor."""
    if not preview_cache:
        return False
    view = context.region.view2d
    x, y = position
    point = np.asarray(view.region_to_view(x, y))
    radius = max(1, round(2 * context.preferences.system.ui_scale))
    padding = np.abs(np.asarray(view.region_to_view(x + radius, y + radius)) - point)
    if not np.all(padding):
        return False
    sync = context.tool_settings.use_uv_select_sync
    for obj in context.objects_in_mode_unique_data:
        if obj.type != "MESH":
            continue
        geometry = preview_cache.get(obj.data.as_pointer())
        if geometry is None:
            continue
        nearby = (
            geometry.visible
            & (geometry.minimum[:, 0] <= point[0] + padding[0])
            & (geometry.maximum[:, 0] >= point[0] - padding[0])
            & (geometry.minimum[:, 1] <= point[1] + padding[1])
            & (geometry.maximum[:, 1] >= point[1] - padding[1])
        )
        if not sync:
            nearby &= geometry.selected
        faces = np.flatnonzero(nearby)
        if not faces.size:
            continue
        found_loops = nearby[geometry.faces]
        start = geometry.starts[found_loops] - point
        end = geometry.ends[found_loops] - point
        counts = geometry.offsets[faces + 1] - geometry.offsets[faces]
        offsets = np.cumsum(counts) - counts
        crosses = (start[:, 1] > 0) != (end[:, 1] > 0)
        difference = end - start
        fraction = np.divide(
            -start[:, 1], difference[:, 1], out=np.zeros(len(start)), where=crosses
        )
        if np.logical_xor.reduceat(
            crosses & (0 < start[:, 0] + fraction * difference[:, 0]), offsets
        ).any():
            return True
        start /= padding
        difference /= padding
        length = np.einsum("ij,ij->i", difference, difference)
        projection = np.divide(
            -np.einsum("ij,ij->i", start, difference),
            length,
            out=np.zeros(len(start)),
            where=length > 0,
        )
        closest = start + np.clip(projection, 0, 1)[:, None] * difference
        if (np.einsum("ij,ij->i", closest, closest) <= 1).any():
            return True
    return False


def pick_element(context, xy, *, prefer_face=False, cached_only=False):
    if context.window and drag_feedback.transform_active(context.window):
        return None
    tools = context.tool_settings
    region = context.region
    view = region.view2d
    uv = np.asarray(view.region_to_view(*xy))
    base = np.asarray(view.region_to_view(0, 0))
    extent = np.asarray(view.region_to_view(region.width, region.height)) - base
    if not all(extent):
        return None
    scale = np.asarray((region.width, region.height)) / extent
    prefs = context.preferences.addons[ADDON_ID].preferences
    ui_scale = context.preferences.system.ui_scale
    vertex_radius = prefs.ps_vertex_pick_radius * ui_scale
    edge_radius = prefs.ps_edge_pick_radius * ui_scale
    best_vertex, best_edge, best_face = None, None, None

    for obj in context.objects_in_mode_unique_data:
        if obj.type != "MESH":
            continue
        mesh = None
        if cached_only:
            geo = geometry_cache.get(obj.data.as_pointer())
        else:
            mesh = bmesh.from_edit_mesh(obj.data)
            geo = geometry_for(context, obj, mesh)
        if geo is None:
            continue

        padding = max(vertex_radius, edge_radius) / scale
        nearby = ((geo.minimum - padding <= uv) & (uv <= geo.maximum + padding)).all(
            axis=1
        )
        if not nearby.any():
            continue
        if mesh is not None:
            mesh.faces.ensure_lookup_table()
            for face_index in np.flatnonzero(nearby):
                face = mesh.faces[int(face_index)]
                geo.visible[face_index] = not face.hide
                geo.selected[face_index] = face.select
        nearby &= geo.visible
        if not tools.use_uv_select_sync:
            nearby &= geo.selected
        corners = np.flatnonzero(nearby[geo.faces])
        if not corners.size:
            continue

        starts = (geo.starts[corners] - uv) * scale
        ends = (geo.ends[corners] - uv) * scale
        vertex_distances = np.linalg.norm(starts, axis=1)
        nearest_vertex = int(np.argmin(vertex_distances))
        vertex_distance = vertex_distances[nearest_vertex]
        if vertex_distance <= vertex_radius and (
            best_vertex is None or vertex_distance < best_vertex[0]
        ):
            item = corners[nearest_vertex]
            best_vertex = (
                vertex_distance,
                UVHit(obj, int(geo.faces[item]), "VERT", int(geo.corners[item])),
            )

        deltas = ends - starts
        lengths = np.sum(deltas * deltas, axis=1)
        projected = np.sum(-starts * deltas, axis=1)
        fractions = np.divide(
            projected, lengths, out=np.zeros_like(projected), where=lengths > 0
        )
        nearest_points = starts + np.clip(fractions, 0, 1)[:, None] * deltas
        edge_distances = np.linalg.norm(nearest_points, axis=1)
        edge_distances[lengths == 0] = np.inf
        nearest_edge = int(np.argmin(edge_distances))
        edge_distance = edge_distances[nearest_edge]
        if edge_distance <= edge_radius and (
            best_edge is None or edge_distance < best_edge[0]
        ):
            item = corners[nearest_edge]
            best_edge = (
                edge_distance,
                UVHit(obj, int(geo.faces[item]), "EDGE", int(geo.corners[item])),
                starts[nearest_edge],
                ends[nearest_edge],
                nearest_points[nearest_edge],
            )

        if best_face is None:
            for face_index in np.flatnonzero(nearby):
                polygon = geo.polygon(face_index)
                if inside_polygon(uv, polygon):
                    best_face = (
                        UVHit(obj, int(face_index), "FACE"),
                        (polygon - uv) * scale,
                    )
                    break

    if prefer_face and best_face:
        return best_face[0]
    if best_vertex:
        return best_vertex[1]
    if best_edge:
        distance, edge, start, end, foot = best_edge
        if best_face:
            face, polygon = best_face
            # Across a shared UV edge, the face under the pointer can be on
            # either side of the loop that supplied the nearest edge.
            same_boundary = edge.obj == face.obj and (
                edge.face == face.face or shares_boundary(polygon, start, end)
            )
            if same_boundary and not within_face_margin(
                (0, 0), start, end, foot, distance, polygon
            ):
                return face
        return edge
    return best_face[0] if best_face else None


def shares_boundary(polygon, start, end):
    starts_at_first = np.max(np.abs(polygon - start), axis=1) < 1e-5
    starts_at_last = np.max(np.abs(polygon - end), axis=1) < 1e-5
    return (starts_at_first & np.roll(starts_at_last, 1)).any() or (
        starts_at_last & np.roll(starts_at_first, 1)
    ).any()


def face_center(hit):
    geometry = geometry_cache.get(hit.obj.data.as_pointer())
    if geometry is not None:
        return tuple(geometry.polygon(hit.face).mean(axis=0))
    return None


def hit_geometry(hit):
    mesh = bmesh.from_edit_mesh(hit.obj.data)
    mesh.faces.ensure_lookup_table()
    face = mesh.faces[hit.face]
    if hit.kind == "FACE":
        loops = tuple(face.loops)
    else:
        corner = face.loops[hit.corner]
        loops = (corner,) if hit.kind == "VERT" else (corner, corner.link_loop_next)
    return mesh, face, loops


def is_selected(context, hit):
    mesh, _, loops = hit_geometry(hit)
    if context.tool_settings.use_uv_select_sync and not mesh.uv_select_sync_valid:
        return all(loop.vert.select for loop in loops)
    return all(loop.uv_select_vert for loop in loops)


def pin_hit(hit):
    if hit is None:
        return None
    mesh, _, loops = hit_geometry(hit)
    layer = mesh.loops.layers.uv.active
    # Keep the Python BMesh and loop handles alive. Recreating them during a native
    # transform can reallocate custom-data layers which the operator is using.
    return hit._replace(pin=UVPin(mesh, layer, loops))


def set_selected(context, hit, selected):
    mesh, face, loops = hit_geometry(hit)
    tools = context.tool_settings
    if not mesh.uv_select_sync_valid:
        if tools.use_uv_select_sync:
            mesh.uv_select_sync_from_mesh()
        else:
            mesh.uv_select_sync_valid = True
    mesh.uv_select_foreach_set(
        selected, loop_verts=loops, sticky_select_mode=tools.uv_sticky_select_mode
    )
    mesh.uv_select_flush(selected)
    if tools.use_uv_select_sync:
        mesh.uv_select_sync_to_mesh()
    if selected and hit.kind == "FACE":
        mesh.faces.active = face
    bmesh.update_edit_mesh(hit.obj.data, loop_triangles=False, destructive=False)


def draw_hit(context, hit, color, offset=(0, 0)):
    if hit.pin:
        points_uv = hit.live_points
    else:
        geometry = geometry_cache.get(hit.obj.data.as_pointer())
        if geometry is None:
            return
        polygon = geometry.polygon(hit.face)
        if hit.kind == "FACE":
            points_uv = polygon
        elif hit.kind == "EDGE":
            points_uv = polygon[[hit.corner, (hit.corner + 1) % len(polygon)]]
        else:
            points_uv = (polygon[hit.corner],)
    if not len(points_uv):
        return
    view = context.region.view2d
    points = [
        Vector(view.view_to_region(*point, clip=False)) + Vector(offset)
        for point in points_uv
    ]
    drag_feedback.draw_element(context, hit.kind, points, color)


def draw_hover(context, xy, color):
    window = context.window
    if drag_feedback.drag_highlight(window) or drag_feedback.transform_active(window):
        return
    region = context.region
    hit = pick_element(context, (xy[0] - region.x, xy[1] - region.y), cached_only=True)
    if hit:
        draw_hit(context, hit, color, (region.x, region.y))


class PowerSelectRefreshUVHover(Operator):
    bl_idname = "power_select.refresh_uv_hover"
    bl_label = "Refresh Power Select UV Hover"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        window = context.window
        if (
            event.ctrl
            or not uv_view(context)
            or drag_feedback.drag_highlight(window)
            or drag_feedback.transform_active(window)
        ):
            return {"PASS_THROUGH"}
        updated = False
        for obj in context.objects_in_mode_unique_data:
            if obj.type == "MESH" and obj.data.as_pointer() not in geometry_cache:
                mesh = bmesh.from_edit_mesh(obj.data)
                updated |= geometry_for(context, obj, mesh) is not None
        if updated:
            context.area.tag_redraw()
        return {"PASS_THROUGH"}


classes = (PowerSelectRefreshUVHover,)


def draw_drag_highlight():
    context = bpy.context
    if not uv_view(context) or not context.space_data.overlay.show_overlays:
        return
    highlight = drag_feedback.drag_highlight(context.window)
    if not highlight or highlight.region != context.region.as_pointer():
        return
    if (
        not isinstance(highlight.hit, UVHit)
        or highlight.hit.obj not in context.objects_in_mode
    ):
        return
    tool = context.workspace.tools.from_space_image_mode("UV")
    addon = context.preferences.addons.get(ADDON_ID)
    if (
        addon
        and addon.preferences.ps_show_hover_highlight
        and tool
        and tool.idname == "power_select.select"
    ):
        draw_hit(context, highlight.hit, tuple(addon.preferences.ps_hover_color))
