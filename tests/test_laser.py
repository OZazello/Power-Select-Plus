"""Verify laser cancellation snapshots and cursor lifecycle without a GUI."""

import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bmesh
import bpy


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    module = addon_utils.enable("power_select", default_set=True)
    assert module
    try:
        assert module.laser.on_stroke((5, 1), [(0, 0), (10, 0)], 2)
        assert not module.laser.on_stroke((5, 3), [(0, 0), (10, 0)], 2)
        assert module.laser.on_stroke((1, 1), [(0, 0)], 2)
        cursor_calls = []
        cursor_context = SimpleNamespace(
            window=SimpleNamespace(
                cursor_modal_set=cursor_calls.append,
                cursor_modal_restore=lambda: cursor_calls.append("RESTORE"),
            ),
            region=SimpleNamespace(as_pointer=lambda: 1),
        )
        available = (
            bpy.types.Window.bl_rna.functions["cursor_modal_set"]
            .parameters["cursor"]
            .enum_items
        )
        assert set(module.laser.NATIVE_CURSORS.values()) <= set(available.keys())
        cursor = module.laser.LaserCursor(cursor_context, 1, "SET")
        for _ in range(100):
            cursor.update(True)
        assert cursor_calls == ["CROSSHAIR"]
        cursor.mode = "ADD"
        cursor.update(True)
        cursor.mode = "SUB"
        cursor.update(True)
        cursor.update(False)
        cursor.close()
        assert cursor_calls == ["CROSSHAIR", "COPY", "ZOOM_OUT", "RESTORE"]
        for tool in module.ui_tools.sm_ui_classes:
            keys = {
                event["type"]
                for operator, event, _ in tool.bl_keymap
                if operator == "power_select.laser_preview"
            }
            assert {"LEFT_CTRL", "RIGHT_CTRL", "MOUSEMOVE"} <= keys
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.mesh.primitive_plane_add(enter_editmode=True)
        obj = bpy.context.object
        mesh = bmesh.from_edit_mesh(obj.data)
        mesh.verts.ensure_lookup_table()
        mesh.faces.ensure_lookup_table()
        mesh.select_history.add(mesh.verts[0])
        snapshot = module.laser.SelectionSnapshot(bpy.context)
        saved = tuple(values for _, _, values in snapshot.values)
        bpy.ops.mesh.select_all(action="DESELECT")
        mesh.select_history.clear()
        snapshot.restore(bpy.context)
        assert all(v.select for v in mesh.verts)
        assert all(edge.select for edge in mesh.edges)
        assert all(face.select for face in mesh.faces)
        assert (
            tuple(
                tuple(getattr(item, name) for name in fields)
                for item, fields, _ in snapshot.values
            )
            == saved
        )
        assert list(mesh.select_history) == [mesh.verts[0]]
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
        snapshot = module.laser.SelectionSnapshot(bpy.context)
        bpy.ops.curve.select_all(action="DESELECT")
        snapshot.restore(bpy.context)
        assert all(
            tuple(getattr(item, name) for name in fields) == values
            for item, fields, values in snapshot.values
        )
        print("Power Select laser snapshot regression passed", flush=True)
    finally:
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        addon_utils.disable("power_select", default_set=True)
    assert not module.laser.cursors
    assert not module.laser_preview.observers
    assert not module.object_hover.geometry_cache
    assert module.object_hover.clear not in bpy.app.handlers.depsgraph_update_post
    assert module.laser.reset not in bpy.app.handlers.load_pre


if __name__ == "__main__":
    main()
