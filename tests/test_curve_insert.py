"""Verify exact Bézier splits, including the closing span of cyclic curves."""

import sys
from pathlib import Path

import addon_utils
import bpy


def controls(points):
    return tuple(
        (point.co.copy(), point.handle_left.copy(), point.handle_right.copy())
        for point in points
    )


def evaluate(points, i, t):
    start, _, right = points[i]
    end, left, _ = points[(i + 1) % len(points)]
    u = 1 - t
    return start * u**3 + right * (3 * u * u * t) + left * (3 * u * t * t) + end * t**3


def fixture(kind, cyclic, count):
    bpy.ops.object.select_all(action="DESELECT")
    data = bpy.data.curves.new("Power Select insertion test", "CURVE")
    data.dimensions = "3D"
    spline = data.splines.new(kind)
    points = spline.bezier_points if kind == "BEZIER" else spline.points
    points.add(count - 1)
    coordinates = ((-2, 0, 0), (1, 2, 0.3), (3, -1, 0.7))
    for i, point in enumerate(points):
        x, y, z = coordinates[i]
        if kind == "BEZIER":
            point.co = x, y, z
            point.handle_left_type = point.handle_right_type = "FREE"
            point.handle_left = x - 0.7, y - 0.5, z - 0.2
            point.handle_right = x + 0.7, y + 0.9, z + 0.1
        else:
            point.co = x, y, z, 1
        point.radius = 1 + i * 0.2
    if kind == "BEZIER" and count == 3:
        points[1].handle_left_type = points[1].handle_right_type = "AUTO"
    spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new("Power Select insertion test", data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    return obj


def check_bezier(cyclic, count, segment):
    obj = fixture("BEZIER", cyclic, count)
    before = controls(obj.data.splines[0].bezier_points)
    fraction = 0.32
    assert bpy.ops.power_select.insert_spline_point(
        object_name=obj.name, spline_index=0, segment=segment, fraction=fraction
    ) == {"FINISHED"}
    points = obj.data.splines[0].bezier_points
    assert len(points) == count + 1
    assert [i for i, point in enumerate(points) if point.select_control_point] == [
        segment + 1
    ]
    after = controls(points)
    for i in range(count if cyclic else count - 1):
        for t in (0, 0.1, 0.25, 0.32, 0.5, 0.75, 0.95, 1):
            if i == segment:
                new_i, new_t = (
                    (i, t / fraction)
                    if t <= fraction
                    else (i + 1, (t - fraction) / (1 - fraction))
                )
            else:
                new_i, new_t = i + int(i > segment), t
            assert (
                evaluate(before, i, t) - evaluate(after, new_i, new_t)
            ).length < 2e-5, (cyclic, count, segment, i, t)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.data.objects.remove(obj, do_unlink=True)


def check_poly():
    obj = fixture("POLY", True, 3)
    points = obj.data.splines[0].points
    expected = points[2].co.lerp(points[0].co, 0.65)
    assert bpy.ops.power_select.insert_spline_point(
        object_name=obj.name, spline_index=0, segment=2, fraction=0.65
    ) == {"FINISHED"}
    points = obj.data.splines[0].points
    assert len(points) == 4 and points[3].select
    assert (points[3].co - expected).length < 1e-5
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.data.objects.remove(obj, do_unlink=True)


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    assert addon_utils.enable("power_select", default_set=True)
    for args in ((False, 3, 0), (True, 3, 2), (True, 2, 0), (True, 2, 1)):
        check_bezier(*args)
    check_poly()
    addon_utils.disable("power_select", default_set=True)
    print("Power Select curve insertion kept spline shapes", flush=True)


if __name__ == "__main__":
    main()
