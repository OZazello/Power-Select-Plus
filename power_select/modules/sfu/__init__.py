"""Supporting Blender operations used by the Power Select tools."""

import math

import bmesh
import bpy
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d


class ArmatureTools:
    # Determine if any armature bones are selected in Armature/Pose.
    # Checks bones, heads, and tails.
    @staticmethod
    def bones_any_selected(ob=0):
        ob = ObjectTools.get(ob)
        ob.update_from_editmode()

        if ob.type == "POSE":
            return bool(bpy.context.selected_pose_bones)
        else:
            for b in ob.data.bones:
                if b.select or b.select_head or b.select_tail:
                    return True
            return False

    # Reselect array of bones from all armatures in Edit Mode.
    @staticmethod
    def select_bones(bones):

        # Bones from context.selected_pose_bones
        # can't be directly selected.
        if bpy.context.mode == "POSE":
            ob = bpy.context.active_object
            for b in bones:
                ob.data.bones[b.name].select = True

        else:
            for b in bones:
                b.select = True

    # Get array selected bones from all armatures in Edit Mode.
    # heads_tails: Send indexed tuple of bones, heads, & tails.
    @staticmethod
    def selected_bones(heads_tails=False):
        context = bpy.context

        if heads_tails:
            context.object.update_from_editmode()
            b, h, t = [], [], []
            i = 0
            for obj in context.objects_in_mode:
                for bone in obj.data.bones:
                    if bone.select:
                        b.append(i)
                    if bone.select_head:
                        h.append(i)
                    if bone.select_tail:
                        t.append(i)
                    i += 1
            return b, h, t

        else:
            if context.mode == "POSE":
                return context.selected_pose_bones
            else:
                return context.selected_bones


class CollectionTools:
    # Check which of a collection's objects are in the active scene.
    @staticmethod
    def objects_in_scene(coll):
        return [o for o in coll.objects if o.users_scene]

    # Return the outliner version of the collection for outliner ops.
    @staticmethod
    def get_outliner(coll):
        view_layer = bpy.context.view_layer
        lc_coll = view_layer.layer_collection

        for child in lc_coll.children:
            if coll.name == child.name:
                return child

            i = 0
            while i < len(bpy.data.collections):
                for c in child.children:
                    if coll.name == c.name:
                        return c
                    if c.children:
                        child = c
                i += 1

    # Hide or unhide all instances using a particular collection.
    @staticmethod
    def instances_hide(coll=0, hide=True):
        for obj in bpy.data.objects:
            if obj.instance_collection:
                if obj.instance_collection == coll:
                    obj.hide_set(hide)

    # Return instance object if collection objects of an instance are
    # occupying the same position and rotation as their collection.
    # coll: The collection to test if occupied by instances of itself.
    # margin: Detectable distance of collection objects from instances.
    @staticmethod
    def instance_occupied(coll, margin=0.25):
        objects = bpy.data.objects

        dg = bpy.context.evaluated_depsgraph_get()
        instance_ob = 0

        for i in dg.object_instances:
            # NOTE: this is an evaluated object (not real data).
            obj = i.object
            if i.is_instance:
                if instance_ob and obj.name in coll.objects:
                    # If instance occupying real object space.
                    ow = objects[obj.name].matrix_world.translation
                    iw = i.matrix_world.translation
                    distance = Geometry.line_length_3d(
                        ow[0], ow[1], ow[2], iw[0], iw[1], iw[2]
                    )

                    if distance < 0.5:
                        return instance_ob

            else:
                instance_coll = obj.instance_collection
                if instance_coll and instance_coll.name == coll.name:
                    instance_ob = objects[obj.name]

        return 0

    # Convert selected instanced object into unique objects
    @staticmethod
    def make_instance_real(new_data=False):
        context = bpy.context
        ob = context.active_object

        # Store collection name and instance location.
        coll_name = ""
        if ob.instance_collection:
            coll_name = ob.instance_collection.name
            ob_coll = ob.users_collection[0]

        # Make instance real traditional way.
        bpy.ops.object.duplicates_make_real()
        bpy.ops.object.make_single_user(
            object=True,
            obdata=new_data,
            material=new_data,
            animation=new_data,
            obdata_animation=new_data,
        )

        # Replicate previous collection.
        if coll_name:
            # Name and create new collection.
            coll = bpy.data.collections.new(name=coll_name)
            for obj in context.selected_objects:
                coll.objects.link(obj)

            # Remove from Instances location.
            new_base_coll = ob_coll
            if " Instances" in ob_coll.name:
                if "Collection" in bpy.data.collections:
                    new_base_coll = bpy.data.collections["Collection"]
                else:
                    new_base_coll = context.scene.collection

            # Link to obj collection.
            new_base_coll.children.link(coll)

            # Remove obs from original link.
            for obj in ob_coll.objects:
                if obj.name in coll.objects:
                    ob_coll.objects.unlink(obj)

            # Remove instance.
            bpy.data.objects.remove(ob)


