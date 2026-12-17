# ===================================================================
#  Addon by Seth Fentress (sethfentress.com)
#  Copyright (C)2012 Seth Fentress
#  Power Select Plus fork by OZazello, with Codex (OpenAI).
#
# ===================================================================

import bpy
from bpy.props import BoolProperty, PointerProperty, StringProperty
from bpy.types import PropertyGroup

from . import preferences as addon_preferences
from .code import (
    curve_hover, curve_insert, edge_insert, keymap_help, laser, laser_preview,
    mesh_hover, object_hover, ops, overlays, point_merge, ui_tools, uv_brush,
    uv_hover, viewport_bar,
)

ADDON_ID = __package__
IS_EXTENSION = ADDON_ID.startswith("bl_ext.")

bl_info = {
    "name": "Power Select Plus",
    "author": "Seth Fentress, OZazello, Codex (OpenAI)",
    "doc_url": "https://github.com/OZazello/Power-Select-Plus",
    "tracker_url": "https://github.com/OZazello/Power-Select-Plus/issues",
    "version": (1, 0, 5),
    "blender": (5, 2, 0),
    "location": "3D View and UV Editor > Toolbar",
    "description": "Select, move and insert mesh and curve points with contextual highlighting",
    "category": "3D View",
}


class PowerSelectWindowSettings(PropertyGroup):
    select_last_mob: StringProperty()
    insert_edge_vertex: BoolProperty()


registered_classes = []


def register():
    if hasattr(bpy.types.WindowManager, "power_select"):
        raise RuntimeError("Disable the other Power Select installation before enabling this one")
    try:
        for cls in (
            PowerSelectWindowSettings,
            *addon_preferences.classes,
            *ops.classes,
            *curve_hover.classes,
            *point_merge.classes,
            *curve_insert.classes,
            *edge_insert.classes,
            *uv_hover.classes,
            *viewport_bar.classes,
            *keymap_help.classes,
            *laser_preview.classes,
        ):
            bpy.utils.register_class(cls)
            registered_classes.append(cls)
        bpy.types.WindowManager.power_select = PointerProperty(
            type=PowerSelectWindowSettings
        )
        mesh_hover.register()
        point_merge.register()
        curve_hover.register()
        curve_insert.register()
        edge_insert.register()
        uv_hover.register()
        uv_brush.register()
        viewport_bar.register()
        laser.register()
        laser_preview.register()
        object_hover.register()
        ui_tools.register()
        overlays.register()
    except Exception:
        unregister()
        raise


def unregister():
    overlays.unregister()
    uv_brush.unregister()
    object_hover.unregister()
    laser_preview.unregister()
    laser.unregister()
    ui_tools.unregister()
    viewport_bar.unregister()
    uv_hover.unregister()
    mesh_hover.unregister()
    if hasattr(bpy.types.WindowManager, "power_select"):
        del bpy.types.WindowManager.power_select
    while registered_classes:
        bpy.utils.unregister_class(registered_classes.pop())
