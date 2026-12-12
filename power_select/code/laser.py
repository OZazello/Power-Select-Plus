"""Laser gesture feedback and reversible selection state for circle painting."""

import bmesh
import bpy
from bpy.app.handlers import persistent
from mathutils import Vector

from . import windows_cursor

NATIVE_CURSORS = {"SET": "CROSSHAIR", "ADD": "COPY", "SUB": "ZOOM_OUT"}
MESH_SEQUENCES = {
    bmesh.types.BMVert: "verts",
    bmesh.types.BMEdge: "edges",
    bmesh.types.BMFace: "faces",
}
cursors = {}


def on_stroke(position, points, tolerance):
    """Test the visible stroke, independently of the element picking radius."""
    point = Vector(position)
    if len(points) == 1:
        return (point - Vector(points[0])).length <= tolerance
    for start, end in zip(points, points[1:]):
        start, end = Vector(start), Vector(end)
        direction = end - start
        factor = (
            max(0, min(1, (point - start).dot(direction) / direction.length_squared))
            if direction.length_squared
            else 0
        )
        if (point - start - factor * direction).length <= tolerance:
            return True
    return False


class SelectionSnapshot:
    def __init__(self, context):
        self.values = []
        self.meshes = []
        self.active = context.view_layer.objects.active
        mode = context.mode
        self.mesh_mode = tuple(context.tool_settings.mesh_select_mode)
        for obj in context.objects_in_mode_unique_data:
            if obj.type == "MESH":
                mesh = bmesh.from_edit_mesh(obj.data)
                if len(mesh.select_history) or mesh.faces.active is not None:
                    for name in MESH_SEQUENCES.values():
                        getattr(mesh, name).index_update()
                capture_uv = mesh.loops.layers.uv.active is not None and (
                    context.tool_settings.use_uv_select_sync
                    or context.area
                    and context.area.type == "IMAGE_EDITOR"
                )
                # A native modal operator owns the edit mesh during painting.
                # Store selection values and indices, not live BMesh wrappers.
                self.meshes.append(
                    (
                        obj,
                        tuple(
                            (MESH_SEQUENCES[type(element)], element.index)
                            for element in mesh.select_history
                        ),
                        mesh.faces.active.index
                        if mesh.faces.active is not None
                        else None,
                        mesh.uv_select_sync_valid,
                        tuple(
                            bytearray(item.select for item in items)
                            for items in (mesh.verts, mesh.edges, mesh.faces)
                        ),
                        bytearray(
                            loop.uv_select_vert | (loop.uv_select_edge << 1)
                            for face in mesh.faces
                            for loop in face.loops
                        )
                        if capture_uv
                        else None,
                        bytearray(face.uv_select for face in mesh.faces)
                        if capture_uv
                        else None,
                    )
                )
            elif obj.type in {"CURVE", "SURFACE"}:
                for spline in obj.data.splines:
                    self.capture(spline.points, ("select",))
                    self.capture(
                        spline.bezier_points,
                        (
                            "select_control_point",
                            "select_left_handle",
                            "select_right_handle",
                        ),
                    )
            elif obj.type == "ARMATURE":
                if mode == "EDIT_ARMATURE":
                    self.capture(
                        obj.data.edit_bones, ("select", "select_head", "select_tail")
                    )
                else:
                    self.capture(obj.data.bones, ("select",))
            elif obj.type == "LATTICE":
                self.capture(obj.data.points, ("select",))
            elif obj.type == "META":
                self.capture(obj.data.elements, ("select",))

    def capture(self, items, fields):
        self.values.extend(
            (item, fields, tuple(getattr(item, name) for name in fields))
            for item in items
        )

    def restore(self, context):
        for item, fields, values in self.values:
            for name, value in zip(fields, values):
                setattr(item, name, value)
        if (
            self.meshes
            and tuple(context.tool_settings.mesh_select_mode) != self.mesh_mode
        ):
            context.tool_settings.mesh_select_mode = self.mesh_mode
        for (
            obj,
            history,
            face_index,
            sync_valid,
            selection,
            uv_selection,
            uv_faces,
        ) in self.meshes:
            mesh = bmesh.from_edit_mesh(obj.data)
            for items, flags in zip((mesh.verts, mesh.edges, mesh.faces), selection):
                for item, flag in zip(items, flags):
                    if item.select != flag:
                        item.select = bool(flag)
            if uv_selection is not None:
                loops = (loop for polygon in mesh.faces for loop in polygon.loops)
                for loop, flag in zip(loops, uv_selection):
                    loop.uv_select_vert = bool(flag & 1)
                    loop.uv_select_edge = bool(flag & 2)
                for face, flag in zip(mesh.faces, uv_faces):
                    face.uv_select = bool(flag)
            mesh.select_history.clear()
            for name in {name for name, _ in history}:
                getattr(mesh, name).ensure_lookup_table()
            for name, index in history:
                mesh.select_history.add(getattr(mesh, name)[index])
            if face_index is not None:
                mesh.faces.ensure_lookup_table()
            mesh.faces.active = None if face_index is None else mesh.faces[face_index]
            mesh.uv_select_sync_valid = sync_valid
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        context.view_layer.objects.active = self.active
        if context.area:
            context.area.tag_redraw()


class LaserCursor:
    def __init__(self, context, operator, mode, *, image="cross"):
        self.window = context.window
        self.region = context.region.as_pointer()
        self.operator = operator
        self.mode = mode
        self.image = image
        self.native_cursor = None
        self.custom_window = None

    def update(self, over_target):
        if over_target and self.custom_window is not None:
            return
        shape = NATIVE_CURSORS[self.mode] if over_target else None
        if shape == self.native_cursor:
            return
        if shape is None:
            self.close()
        else:
            self.clear_custom()
            self.window.cursor_modal_set(shape)
            self.native_cursor = shape
            if not bpy.app.background:
                self.custom_window = windows_cursor.show(self.image)

    def clear_custom(self):
        if self.custom_window is not None:
            windows_cursor.hide(self.custom_window)
            self.custom_window = None

    def close(self):
        self.clear_custom()
        if self.native_cursor is not None:
            self.window.cursor_modal_restore()
            self.native_cursor = None


def start_cursor(context, operator, mode, *, image="cross"):
    clear_cursor(context.window)
    cursor = LaserCursor(context, operator, mode, image=image)
    cursors[context.window.as_pointer()] = cursor
    return cursor


def clear_cursor(window):
    cursor = cursors.pop(window.as_pointer(), None)
    if cursor:
        cursor.close()


@persistent
def reset(*args):
    for window in bpy.context.window_manager.windows:
        clear_cursor(window)


def active_cursor(window):
    cursor = cursors.get(window.as_pointer())
    if not cursor or cursor.native_cursor is None:
        return cursor
    if not any(op.as_pointer() == cursor.operator for op in window.modal_operators):
        clear_cursor(window)
        return None
    return cursor


def cursor_active(context):
    cursor = active_cursor(context.window)
    return bool(
        cursor and cursor.native_cursor and context.region.as_pointer() == cursor.region
    )


def register():
    bpy.app.handlers.load_pre.append(reset)


def unregister():
    reset()
    windows_cursor.release()
    if reset in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset)