class CurveTools:
    # Take a dictionary of splines and lists of indices of their selected
    # content and reselect them.
    @staticmethod
    def reselect_points(splines_dic):
        context = bpy.context
        curve = context.active_object.data

        for i in splines_dic:
            spline = curve.splines[i]

            if len(splines_dic[i]) == 3:
                bpoints = spline.bezier_points

                # Points, left handles, right handles.
                for p in splines_dic[i][0]:
                    bpoints[p].select_control_point = True
                for p in splines_dic[i][1]:
                    bpoints[p].select_left_handle = True
                for p in splines_dic[i][2]:
                    bpoints[p].select_right_handle = True
            else:
                # Regular points.
                for p in splines_dic[i][0]:
                    spline.points[p].select = True

    # Return a dictionary of splines and corresponding lists of
    # selected points. Bezier splines include l & r handle states.
    @staticmethod
    def selected_points(ob=0):
        ob = ObjectTools.get(ob)

        splines = {}
        for i, spline in enumerate(ob.data.splines):
            pts, lh, rh = [], [], []

            if spline.type == "BEZIER":
                for b, point in enumerate(spline.bezier_points):
                    if point.select_control_point:
                        pts.append(b)
                    if point.select_left_handle:
                        lh.append(b)
                    if point.select_right_handle:
                        rh.append(b)
                splines[i] = [pts, lh, rh]

            else:
                for b, point in enumerate(spline.points):
                    if point.select:
                        pts.append(b)
                splines[i] = [pts]

        return splines


class Geometry:
    # Get length of a 3D line given start and end points.
    @staticmethod
    def line_length_3d(x1, y1, z1, x2, y2, z2):

        # Round to avoid errors.
        x1 = round(x1, 4)
        y1 = round(y1, 4)
        z1 = round(z1, 4)
        x2 = round(x2, 4)
        y2 = round(y2, 4)
        z2 = round(z2, 4)

        length = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
        return length


class LatticeTools:
    # Get selected lattice points.
    # ob: Lattice to get points from.
    # deselect: Deselect points after getting them.
    # get_index: Return array of point indices instead of actual points.
    @staticmethod
    def selected_points(ob=0, deselect=False, get_index=False):
        ob = ObjectTools.get(ob)

        points = []
        if deselect and get_index:
            for i, p in enumerate(ob.data.points):
                if p.select:
                    points.append(i)
                    p.select = False
        elif get_index:
            for i, p in enumerate(ob.data.points):
                if p.select:
                    points.append(i)
        elif deselect:
            for p in ob.data.points:
                if p.select:
                    points.append(p)
                    p.select = False
        else:
            for p in ob.data.points:
                if p.select:
                    points.append(p)

        return points

    # Select lattice points (from array of existing points).
    @staticmethod
    def select_points(points, deselect_first=False):
        if deselect_first:
            bpy.ops.view3d.select(deselect_all=True)

        for p in points:
            p.select = True


