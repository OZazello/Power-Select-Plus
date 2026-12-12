"""Compact Power Select controls and their per-viewport settings drawer."""

from math import cos, pi, sin
from typing import NamedTuple

import blf
import bpy
import gpu
from bpy.app.handlers import persistent
from bpy.props import EnumProperty
from bpy.types import Operator
from gpu_extras.batch import batch_for_shader

from . import keymap_help

TOOL_ID = "power_select.select"
BUTTON_SIZE = 26
PADDING = 4
GAP = 3
PANEL = (0.085, 0.087, 0.095, 0.96)
BORDER = (0.30, 0.31, 0.33, 1.0)
TEXT = (0.76, 0.78, 0.80, 1.0)
DIM = (0.38, 0.40, 0.43, 1.0)
CYAN = (0.20, 0.77, 0.91, 1.0)
BLUE = (0.25, 0.62, 0.95, 1.0)
EDIT_FIELDS = {
    "ps_hover_color": "Highlight color",
    "ps_vertex_pick_radius": "Vertex pick distance",
    "ps_edge_pick_radius": "Edge pick distance",
}
BOOLEAN_FIELDS = {
    "ps_outline_highlight": "Outline highlights",
    "ps_show_keymap_help": "Shortcut reference (F1)",
    "ps_toggle_editmode": "Double-click to edit",
    "ps_auto_enable_cage_edit": "Enable modifier cage on entry",
    "ps_disable_face_highlight": "Hide face fill in material view",
}
settings_regions = set()
draw_handlers = []


class Rectangle(NamedTuple):
    x: float
    y: float
    width: float
    height: float

    def contains(self, x, y):
        return (
            self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.height
        )

    def inset(self, distance):
        return Rectangle(
            self.x + distance,
            self.y + distance,
            self.width - 2 * distance,
            self.height - 2 * distance,
        )

    def offset(self, x, y):
        return Rectangle(self.x + x, self.y + y, self.width, self.height)


class Control(NamedTuple):
    action: str
    label: str
    active: bool = False


class BarLayout(NamedTuple):
    panel: Rectangle
    controls: tuple
    scale: float
    drawer: Rectangle | None
    fields: tuple

    def control_at(self, x, y):
        return next(
            ((button, rect) for button, rect in self.controls if rect.contains(x, y)),
            None,
        )


def layout_for(context):
    area, region = context.area, context.region
    if not area or not region or region.type != "WINDOW":
        return None
    addon = context.preferences.addons.get("power_select")
    if not addon:
        return None
    if area.type == "VIEW_3D":
        tool = context.workspace.tools.from_space_view3d_mode(context.mode)
    elif area.type == "IMAGE_EDITOR" and context.space_data.show_uvedit:
        tool = context.workspace.tools.from_space_image_mode("UV")
    else:
        return None
    if not tool or tool.idname != TOOL_ID or region.width < 100 or region.height < 80:
        return None
    prefs = addon.preferences
    buttons = [Control("settings", "Settings", region.as_pointer() in settings_regions)]
    if not (area.type == "VIEW_3D" and context.mode == "OBJECT"):
        buttons.append(
            Control("highlight", "Highlight", not prefs.ps_show_hover_highlight)
        )
    buttons.append(
        Control(
            "shift",
            "Shift subtract" if prefs.ps_invert_shift else "Shift add",
            prefs.ps_invert_shift,
        )
    )
    if area.type == "VIEW_3D" and context.mode in {"EDIT_MESH", "EDIT_CURVE"}:
        settings = context.window_manager.power_select
        buttons.append(
            Control(
                "insert_vertex",
                "Insert Point on Curve"
                if context.mode == "EDIT_CURVE"
                else "Insert Vertex on Edge",
                settings.insert_edge_vertex,
            )
        )
    width = BUTTON_SIZE * len(buttons) + GAP * (len(buttons) - 1) + PADDING * 2
    scale = min(context.preferences.system.ui_scale, (region.width - 16) / width)
    panel = Rectangle(
        (region.width - width * scale) / 2,
        18 * scale,
        width * scale,
        (BUTTON_SIZE + 2 * PADDING) * scale,
    )
    controls = tuple(
        (
            button,
            Rectangle(
                panel.x + (PADDING + i * (BUTTON_SIZE + GAP)) * scale,
                panel.y + PADDING * scale,
                BUTTON_SIZE * scale,
                BUTTON_SIZE * scale,
            ),
        )
        for i, button in enumerate(buttons)
    )
    drawer, fields = None, []
    if buttons[0].active:
        rows = (*EDIT_FIELDS, *BOOLEAN_FIELDS)
        row_height = 24 * scale
        width = min(274 * scale, region.width - 16)
        height = (len(rows) * 24 + 10) * scale
        drawer = Rectangle(
            (region.width - width) / 2,
            panel.y + panel.height + 6 * scale,
            width,
            height,
        )
        for i, name in enumerate(rows):
            rect = Rectangle(
                drawer.x + 5 * scale,
                drawer.y + height - (i + 1) * row_height - 5 * scale,
                width - 10 * scale,
                row_height,
            )
            fields.append((name, rect))
    return BarLayout(panel, controls, scale, drawer, tuple(fields))


