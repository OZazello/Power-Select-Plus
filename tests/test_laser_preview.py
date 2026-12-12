"""GUI regression: run in an isolated Blender with --enable-event-simulate."""

import sys
import traceback
from collections import deque
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import addon_utils
import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


class PreviewCheck:
    def __init__(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        self.module = addon_utils.enable("power_select", default_set=True)
        assert self.module
        self.native_probe = self.module.ops.laser_hit.object_under_pointer
        self.module.ops.laser_hit.object_under_pointer = self.forbidden_probe
        self.uv_pick = self.module.uv_hover.pick_element
        self.module.uv_hover.pick_element = self.check_uv_pick
        self.guard_uv_preview = False
        self.window = bpy.context.window
        self.area = next(a for a in self.window.screen.areas if a.type == "VIEW_3D")
        self.jobs = deque([self.setup, self.object_point])
        self.add_preview_checks()
        self.jobs.append(self.edit_mesh)
        self.add_preview_checks()
        self.add_stroke_checks()
        self.jobs.extend([self.uv_editor, self.uv_point])
        self.add_preview_checks()
        self.jobs.extend(
            [
                self.start_cold_uv_preview,
                self.check_cold_uv_preview,
                partial(self.event, "LEFT_CTRL", "RELEASE", ctrl=False),
                self.check_closed,
                self.stop_uv_preview_guard,
            ]
        )
        for _ in range(2):
            self.jobs.append(self.uv_face_edge_point)
            self.add_stroke_checks()
            self.jobs.append(self.check_uv_face)
        self.jobs.append(self.enable_uv_sync)
        self.jobs.append(self.uv_face_edge_point)
        self.jobs.append(self.capture_uv_before)
        self.add_stroke_checks()
        self.jobs.append(self.check_uv_face)
        self.jobs.extend(
            [
                partial(self.set_shift_subtract, True),
                partial(self.event, "LEFT_CTRL", "PRESS"),
                partial(self.event, "LEFT_SHIFT", "PRESS", shift=True),
                partial(self.event, "LEFTMOUSE", "PRESS", shift=True),
                partial(self.drag_brush, shift=True),
                partial(self.event, "LEFTMOUSE", "RELEASE", shift=True),
                partial(self.event, "LEFT_SHIFT", "RELEASE"),
                partial(self.event, "LEFT_CTRL", "RELEASE", ctrl=False),
                partial(self.check_uv_face, selected=False),
            ]
        )

    def forbidden_probe(self, *args):
        raise AssertionError("Cursor preview called the native selection operator")

    def check_uv_pick(self, *args, **kwargs):
        if self.guard_uv_preview and not kwargs.get("cached_only"):
            assert (
                self.window.as_pointer() not in self.module.laser_preview.observers
            ), "Ctrl preview read the live UV mesh"
        assert not any(
            operator.bl_idname == "UV_OT_select_circle"
            for operator in self.window.modal_operators
        ), "Cursor picked UVs during a brush stroke"
        return self.uv_pick(*args, **kwargs)

    def event(self, kind, value, *, ctrl=True, shift=False, point=None):
        point = self.point if point is None else point
        region = bpy.context.region
        self.window.event_simulate(
            type=kind,
            value=value,
            ctrl=ctrl,
            shift=shift,
            x=region.x + round(point[0]),
            y=region.y + round(point[1]),
        )

    def setup(self):
        self.point = (400, 400)
        self.event("ESC", "PRESS", ctrl=False)
        self.event("ESC", "RELEASE", ctrl=False)
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.mesh.primitive_plane_add(size=4, location=(5, 0, 0))
        self.obj = bpy.context.object
        self.obj.select_set(False)
        bpy.ops.wm.tool_set_by_id(name="power_select.select")
        view = bpy.context.space_data.region_3d
        view.view_location = (5, 0, 0)
        view.view_rotation = Quaternion((1, 0, 0, 0))
        view.view_perspective = "ORTHO"
        view.view_distance = 14

    def object_point(self):
        self.point = location_3d_to_region_2d(
            bpy.context.region, bpy.context.region_data, Vector((5, 0, 0))
        )

    def edit_mesh(self):
        self.obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.wm.tool_set_by_id(name="power_select.select")

    def uv_editor(self):
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.context.tool_settings.use_uv_select_sync = False
        self.area.type = "IMAGE_EDITOR"
        self.area.ui_type = "UV"

    def uv_point(self):
        bpy.ops.wm.tool_set_by_id(name="power_select.select")
        self.point = bpy.context.region.view2d.view_to_region(0.4, 0.4, clip=False)

    def start_cold_uv_preview(self):
        self.module.uv_hover.clear_geometry()
        self.guard_uv_preview = True
        self.event("LEFT_CTRL", "PRESS")

    def check_cold_uv_preview(self):
        assert self.window.as_pointer() in self.module.laser_preview.observers
        assert not self.module.uv_hover.geometry_cache
        assert not self.module.uv_hover.preview_cache

    def stop_uv_preview_guard(self):
        self.guard_uv_preview = False

    def uv_face_edge_point(self):
        bpy.context.tool_settings.uv_select_mode = "FACE"
        bpy.ops.uv.select_all(action="DESELECT")
        self.point = bpy.context.region.view2d.view_to_region(0.02, 0.4, clip=False)
        assert self.uv_pick(bpy.context, self.point).kind == "EDGE"
        mesh = bmesh.from_edit_mesh(self.obj.data)
        self.mesh_selection_before_stroke = tuple(face.select for face in mesh.faces)

    def check_uv_face(self, selected=True):
        mesh = bmesh.from_edit_mesh(self.obj.data)
        assert any(face.uv_select for face in mesh.faces) == selected

    def enable_uv_sync(self):
        tools = bpy.context.tool_settings
        tools.mesh_select_mode = (False, False, True)
        tools.use_uv_select_sync = True

    def uv_screen_pixel(self):
        region = bpy.context.region
        x, y = region.view2d.view_to_region(0.55, 0.57, clip=False)
        with TemporaryDirectory(prefix="power-select-preview-pixel-") as folder:
            screenshot = str(Path(folder) / "screen.png")
            bpy.ops.screen.screenshot(filepath=screenshot)
            image = bpy.data.images.load(screenshot, check_existing=False)
            try:
                width, height = image.size
                x, y = x + region.x, y + region.y
                assert 0 <= x < width and 0 <= y < height
                index = 4 * (y * width + x)
                return tuple(image.pixels[index : index + 3])
            finally:
                bpy.data.images.remove(image)

    def capture_uv_before(self):
        self.uv_before = self.uv_screen_pixel()

    def save_selection(self):
        self.selected = tuple(bpy.context.selected_objects)
        self.snapshot = self.module.laser.SelectionSnapshot(bpy.context)

    def check_cursor(self, mode="SET", over_target=True):
        cursor = self.module.laser.cursors.get(self.window.as_pointer())
        assert cursor and cursor.mode == mode
        assert (cursor.native_cursor is not None) == over_target
        if sys.platform == "win32":
            image = "cross" if bpy.context.mode == "OBJECT" else "brush_preview"
            self.check_windows_cursor(cursor, image if over_target else None)
        assert tuple(bpy.context.selected_objects) == self.selected
        assert all(
            tuple(getattr(item, field) for field in fields) == values
            for item, fields, values in self.snapshot.values
        ), "Ctrl preview changed selection"

    def check_windows_cursor(self, cursor, image):
        from ctypes import c_ssize_t, wintypes

        native = self.module.laser.windows_cursor
        if image is None:
            assert cursor.custom_window is None and not native.active_windows
            return
        hwnd = cursor.custom_window
        assert hwnd and hwnd in native.active_windows
        send = native.user32.SendMessageW
        send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        send.restype = c_ssize_t
        native.user32.GetCursor.restype = wintypes.HANDLE
        assert send(hwnd, native.WM_SETCURSOR, hwnd, native.HTCLIENT) == 1
        assert cursor.image == image
        assert native.user32.GetCursor() == native.cursor_handles[image]

    def check_closed(self):
        assert not self.module.laser.cursors
        assert not self.module.laser_preview.observers
        assert not self.module.laser.windows_cursor.active_windows

    def check_brush_center(self):
        cursor = self.module.laser.active_cursor(self.window)
        synced_uv = (
            self.area.type == "IMAGE_EDITOR"
            and bpy.context.tool_settings.use_uv_select_sync
        )
        image = "brush_preview" if synced_uv else "brush_center"
        assert cursor and cursor.image == image
        if sys.platform == "win32":
            self.check_windows_cursor(cursor, image)
        if synced_uv:
            stroke = self.module.uv_brush.previews[self.window.as_pointer()]
            assert stroke.batch is not None, (
                "UV selection preview was not drawn before release"
            )
            mesh = bmesh.from_edit_mesh(self.obj.data)
            assert (
                tuple(face.select for face in mesh.faces)
                == self.mesh_selection_before_stroke
            )
            during = self.uv_screen_pixel()
            assert during[0] > self.uv_before[0] + 0.1, (self.uv_before, during)

    def drag_brush(self, offset=6, *, shift=False):
        x, y = self.point
        self.event("MOUSEMOVE", "NOTHING", point=(x + offset, y), shift=shift)

    def add_stroke_checks(self):
        self.jobs.extend(
            [
                partial(self.event, "LEFT_CTRL", "PRESS"),
                partial(self.event, "LEFTMOUSE", "PRESS"),
                self.drag_brush,
                self.check_brush_center,
                partial(self.drag_brush, 12),
                partial(self.event, "LEFTMOUSE", "RELEASE"),
                partial(self.event, "MOUSEMOVE", "NOTHING"),
                self.save_selection,
                self.check_cursor,
                partial(self.event, "LEFT_CTRL", "RELEASE", ctrl=False),
                self.check_closed,
            ]
        )

    def set_shift_subtract(self, enabled):
        bpy.context.preferences.addons[
            "power_select"
        ].preferences.ps_invert_shift = enabled

    def add_preview_checks(self):
        self.jobs.extend(
            [
                self.save_selection,
                partial(self.event, "MOUSEMOVE", "NOTHING", ctrl=False),
                partial(self.event, "LEFT_CTRL", "PRESS"),
                self.check_cursor,
                partial(self.event, "LEFT_SHIFT", "PRESS", shift=True),
                partial(self.check_cursor, "ADD"),
                partial(self.event, "LEFT_SHIFT", "RELEASE"),
                partial(self.set_shift_subtract, True),
                partial(self.event, "LEFT_SHIFT", "PRESS", shift=True),
                partial(self.check_cursor, "SUB"),
                partial(
                    self.event, "MOUSEMOVE", "NOTHING", shift=True, point=(1200, 700)
                ),
                partial(self.check_cursor, "SUB", over_target=False),
                partial(self.event, "MOUSEMOVE", "NOTHING", shift=True),
                partial(self.check_cursor, "SUB"),
                partial(self.event, "LEFT_SHIFT", "RELEASE"),
                partial(self.set_shift_subtract, False),
                self.check_cursor,
                partial(self.event, "MOUSEMOVE", "NOTHING", point=(1200, 700)),
                partial(self.check_cursor, over_target=False),
                partial(self.event, "MOUSEMOVE", "NOTHING"),
                self.check_cursor,
                partial(self.event, "LEFT_CTRL", "RELEASE", ctrl=False),
                self.check_closed,
                partial(self.event, "RIGHT_CTRL", "PRESS"),
                self.check_cursor,
                partial(self.event, "RIGHT_CTRL", "RELEASE", ctrl=False),
                self.check_closed,
            ]
        )

    def run(self):
        try:
            region = next(r for r in self.area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(
                window=self.window, area=self.area, region=region
            ):
                if not self.jobs:
                    self.module.ops.laser_hit.object_under_pointer = self.native_probe
                    self.module.uv_hover.pick_element = self.uv_pick
                    addon_utils.disable("power_select", default_set=True)
                    self.check_closed()
                    print("Power Select Ctrl preview GUI regression passed", flush=True)
                    bpy.ops.wm.quit_blender()
                    return None
                self.jobs.popleft()()
                self.area.tag_redraw()
            return 0.2
        except Exception:
            traceback.print_exc()
            bpy.ops.wm.quit_blender()
            return None


if __name__ == "__main__":
    check = PreviewCheck()
    bpy.app.timers.register(check.run, first_interval=2)