class MeshTools:
    # Get mesh totals. Set mesh_type to USE_SELECTED_MODES for
    # total count of all active mesh selection modes.
    # mesh_type: 'VERTS','EDGES','FACES','USE_SELECTED_MODES'
    # get_selected: Return mesh total count or only selected.
    @staticmethod
    def count(ob=0, type="VERTS", get_selected=True):
        context = bpy.context
        tools = context.tool_settings
        ob = ObjectTools.get(ob)

        if get_selected:
            mtypes = ["total_vert_sel"]
            if type == "USE_SELECTED_MODES":
                mtypes.extend(["total_edge_sel", "total_face_sel"])
            else:
                if type == "EDGES":
                    mtypes = ["total_edge_sel"]
                elif type == "FACES":
                    mtypes = ["total_face_sel"]
        else:
            mtypes = ["vertices"]
            if type == "USE_SELECTED_MODES":
                mtypes.extend(["edges", "polygons"])
            else:
                if type == "EDGES":
                    mtypes = ["edges"]
                elif type == "FACES":
                    mtypes = ["vertices"]

        count = 0
        if type == "USE_SELECTED_MODES":
            for i, mtype in enumerate(mtypes):
                if tools.mesh_select_mode[i]:
                    count += getattr(ob.data, mtype)
        else:
            count = getattr(ob.data, mtypes[0])

        if get_selected:
            return count
        else:
            return len(count)

    # Return the last selected mesh item.
    @staticmethod
    def last_selected(bm=0):
        context = bpy.context
        if not bm:
            ob = context.active_object
            bm = bmesh.from_edit_mesh(ob.data)
        if bm.select_history:
            return bm.select_history[-1].index
        return None

    # Get selected mesh. Returns tuple of verts, edges, and faces index arrays
    # based on mesh selection mode.
    # bm: Supply bmesh (OPTIONAL).
    # mesh_type: Return only "VERTS", "EDGES", or "FACES" (OPTIONAL).
    # index: Return selected indices rather than data items (OPTIONAL).
    @staticmethod
    def selected(bm=0, mesh_type="", index=True):
        context = bpy.context
        tools = context.tool_settings
        tsm = tools.mesh_select_mode
        vm, em, fm = tsm[0], tsm[1], tsm[2]
        verts, edges, faces = [], [], []

        if not bm:
            ob = context.active_object
            bm = bmesh.from_edit_mesh(ob.data)

        if vm or mesh_type and mesh_type == "VERTS":
            if index:
                verts = [v.index for v in bm.verts if v.select]
            else:
                verts = [v for v in bm.verts if v.select]
            if mesh_type == "VERTS":
                return verts

        if em or mesh_type and mesh_type == "EDGES":
            if index:
                edges = [e.index for e in bm.edges if e.select]
            else:
                edges = [e for e in bm.edges if e.select]
            if mesh_type == "EDGES":
                return edges

        if fm or mesh_type and mesh_type == "FACES":
            if index:
                faces = [f.index for f in bm.faces if f.select]
            else:
                faces = [f for f in bm.faces if f.select]
            if mesh_type == "FACES":
                return faces

        return verts, edges, faces


class MetaballTools:
    # Return list of selected elements within a metaball object.
    @staticmethod
    def selected_elements(ob=0):
        ob = ObjectTools.get(ob)
        elements = []

        for e in ob.data.elements:
            if e.select:
                elements.append(e)

        return elements

    # Select a list of supplied metaball elements.
    @staticmethod
    def select_elements(elements):
        for e in elements:
            e.select = True


class ModalTools:
    # Return the max distance the mouse has moved in any direction
    # since the previous event cycle.
    @staticmethod
    def drag_distance(event, init_x, init_y):
        dif_x = abs(event.mouse_x - init_x)
        dif_y = abs(event.mouse_y - init_y)
        return max([dif_x, dif_y])


class ModifierTools:
    @staticmethod
    def show_edit_views():
        for edited_object in bpy.context.objects_in_mode:
            for modifier in edited_object.modifiers:
                modifier.show_in_editmode = True
                modifier.show_on_cage = True


