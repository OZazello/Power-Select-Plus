from .. import ADDON_ID
from typing import NamedTuple

import bmesh
import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy_extras.view3d_utils import (
    location_3d_to_region_2d,
    region_2d_to_origin_3d,
    region_2d_to_vector_3d,
)
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import drag_feedback
from .pick_width import within_face_margin


class MeshHit(NamedTuple):
    obj: bpy.types.Object
    kind: str
    index: int
    points: tuple
    vertex_indices: tuple[int, ...]
    on_cage: bool


class EditGeometry:
    def __init__(self, bm, vertices, on_cage):
        self.vertices = vertices
        self.on_cage = on_cage
        self.visible_vertices = np.array([not v.hide for v in bm.verts], dtype=bool)
        edges = [e for e in bm.edges if not e.hide]
        self.edges = np.array(
            [tuple(v.index for v in e.verts) for e in edges], dtype=np.intp
        ).reshape(-1, 2)
        self.edge_indices = [e.index for e in edges]
        faces = [
            (f.index, tuple(v.index for v in f.verts)) for f in bm.faces if not f.hide
        ]
        self.faces = faces
        self.surface = (
            BVHTree.FromPolygons(vertices, [indices for _, indices in faces])
            if faces
            else None
        )
        self.projection = None

    @classmethod
    def from_mesh(cls, mesh, surface):
        geometry = cls.__new__(cls)
        geometry.on_cage = False
        geometry.vertices = np.empty((len(mesh.vertices), 3), dtype=np.float32)
        mesh.vertices.foreach_get("co", geometry.vertices.ravel())
        geometry.visible_vertices = visible_elements(mesh, "VERT", mesh.vertices)
        edges = np.empty((len(mesh.edges), 2), dtype=np.int32)
        mesh.edges.foreach_get("vertices", edges.ravel())
        geometry.edge_indices = np.flatnonzero(
            visible_elements(mesh, "EDGE", mesh.edges)
        )
        geometry.edges = edges[geometry.edge_indices]
        geometry.faces = None
        geometry.face_offsets = np.empty(len(mesh.polygons) + 1, dtype=np.int32)
        mesh.polygons.foreach_get("loop_start", geometry.face_offsets[:-1])
        geometry.face_offsets[-1] = len(mesh.loops)
        geometry.face_vertices = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", geometry.face_vertices)
        geometry.surface = surface
        geometry.projection = None
        return geometry

    def face_data(self, index):
        if self.faces is not None:
            return self.faces[index]
        start, end = self.face_offsets[index : index + 2]
        return index, tuple(map(int, self.face_vertices[start:end]))

    def project(self, context, world):
        region = context.region
        matrix = context.region_data.perspective_matrix @ world
        size = (region.width, region.height)
        key = (tuple(tuple(row) for row in matrix), size)
        if self.projection is None or self.projection[0] != key:
            matrix = np.array(matrix)
            clip = self.vertices @ matrix[:, :3].T + matrix[:, 3]
            visible = (clip[:, 3] > 0) & (np.abs(clip[:, 2]) <= clip[:, 3])
            w = np.where(visible, clip[:, 3], 1)
            points = (clip[:, :2] / w[:, None] + 1) * (np.asarray(size) * 0.5)
            first, second = self.edges.T
            starts, ends = points[first], points[second]
            valid_edges = visible[first] & visible[second]
            lower = np.ascontiguousarray(np.minimum(starts, ends).T)
            upper = np.ascontiguousarray(np.maximum(starts, ends).T)
            self.projection = (
                key,
                points,
                visible,
                starts,
                ends,
                valid_edges,
                w,
                lower,
                upper,
            )
        return self.projection[1:]


def visible_elements(mesh, kind, elements):
    hidden = mesh.attributes.get(f".hide_{kind.lower()}")
    visible = np.ones(len(elements), dtype=bool)
    if hidden is not None:
        hidden.data.foreach_get("value", visible)
        np.logical_not(visible, out=visible)
    return visible


geometry_cache = {}
cage_cache = {}
surface_cache = {}
drag_draw_handler = None


@persistent
def reset_hover_state(*args):
    geometry_cache.clear()
    cage_cache.clear()
    surface_cache.clear()
    drag_feedback.clear()


@persistent
def geometry_updated(scene, depsgraph):
    if any(update.is_updated_geometry for update in depsgraph.updates):
        geometry_cache.clear()
        cage_cache.clear()
        surface_cache.clear()


