from ..preferences import ADDON_ID
from math import cos, sin, tau
from typing import NamedTuple

import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

from .outline_geometry import inset_contour


class DragHighlight(NamedTuple):
    region: int
    operator: int
    hit: object | None


drag_highlights = {}


def clear():
    drag_highlights.clear()


def drag_highlight(window):
    key = window.as_pointer()
    highlight = drag_highlights.get(key)
    if highlight and not any(
        operator.as_pointer() == highlight.operator
        for operator in window.modal_operators
    ):
        del drag_highlights[key]
        return None
    return highlight


def transform_active(window):
    return any(
        operator.bl_idname.startswith("TRANSFORM_OT_")
        for operator in window.modal_operators
    )


def lock_drag_highlight(context, operator_pointer, hit):
    drag_highlights[context.window.as_pointer()] = DragHighlight(
        context.region.as_pointer(), operator_pointer, hit
    )
    context.area.tag_redraw()


def invoke_drag(context, hit, operator, *, on_start=None, **properties):
    before = {item.as_pointer() for item in context.window.modal_operators}
    result = operator("INVOKE_DEFAULT", **properties)
    if "RUNNING_MODAL" in result:
        for item in context.window.modal_operators:
            pointer = item.as_pointer()
            if pointer not in before:
                lock_drag_highlight(context, pointer, hit)
                if on_start:
                    on_start(pointer)
                break
    return result


def draw_outline(context, kind, points, color, scale):
    theme = context.preferences.themes[0]
    editor_theme = (
        theme.image_editor if context.area.type == "IMAGE_EDITOR" else theme.view_3d
    )
    line_width = max(1.0, 1.25 * scale)
    if kind == "VERT":
        radius = max(6, 0.75 * editor_theme.vertex_size + 2.5) * scale
        circle = [
            points[0] + Vector((cos(i * tau / 32), sin(i * tau / 32))) * radius
            for i in range(32)
        ]
        primitive, vertices = "LINE_STRIP", [*circle, circle[0]]
    elif kind == "EDGE":
        start, end = points
        direction = end - start
        if direction.length_squared <= 1e-8:
            return
        edge_width = getattr(editor_theme, "edge_width", 1.5)
        inset = max(3, edge_width / 2 + 2) * scale
        normal = Vector((-direction.y, direction.x)).normalized() * inset
        primitive = "LINES"
        vertices = (start + normal, end + normal, start - normal, end - normal)
    else:
        edge_width = getattr(editor_theme, "edge_width", 1.5)
        outline = inset_contour(points, max(4, edge_width / 2 + 2) * scale)
        if outline is None:
            return
        inner, distance = outline
        primitive, vertices = "LINE_STRIP", [*inner, inner[0]]
        line_width = min(line_width, 2 * distance - 1)

    shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    shader.bind()
    shader.uniform_float("color", (*color, 1.0))
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", line_width)
    batch_for_shader(shader, primitive, {"pos": vertices}).draw(shader)


def draw_element(context, kind, points, color):
    scale = context.preferences.system.ui_scale
    old_blend = gpu.state.blend_get()
    gpu.state.blend_set("ALPHA")
    try:
        if (
            kind in {"VERT", "EDGE", "FACE"}
            and context.preferences.addons[ADDON_ID].preferences.ps_outline_highlight
        ):
            draw_outline(context, kind, points, color, scale)
            return
        if kind == "HANDLE":
            center = points[0]
            triangle = [
                center + Vector((x, y)) * scale
                for x, y in ((0, 6), (-5.2, -3), (5.2, -3))
            ]
            shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            shader.bind()
            shader.uniform_float("color", (*color, 1.0))
            batch_for_shader(shader, "TRIS", {"pos": triangle}).draw(shader)
            return
        if kind in {"VERT", "INSERT"}:
            shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            shader.bind()
            layers = [(5, color)]
            if kind == "INSERT":
                layers.insert(0, (6.5, (0.02, 0.06, 0.15)))
            for radius, rgb in layers:
                rim = [
                    points[0] + Vector((cos(i * tau / 20), sin(i * tau / 20))) * radius * scale
                    for i in range(20)
                ]
                shader.uniform_float("color", (*rgb, 1.0))
                batch_for_shader(
                    shader, "TRI_FAN", {"pos": [points[0], *rim, rim[0]]}
                ).draw(shader)
            return
        if kind == "FACE":
            triangles = tessellate_polygon([[point.to_3d() for point in points]])
            if triangles:
                shader = gpu.shader.from_builtin("UNIFORM_COLOR")
                shader.bind()
                shader.uniform_float("color", (*color, 0.24))
                batch_for_shader(
                    shader,
                    "TRIS",
                    {"pos": [points[i] for tri in triangles for i in tri]},
                ).draw(shader)
            points.append(points[0])
        shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
        shader.bind()
        shader.uniform_float("color", (*color, 1.0))
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        shader.uniform_float("lineWidth", 2.5 * scale)
        batch_for_shader(shader, "LINE_STRIP", {"pos": points}).draw(shader)
    finally:
        gpu.state.blend_set(old_blend)
