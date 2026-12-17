"""Pass-through Ctrl observer for the laser cursor before a mouse gesture."""

from ..preferences import ADDON_ID
import bpy
from bpy.app.handlers import persistent
from bpy.types import Operator

from . import laser, laser_hit, viewport_bar

observers = {}


def tool_active(context):
    area, region = context.area, context.region
    if not area or not region or region.type != "WINDOW" or context.mode == "EDIT_TEXT":
        return False
    if area.type == "VIEW_3D":
        tool = context.workspace.tools.from_space_view3d_mode(context.mode)
    elif area.type == "IMAGE_EDITOR" and context.space_data.show_uvedit:
        tool = context.workspace.tools.from_space_image_mode("UV")
    else:
        return False
    return bool(tool and tool.idname == "power_select.select")


def refresh(context, event):
    observer = observers.get(context.window.as_pointer())
    if observer:
        observer.update(context, event)


@persistent
def reset(*args):
    for window in bpy.context.window_manager.windows:
        observer = observers.pop(window.as_pointer(), None)
        if observer:
            observer.close(window)


class PreviewState:
    def __init__(self, operator):
        self.operator = operator

    def close(self, window):
        cursor = laser.active_cursor(window)
        if cursor and cursor.operator == self.operator:
            laser.clear_cursor(window)

    def update(self, context, event):
        cursor = laser.active_cursor(context.window)
        if cursor and cursor.operator != self.operator:
            return
        if not event.ctrl or event.alt or not tool_active(context):
            self.close(context.window)
            return
        if any(
            panel.type != "WINDOW"
            and panel.width > 1
            and panel.height > 1
            and panel.x <= event.mouse_x < panel.x + panel.width
            and panel.y <= event.mouse_y < panel.y + panel.height
            for panel in context.area.regions
        ):
            self.close(context.window)
            return
        position = (event.mouse_region_x, event.mouse_region_y)
        layout = viewport_bar.layout_for(context)
        if layout and (
            layout.panel.contains(*position)
            or layout.drawer
            and layout.drawer.contains(*position)
        ):
            self.close(context.window)
            return
        prefs = context.preferences.addons[ADDON_ID].preferences
        mode = ("SUB" if prefs.ps_invert_shift else "ADD") if event.shift else "SET"
        if cursor is None:
            image = "cross" if context.mode == "OBJECT" else "brush_preview"
            cursor = laser.start_cursor(context, self.operator, mode, image=image)
        cursor.mode = mode
        cursor.update(laser_hit.over_target(context, position))


class PowerSelectLaserPreview(Operator):
    bl_idname = "power_select.laser_preview"
    bl_label = "Power Select Laser Cursor"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        key = context.window.as_pointer()
        if key in observers or not event.ctrl or event.alt or not tool_active(context):
            return {"PASS_THROUGH"}
        self.state = PreviewState(self.as_pointer())
        observers[key] = self.state
        context.window_manager.modal_handler_add(self)
        self.state.update(context, event)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        key = context.window.as_pointer()
        if observers.get(key) is not self.state:
            return {"FINISHED"}
        if (
            event.type == "WINDOW_DEACTIVATE"
            or not event.ctrl
            or not tool_active(context)
        ):
            observers.pop(key, None)
            self.state.close(context.window)
            return {"FINISHED"}
        if event.type in {
            "MOUSEMOVE",
            "INBETWEEN_MOUSEMOVE",
            "LEFT_CTRL",
            "RIGHT_CTRL",
            "LEFT_SHIFT",
            "RIGHT_SHIFT",
            "LEFT_ALT",
            "RIGHT_ALT",
        }:
            self.state.update(context, event)
        return {"PASS_THROUGH"}

    def cancel(self, context):
        observers.pop(context.window.as_pointer(), None)
        self.state.close(context.window)


classes = (PowerSelectLaserPreview,)


def register():
    bpy.app.handlers.load_pre.append(reset)


def unregister():
    reset()
    if reset in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset)