def register():
    global drag_draw_handler
    bpy.app.handlers.depsgraph_update_post.append(geometry_updated)
    bpy.app.handlers.load_pre.append(reset_hover_state)
    if not bpy.app.background:
        drag_draw_handler = bpy.types.SpaceView3D.draw_handler_add(
            draw_drag_highlight, (), "WINDOW", "POST_PIXEL"
        )


def unregister():
    global drag_draw_handler
    if drag_draw_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(drag_draw_handler, "WINDOW")
        drag_draw_handler = None
    for handlers, callback in (
        (bpy.app.handlers.depsgraph_update_post, geometry_updated),
        (bpy.app.handlers.load_pre, reset_hover_state),
    ):
        if callback in handlers:
            handlers.remove(callback)
    reset_hover_state()


def cage_vertices(context, obj, bm):
    key = obj.as_pointer()
    if key in cage_cache:
        return cage_cache[key]

    depsgraph = context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    result = evaluated.to_mesh()
    try:
        if result is None or (
            len(result.vertices),
            len(result.edges),
            len(result.polygons),
        ) != (len(bm.verts), len(bm.edges), len(bm.faces)):
            cage_cache[key] = None
            return None

        bm.verts.index_update()
        original_edges = {
            tuple(sorted(vertex.index for vertex in edge.verts)) for edge in bm.edges
        }
        if any(
            tuple(sorted(edge.vertices)) not in original_edges for edge in result.edges
        ):
            cage_cache[key] = None
            return None

        coordinates = np.empty(len(result.vertices) * 3, dtype=np.float32)
        result.vertices.foreach_get("co", coordinates)
        cage_cache[key] = coordinates.reshape(-1, 3)
    finally:
        evaluated.to_mesh_clear()
    return cage_cache[key]


def edit_geometry(context, obj):
    key = obj.as_pointer()
    if key not in geometry_cache:
        enabled = [
            modifier
            for modifier in obj.modifiers
            if modifier.show_viewport and modifier.show_in_editmode
        ]
        on_cage = any(modifier.show_on_cage for modifier in enabled)
        if on_cage and not enabled[-1].show_on_cage:
            # Python exposes the final evaluated mesh, not an intermediate edit cage.
            geometry_cache[key] = None
            return None

        bm = bmesh.from_edit_mesh(obj.data)
        for elements in (bm.verts, bm.edges, bm.faces):
            elements.index_update()
        if not enabled and obj.data.shape_keys is None:
            surface = native_surface(obj, bm)
            # The evaluated copy of an unmodified edit mesh keeps BMesh indices.
            # Copy its coordinate and edge arrays in bulk and fetch face loops on demand.
            if surface is not None or not bm.faces:
                evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
                result = evaluated.to_mesh()
                try:
                    if result is not None and (
                        len(result.vertices),
                        len(result.edges),
                        len(result.polygons),
                    ) == (len(bm.verts), len(bm.edges), len(bm.faces)):
                        geometry_cache[key] = EditGeometry.from_mesh(result, surface)
                        return geometry_cache[key]
                finally:
                    evaluated.to_mesh_clear()
        vertices = (
            cage_vertices(context, obj, bm)
            if on_cage
            else np.array([tuple(v.co) for v in bm.verts], dtype=np.float64).reshape(
                -1, 3
            )
        )
        geometry_cache[key] = (
            EditGeometry(bm, vertices, on_cage) if vertices is not None else None
        )
    return geometry_cache[key]


def native_surface(obj, mesh):
    key = obj.as_pointer()
    if key not in surface_cache:
        surface_cache[key] = None
        if mesh.faces and not any(face.hide for face in mesh.faces):
            mesh.faces.index_update()
            surface_cache[key] = BVHTree.FromBMesh(mesh)
    return surface_cache[key]


def surface_at(context, xy, meshes):
    region, view = context.region, context.region_data
    direction = region_2d_to_vector_3d(region, view, xy)
    origin = region_2d_to_origin_3d(region, view, xy, clamp=context.space_data.clip_end)
    hits = []
    for obj, geom, world, inverse in meshes:
        if geom.surface is None:
            continue
        local_direction = (inverse.to_3x3() @ direction).normalized()
        location, _, face, _ = geom.surface.ray_cast(inverse @ origin, local_direction)
        if face is not None:
            hits.append(
                ((world @ location - origin).dot(direction), obj, geom, world, face)
            )
    return origin, direction, min(hits, key=lambda item: item[0], default=None)


