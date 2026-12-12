"""Run with Blender --background --factory-startup --python-exit-code 1."""

import sys
from pathlib import Path

import addon_utils
import bpy


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    assert addon_utils.enable("power_select", default_set=True)
    bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)

    def points():
        return bpy.context.active_object.data.splines[0].bezier_points

    try:
        first, second = points()
        first.select_control_point = True
        first.select_left_handle = first.select_right_handle = True
        second.select_control_point = False
        second.select_left_handle = True
        second.select_right_handle = False
        assert bpy.ops.power_select.finish_curve_drag(clear_handles=True) == {
            "FINISHED"
        }
        first, second = points()
        assert first.select_control_point
        assert not first.select_left_handle and not first.select_right_handle
        assert second.select_left_handle and not second.select_right_handle

        first.select_left_handle = True
        assert bpy.ops.power_select.finish_curve_drag(clear_handles=False) == {
            "FINISHED"
        }
        assert points()[0].select_left_handle
        print("Power Select curve selection regression passed", flush=True)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        addon_utils.disable("power_select", default_set=True)


if __name__ == "__main__":
    main()