def rounded_shape(shader, rect, radius, color):
    corners = (
        (rect.x + rect.width - radius, rect.y + radius, -pi / 2),
        (rect.x + rect.width - radius, rect.y + rect.height - radius, 0),
        (rect.x + radius, rect.y + rect.height - radius, pi / 2),
        (rect.x + radius, rect.y + radius, pi),
    )
    outline = [
        (
            x + cos(angle + segment * pi / 10) * radius,
            y + sin(angle + segment * pi / 10) * radius,
        )
        for x, y, angle in corners
        for segment in range(6)
    ]
    center = (rect.x + rect.width / 2, rect.y + rect.height / 2)
    shader.uniform_float("color", color)
    batch_for_shader(shader, "TRI_FAN", {"pos": [center, *outline, outline[0]]}).draw(
        shader
    )


def stroke(points, color, width=1.0, closed=False):
    shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    shader.bind()
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", width)
    shader.uniform_float("color", color)
    path = [*points, points[0]] if closed else points
    batch_for_shader(shader, "LINE_STRIP", {"pos": path}).draw(shader)


def fill_triangle(points, color):
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shader.bind()
    shader.uniform_float("color", color)
    batch_for_shader(shader, "TRIS", {"pos": points}).draw(shader)


def draw_icon(action, rect, pressed, scale):
    def point(x, y):
        return rect.x + x * rect.width, rect.y + y * rect.height

    line_width = max(1.0, 1.05 * scale)
    if action == "settings":
        teeth = []
        for i in range(64):
            angle = i * 2 * pi / 64
            radius = 0.32 if i % 8 in (2, 3, 4, 5) else 0.25
            teeth.append(point(0.5 + cos(angle) * radius, 0.5 + sin(angle) * radius))
        stroke(teeth, TEXT, line_width, closed=True)
        circle = [
            point(0.5 + cos(i * pi / 16) * 0.105, 0.5 + sin(i * pi / 16) * 0.105)
            for i in range(32)
        ]
        stroke(circle, TEXT, line_width, closed=True)
    elif action == "highlight":
        a, b, c = point(0.16, 0.17), point(0.84, 0.17), point(0.5, 0.82)
        ab, bc, ca = point(0.5, 0.17), point(0.67, 0.495), point(0.33, 0.495)
        fill_triangle(
            [ab, bc, ca], (0.31, 0.32, 0.34, 1) if pressed else (0.16, 0.51, 0.60, 1)
        )
        stroke([a, b, c], TEXT, line_width, closed=True)
        stroke([ab, bc, ca], TEXT if pressed else CYAN, line_width, closed=True)
    elif action == "insert_vertex":
        border = [
            point(x, y)
            for x, y in ((0.20, 0.20), (0.80, 0.20), (0.80, 0.80), (0.20, 0.80))
        ]
        stroke(border, TEXT, line_width, closed=True)
        size = rect.width * 0.22
        x, y = point(0.5, 0.5)
        dot = Rectangle(x - size / 2, y - size / 2, size, size)
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.bind()
        rounded_shape(shader, dot, size / 2, CYAN if pressed else TEXT)
    else:
        plus = DIM if pressed else BLUE
        minus = BLUE if pressed else DIM
        stroke([point(0.23, 0.73), point(0.41, 0.73)], plus, line_width * 1.4)
        stroke([point(0.32, 0.64), point(0.32, 0.82)], plus, line_width * 1.4)
        stroke([point(0.60, 0.73), point(0.78, 0.73)], minus, line_width * 1.4)
        stroke(
            [
                point(0.31, 0.15),
                point(0.69, 0.15),
                point(0.69, 0.49),
                point(0.31, 0.49),
            ],
            TEXT,
            line_width,
            closed=True,
        )
        stroke(
            [
                point(0.46, 0.21),
                point(0.54, 0.21),
                point(0.54, 0.32),
                point(0.61, 0.32),
                point(0.5, 0.43),
                point(0.39, 0.32),
                point(0.46, 0.32),
            ],
            TEXT,
            line_width,
            closed=True,
        )