def blocked_by_object(context, origin, direction, distance):
    hit, _, _, _, obj, _ = context.scene.ray_cast(
        context.evaluated_depsgraph_get(),
        origin,
        direction,
        distance=max(0, distance - 1e-4),
    )
    return (
        hit
        and obj.mode != "EDIT"
        and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
    )


def has_external_occluders(context):
    return any(
        obj.mode != "EDIT"
        and (
            obj.type
            in {
                "MESH",
                "CURVE",
                "SURFACE",
                "FONT",
                "META",
                "VOLUME",
                "POINTCLOUD",
                "CURVES",
                "GREASEPENCIL",
            }
            or obj.instance_type != "NONE"
        )
        for obj in context.visible_objects
    )


def surface_touches_hit(surface, hit):
    _, obj, geo, _, face = surface
    if obj != hit.obj:
        return False
    _, face_vertices = geo.face_data(face)
    if hit.kind == "VERT":
        return hit.index in face_vertices
    for index, vertex in enumerate(face_vertices):
        previous = face_vertices[index - 1]
        if (previous, vertex) == hit.vertex_indices or (
            vertex,
            previous,
        ) == hit.vertex_indices:
            return True
    return False


def editable_surfaces(context):
    meshes = []
    for obj in context.objects_in_mode:
        if obj.type != "MESH" or not obj.visible_get(
            view_layer=context.view_layer, viewport=context.space_data
        ):
            continue
        geometry = edit_geometry(context, obj)
        if geometry is not None:
            world = obj.matrix_world
            meshes.append((obj, geometry, world, world.inverted_safe()))
    return meshes


def pick_element(context, xy, *, merge_source=None):
    meshes = editable_surfaces(context)
    pixel = np.asarray(xy)
    scale = context.preferences.system.ui_scale
    prefs = context.preferences.addons[ADDON_ID].preferences
    vertex_radius = prefs.ps_vertex_pick_radius * scale
    edge_radius = prefs.ps_edge_pick_radius * scale
    shading = context.space_data.shading
    xray = (
        shading.show_xray_wireframe
        if shading.type == "WIREFRAME"
        else shading.show_xray
    )
    vertices, edges = [], []
    external_occluders = not xray and has_external_occluders(context)

    for obj, geom, world, _ in meshes:
        points, visible, starts, ends, valid_edges, w, lower, upper = geom.project(
            context, world
        )
        near = (
            visible
            & geom.visible_vertices
            & (np.abs(points - pixel) <= vertex_radius).all(axis=1)
        )
        if merge_source is not None:
            if obj != merge_source[0]:
                continue
            near[merge_source[1]] = False
        for index in np.flatnonzero(near):
            distance = np.linalg.norm(points[index] - pixel)
            if distance <= vertex_radius:
                point = world @ Vector(geom.vertices[index])
                vertices.append(
                    (
                        distance,
                        points[index],
                        point,
                        MeshHit(
                            obj,
                            "VERT",
                            int(index),
                            (point,),
                            (int(index),),
                            geom.on_cage,
                        ),
                    )
                )

        if merge_source is not None:
            continue
        near = (
            valid_edges
            & (lower[0] <= pixel[0] + edge_radius)
            & (upper[0] >= pixel[0] - edge_radius)
            & (lower[1] <= pixel[1] + edge_radius)
            & (upper[1] >= pixel[1] - edge_radius)
        )
        for row in np.flatnonzero(near):
            delta = ends[row] - starts[row]
            length_sq = delta @ delta
            if length_sq == 0:
                continue
            fraction = max(0.0, min(1.0, ((pixel - starts[row]) @ delta) / length_sq))
            screen = starts[row] + fraction * delta
            distance = np.linalg.norm(screen - pixel)
            if distance <= edge_radius:
                first, second = map(int, geom.edges[row])
                a, b = (
                    world @ Vector(geom.vertices[index]) for index in (first, second)
                )
                weight = fraction * w[first]
                point = a.lerp(b, weight / ((1 - fraction) * w[second] + weight))
                edges.append(
                    (
                        distance,
                        screen,
                        point,
                        MeshHit(
                            obj,
                            "EDGE",
                            int(geom.edge_indices[row]),
                            (a, b),
                            (first, second),
                            geom.on_cage,
                        ),
                    )
                )

    edge = None
    for candidates in (vertices, edges):
        for distance, screen, point, hit in sorted(
            candidates, key=lambda item: item[0]
        ):
            if xray:
                if hit.kind == "VERT":
                    return hit
                edge = distance, screen, hit
                break
            origin, direction, front = surface_at(context, screen, meshes)
            tolerance = max(
                1e-4, (point - context.region_data.view_location).length * 1e-5
            )
            depth = (point - origin).dot(direction)
            if (
                # At a projected edge or vertex, the mesh's own incident face can
                # round to a slightly nearer ray depth, especially in orthographic view.
                front is None
                or depth <= front[0] + tolerance
                or surface_touches_hit(front, hit)
            ) and (
                not external_occluders
                or not blocked_by_object(context, origin, direction, depth)
            ):
                if hit.kind == "VERT":
                    return hit
                edge = distance, screen, hit
                break

    if merge_source is not None:
        return None
    origin, direction, front = surface_at(context, xy, meshes)
    if front:
        depth, obj, geom, world, face = front
        if not external_occluders or not blocked_by_object(
            context, origin, direction, depth
        ):
            index, vertices = geom.face_data(face)
            if edge:
                distance, screen, hit = edge
                if not surface_touches_hit(front, hit):
                    return hit
                points, visible, *_ = geom.project(context, world)
                face_indices = list(vertices)
                first, second = hit.vertex_indices
                if not visible[face_indices].all() or within_face_margin(
                    pixel,
                    points[first],
                    points[second],
                    screen,
                    distance,
                    points[face_indices],
                ):
                    return hit
            return MeshHit(
                obj,
                "FACE",
                index,
                tuple(world @ Vector(geom.vertices[i]) for i in vertices),
                vertices,
                geom.on_cage,
            )
    return edge[2] if edge else None


