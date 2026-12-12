"""Run in Blender with --background --factory-startup --python-exit-code 1."""

import sys
from pathlib import Path

import addon_utils
import bmesh
import bpy
import numpy as np


def evaluated_positions(context, obj):
    depsgraph = context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
    try:
        return np.array([tuple(vertex.co) for vertex in mesh.vertices])
    finally:
        evaluated.to_mesh_clear()


def main():
    sys.dont_write_bytecode = True
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    addon = addon_utils.enable("power_select", default_set=True)
    assert addon
    try:
        context = bpy.context
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2)
        obj = context.active_object
        data = bpy.data.lattices.new("Power Select cage fixture")
        cage = bpy.data.objects.new("Power Select cage fixture", data)
        context.scene.collection.objects.link(cage)
        cage.scale = (3, 3, 3)
        for point in data.points:
            point.co_deform.x += 0.1
        lattice = obj.modifiers.new("Lattice", "LATTICE")
        lattice.object = cage
        lattice.show_in_editmode = True
        lattice.show_on_cage = True
        bpy.ops.object.mode_set(mode="EDIT")
        mesh = bmesh.from_edit_mesh(obj.data)
        original = np.array([tuple(vertex.co) for vertex in mesh.verts])
        geometry = addon.mesh_hover.edit_geometry(context, obj)
        expected = evaluated_positions(context, obj)
        assert geometry.on_cage
        assert np.allclose(geometry.vertices, expected)
        assert np.max(np.linalg.norm(original - expected, axis=1)) > 0.1

        for point in lattice.object.data.points:
            point.co_deform.x += 0.25
        context.view_layer.update()
        updated = addon.mesh_hover.edit_geometry(context, obj)
        assert np.allclose(updated.vertices, evaluated_positions(context, obj))
        assert not np.allclose(updated.vertices, expected)

        lattice.show_on_cage = False
        context.view_layer.update()
        assert np.allclose(
            addon.mesh_hover.edit_geometry(context, obj).vertices, original
        )

        lattice.show_on_cage = True
        display = obj.modifiers.new("Display only", "SIMPLE_DEFORM")
        display.show_in_editmode = True
        display.show_on_cage = False
        context.view_layer.update()
        assert addon.mesh_hover.edit_geometry(context, obj) is None
    finally:
        addon_utils.disable("power_select", default_set=True)

    print("Power Select Lattice edit cage regression passed", flush=True)


if __name__ == "__main__":
    main()
