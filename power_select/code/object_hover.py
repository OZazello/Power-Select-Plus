"""Read-only object hover tests, without running Blender's selection operator."""

from math import cos, sin, tau

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

geometry_cache = {}
candidate_cache = {}
instance_cache = {}


@persistent
def clear(*args):
    geometry_cache.clear()
    candidate_cache.clear()
    instance_cache.clear()


def selectable(context, obj):
    return not obj.hide_select and obj.visible_get(
        view_layer=context.view_layer, viewport=context.space_data
    )


def selectable_hit(context, obj, matrix, depsgraph):
    source_selectable = selectable(context, obj)
    if source_selectable and obj.matrix_world == matrix:
        return obj
    key = (
        context.area.as_pointer(),
        obj.as_pointer(),
        tuple(tuple(row) for row in matrix),
    )
    if key not in instance_cache:
        instance_cache[key] = next(
            (
                instance.parent.original
                for instance in depsgraph.object_instances
                if instance.is_instance
                and instance.object.original == obj
                and instance.matrix_world == matrix
                and instance.parent
                and selectable(context, instance.parent.original)
            ),
            None,
        )
    return instance_cache[key] or (obj if source_selectable else None)


def display_geometry(context, obj, depsgraph):
    """Cache wire geometry for objects that cannot be hit by a surface ray."""
    key = obj.as_pointer()
    if key in geometry_cache:
        return geometry_cache[key]
    vertices, edges = [], []
    if obj.type == "CAMERA":
        frame = obj.data.view_frame(scene=context.scene)
        scale = obj.data.display_size / max(abs(point.z) for point in frame)
        vertices = [(0, 0, 0), *(tuple(point * scale) for point in frame)]
        edges = [(0, i) for i in range(1, 5)] + [(i, i % 4 + 1) for i in range(1, 5)]
    elif obj.type in {"EMPTY", "LIGHT"}:
        size = obj.empty_display_size if obj.type == "EMPTY" else 0.25
        vertices = [(0, 0, 0)]
        if obj.type == "EMPTY" and obj.empty_display_type == "CUBE":
            vertices = [
                (x * size, y * size, z * size)
                for x in (-1, 1)
                for y in (-1, 1)
                for z in (-1, 1)
            ]
            edges = [
                (i, i ^ bit) for i in range(8) for bit in (1, 2, 4) if i < (i ^ bit)
            ]
        elif obj.type == "EMPTY" and obj.empty_display_type in {"CIRCLE", "SPHERE"}:
            for axis in range(3 if obj.empty_display_type == "SPHERE" else 1):
                start = len(vertices)
                for i in range(32):
                    point = [cos(i * tau / 32) * size, sin(i * tau / 32) * size, 0]
                    vertices.append(point[axis:] + point[:axis])
                edges.extend((start + i, start + (i + 1) % 32) for i in range(32))
        else:
            for axis in range(3):
                point = [0, 0, 0]
                point[axis] = size
                vertices.extend([point, tuple(-value for value in point)])
                edges.append((len(vertices) - 2, len(vertices) - 1))
    elif obj.type == "ARMATURE":
        for bone in obj.pose.bones:
            if not bone.bone.hide:
                start = len(vertices)
                vertices.extend((tuple(bone.head), tuple(bone.tail)))
                edges.append((start, start + 1))
    elif obj.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            if mesh:
                vertices = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
                mesh.vertices.foreach_get("co", vertices)
                vertices = vertices.reshape(-1, 3)
                edges = np.empty(len(mesh.edges) * 2, dtype=np.int32)
                mesh.edges.foreach_get("vertices", edges)
                edges = edges.reshape(-1, 2)
        finally:
            evaluated.to_mesh_clear()
    if len(vertices) == 0:
        vertices = [(0, 0, 0)]
    geometry = WireGeometry(vertices, edges)
    geometry_cache[key] = geometry
    return geometry


class WireGeometry:
    def __init__(self, vertices, edges):
        self.vertices = np.asarray(vertices, dtype=np.float32).reshape(-1, 3)
        self.edges = np.asarray(edges, dtype=np.int32).reshape(-1, 2)
        self.projection = None

    def covers(self, context, obj, position):
        region = context.region
        matrix = context.region_data.perspective_matrix @ obj.matrix_world
        key = (tuple(tuple(row) for row in matrix), region.width, region.height)
        if self.projection is None or self.projection[0] != key:
            matrix = np.asarray(matrix)
            clip = self.vertices @ matrix[:, :3].T + matrix[:, 3]
            visible = (clip[:, 3] > 0) & (np.abs(clip[:, 2]) <= clip[:, 3])
            points = (clip[:, :2] / np.where(visible, clip[:, 3], 1)[:, None] + 1) * (
                np.asarray((region.width, region.height)) * 0.5
            )
            edges = self.edges[visible[self.edges].all(axis=1)]
            self.projection = key, points[visible], points[edges]
        _, points, edges = self.projection
        tolerance = 6 * context.preferences.system.ui_scale
        pixel = np.asarray(position)
        if len(points) and np.any(
            np.sum((points - pixel) ** 2, axis=1) <= tolerance**2
        ):
            return True
        if not len(edges):
            return False
        starts, ends = edges.transpose(1, 0, 2)
        directions = ends - starts
        lengths = np.sum(directions * directions, axis=1)
        factors = np.divide(
            np.sum((pixel - starts) * directions, axis=1),
            lengths,
            out=np.zeros_like(lengths),
            where=lengths > 0,
        )
        nearest = starts + np.clip(factors, 0, 1)[:, None] * directions
        return bool(np.any(np.sum((nearest - pixel) ** 2, axis=1) <= tolerance**2))


def pick_object(context, position, depsgraph=None):
    view, region = context.region_data, context.region
    if view is None:
        return None
    if depsgraph is None:
        depsgraph = context.evaluated_depsgraph_get()
    direction = region_2d_to_vector_3d(region, view, position)
    origin = region_2d_to_origin_3d(
        region, view, position, clamp=context.space_data.clip_end
    )
    distance = context.space_data.clip_end * 2
    while distance > 0:
        hit, location, _, _, obj, matrix = context.scene.ray_cast(
            depsgraph, origin, direction, distance=distance
        )
        if not hit:
            break
        target = selectable_hit(context, obj, matrix, depsgraph)
        if target is not None:
            return target
        epsilon = max(
            1e-4, float(np.spacing(np.float32(max(abs(v) for v in location)))) * 2
        )
        step = (location - origin).length + epsilon
        origin += direction * step
        distance -= step
    key = (
        context.scene.as_pointer(),
        context.view_layer.as_pointer(),
        len(context.view_layer.objects),
    )
    if key not in candidate_cache:
        candidate_cache[key] = tuple(
            obj
            for obj in context.view_layer.objects
            if obj.type != "MESH" or not obj.data.polygons
        )
    return next(
        (
            obj
            for obj in candidate_cache[key]
            if selectable(context, obj)
            and display_geometry(context, obj, depsgraph).covers(context, obj, position)
        ),
        None,
    )


def over_object(context, position):
    return pick_object(context, position) is not None


def register():
    bpy.app.handlers.depsgraph_update_post.append(clear)
    bpy.app.handlers.load_pre.append(clear)


def unregister():
    for handlers in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_pre):
        if clear in handlers:
            handlers.remove(clear)
    clear()