def live_hit_points(context, hit):
    mesh = bmesh.from_edit_mesh(hit.obj.data)
    if max(hit.vertex_indices) >= len(mesh.verts):
        return ()
    world = hit.obj.matrix_world
    if hit.on_cage:
        positions = cage_vertices(context, hit.obj, mesh)
        if positions is None:
            return ()
        return tuple(world @ Vector(positions[index]) for index in hit.vertex_indices)

    mesh.verts.ensure_lookup_table()
    return tuple(world @ mesh.verts[index].co for index in hit.vertex_indices)


def draw_drag_highlight():
    context = bpy.context
    if context.mode != "EDIT_MESH" or not context.region_data:
        return
    if not context.space_data.overlay.show_overlays:
        return
    highlight = drag_feedback.drag_highlight(context.window)
    if not highlight or highlight.region != context.region.as_pointer():
        return
    hit = highlight.hit
    if hit is None or hit.obj not in context.objects_in_mode:
        return
    tool = context.workspace.tools.from_space_view3d_mode("EDIT_MESH")
    addon = context.preferences.addons.get(ADDON_ID)
    if (
        addon
        and addon.preferences.ps_show_hover_highlight
        and tool
        and tool.idname == "power_select.select"
    ):
        points = live_hit_points(context, hit)
        if points:
            draw_element(
                context, hit.kind, points, tuple(addon.preferences.ps_hover_color)
            )


def draw_hover(context, xy, color):
    if drag_feedback.drag_highlight(context.window) or drag_feedback.transform_active(
        context.window
    ):
        return
    region = context.region
    local = (xy[0] - region.x, xy[1] - region.y)
    hit = pick_element(context, local)
    if hit is not None:
        draw_element(context, hit.kind, hit.points, color, (region.x, region.y))
        if hit.kind == "EDGE":
            # Import here because edge_insert also uses MeshHit.
            from . import edge_insert

            target = edge_insert.from_hit(context, hit, local)
            if target is not None:
                draw_element(
                    context, "INSERT", (target.position,), (0.05, 0.39, 1.0),
                    (region.x, region.y),
                )


def draw_element(context, kind, world_points, color, offset=(0, 0)):
    region = context.region
    points = [
        location_3d_to_region_2d(region, context.region_data, point)
        for point in world_points
    ]
    if any(point is None for point in points):
        return
    drag_feedback.draw_element(
        context, kind, [point + Vector(offset) for point in points], color
    )
