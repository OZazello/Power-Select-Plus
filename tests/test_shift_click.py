"""Exercise Shift-click toggling on actual Blender selection data."""

import sys
from pathlib import Path
from types import MethodType, SimpleNamespace

import addon_utils
import bmesh
import bpy


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    module = addon_utils.enable("power_select", default_set=True)
    assert module
    operator_type = module.ops.POWERTOOLS_select_move
    operator = SimpleNamespace(key_modifier="SHIFT", invert_shift=False, uv_view=False)
    operator.mesh_element = operator_type.mesh_element
    for name in (
        "finish_modified_click",
        "enable_mesh_type",
        "set_mesh_pick_selection",
    ):
        setattr(operator, name, MethodType(getattr(operator_type, name), operator))

    def click(hit):
        operator.modified_hit = hit
        operator.finish_modified_click(bpy.context)

    def mesh_selected(hit):
        mesh, element = operator.mesh_element(hit)
        return element.select

    def cycle(hit, selected):
        operator.invert_shift = False
        assert not selected()
        click(hit)
        assert selected(), (hit, "first click did not select")
        click(hit)
        assert not selected(), (hit, "second click did not deselect")
        operator.invert_shift = True
        click(hit)
        assert not selected(), (hit, "subtract mode added selection")
        operator.invert_shift = False
        click(hit)
        operator.invert_shift = True
        click(hit)
        assert not selected(), (hit, "subtract mode did not deselect")

    try:
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.mesh.primitive_plane_add()
        obj = bpy.context.object
        bpy.ops.mesh.primitive_plane_add(location=(4, 0, 0))
        other = bpy.context.object
        cycle(obj, obj.select_get)
        assert other.select_get()
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.join()
        bpy.ops.object.mode_set(mode="EDIT")
        for selection_mode in (
            (True, False, False),
            (False, True, False),
            (False, False, True),
            (True, True, True),
        ):
            for kind in ("VERT", "EDGE", "FACE"):
                bpy.context.tool_settings.mesh_select_mode = selection_mode
                bpy.ops.mesh.select_all(action="DESELECT")
                mesh = bmesh.from_edit_mesh(obj.data)
                mesh.faces.ensure_lookup_table()
                mesh.faces[1].select_set(True)
                hit = module.mesh_hover.MeshHit(obj, kind, 0, (), (), False)
                cycle(hit, lambda: mesh_selected(hit))
                assert mesh.faces[1].select, "Shift-click cleared unrelated selection"
        print("Shift-click mesh toggles passed", flush=True)

        operator.uv_view = True
        for sync in (False, True):
            bpy.context.tool_settings.use_uv_select_sync = sync
            if not sync:
                bpy.ops.mesh.select_all(action="SELECT")
            for kind in ("VERT", "EDGE", "FACE"):
                face = module.uv_hover.UVHit(obj, 0, "FACE")
                module.uv_hover.set_selected(bpy.context, face, False)
                hit = module.uv_hover.UVHit(obj, 0, kind)
                cycle(hit, lambda: module.uv_hover.is_selected(bpy.context, hit))
        operator.uv_view = False
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
        curve = bpy.context.object
        for part in ("co", "handle_left", "handle_right"):
            bpy.ops.curve.select_all(action="DESELECT")
            other_point = module.curve_hover.CurveHit(curve, 0, 1, "co")
            module.curve_hover.set_selected(other_point, True)
            hit = module.curve_hover.CurveHit(curve, 0, 0, part)
            cycle(hit, hit.selected)
            assert other_point.selected()
        print("Power Select Shift-click regression passed", flush=True)
    finally:
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        addon_utils.disable("power_select", default_set=True)


if __name__ == "__main__":
    main()
