"""Run with Blender UI in a disposable profile after extension install-file -e."""
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

import addon_utils
import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector


KEY = "bl_ext.user_default.power_select_plus"


def check_edge_preview(ctx, module):
    region = ctx.region
    offset = Vector((region.x, region.y))
    obj = ctx.edit_object
    mesh = bmesh.from_edit_mesh(obj.data)
    hover = module.mesh_hover
    for edge in mesh.edges:
        coords = [location_3d_to_region_2d(region, ctx.region_data, obj.matrix_world @ v.co)
                  for v in edge.verts]
        if None in coords:
            continue
        point = coords[0].lerp(coords[1], 0.4)
        hit = hover.pick_element(ctx, point)
        if hit and hit.kind == "EDGE" and hit.obj == obj:
            break
    else:
        raise AssertionError("No visible edge")
    with patch.object(hover.drag_feedback, "draw_element") as draw:
        hover.draw_hover(ctx, point + offset, (0.18, 0.82, 1.0))
        assert [call.args[1] for call in draw.call_args_list] == ["EDGE", "INSERT"]
        preview = draw.call_args.args[2][0] - offset
    target = module.edge_insert.from_hit(ctx, hit, point)
    assert module.edge_insert.insert(target) == {"FINISHED"}
    v = bmesh.from_edit_mesh(obj.data).select_history.active
    actual = location_3d_to_region_2d(region, ctx.region_data, obj.matrix_world @ v.co)
    assert (actual - preview).length < 0.01
    print("Edge preview error in pixels:", (actual - preview).length)


def check():
    ctx = bpy.context
    module = sys.modules[KEY]
    assert module.ADDON_ID == KEY and module.IS_EXTENSION
    assert not hasattr(module.laser, "windows_cursor")
    assert Path(module.ui_tools.TOOL_ICON + ".dat").is_file()
    area = next(a for a in ctx.screen.areas if a.type == "VIEW_3D")
    with ctx.temp_override(area=area):
        bpy.ops.object.select_all(action="DESELECT")
        for obj in ctx.view_layer.objects:
            obj.hide_set(True)
        bpy.ops.mesh.primitive_ico_sphere_add()
    for mode in ("OBJECT", "EDIT_MESH", "UV", "EDIT_CURVE"):
        area.type = "IMAGE_EDITOR" if mode == "UV" else "VIEW_3D"
        if mode == "UV":
            area.ui_type = "UV"
        region = next(r for r in area.regions if r.type == "WINDOW")
        with ctx.temp_override(area=area, region=region):
            if mode == "EDIT_CURVE":
                bpy.ops.object.mode_set(mode="OBJECT")
                bpy.ops.curve.primitive_bezier_curve_add()
            if mode.startswith("EDIT"):
                bpy.ops.object.mode_set(mode="EDIT")
            assert bpy.ops.wm.tool_set_by_id(name="power_select.select") == {"FINISHED"}
            assert module.viewport_bar.layout_for(ctx), mode
            if mode == "EDIT_MESH":
                check_edge_preview(ctx, module)
            prefs = ctx.preferences.addons[KEY].preferences
            initial = prefs.ps_show_keymap_help
            bpy.ops.power_select.toggle_help()
            assert prefs.ps_show_keymap_help != initial
            bpy.ops.power_select.toggle_help()
            cursor = module.laser.LaserCursor(ctx, 0, "SET")
            try:
                cursor.update(True)
                assert cursor.native_cursor == "CROSSHAIR"
            finally:
                cursor.close()
            print("Checked", mode)
    bpy.ops.object.mode_set(mode="OBJECT")
    addon_utils.disable(KEY, default_set=True)
    assert not hasattr(bpy.types.WindowManager, "power_select")
    assert addon_utils.enable(KEY, default_set=True)
    print("Extension smoke passed", flush=True)


def run():
    try:
        check()
    except Exception:
        traceback.print_exc()
    finally:
        bpy.ops.wm.quit_blender()


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.app.timers.register(run, first_interval=1)
