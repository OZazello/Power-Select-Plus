"""Batch a synced UV brush stroke into a single edit mesh update."""

from math import ceil, hypot
from time import monotonic

import bmesh
import bpy
import gpu
import numpy as np
from bpy.app.handlers import persistent
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

from . import uv_hover

PREVIEW_INTERVAL = 0.05
previews = {}
draw_handler = None


def samples(points, radius):
    result = [points[0]]
    for (x, y), (end_x, end_y) in zip(points, points[1:]):
        dx, dy = end_x - x, end_y - y
        steps = max(1, ceil(hypot(dx, dy) / (radius / 3)))
        result.extend(
            (x + dx * i / steps, y + dy * i / steps) for i in range(1, steps + 1)
        )
    return np.asarray(result)


def brush_hits(start, end, points, radius):
    lower = points.min(axis=0) - radius
    upper = points.max(axis=0) + radius
    bounds = start if end is None else np.minimum(start, end)
    limits = start if end is None else np.maximum(start, end)
    candidates = np.flatnonzero(((bounds <= upper) & (limits >= lower)).all(axis=1))
    start = start[candidates]
    if end is not None:
        delta = end[candidates] - start
        length_squared = np.einsum("ij,ij->i", delta, delta)
    hits = np.zeros(len(candidates), dtype=bool)
    for point in points:
        difference = point - start
        if end is not None:
            projection = np.einsum("ij,ij->i", difference, delta)
            fraction = np.divide(
                projection,
                length_squared,
                out=np.zeros_like(projection),
                where=length_squared > 0,
            )
            difference -= delta * np.clip(fraction, 0, 1)[:, None]
        hits |= np.einsum("ij,ij->i", difference, difference) <= radius**2
    return candidates[hits]


def selection_kind(tools):
    vertices, edges, _ = tools.mesh_select_mode
    return "VERT" if vertices else "EDGE" if edges else "FACE"


class ProjectedUVs:
    def __init__(self, obj, geometry, kind, origin, scale):
        self.obj = obj
        self.geometry = geometry
        self.pixels = (geometry.starts - origin) * scale
        self.ends = (geometry.ends - origin) * scale if kind == "EDGE" else None
        if kind == "FACE":
            offsets = geometry.offsets
            self.centers = (
                np.add.reduceat(self.pixels, offsets[:-1], axis=0)
                / np.diff(offsets)[:, None]
            )
            self.visible = geometry.visible
        else:
            self.centers = self.pixels
            self.visible = geometry.visible[geometry.faces]
        self.marked = np.zeros(len(self.centers), dtype=bool)
        self.previewed = np.zeros(len(self.centers), dtype=bool)
        self.preview_pieces = []

    def mark(self, indices):
        indices = indices[self.visible[indices] & ~self.marked[indices]]
        self.marked[indices] = True
        return bool(len(indices))

    def elements(self, mesh, kind):
        mesh.faces.ensure_lookup_table()
        geometry = self.geometry
        indices = np.flatnonzero(self.marked)
        if kind == "FACE":
            return [i for i in map(int, indices) if not mesh.faces[i].hide]
        return [
            (int(geometry.faces[i]), int(geometry.corners[i]))
            for i in indices
            if not mesh.faces[int(geometry.faces[i])].hide
        ]

    def preview_vertices(self, kind):
        indices = np.flatnonzero(self.marked & ~self.previewed)
        self.previewed[indices] = True
        if len(indices):
            self.preview_pieces.append(self.new_preview_vertices(kind, indices))
        return (
            np.concatenate(self.preview_pieces)
            if self.preview_pieces
            else np.empty((0, 2))
        )

    def new_preview_vertices(self, kind, indices):
        if kind == "VERT":
            square = ((-2, -2), (2, -2), (2, 2), (-2, -2), (2, 2), (-2, 2))
            return (self.pixels[indices, None] + square).reshape(-1, 2)
        if kind == "EDGE":
            return np.stack((self.pixels[indices], self.ends[indices]), axis=1).reshape(
                -1, 2
            )
        offsets = self.geometry.offsets
        triangles = offsets[indices + 1] - offsets[indices] == 3
        pieces = [
            self.pixels[(offsets[indices[triangles], None] + np.arange(3)).ravel()]
        ]
        for index in indices[~triangles]:
            polygon = [
                Vector((*p, 0))
                for p in self.pixels[offsets[index] : offsets[index + 1]]
            ]
            pieces.append(
                np.asarray(
                    [
                        tuple(polygon[i].xy)
                        for triangle in tessellate_polygon([polygon])
                        for i in triangle
                    ]
                ).reshape(-1, 2)
            )
        return np.concatenate(pieces)