def draw_button(control, rect, scale, hovered=False):
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shader.bind()
    pressed = control.active
    edge = (0.11, 0.12, 0.13, 1) if pressed else (0.39, 0.40, 0.42, 1)
    rounded_shape(shader, rect, 5 * scale, edge)
    rect_inner = rect.inset(scale)
    rounded_shape(
        shader,
        rect_inner,
        4 * scale,
        (0.09, 0.095, 0.10, 1) if pressed else (0.19, 0.20, 0.215, 1),
    )
    # A dark top inset and a light lower edge distinguish the latched state.
    if pressed:
        rounded_shape(
            shader, rect_inner.inset(scale), 3 * scale, (0.115, 0.12, 0.13, 1)
        )
    if hovered:
        rounded_shape(
            shader,
            rect_inner.inset(scale),
            3 * scale,
            (0.17, 0.18, 0.20, 1) if pressed else (0.24, 0.25, 0.27, 1),
        )
    draw_icon(
        control.action, rect.offset(0, -0.5 * scale if pressed else 0), pressed, scale
    )


def text(label, x, y, size, color=TEXT):
    blf.size(0, size)
    blf.color(0, *color)
    blf.position(0, x, y, 0)
    blf.draw(0, label)


def draw_mini_button(control, x, y, size):
    draw_button(control, Rectangle(x, y, size, size), size / BUTTON_SIZE)


def draw_bar():
    context = bpy.context
    layout = layout_for(context)
    if layout is None:
        return
    old_blend = gpu.state.blend_get()
    gpu.state.blend_set("ALPHA")
    try:
        keymap_help.draw(context, layout, draw_mini_button)
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.bind()
        rounded_shape(shader, layout.panel, 7 * layout.scale, BORDER)
        rounded_shape(shader, layout.panel.inset(layout.scale), 6 * layout.scale, PANEL)
        for control, rect in layout.controls:
            draw_button(control, rect, layout.scale)
        if layout.drawer:
            shader.bind()
            rounded_shape(shader, layout.drawer, 7 * layout.scale, BORDER)
            rounded_shape(
                shader, layout.drawer.inset(layout.scale), 6 * layout.scale, PANEL
            )
            prefs = context.preferences.addons["power_select"].preferences
            for field, rect in layout.fields:
                label = (EDIT_FIELDS | BOOLEAN_FIELDS)[field]
                text(
                    label,
                    rect.x + 6 * layout.scale,
                    rect.y + 8 * layout.scale,
                    11 * layout.scale,
                )
                if field == "ps_hover_color":
                    color = (*prefs.ps_hover_color, 1)
                    shader.bind()
                    swatch = Rectangle(
                        rect.x + rect.width - 36 * layout.scale,
                        rect.y + 5 * layout.scale,
                        28 * layout.scale,
                        14 * layout.scale,
                    )
                    rounded_shape(shader, swatch, 3 * layout.scale, color)
                else:
                    value = getattr(prefs, field)
                    label = (
                        ("On" if value else "Off")
                        if field in BOOLEAN_FIELDS
                        else str(value)
                    )
                    blf.size(0, 11 * layout.scale)
                    width, _ = blf.dimensions(0, label)
                    text(
                        label,
                        rect.x + rect.width - width - 7 * layout.scale,
                        rect.y + 8 * layout.scale,
                        11 * layout.scale,
                        BLUE if value else DIM,
                    )
    finally:
        gpu.state.blend_set(old_blend)