class ObjectTools:
    # Get active object or return supplied.
    @staticmethod
    def get(ob=0):
        context = bpy.context

        if ob:
            return ob
        else:
            return context.active_object

    @staticmethod
    def editmode_toggle(cycle=False):
        active_object = bpy.context.active_object
        if (
            active_object is None
            or active_object.type not in ObjectTools.editmode_types()
        ):
            return
        bpy.ops.object.editmode_toggle()
        if cycle:
            bpy.ops.object.editmode_toggle()

    # List of all object types with edit modes (not the active object).
    @staticmethod
    def editmode_types():
        return ["MESH", "CURVE", "SURFACE", "ARMATURE", "LATTICE", "FONT", "META"]

    # Get list of modifier types on an object.
    @staticmethod
    def modifier_types(ob=0):
        ob = ObjectTools.get(ob)

        types = []
        for mod in ob.modifiers:
            if mod.type not in types:
                types.append(mod.type)

        return types

    @staticmethod
    def mode_set(mode):
        active_object = bpy.context.active_object
        if not active_object or active_object.type in {
            "EMPTY",
            "LIGHT",
            "CAMERA",
            "SPEAKER",
        }:
            return
        if "EDIT" in mode:
            mode = "EDIT"
        mode = {
            "PAINT_VERTEX": "VERTEX_PAINT",
            "PAINT_WEIGHT": "WEIGHT_PAINT",
            "PAINT_TEXTURE": "TEXTURE_PAINT",
        }.get(mode, mode)
        bpy.ops.object.mode_set(mode=mode)


class ObjectSelection:
    # Deselect all (faster than bpy.ops version).
    # get: Return deselected objects.
    @staticmethod
    def deselect(get=False):
        if get:
            selected = bpy.context.selected_objects
        for obj in bpy.context.selected_objects:
            obj.select_set(False)

        if get:
            return selected

    # Reselect objects.
    @staticmethod
    def reselect(selected):
        if selected:
            for obj in selected:
                obj.select_set(True)

    # Get a list (i.e. verts, points, etc.) of all selected data from a
    # list of objects.
    # objects: Objects to get selected from. Uses mode if not supplied.
    # count_only: Return only number of objects' selected items.
    @staticmethod
    def selected_data(objects=(), count_only=False):
        context = bpy.context
        mode = context.mode
        if not objects:
            objects = context.objects_in_mode

        sel_data = []
        count = 0

        if mode == "EDIT_MESH":
            for obj in objects:
                if count_only:
                    count += MeshTools.count(obj, type="USE_SELECTED_MODES")
                else:
                    mesh = bmesh.from_edit_mesh(obj.data)
                    sel_data.extend(MeshTools.selected(bm=mesh))

        elif mode == "EDIT_LATTICE":
            for obj in objects:
                if count_only:
                    count += len(LatticeTools.selected_points(obj))
                else:
                    sel_data.extend(LatticeTools.selected_points(obj))

        elif mode == "EDIT_METABALL":
            for obj in objects:
                if count_only:
                    count += len(MetaballTools.selected_elements(obj))
                else:
                    sel_data.extend(MetaballTools.selected_elements(obj))

        elif mode in ["EDIT_CURVE", "EDIT_SURFACE"]:
            for obj in objects:
                if count_only:
                    count = CurveTools.selected_points(obj, count_only=True)
                else:
                    sel_data.append(CurveTools.selected_points(obj))

        elif mode == "EDIT_ARMATURE":
            if count_only:
                count = ArmatureTools.selected_bones(heads_tails=True, count_only=True)
            else:
                sel_data.extend(ArmatureTools.selected_bones(heads_tails=True))

        elif mode == "POSE":
            if count_only:
                count = len(bpy.context.selected_pose_bones)
            else:
                sel_data.extend(bpy.context.selected_pose_bones)

        if count_only:
            return count
        else:
            return sel_data


