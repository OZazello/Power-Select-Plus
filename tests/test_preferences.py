"""Run in Blender with --background --factory-startup --python-exit-code 1."""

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
        preferences = bpy.context.preferences.addons["power_select"].preferences
        system = bpy.context.preferences.system
        initial_gpu_subdivision = system.use_gpu_subdivision

        assert preferences.bl_rna.properties.get("ps_tweak_gpencil") is None
        assert preferences.bl_rna.properties.get("ps_always_on") is None
        assert preferences.bl_rna.properties.get("ps_use_gpu_sub") is None
        assert preferences.bl_rna.properties.get("ps_enhance_face_select") is None
        assert preferences.bl_rna.properties.get("ps_tweak_object") is None
        assert preferences.bl_rna.properties.get("ps_shift_select_mode") is None
        assert preferences.bl_rna.properties.get("ps_shift_drag_deselect") is None
        assert preferences.bl_rna.properties.get("ps_industry_compatible") is None
        assert "shift_select_mode" not in dir(bpy.ops.power_select)
        assert "alt_transform" not in dir(bpy.ops.power_select)
        assert "install_addon_update" not in dir(bpy.ops.power_select)
        assert not hasattr(bpy.types.Scene, "power_select")
        assert not hasattr(bpy.types.Screen, "power_select")

        preferences.ps_hover_color = (1.0, 0.0, 0.0)
        preferences.ps_vertex_pick_radius = 20
        preferences.ps_edge_pick_radius = 30
        assert not any(
            "tweak" in prop.identifier for prop in preferences.bl_rna.properties
        )
        for name in (
            "ps_circle_radius",
            "ps_linked_select",
            "ps_double_click",
            "ps_double_click_vgroup",
        ):
            assert preferences.bl_rna.properties.get(name) is None
        for name in ("group_add", "viewport_options", "set_tweak_mode"):
            assert name not in dir(bpy.ops.power_select)
        preferences.ps_invert_shift = True
        preferences.ps_show_hover_highlight = False
        preferences.ps_outline_highlight = True
        preferences.basic_settings_menu = True

        assert bpy.ops.power_select.restore_defaults() == {"FINISHED"}
        assert preferences.ps_vertex_pick_radius == 8
        assert preferences.ps_edge_pick_radius == 16
        assert preferences.ps_show_hover_highlight
        assert not preferences.ps_outline_highlight
        assert not preferences.ps_invert_shift
        assert tuple(preferences.ps_hover_color) == tuple(
            preferences.bl_rna.properties["ps_hover_color"].default_array
        )
        assert not preferences.basic_settings_menu
        assert system.use_gpu_subdivision == initial_gpu_subdivision
        gestures = (
            ("", False, "BOX", "SET"),
            ("SHIFT", False, "BOX", "ADD"),
            ("SHIFT", True, "BOX", "ADD"),
            ("CTRL", False, "LASSO", "SET"),
            ("CTRL_SHIFT", False, "LASSO", "ADD"),
            ("CTRL", True, "CIRCLE", "SET"),
            ("CTRL_SHIFT", True, "CIRCLE", "ADD"),
        )
        for modifier, on_element, shape, selection_mode in gestures:
            assert module.ops.selection_recipe(modifier, on_element) == (
                shape,
                selection_mode,
            )
            inverted = "SUB" if "SHIFT" in modifier else selection_mode
            assert module.ops.selection_recipe(modifier, on_element, True) == (
                shape,
                inverted,
            )
        for tool in module.ui_tools.sm_ui_classes:
            assert not any(event.get("alt", False) for _, event, _ in tool.bl_keymap)
    finally:
        addon_utils.disable("power_select", default_set=True)

    assert not hasattr(bpy.types.WindowManager, "power_select")
    print("Power Select preferences regression passed", flush=True)


if __name__ == "__main__":
    main()