class SyncedUVStroke:
    def __init__(self, context, position, hit, mode, radius):
        self.points = [position]
        self.mode = mode
        self.radius = radius
        self.kind = selection_kind(context.tool_settings)
        self.processed = 0
        self.next_update = 0.0
        self.batch = None
        self.shader = None
        self.dirty = False
        self.projections = []
        self.window_key = context.window.as_pointer()
        self.region_key = context.region.as_pointer()
        self.timer = None

        region = context.region
        view = region.view2d
        origin = np.asarray(view.region_to_view(0, 0))
        extent = np.asarray(view.region_to_view(region.width, region.height)) - origin
        self.bounds = region.width, region.height
        if not np.all(extent):
            return
        scale = np.asarray(self.bounds) / extent
        for obj in context.objects_in_mode_unique_data:
            if obj.type != "MESH":
                continue
            key = obj.data.as_pointer()
            geometry = uv_hover.geometry_cache.get(key) or uv_hover.preview_cache.get(
                key
            )
            if geometry is None:
                continue
            projected = ProjectedUVs(obj, geometry, self.kind, origin, scale)
            if self.kind == "FACE" and obj == hit.obj and hit.kind == "FACE":
                self.dirty |= projected.mark(np.asarray([hit.face]))
            self.projections.append(projected)
        previews[self.window_key] = self
        self.timer = context.window_manager.event_timer_add(
            PREVIEW_INTERVAL, window=context.window
        )

    def add(self, position):
        if position != self.points[-1]:
            self.points.append(position)

    def update(self, *, force=False):
        if self.processed == len(self.points):
            return
        now = monotonic()
        if not force and now < self.next_update:
            return
        self.next_update = now + PREVIEW_INTERVAL
        points = samples(self.points[max(0, self.processed - 1) :], self.radius)
        self.processed = len(self.points)
        points = points[((points >= 0) & (points < self.bounds)).all(axis=1)]
        if not len(points):
            return
        for projected in self.projections:
            selected = brush_hits(
                projected.centers, projected.ends, points, self.radius
            )
            self.dirty |= projected.mark(selected)

    def close(self, manager):
        if previews.get(self.window_key) is self:
            del previews[self.window_key]
        if self.timer is not None:
            manager.event_timer_remove(self.timer)
            self.timer = None

    def apply(self, context):
        self.update(force=True)
        tools = context.tool_settings
        kind = self.kind
        pending = []
        for projected in self.projections:
            mesh = bmesh.from_edit_mesh(projected.obj.data)
            if len(mesh.faces) + 1 != len(projected.geometry.offsets):
                continue
            data = projected.elements(mesh, kind)
            if data:
                pending.append((projected.obj, data))
        if not self.projections:
            return
        if self.mode == "SET":
            bpy.ops.uv.select_all("EXEC_DEFAULT", False, action="DESELECT")

        for obj, data in pending:
            mesh = bmesh.from_edit_mesh(obj.data)
            mesh.faces.ensure_lookup_table()
            if not mesh.uv_select_sync_valid:
                mesh.uv_select_sync_from_mesh()
            if kind == "FACE":
                selection = {"faces": [mesh.faces[index] for index in data]}
            else:
                loops = [mesh.faces[index].loops[corner] for index, corner in data]
                selection = {"loop_verts" if kind == "VERT" else "loop_edges": loops}
            mesh.uv_select_foreach_set(
                self.mode != "SUB",
                sticky_select_mode=tools.uv_sticky_select_mode,
                **selection,
            )
            mesh.uv_select_flush_mode(flush_down=True)
            mesh.uv_select_sync_to_mesh()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

    def draw(self):
        if self.dirty:
            vertices = np.concatenate(
                [item.preview_vertices(self.kind) for item in self.projections]
            )
            self.dirty = False
            if len(vertices):
                # Blender copies NumPy buffers directly into float32 vertex
                # attributes. Convert projected float64 coordinates explicitly.
                vertices = np.ascontiguousarray(vertices, dtype=np.float32)
                shader_name = (
                    "POLYLINE_UNIFORM_COLOR" if self.kind == "EDGE" else "UNIFORM_COLOR"
                )
                self.shader = gpu.shader.from_builtin(shader_name)
                primitive = "LINES" if self.kind == "EDGE" else "TRIS"
                self.batch = batch_for_shader(self.shader, primitive, {"pos": vertices})
        if self.batch is None:
            return
        opacity = 0.45 if self.kind == "FACE" else 0.85
        color = (
            (0.9, 0.18, 0.12, opacity)
            if self.mode == "SUB"
            else (1.0, 0.48, 0.08, opacity)
        )
        blend = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            self.shader.bind()
            self.shader.uniform_float("color", color)
            if self.kind == "EDGE":
                self.shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
                self.shader.uniform_float("lineWidth", 2.5)
            self.batch.draw(self.shader)
        finally:
            gpu.state.blend_set(blend)


def draw_preview():
    context = bpy.context
    stroke = previews.get(context.window.as_pointer()) if context.window else None
    if stroke and context.region and context.region.as_pointer() == stroke.region_key:
        stroke.draw()


@persistent
def reset_previews(*args):
    for stroke in tuple(previews.values()):
        stroke.close(bpy.context.window_manager)


def register():
    global draw_handler
    bpy.app.handlers.load_pre.append(reset_previews)
    if not bpy.app.background:
        draw_handler = bpy.types.SpaceImageEditor.draw_handler_add(
            draw_preview, (), "WINDOW", "POST_PIXEL"
        )


def unregister():
    global draw_handler
    reset_previews()
    if draw_handler is not None:
        bpy.types.SpaceImageEditor.draw_handler_remove(draw_handler, "WINDOW")
        draw_handler = None
    if reset_previews in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset_previews)
