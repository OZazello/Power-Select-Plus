"""Exercise narrow-face picking in a Blender UI test window."""

import sys
import traceback
from pathlib import Path
from timeit import timeit

import addon_utils
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    addon = addon_utils.enable("power_select", default_set=True)
    assert addon
    bpy.context.preferences.addons["power_select"].preferences.ps_edge_pick_radius = 32
    window = bpy.context.window
    area = next(area for area in window.screen.areas if area.type == "VIEW_3D")
    context = bpy.context

    def checks(pick, left, right):
        near = left.lerp(right, 0.10)
        center = left.lerp(right, 0.50)
        outside = left - (right - left).normalized() * 5
        assert (right - left).length < 64 * context.preferences.system.ui_scale
        for point, kind in ((near, "EDGE"), (center, "FACE"), (outside, "EDGE")):
            hit = pick(context, point)
            assert hit and hit.kind == kind, (area.type, point, kind, hit)

    def setup():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in context.view_layer.objects:
            obj.hide_set(True)
        mesh = bpy.data.meshes.new("Narrow face")
        mesh.from_pydata(
            [(-0.15, -2, 0), (0.15, -2, 0), (0.15, 2, 0), (-0.15, 2, 0)],
            [],
            [(0, 1, 2, 3)],
        )
        uv = mesh.uv_layers.new()
        for entry, point in zip(uv.uv, ((0.45, 0), (0.55, 0), (0.55, 1), (0.45, 1))):
            entry.vector = point
        obj = bpy.data.objects.new("Narrow face", mesh)
        context.scene.collection.objects.link(obj)
        context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        view = area.spaces.active.region_3d
        view.view_perspective = "ORTHO"
        view.view_rotation = Quaternion((1, 0, 0, 0))
        view.view_location = (0, 0, 0)
        view.view_distance = 14

    def check_mesh():
        for xray in (False, True):
            area.spaces.active.shading.show_xray = xray
            checks(
                addon.mesh_hover.pick_element,
                *[
                    location_3d_to_region_2d(
                        context.region, context.region_data, Vector((x, 0, 0))
                    )
                    for x in (-0.15, 0.15)
                ],
            )
        context.tool_settings.use_uv_select_sync = False
        area.type = "IMAGE_EDITOR"
        area.ui_type = "UV"

    def check_uv():
        view = context.region.view2d
        checks(
            addon.uv_hover.pick_element,
            *(Vector(view.view_to_region(x, 0.5, clip=False)) for x in (0.45, 0.55)),
        )
        margin = addon.mesh_hover.within_face_margin
        quad = ((0, 0), (20, 0), (20, 100), (0, 100))
        count = 10000
        elapsed = timeit(
            lambda: margin((10, 5), quad[0], quad[1], (10, 0), 5, quad), number=count
        )
        print(f"Quad width calculation: {elapsed / count * 1e6:.2f} us", flush=True)
        print("Power Select narrow face regression passed", flush=True)

    jobs = iter((setup, check_mesh, check_uv))

    def run():
        try:
            region = next(region for region in area.regions if region.type == "WINDOW")
            with context.temp_override(window=window, area=area, region=region):
                job = next(jobs, None)
                if job:
                    job()
                    area.tag_redraw()
                    return 0.5
        except Exception:
            traceback.print_exc()
        bpy.ops.wm.quit_blender()
        return None

    bpy.app.timers.register(run, first_interval=2)


if __name__ == "__main__":
    main()
