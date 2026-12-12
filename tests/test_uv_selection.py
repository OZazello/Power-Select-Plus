"""Run in Blender with --background --factory-startup --python-exit-code 1."""

import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np


def check_live_uv_arrays(obj, uv_hover):
    mesh = bmesh.from_edit_mesh(obj.data)
    mesh.faces.ensure_lookup_table()
    layer = mesh.loops.layers.uv.active
    for loop in mesh.faces[0].loops:
        loop[layer].uv.x += 0.25
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    expected = [tuple(loop[layer].uv) for loop in mesh.faces[0].loops]

    for use_modifier in (False, True):
        if use_modifier:
            modifier = obj.modifiers.new("UV cage topology check", "TRIANGULATE")
            modifier.show_in_editmode = True
        geometry = uv_hover.UVGeometry(
            layer.name, *uv_hover.read_uv_arrays(bpy.context, obj, mesh, layer)
        )
        np.testing.assert_allclose(geometry.polygon(0), expected)
        np.testing.assert_allclose(geometry.ends[-1], expected[0])


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from power_select.code import uv_hover

    bpy.ops.object.select_all(action="DESELECT")
    data = bpy.data.meshes.new("Power Select test UVs")
    data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    layer = data.uv_layers.new()
    for entry, point in zip(layer.uv, ((0, 0), (1, 0), (1, 1), (0, 1))):
        entry.vector = point
    obj = bpy.data.objects.new("Power Select test UVs", data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        settings = bpy.context.tool_settings
        settings.use_uv_select_sync = False
        for mode, kind, expected in (
            ("FACE", "VERT", 1),
            ("VERTEX", "EDGE", 2),
            ("EDGE", "FACE", 4),
        ):
            settings.uv_select_mode = mode
            uv_hover.set_selected(bpy.context, uv_hover.UVHit(obj, 0, "FACE"), False)
            hit = uv_hover.UVHit(obj, 0, kind)
            assert not uv_hover.is_selected(bpy.context, hit)
            uv_hover.set_selected(bpy.context, hit, True)
            mesh = bmesh.from_edit_mesh(data)
            assert (
                sum(loop.uv_select_vert for face in mesh.faces for loop in face.loops)
                == expected
            )
            assert uv_hover.is_selected(bpy.context, hit)
            uv_hover.set_selected(bpy.context, hit, False)
        check_live_uv_arrays(obj, uv_hover)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.data.objects.remove(obj, do_unlink=True)

    print("Power Select UV selection regression passed", flush=True)


if __name__ == "__main__":
    main()
