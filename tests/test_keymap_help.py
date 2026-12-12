"""Check the reference against supported modes, preferences, and tool bindings."""

import sys
from pathlib import Path

import addon_utils
import bpy


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    module = addon_utils.enable("power_select", default_set=True)
    assert module is not None
    try:
        help_module = module.keymap_help
        prefs = bpy.context.preferences.addons["power_select"].preferences
        assert prefs.ps_show_keymap_help
        for tool in module.ui_tools.sm_ui_classes:
            mode = tool.bl_context_mode
            assert mode in help_module.MODE_NAMES
            assert (
                sum(
                    operator == "power_select.toggle_help"
                    and event == {"type": "F1", "value": "PRESS"}
                    for operator, event, _ in tool.bl_keymap
                )
                == 1
            )
            for inverted in (False, True):
                blocks = help_module.help_blocks(
                    mode, invert_shift=inverted, toggle_editmode=True
                )
                assert all(blocks)
                rows = [(row.label, row.keys) for block in blocks for row in block]
                labels = [label for label, _ in rows]
                panel_icons = [row.icon for row in blocks[-1] if row.icon]
                expected_icons = ["settings"]
                if mode != "OBJECT":
                    expected_icons.append("highlight")
                expected_icons.append("shift")
                if mode in {"EDIT_MESH", "EDIT_CURVE"}:
                    expected_icons.append("insert_vertex")
                assert panel_icons == expected_icons
                assert not any(row.icon for block in blocks[:-1] for row in block)
                assert len(labels) == len(set(labels))
                assert ("Show / hide this reference", "F1") in rows
                if mode == "OBJECT":
                    assert not any("highlight" in label for label in labels)
                if mode != "EDIT_TEXT":
                    verb = "Remove" if inverted else "Add"
                    assert (f"{verb} with box", "Shift + LMB drag") in rows
                if mode == "UV":
                    assert "Select shortest path" not in labels
                    assert "Return to Object Mode" not in labels
                disabled = help_module.help_blocks(
                    mode, invert_shift=inverted, toggle_editmode=False
                )
                assert not any(
                    row.label
                    in {"Return to Object Mode", "Edit object / collection instance"}
                    for block in disabled
                    for row in block
                )
        assert bpy.ops.power_select.toggle_help() == {"FINISHED"}
        assert not prefs.ps_show_keymap_help
        bpy.ops.power_select.restore_defaults()
        assert prefs.ps_show_keymap_help
    finally:
        addon_utils.disable("power_select", default_set=True)
    assert not hasattr(bpy.types, "POWER_SELECT_OT_toggle_help")
    print("Power Select keymap help regression passed", flush=True)


if __name__ == "__main__":
    main()
