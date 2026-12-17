"""Context-sensitive shortcut reference for the active Power Select tool."""

from ..preferences import ADDON_ID
from typing import NamedTuple

import blf
from bpy.types import Operator

MODE_NAMES = {
    "OBJECT": "Objects",
    "EDIT_MESH": "Edit Mesh",
    "EDIT_CURVE": "Edit Curve",
    "EDIT_SURFACE": "Edit Surface",
    "EDIT_ARMATURE": "Edit Armature",
    "EDIT_METABALL": "Edit Metaball",
    "EDIT_LATTICE": "Edit Lattice",
    "EDIT_TEXT": "Edit Text",
    "POSE": "Pose",
    "UV": "UV Editor",
}
TEXT_COLOR = (0.94, 0.94, 0.94, 1.0)
KEY_COLOR = (0.25, 0.85, 0.94, 1.0)


class HelpRow(NamedTuple):
    label: str
    keys: str = ""
    icon: str | None = None


def help_blocks(mode, *, invert_shift, toggle_editmode):
    """Group available actions by what the user is doing."""
    change = "Remove" if invert_shift else "Add"
    target = "object" if mode == "OBJECT" else "element"
    selection, gestures, context_actions, transform = [], [], [], []
    if mode != "EDIT_TEXT":
        selection.extend(
            (
                HelpRow(f"Select {target}", "LMB click"),
                HelpRow(f"Move {target} / selection", f"LMB drag on {target}"),
                HelpRow(
                    f"Remove {target}" if invert_shift else f"Add / remove {target}",
                    "Shift + LMB click",
                ),
            )
        )
        gestures.extend(
            (
                HelpRow("Box select (empty space)", "LMB drag"),
                HelpRow(f"{change} with box", "Shift + LMB drag"),
                HelpRow("Lasso (empty space)", "Ctrl + LMB drag"),
                HelpRow(f"{change} with lasso", "Ctrl + Shift + drag (empty)"),
                HelpRow(f"Laser (on {target})", "Ctrl + LMB drag"),
                HelpRow(f"{change} with laser", f"Ctrl + Shift + drag (on {target})"),
            )
        )
    if mode == "EDIT_MESH":
        selection.extend(
            (
                HelpRow("Insert vertex on edge", "Period (.)"),
                HelpRow(
                    "Insert / move vertex on an edge", "LMB with edge insertion on"
                ),
            )
        )
    elif mode == "EDIT_CURVE":
        selection.extend(
            (
                HelpRow("Insert point on curve", "Period (.)"),
                HelpRow("Insert / move point on curve", "LMB with point insertion on"),
            )
        )
    if mode in {"EDIT_MESH", "EDIT_CURVE"}:
        selection.append(HelpRow("Merge in insertion mode", "Drag point onto point"))
    if mode in {"EDIT_MESH", "EDIT_CURVE", "EDIT_SURFACE", "EDIT_ARMATURE"}:
        context_actions.append(
            HelpRow("Select shortest path", "Ctrl / Ctrl + Shift + click")
        )
    elif mode == "POSE":
        context_actions.append(
            HelpRow("Extend bone selection", "Ctrl / Ctrl + Shift + click")
        )
    if mode in {"EDIT_MESH", "EDIT_CURVE", "EDIT_SURFACE", "UV"}:
        context_actions.append(HelpRow("Select linked", "LMB double-click"))
    if mode == "UV":
        context_actions.append(
            HelpRow("Select linked immediately", "Shift + LMB double-click")
        )
    if toggle_editmode:
        if mode == "OBJECT":
            context_actions.extend(
                (
                    HelpRow("Edit object / collection instance", "LMB double-click"),
                    HelpRow(
                        "Close edited collection instance", "Double-click empty space"
                    ),
                )
            )
        elif mode not in {"UV", "EDIT_TEXT"}:
            context_actions.append(
                HelpRow("Return to Object Mode", "Double-click empty space")
            )
    if mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
        selection.append(
            HelpRow("Move control point / handle", "Drag circle / triangle")
        )
    if mode == "EDIT_TEXT":
        selection.append(HelpRow("Text editing", "Blender text shortcuts"))
    else:
        transform.append(
            HelpRow("Constrain move to axis", "X / Y" if mode == "UV" else "X / Y / Z")
        )
        if mode != "UV":
            transform.append(HelpRow("Constrain move to plane", "Shift + X / Y / Z"))
        transform.extend(
            (
                HelpRow("Precision / snap while moving", "Shift / Ctrl"),
                HelpRow("Finish move / cancel gesture", "Release LMB / Esc or RMB"),
            )
        )

    panel = [HelpRow("Open / close settings", icon="settings")]
    if mode != "OBJECT":
        panel.append(HelpRow("Toggle element highlight", icon="highlight"))
    panel.append(HelpRow(f"Shift: {change.lower()} selection", icon="shift"))
    if mode == "EDIT_MESH":
        panel.append(HelpRow("Toggle edge insertion", icon="insert_vertex"))
    elif mode == "EDIT_CURVE":
        panel.append(HelpRow("Toggle point insertion", icon="insert_vertex"))
    panel.append(HelpRow("Show / hide this reference", "F1"))
    return tuple(
        tuple(block)
        for block in (selection, gestures, context_actions, transform, panel)
        if block
    )


