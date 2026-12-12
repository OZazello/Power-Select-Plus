"""Read-only object hit and visibility regression; no GPU selection required."""

import sys
from pathlib import Path

import addon_utils
import bpy
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    module = addon_utils.enable("power_select", default_set=True)
    assert module
    try:
        window = bpy.context.window
        area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=window, area=area, region=region):
            bpy.ops.object.select_all(action="SELECT")
            bpy.ops.object.delete()
            point = (region.width / 2, region.height / 2)
            origin = region_2d_to_origin_3d(region, bpy.context.region_data, point)
            direction = region_2d_to_vector_3d(region, bpy.context.region_data, point)
            location = origin + direction * 5
            bpy.ops.mesh.primitive_cube_add(size=1, location=location)
            obj = bpy.context.object
            before = (
                tuple(bpy.context.selected_objects),
                bpy.context.view_layer.objects.active,
            )
            hover = module.object_hover.over_object
            assert hover(bpy.context, point)
            assert before == (
                tuple(bpy.context.selected_objects),
                bpy.context.view_layer.objects.active,
            )
            obj.hide_select = True
            assert not hover(bpy.context, point)
            obj.hide_select = False
            obj.hide_set(True)
            bpy.context.view_layer.update()
            assert not hover(bpy.context, point)
            obj.hide_set(False)
            obj.location += direction.orthogonal().normalized() * 20
            bpy.context.view_layer.update()
            assert not hover(bpy.context, point)
            collection = bpy.data.collections.new("Hover source")
            source = bpy.data.objects.new("Hover source mesh", obj.data)
            collection.objects.link(source)
            instance = bpy.data.objects.new("Hover collection instance", None)
            instance.instance_type = "COLLECTION"
            instance.instance_collection = collection
            instance.location = location
            bpy.context.scene.collection.objects.link(instance)
            bpy.context.view_layer.update()
            assert module.object_hover.pick_object(bpy.context, point) == instance
    finally:
        addon_utils.disable("power_select", default_set=True)
    print("Power Select object hover regression passed", flush=True)


if __name__ == "__main__":
    main()
