"""Verify topology, UV interpolation and selection for an edge insertion."""

import sys
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

import addon_utils
import bmesh
import bpy
from mathutils import Vector


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    assert addon_utils.enable("power_select", default_set=True)
    from power_select.code import edge_insert, mesh_hover

    settings = bpy.context.window_manager.power_select
    context = SimpleNamespace(region=SimpleNamespace(x=0, y=0),
                              window=bpy.context.window, window_manager=bpy.context.window_manager)
    hit = SimpleNamespace(kind="EDGE", points=())
    with (
        patch.object(mesh_hover, "pick_element", return_value=hit),
        patch.object(mesh_hover, "draw_element") as draw,
        patch.object(edge_insert, "from_hit") as preview,
    ):
        for enabled in (False, True, False):
            settings.insert_edge_vertex = enabled
            mesh_hover.draw_hover(context, (10, 10), (1, 1, 1))
            assert [call.args[1] for call in draw.call_args_list] == (
                ["EDGE", "INSERT"] if enabled else ["EDGE"]
            )
            assert preview.called == enabled
            draw.reset_mock()
            preview.reset_mock()
    bpy.ops.mesh.primitive_plane_add(enter_editmode=True)
    obj = bpy.context.object
    bpy.context.tool_settings.mesh_select_mode = (False, True, False)
    mesh = bmesh.from_edit_mesh(obj.data)
    mesh.edges.ensure_lookup_table()
    mesh.verts.index_update()
    edge = mesh.edges[0]
    first, second = edge.verts
    expected_vertex = first.co.lerp(second.co, 0.25)
    layer = mesh.loops.layers.uv.active
    face = edge.link_faces[0]
    first_uv = next(loop[layer].uv.copy() for loop in face.loops if loop.vert == first)
    second_uv = next(
        loop[layer].uv.copy() for loop in face.loops if loop.vert == second
    )
    expected_uv = first_uv.lerp(second_uv, 0.25)
    result = bpy.ops.power_select.insert_edge_vertex(
        object_name=obj.name,
        edge_index=edge.index,
        first_vertex=first.index,
        fraction=0.25,
    )
    assert result == {"FINISHED"}
    mesh = bmesh.from_edit_mesh(obj.data)
    assert (len(mesh.verts), len(mesh.edges), len(mesh.faces)) == (5, 5, 1)
    vertex = mesh.select_history.active
    assert isinstance(vertex, bmesh.types.BMVert)
    assert (vertex.co - expected_vertex).length < 1e-6
    assert {v for v in mesh.verts if v.select} == {vertex}
    layer = mesh.loops.layers.uv.active
    uv = Vector(vertex.link_loops[0][layer].uv)
    assert (uv - expected_uv).length < 1e-6
    assert tuple(bpy.context.tool_settings.mesh_select_mode) == (True, True, False)
    bpy.ops.object.mode_set(mode="OBJECT")
    addon_utils.disable("power_select", default_set=True)
    print("Power Select edge insertion topology and UVs passed", flush=True)


if __name__ == "__main__":
    main()