def draw(context, bar_layout, draw_mini_button):
    prefs = context.preferences.addons[ADDON_ID].preferences
    if not prefs.ps_show_keymap_help:
        return
    mode = "UV" if context.area.type == "IMAGE_EDITOR" else context.mode
    if mode not in MODE_NAMES:
        return
    blocks = help_blocks(
        mode,
        invert_shift=prefs.ps_invert_shift,
        toggle_editmode=prefs.ps_toggle_editmode,
    )
    region = context.region
    scale = context.preferences.system.ui_scale
    # Leave Blender's toolbar and the centered control bar unobstructed.
    left = 18 * scale
    for panel in context.area.regions:
        if panel.type == "TOOLS" and panel.width > 1:
            left = max(left, panel.x + panel.width - region.x + 12 * scale)
    bottom = bar_layout.panel.y + bar_layout.panel.height + 12 * scale
    size = 11 * scale
    icon_space = 20 * scale
    blocks = [
        (block, icon_space if any(row.icon for row in block) else 0) for block in blocks
    ]
    controls = {control.action: control for control, _ in bar_layout.controls}
    blf.size(0, size)
    label_width = max(
        blf.dimensions(0, row.label)[0] + pad for block, pad in blocks for row in block
    )
    key_width = max(
        blf.dimensions(0, row.keys)[0] for block, _ in blocks for row in block
    )
    width = label_width + key_width + 20 * scale
    if bar_layout.drawer and left + width > bar_layout.drawer.x:
        bottom = bar_layout.drawer.y + bar_layout.drawer.height + 12 * scale
    line_count = sum(len(block) for block, _ in blocks) + len(blocks) - 1
    fit = min(
        1.0,
        (region.width - left - 16 * scale) / width,
        (region.height - bottom - 80 * scale) / ((line_count + 2) * 15 * scale),
    )
    # Tiny split editors should remain usable rather than display illegible text.
    if fit < 0.65:
        return
    size *= fit
    line = 15 * scale * fit
    key_x = left + (label_width + 20 * scale) * fit
    blf.size(0, size)
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 3, 0.0, 0.0, 0.0, 0.85)
    blf.shadow_offset(0, 1, -1)
    try:
        title = f"Power Select Plus | {MODE_NAMES[mode]}"
        y = bottom + (line_count + 1) * line
        blf.color(0, *TEXT_COLOR)
        blf.position(0, left, y, 0)
        blf.draw(0, title)
        y -= 2 * line
        for block, pad in blocks:
            for row in block:
                if row.icon in controls:
                    draw_mini_button(
                        controls[row.icon], left, y - 3 * scale * fit, 14 * scale * fit
                    )
                blf.color(0, *TEXT_COLOR)
                blf.position(0, left + pad * fit, y, 0)
                blf.draw(0, row.label)
                if row.keys:
                    blf.color(0, *KEY_COLOR)
                    blf.position(0, key_x, y, 0)
                    blf.draw(0, row.keys)
                y -= line
            y -= line
    finally:
        blf.disable(0, blf.SHADOW)


class PowerSelectToggleHelp(Operator):
    bl_idname = "power_select.toggle_help"
    bl_label = "Toggle Power Select Shortcut Reference"
    bl_description = "Show or hide the shortcut reference in the active editor"

    def execute(self, context):
        prefs = context.preferences.addons[ADDON_ID].preferences
        prefs.ps_show_keymap_help = not prefs.ps_show_keymap_help
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                    area.tag_redraw()
        return {"FINISHED"}


classes = (PowerSelectToggleHelp,)