class LayoutTools:
    # Collapsable menu for settings.
    @staticmethod
    def collapsable_menu(data, box, prop, scale):
        row = box.row(align=True)

        icn = "TRIA_RIGHT"
        state = getattr(data, prop)
        if state:
            icn = "TRIA_DOWN"

        row.prop(data, prop, icon=icn, emboss=False)
        row.alignment = "LEFT"
        row.scale_x = scale
        return state


class ViewportTools:
    # Detect if mouse is over a mesh object.
    # event: Event passed from a modal event.
    # get_object: Return the object the mouse is over.
    # print_results: Print the results of the test.
    @staticmethod
    def mouse_over_mesh(event, get_object=False, print_results=False):
        context = bpy.context
        scene = context.scene
        region = context.region
        rv3d = context.region_data
        coord = event.mouse_region_x, event.mouse_region_y

        view_vector = region_2d_to_vector_3d(region, rv3d, coord)
        ray_origin = region_2d_to_origin_3d(region, rv3d, coord)

        result, location, normal, index, object, matrix = scene.ray_cast(
            context.evaluated_depsgraph_get(), ray_origin, view_vector
        )

        if print_results:
            print("\n", "object", object)
            print("location", location)
            print("matrix", matrix)
            print("index", index)
            print("normal", normal, "\n")

        if get_object:
            return object
        else:
            return result

    # Determine if mouse is over an object.
    # event: The event from a modal event.
    # get_object: Return the object the mouse is over.
    # repeat_sel: Return True if mouse over already selected contents.
    @staticmethod
    def mouse_over_ob(event, get_object=False, repeat_sel=False):
        context = bpy.context
        ob = context.active_object
        mode = context.mode

        mob = False
        rsel = False

        if mode == "EDIT_MESH":
            # If multi-selected objects attempt raycast to determine mesh.
            if len(context.objects_in_mode) > 1:
                tmob = ViewportTools.mouse_over_mesh(event, get_object=True)
                edit_objects = context.selected_editable_objects
                if tmob and tmob != ob and tmob in edit_objects:
                    mob = tmob
                    ob = tmob

            click_a, click_b, click_c = 0, 0, 0
            bm = bmesh.from_edit_mesh(ob.data)
            bm_face = bm.faces.active
            click_a = MeshTools.last_selected(bm)

            init_count = ObjectSelection.selected_data(count_only=True)
            bpy.ops.view3d.select("INVOKE_DEFAULT", extend=True)
            test_count = ObjectSelection.selected_data(count_only=True)
            click_b = MeshTools.last_selected(bm)

            # At this point, might be outside or might be same.
            bpy.ops.view3d.select("INVOKE_DEFAULT", toggle=True)
            click_c = MeshTools.last_selected(bm)

            # Check if all different and thus mouse over object.
            clicks = [click_a, click_b, click_c]
            if clicks.count(clicks[0]) != len(clicks):
                mob = ob

                # Detect whether the pointer is over the existing selection. Only accept
                # if greater than one when shift to help drag de/select.
                if event.shift:
                    rsel = init_count > 1 and init_count == test_count
                else:
                    rsel = init_count == test_count

                if rsel:
                    bpy.ops.view3d.select("INVOKE_DEFAULT", extend=True)
                    if bm_face:
                        bm.faces.active = bm_face

            # Additional check if vert/edge.
            if not mob:
                mmode = context.tool_settings.mesh_select_mode
                if mmode[0] or mmode[1]:
                    m = ViewportTools.mouse_over_mesh(event, get_object=True)
                    if m == ob:
                        rsel = True
                        mob = m

        elif mode in ["EDIT_ARMATURE", "POSE"]:
            # Store active bone
            if mode == "POSE":
                # Pose bones testing.
                bpy.ops.object.mode_set()
                bpy.ops.view3d.select("INVOKE_DEFAULT", deselect_all=True)
                if context.selected_objects:
                    mob = ob

                # Ensure original ob active is clicked.
                if context.active_object != ob:
                    context.active_object.select_set(False)
                    context.view_layer.objects.active = ob
                    ob.select_set(True)
                bpy.ops.object.mode_set(mode="POSE")

                bones_a = ArmatureTools.selected_bones()
                bpy.ops.view3d.select("INVOKE_DEFAULT")
                bones_b = ArmatureTools.selected_bones()

            else:
                # Armature bones testing.
                bones_a = ArmatureTools.selected_bones()

                # This is used if only tails/heads selected.
                bpy.ops.view3d.select(
                    "INVOKE_DEFAULT",
                    deselect_all=True,
                    extend=(event.shift and not bones_a),
                )
                bones_b = ArmatureTools.selected_bones()

                if bones_b:
                    mob = ob

                # Test for heads/tails even if no bones selected.
                elif ArmatureTools.bones_any_selected():
                    mob = ob

            if event.shift and bones_a:
                ArmatureTools.select_bones(bones_a)
                if mode == "EDIT_ARMATURE":
                    ObjectTools.editmode_toggle(cycle=True)

            if mob and bones_b and bones_b[0] in bones_a:
                if event.shift:
                    if len(bones_a) > 1:
                        bpy.ops.view3d.select("INVOKE_DEFAULT", toggle=True)
                        rsel = True
                else:
                    rsel = True
                    ArmatureTools.select_bones(bones_a)
                    if mode != "POSE" and len(bones_a) > 1:
                        ObjectTools.editmode_toggle(cycle=True)

        elif mode in ["EDIT_CURVE", "EDIT_SURFACE"]:
            splines_a = CurveTools.selected_points(ob=ob)
            bpy.ops.view3d.select("INVOKE_DEFAULT", deselect_all=True)
            splines_b = CurveTools.selected_points(ob=ob)

            for spline in splines_b:
                if any(splines_b[spline]):
                    mob = ob
                    if splines_b[spline][0]:
                        s_test = splines_b[spline][0][0] in splines_a[spline][0]
                        if event.shift:
                            if len(splines_a[spline][0]) > 1 and s_test:
                                rsel = ob
                        elif s_test:
                            rsel = ob
                        break

            if event.shift or rsel:
                bpy.ops.view3d.select("INVOKE_DEFAULT", toggle=True)
                CurveTools.reselect_points(splines_a)

        elif mode in ["EDIT_LATTICE", "EDIT_METABALL"]:
            points_a = ObjectSelection.selected_data()
            bpy.ops.view3d.select("INVOKE_DEFAULT", deselect_all=True)
            points_b = ObjectSelection.selected_data()

            if points_b:
                mob = ob
                if points_b[0] in points_a:
                    rsel = True

            if event.shift or rsel:
                bpy.ops.view3d.select("INVOKE_DEFAULT", toggle=True)
                if mode == "EDIT_LATTICE":
                    LatticeTools.select_points(points_a)
                elif mode == "EDIT_METABALL":
                    MetaballTools.select_elements(points_a)

        else:
            # OBJECT MODE AND CATCH ALL
            if mode != "OBJECT":
                bpy.ops.object.mode_set(toggle=True)

            # Test before/after selection.
            sel_before = ObjectSelection.deselect(get=True)

            bpy.ops.view3d.select("INVOKE_DEFAULT", extend=True)
            sel_after = context.selected_objects

            ObjectSelection.reselect(sel_before)

            if sel_after:
                mob = context.active_object

                # Considerations for Power Cursor
                if event.type == "RIGHTMOUSE":
                    if mob not in sel_before:
                        mob.select_set(False)
                else:
                    if event.shift and mob in sel_before:
                        mob.select_set(False)

                if event.shift:
                    if len(sel_before) > 1 and mob in sel_before:
                        rsel = True
                elif mob in sel_before:
                    rsel = True

            if mode != "OBJECT":
                bpy.ops.object.mode_set(toggle=True)

        if not get_object:
            mob = bool(mob)
        if repeat_sel:
            return mob, rsel
        else:
            return mob