def draw_hover(context, xy):
    layout = layout_for(context)
    if layout is None:
        return False
    region = context.region
    x, y = xy[0] - region.x, xy[1] - region.y
    if layout.drawer and layout.drawer.contains(x, y):
        return True
    if not layout.panel.contains(x, y):
        return False
    target = layout.control_at(x, y)
    if target:
        old_blend = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            control, rect = target
            draw_button(
                control, rect.offset(region.x, region.y), layout.scale, hovered=True
            )
        finally:
            gpu.state.blend_set(old_blend)
    return True


class PowerSelectEditOption(Operator):
    bl_idname = "power_select.edit_option"
    bl_label = "Power Select Plus Settings"
    field: EnumProperty(
        items=tuple((name, label, label) for name, label in EDIT_FIELDS.items())
    )

    def execute(self, context):
        return {"FINISHED"}

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=250)

    def draw(self, context):
        prefs = context.preferences.addons["power_select"].preferences
        self.layout.prop(prefs, self.field)


def handle_click(context, event, *, activate):
    layout = layout_for(context)
    if layout is None:
        return False
    x, y = event.mouse_region_x, event.mouse_region_y
    prefs = context.preferences.addons["power_select"].preferences
    if layout.drawer and layout.drawer.contains(x, y):
        if activate:
            target = next(
                (name for name, rect in layout.fields if rect.contains(x, y)), None
            )
            if target in BOOLEAN_FIELDS:
                setattr(prefs, target, not getattr(prefs, target))
            elif target in EDIT_FIELDS:
                bpy.ops.power_select.edit_option("INVOKE_DEFAULT", field=target)
            context.area.tag_redraw()
        return True
    if not layout.panel.contains(x, y):
        return False
    target = layout.control_at(x, y)
    if activate and target:
        action = target[0].action
        if action == "settings":
            key = context.region.as_pointer()
            if key in settings_regions:
                settings_regions.remove(key)
            else:
                settings_regions.add(key)
        elif action == "shift":
            prefs.ps_invert_shift = not prefs.ps_invert_shift
        elif action == "insert_vertex":
            settings = context.window_manager.power_select
            settings.insert_edge_vertex = not settings.insert_edge_vertex
        else:
            prefs.ps_show_hover_highlight = not prefs.ps_show_hover_highlight
        context.area.tag_redraw()
    return True


@persistent
def reset_regions(*args):
    settings_regions.clear()


classes = (PowerSelectEditOption,)


def register():
    bpy.app.handlers.load_pre.append(reset_regions)
    if not bpy.app.background:
        for space in (bpy.types.SpaceView3D, bpy.types.SpaceImageEditor):
            handler = space.draw_handler_add(draw_bar, (), "WINDOW", "POST_PIXEL")
            draw_handlers.append((space, handler))


def unregister():
    while draw_handlers:
        space, handler = draw_handlers.pop()
        space.draw_handler_remove(handler, "WINDOW")
    if reset_regions in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset_regions)
    reset_regions()
