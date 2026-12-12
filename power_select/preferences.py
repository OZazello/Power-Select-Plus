from bpy.props import (
    BoolProperty,
    FloatVectorProperty,
    IntProperty,
)
from bpy.types import AddonPreferences, Operator

from .modules import sfu

ADDON_ID = __package__


class PowerSelectPreferences(AddonPreferences):
    bl_idname = ADDON_ID

    ps_show_keymap_help: BoolProperty(
        name="Shortcut Reference",
        description="Show mode-specific Power Select shortcuts in the lower left (F1)",
        default=True,
    )

    ps_invert_shift: BoolProperty(
        name="Subtract with Shift",
        description=(
            "Shift removes when enabled; otherwise clicks toggle selection "
            "and selection gestures add"
        ),
        default=False,
    )

    ps_show_hover_highlight: BoolProperty(
        name="Element Highlight",
        description="Highlight the picked or dragged mesh, curve, or UV element",
        default=True,
    )

    ps_outline_highlight: BoolProperty(
        name="Outline Element Highlights",
        description=(
            "Use rings for vertices, side lines for edges and an inner contour "
            "for faces so Blender's selection colors remain visible"
        ),
        default=False,
    )

    ps_hover_color: FloatVectorProperty(
        name="Hover Highlight Color",
        description="Color of the mesh, curve, or UV element under the cursor",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(0.18, 0.82, 1.0),
    )

    ps_vertex_pick_radius: IntProperty(
        name="Vertex Pick Radius",
        description="Maximum distance in viewport pixels from the cursor to a vertex",
        default=8,
        min=1,
        max=64,
    )

    ps_edge_pick_radius: IntProperty(
        name="Edge Pick Radius",
        description="Maximum distance in viewport pixels from the cursor to an edge",
        default=16,
        min=1,
        max=64,
    )

    ps_disable_face_highlight: BoolProperty(
        name="Disable Face Highlight",
        description=(
            "Disable face highlight on objects with materials while "
            "Material or Rendered viewport shading is active when "
            "double-clicking to edit"
        ),
        default=True,
    )

    ps_auto_enable_cage_edit: BoolProperty(
        name="Auto Enable Cage Edit",
        description=(
            "Auto enable modifier effects and cage editing for "
            "objects with modifiers when entering Edit Mode double-click"
        ),
        default=True,
    )

    ps_toggle_editmode: BoolProperty(
        name="Toggle Edit Mode",
        description=(
            "Toggle Object/Edit Modes by double-clicking objects. "
            "Double-click off of object to return to Object Mode"
        ),
        default=True,
    )

    basic_settings_menu: BoolProperty(name="Basic Settings")

    double_click_menu: BoolProperty(name="Double-Click")

    def draw(self, context):
        self.draw_settings(self.layout)

    def draw_settings(self, layout):
        box = layout.box()

        if sfu.LayoutTools.collapsable_menu(self, box, "basic_settings_menu", 0.5):
            settings = box.box()

            settings.prop(self, "ps_show_keymap_help")
            settings.prop(self, "ps_show_hover_highlight")
            settings.prop(self, "ps_outline_highlight")
            settings.prop(self, "ps_invert_shift")
            settings.prop(self, "ps_hover_color")
            settings.prop(self, "ps_vertex_pick_radius")
            settings.prop(self, "ps_edge_pick_radius")

        if sfu.LayoutTools.collapsable_menu(self, box, "double_click_menu", 0.49):
            settings = box.box()
            for name in (
                "ps_toggle_editmode",
                "ps_auto_enable_cage_edit",
                "ps_disable_face_highlight",
            ):
                settings.prop(self, name)

        row = box.box().row(align=True)
        row.alignment = "CENTER"
        row.operator("wm.save_userpref", icon="DISC")
        row.separator()
        row.operator("power_select.restore_defaults", icon="FILE_REFRESH")


class PowerSelectRestoreDefaults(Operator):
    bl_idname = "power_select.restore_defaults"
    bl_label = "Restore Defaults"
    bl_description = "Restore Power Select settings to their default values"

    def execute(self, context):
        preferences = context.preferences.addons[ADDON_ID].preferences
        for name in PowerSelectPreferences.__annotations__:
            preferences.property_unset(name)
        return {"FINISHED"}


classes = (
    PowerSelectPreferences,
    PowerSelectRestoreDefaults,
)
