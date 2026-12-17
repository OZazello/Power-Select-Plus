from pathlib import Path

import bpy
from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
from bpy.types import WorkSpaceTool

from ..preferences import ADDON_ID
from . import (
    curve_hover,
    curve_insert,
    laser,
    laser_preview,
    mesh_hover,
    overlays,
    uv_hover,
    viewport_bar,
)

TOOL_ICON = str(Path(__file__).resolve().parents[1] / "icons" / "power_select.power_select")


def select_keymap():
    bindings = [
        ("PRESS", "", {}),
        ("DOUBLE_CLICK", "", {}),
        ("DOUBLE_CLICK", "SHIFT", {"shift": True}),
        ("PRESS", "SHIFT", {"shift": True}),
        ("PRESS", "CTRL", {"ctrl": True}),
        ("PRESS", "CTRL_SHIFT", {"ctrl": True, "shift": True}),
    ]
    selection = tuple(
        (
            "power_select.select_move",
            {"type": "LEFTMOUSE", "value": value, **modifiers},
            {"properties": [("key_modifier", modifier), ("key_value", value)]},
        )
        for value, modifier, modifiers in bindings
    )
    return (
        *selection,
        (
            "power_select.laser_preview",
            {"type": "LEFT_CTRL", "value": "PRESS", "any": True},
            {},
        ),
        (
            "power_select.laser_preview",
            {"type": "RIGHT_CTRL", "value": "PRESS", "any": True},
            {},
        ),
        (
            "power_select.laser_preview",
            {"type": "MOUSEMOVE", "value": "ANY", "ctrl": True},
            {},
        ),
        (
            "power_select.laser_preview",
            {"type": "MOUSEMOVE", "value": "ANY", "ctrl": True, "shift": True},
            {},
        ),
        ("power_select.toggle_help", {"type": "F1", "value": "PRESS"}, {}),
    )


class PowerSelectWorkspaceTool(WorkSpaceTool):
    bl_idname = "power_select.select"
    bl_label = "Power Select Plus"
    bl_description = "Select and move elements, or drag from empty space to box select"
    bl_space_type = "VIEW_3D"
    bl_icon = TOOL_ICON
    bl_widget = None
    bl_keymap = select_keymap()

    def draw_cursor(context, tool, xy):
        overlays.request(bpy.context)
        if laser.cursor_active(bpy.context):
            return
        viewport_bar.draw_hover(bpy.context, xy)


class POWERTOOLS_select_edit_uv(PowerSelectWorkspaceTool):
    bl_space_type = "IMAGE_EDITOR"
    bl_context_mode = "UV"
    bl_keymap = (
        *select_keymap(),
        ("power_select.refresh_uv_hover", {"type": "MOUSEMOVE", "value": "ANY"}, {}),
    )

    def draw_cursor(context, tool, xy):
        overlays.request(bpy.context)
        context = bpy.context
        if (
            laser.cursor_active(context)
            or context.window.as_pointer() in laser_preview.observers
        ):
            return
        if viewport_bar.draw_hover(context, xy):
            return
        if uv_hover.uv_view(context) and context.space_data.overlay.show_overlays:
            addon = context.preferences.addons.get(ADDON_ID)
            if addon and addon.preferences.ps_show_hover_highlight:
                uv_hover.draw_hover(
                    context, xy, tuple(addon.preferences.ps_hover_color)
                )


class POWERTOOLS_select_object(PowerSelectWorkspaceTool):
    bl_context_mode = "OBJECT"


class POWERTOOLS_select_edit_mesh(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_MESH"
    bl_keymap = (
        *select_keymap(),
        (
            "power_select.insert_vertex_at_pointer",
            {"type": "PERIOD", "value": "PRESS"},
            {},
        ),
    )

    def draw_cursor(context, tool, xy):
        overlays.request(bpy.context)
        context = bpy.context
        if (
            laser.cursor_active(context)
            or context.window.as_pointer() in laser_preview.observers
        ):
            return
        if (
            context.mode != "EDIT_MESH"
            or not context.region_data
            or not context.space_data.overlay.show_overlays
        ):
            return
        if viewport_bar.draw_hover(context, xy):
            return
        active_tool = context.workspace.tools.from_space_view3d_mode("EDIT_MESH")
        addon = context.preferences.addons.get(ADDON_ID)
        if (
            addon
            and addon.preferences.ps_show_hover_highlight
            and active_tool
            and active_tool.idname == "power_select.select"
        ):
            mesh_hover.draw_hover(context, xy, tuple(addon.preferences.ps_hover_color))


class POWERTOOLS_select_edit_curve(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_CURVE"
    bl_keymap = POWERTOOLS_select_edit_mesh.bl_keymap

    def draw_cursor(context, tool, xy):
        overlays.request(bpy.context)
        context = bpy.context
        if laser.cursor_active(context):
            return
        if viewport_bar.draw_hover(context, xy):
            return
        addon = context.preferences.addons.get(ADDON_ID)
        if (
            addon
            and addon.preferences.ps_show_hover_highlight
            and context.space_data.overlay.show_overlays
        ):
            insert_mode = (
                context.mode == "EDIT_CURVE"
                and context.window_manager.power_select.insert_edge_vertex
            )
            curve_hover.draw_hover(
                context,
                xy,
                tuple(addon.preferences.ps_hover_color),
                on_empty=curve_insert.draw_hover if insert_mode else None,
            )


class POWERTOOLS_select_edit_surface(POWERTOOLS_select_edit_curve):
    bl_context_mode = "EDIT_SURFACE"
    bl_keymap = select_keymap()


class POWERTOOLS_select_edit_armature(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_ARMATURE"


class POWERTOOLS_select_edit_metaball(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_METABALL"


class POWERTOOLS_select_edit_lattice(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_LATTICE"


class POWERTOOLS_select_pose(PowerSelectWorkspaceTool):
    bl_idname_fallback = "builtin.select"
    bl_context_mode = "POSE"


class POWERTOOLS_select_edit_text(PowerSelectWorkspaceTool):
    bl_context_mode = "EDIT_TEXT"


sm_ui_classes = (
    POWERTOOLS_select_edit_uv,
    POWERTOOLS_select_object,
    POWERTOOLS_select_edit_mesh,
    POWERTOOLS_select_edit_curve,
    POWERTOOLS_select_edit_surface,
    POWERTOOLS_select_edit_armature,
    POWERTOOLS_select_edit_metaball,
    POWERTOOLS_select_edit_lattice,
    POWERTOOLS_select_pose,
    POWERTOOLS_select_edit_text,
)


registered_tools = []


def register():
    for tool in sm_ui_classes:
        after = (
            "builtin.cursor"
            if tool.bl_context_mode == "EDIT_TEXT"
            else "builtin.select"
        )
        bpy.utils.register_tool(tool, after={after}, separator=True, group=True)
        registered_tools.append(tool)
        # Blender's insertion API places an ungrouped tool inside the existing
        # selection flyout. Unwrap only our newly inserted singleton group.
        toolbar = ToolSelectPanelHelper._tool_class_from_space_type(tool.bl_space_type)
        items = toolbar._tools[tool.bl_context_mode]
        index = items.index((tool._bl_tool,))
        items[index] = tool._bl_tool


def unregister():
    while registered_tools:
        bpy.utils.unregister_tool(registered_tools.pop())
