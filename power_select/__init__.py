# ===================================================================
#  Addon by Seth Fentress (sethfentress.com)
#  Copyright (C)2012 Seth Fentress
#  Power Select Plus fork by OZazello, with Codex (OpenAI).
#
# ===================================================================

import sys
from importlib import import_module, reload

import bpy
from bpy.props import BoolProperty, PointerProperty, StringProperty
from bpy.types import PropertyGroup


ADDON_ID = __package__
IS_EXTENSION = ADDON_ID.startswith("bl_ext.")


def _load_component(name):
    # Blender keeps submodules cached after updating or failing to enable the add-on.
    # Resolve them by qualified name because old versions exported a "preferences" object.
    module = sys.modules.get(f"{__package__}.{name}")
    return (
        reload(module) if module is not None else import_module(f".{name}", __package__)
    )


_load_component("modules.sfu")
_load_component("code.outline_geometry")
_load_component("code.drag_feedback")
_load_component("code.pick_width")
laser = _load_component("code.laser")
keymap_help = _load_component("code.keymap_help")
viewport_bar = _load_component("code.viewport_bar")
mesh_hover = _load_component("code.mesh_hover")
curve_hover = _load_component("code.curve_hover")
point_merge = _load_component("code.point_merge")
curve_insert = _load_component("code.curve_insert")
edge_insert = _load_component("code.edge_insert")
uv_hover = _load_component("code.uv_hover")
uv_brush = _load_component("code.uv_brush")
object_hover = _load_component("code.object_hover")
_load_component("code.laser_hit")
laser_preview = _load_component("code.laser_preview")
addon_preferences = _load_component("preferences")
ops = _load_component("code.ops")
ui_tools = _load_component("code.ui_tools")

bl_info = {
    "name": "Power Select Plus",
    "author": "Seth Fentress, OZazello, Codex (OpenAI)",
    "doc_url": "https://github.com/OZazello/Power-Select-Plus",
    "tracker_url": "https://github.com/OZazello/Power-Select-Plus/issues",
    "version": (1, 0, 2),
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
    except Exception:
        unregister()
        raise


def unregister():
    uv_brush.unregister()
    object_hover.unregister()
    laser_preview.unregister()
    laser.unregister()
    ui_tools.unregister()
    viewport_bar.unregister()
    curve_hover.unregister()
    uv_hover.unregister()
    mesh_hover.unregister()
    if hasattr(bpy.types.WindowManager, "power_select"):
        del bpy.types.WindowManager.power_select
    while registered_classes:
        bpy.utils.unregister_class(registered_classes.pop())
