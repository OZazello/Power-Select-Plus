"""Run in an isolated Blender UI profile with the extension installed."""

import sys
import traceback

import addon_utils
import bpy

KEY = "bl_ext.user_default.power_select_plus"


def check():
    module = sys.modules[KEY]
    overlays = module.overlays
    ctx = bpy.context
    window = ctx.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")

    def activate(tool):
        region = next(r for r in area.regions if r.type == "WINDOW")
        with ctx.temp_override(window=window, area=area, region=region):
            assert bpy.ops.wm.tool_set_by_id(name=tool) == {"FINISHED"}
            area.tag_redraw()

    assert not overlays.handlers
    activate("power_select.select")
    yield
    assert set(overlays.handlers) == {"VIEW_3D"}, overlays.handlers
    original = overlays.handlers.copy()
    yield
    assert original == overlays.handlers
    activate("builtin.select_box")
    yield
    assert not overlays.handlers
    with ctx.temp_override(window=window, area=area):
        bpy.ops.object.mode_set(mode="EDIT")
        area.type = "IMAGE_EDITOR"
        area.ui_type = "UV"
    yield
    activate("power_select.select")
    yield
    assert set(overlays.handlers) == {"IMAGE_EDITOR"}, overlays.handlers
    addon_utils.disable(KEY, default_set=True)
    assert not overlays.handlers and not bpy.app.timers.is_registered(overlays.sync)
    assert addon_utils.enable(KEY, default_set=True)
    print("Overlay lifecycle passed", flush=True)


steps = check()


def run():
    try:
        next(steps)
        return 0.5
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()
    return None


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
bpy.app.timers.register(run, first_interval=1)
