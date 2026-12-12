"""Read-only hit tests shared by the laser preview and painting gesture."""

import bmesh
import bpy
from bpy_extras.view3d_utils import (
    location_3d_to_region_2d,
    region_2d_to_origin_3d,
    region_2d_to_vector_3d,
)

from . import curve_hover, laser, mesh_hover, object_hover, uv_hover


def object_under_pointer(context, location):
    view_layer = context.view_layer
    selection = set(context.selected_objects)
    active = view_layer.objects.active
    picked = bpy.ops.view3d.select(
        "EXEC_DEFAULT",
        False,
        location=tuple(round(value) for value in location),
        extend=True,
        deselect=False,
        toggle=False,
        deselect_all=False,
        center=False,
        enumerate=False,
    )
    hit = view_layer.objects.active if "FINISHED" in picked else None
    if hit is not None and hit not in selection:
        hit.select_set(False)
    view_layer.objects.active = active
    return hit


def inside_region(context, position):
    region = context.region
    return bool(
        region and 0 <= position[0] < region.width and 0 <= position[1] < region.height
    )


def edit_surface(context, position):
    if not inside_region(context, position):
        return None
    region, view = context.region, context.region_data
    if view is None:
        return None
    direction = region_2d_to_vector_3d(region, view, position)
    origin = region_2d_to_origin_3d(
        region, view, position, clamp=context.space_data.clip_end
    )
    # Scene.ray_cast rebuilds its snap context on every call. A plain edit
    # mesh can use the same persistent native BVH as the element picker.
    if not mesh_hover.has_external_occluders(context):
        for obj in context.objects_in_mode:
            if obj.type != "MESH" or not obj.visible_get(
                view_layer=context.view_layer, viewport=context.space_data
            ):
                continue
            if any(mod.show_viewport and mod.show_in_editmode for mod in obj.modifiers):
                break
            mesh = bmesh.from_edit_mesh(obj.data)
            if not mesh.faces:
                continue
            surface = mesh_hover.native_surface(obj, mesh)
            if surface is None:
                break
            inverse = obj.matrix_world.inverted_safe()
            local_direction = (inverse.to_3x3() @ direction).normalized()
            if surface.ray_cast(inverse @ origin, local_direction)[2] is not None:
                return obj
        else:
            return None
    depsgraph = context.evaluated_depsgraph_get()
    found, _, _, _, obj, _ = context.scene.ray_cast(depsgraph, origin, direction)
    if (
        found
        and obj.type == "MESH"
        and obj.mode == "EDIT"
        and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
    ):
        return obj
    return None


def over_target(context, position):
    if not inside_region(context, position):
        return False
    if context.mode == "OBJECT":
        return object_hover.over_object(context, position)
    if context.area.type == "IMAGE_EDITOR" and uv_hover.uv_view(context):
        return uv_hover.cached_surface_at(context, position)
    if context.mode == "EDIT_MESH":
        return bool(edit_surface(context, position))
    if context.mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
        hit = curve_hover.pick_element(context, position)
        if not hit:
            return False
        point = location_3d_to_region_2d(
            context.region, context.region_data, hit.position()
        )
        return point is not None and laser.on_stroke(
            position, [point], 6 * context.preferences.system.ui_scale
        )
    snapshot = laser.SelectionSnapshot(context)
    try:
        result = bpy.ops.view3d.select(
            "EXEC_DEFAULT",
            False,
            location=tuple(round(v) for v in position),
            extend=True,
            toggle=False,
            deselect_all=False,
        )
        return "FINISHED" in result
    finally:
        snapshot.restore(context)
