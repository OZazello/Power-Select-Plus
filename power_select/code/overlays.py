"""Own one draw handler per editor while Power Select Plus is active."""

import bpy
from bpy.app.handlers import persistent

from . import curve_hover, mesh_hover, uv_brush, uv_hover, viewport_bar

handlers = {}
owner = object()


def draw_view():
    if viewport_bar.layout_for(bpy.context) is None:
        return
    if bpy.context.mode == "EDIT_MESH":
        mesh_hover.draw_drag_highlight()
    elif bpy.context.mode in {"EDIT_CURVE", "EDIT_SURFACE"}:
        curve_hover.draw_drag_highlight()
    viewport_bar.draw_bar()


def draw_uv():
    if viewport_bar.layout_for(bpy.context) is None:
        return
    uv_hover.draw_drag_highlight()
    uv_brush.draw_preview()
    viewport_bar.draw_bar()


EDITORS = {
    "VIEW_3D": (bpy.types.SpaceView3D, draw_view),
    "IMAGE_EDITOR": (bpy.types.SpaceImageEditor, draw_uv),
}


def active_editors():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type not in EDITORS:
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if region is None:
                continue
            with bpy.context.temp_override(window=window, area=area, region=region):
                if viewport_bar.layout_for(bpy.context) is not None:
                    yield area.type


def sync():
    active = set(active_editors())
    for kind in handlers.keys() - active:
        EDITORS[kind][0].draw_handler_remove(handlers.pop(kind), "WINDOW")
    for kind in active - handlers.keys():
        space, callback = EDITORS[kind]
        handlers[kind] = space.draw_handler_add(callback, (), "WINDOW", "POST_PIXEL")
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == kind:
                    area.tag_redraw()
    if handlers:
        # Also catch closed areas and changes of workspace or editor mode.
        return 0.25
    return None


def schedule():
    if not bpy.app.timers.is_registered(sync):
        bpy.app.timers.register(sync)


def request(context):
    # Cursor callbacks can run inside a draw pass. Change the handler list
    # only after Blender has returned to its event loop.
    if context.area and context.area.type not in handlers:
        schedule()


@persistent
def clear(*args):
    if bpy.app.timers.is_registered(sync):
        bpy.app.timers.unregister(sync)
    for kind, handle in handlers.items():
        EDITORS[kind][0].draw_handler_remove(handle, "WINDOW")
    handlers.clear()


@persistent
def subscribe(*args):
    bpy.msgbus.clear_by_owner(owner)
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.WorkSpace, "tools"), owner=owner, args=(), notify=schedule
    )


def register():
    if not bpy.app.background:
        subscribe()
        bpy.app.handlers.load_pre.append(clear)
        bpy.app.handlers.load_post.append(subscribe)


def unregister():
    clear()
    bpy.msgbus.clear_by_owner(owner)
    for callbacks, fn in (
        (bpy.app.handlers.load_pre, clear),
        (bpy.app.handlers.load_post, subscribe),
    ):
        if fn in callbacks:
            callbacks.remove(fn)
