"""
Blender-side prototype:
1. Create a simple 3D printer, hinged front door, and paper.
2. Animate the door and paper with a fixed camera.
3. Export sampled, camera-projected mesh faces to projected_frames.json.

Run:
  blender --background --python create_scene_and_export.py

Tested design target: Blender 3.6+ / 4.x Python API.
This is a deliberately simple proof of concept, not a general mesh visibility solver.
"""
import bpy
import json
import math
from pathlib import Path
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(PROJECT_ROOT, "blender")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")

os.makedirs(OUTPUT_DIR, exist_ok=True)

OUT = Path(OUTPUT_DIR) / "projected_frames.json"
WIDTH, HEIGHT, FPS = 256, 256, 30
START, END = 1, 61  # 2 seconds at 30 fps

def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.materials):
        # Keep Blender's built-in datablocks safe; unused data is harmless in this prototype.
        pass

def material(name, color):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    return m

def cube_obj(name, loc, scale, mat, bevel=0.025):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Soft_edges", "BEVEL")
        mod.width = bevel
        mod.segments = 8
        mod.profile = 0.5

        for polygon in obj.data.polygons:
            polygon.use_smooth = True

        obj.modifiers.new("Weighted_normals", "WEIGHTED_NORMAL")
    return obj

def set_linear(obj):
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"

def get_action_fcurves(obj):
    """Return F-curves from an object's active action.
    
    Supports legacy Blender Actions and the newer layered Action API.
    """
    animation_data = obj.animation_data

    if not animation_data or not animation_data.action:
        return []

    action = animation_data.action

    # Legacy Action API (Blender 4.x and older)
    if hasattr(action, "fcurves"):
        return list(action.fcurves)

    # Layered Action API (newer Blender versions)
    result = []

    for slot in action.slots:
        channelbag = action.layers[0].strips[0].channelbag(slot)

        if channelbag:
            result.extend(channelbag.fcurves)

    return result

def make_scene():
    clear_scene()
    scene = bpy.context.scene
    available_engines = {
        item.identifier
        for item in scene.render.bl_rna.properties["engine"].enum_items
    }

    if "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    elif "BLENDER_EEVEE" in available_engines:
        scene.render.engine = "BLENDER_EEVEE"
    else:
        scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = START, END
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"

    # Create and assign the camera
    camera_data = bpy.data.cameras.new("PrinterCamera")
    camera_object = bpy.data.objects.new("PrinterCamera", camera_data)

    scene.collection.objects.link(camera_object)
    scene.camera = camera_object

    # Configure camera
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 4.5

    camera_object.location = (5.0, -8.0, 5.0)

    # Point camera toward the printer
    from mathutils import Vector

    target = Vector((0.0, 0.0, 1.0))
    direction = target - camera_object.location

    camera_object.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    
    scene.camera.data.ortho_scale = 3.8

    body_mat = material("Printer body - warm gray", (0.72, 0.75, 0.77))
    dark_mat = material("Slot and interior", (0.13, 0.16, 0.19))
    door_mat = material("Door front", (0.30, 0.48, 0.62))
    paper_mat = material("Paper", (0.96, 0.96, 0.91))
    accent_mat = material("Accent", (0.12, 0.28, 0.38))

    # Main body. The front of the printer faces -Y.
    body = cube_obj("Printer_Body", (0, 0, 0.65), (1.75, 1.05, 1.25), body_mat, 0.07)
    slot = cube_obj("Paper_Slot", (0, -0.535, 0.83), (1.18, 0.035, 0.10), dark_mat, 0.01)
    trim = cube_obj("Front_Trim", (0, -0.54, 0.45), (1.30, 0.035, 0.06), accent_mat, 0.01)

    # Hinged door: origin is at the lower/front hinge line. Geometry is offset from origin.
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.58, 0.20))
    door = bpy.context.object
    door.name = "Hinged_Door"
    door.dimensions = (1.55, 0.12, 0.62)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    # Move mesh upward so object origin stays at hinge.
    for v in door.data.vertices:
        v.co.z += 0.31
    door.data.materials.append(door_mat)
    door_bevel = door.modifiers.new("Door_soft_edges", "BEVEL")
    door_bevel.width = 0.025
    door_bevel.segments = 2
    door.modifiers.new("Door_normals", "WEIGHTED_NORMAL")
    door.rotation_mode = "XYZ"

    # Paper starts outside and moves into the slot.
    paper = cube_obj("Paper", (0, -0.73, 1.16), (0.78, 0.025, 0.01), paper_mat, 0.003)

    # Camera: fixed, orthographic three-quarter view.
    bpy.ops.object.camera_add(location=(3.1, -4.7, 3.0))
    cam = bpy.context.object
    cam.name = "Fixed_Camera"
    target = Vector((0, -0.05, 0.70))
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    # Lighting is useful for Blender preview; Lottie output uses flat face colors.
    bpy.ops.object.light_add(type="AREA", location=(-3, -4, 5))
    light = bpy.context.object
    light.data.energy = 450
    light.data.shape = "DISK"
    light.data.size = 4

    # Animate door opening from 0 to about 72 degrees around its hinge.
    door.rotation_euler.x = 0.0
    door.keyframe_insert(data_path="rotation_euler", frame=START)
    door.rotation_euler.x = math.radians(-72)
    door.keyframe_insert(data_path="rotation_euler", frame=31)
    door.rotation_euler.x = math.radians(-72)
    door.keyframe_insert(data_path="rotation_euler", frame=END)

    # Paper feeds toward the slot after the door opens.
    paper.location = (0, -0.73, 1.16)
    paper.keyframe_insert(data_path="location", frame=START)
    paper.location = (0, -0.57, 1.02)
    paper.keyframe_insert(data_path="location", frame=END)

    # Keep a pleasant ease-in/ease-out.
    for obj in (door, paper):
        if obj.animation_data and obj.animation_data.action:
            for fc in get_action_fcurves(obj):
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    scene.frame_set(START)
    return scene

def export_material(mat):
    """
    Export a supported Blender material to Lottie-compatible data.

    Priority:
    1. Node tree containing Gradient Texture → Color Ramp
    2. Color Ramp alone
    3. Principled BSDF unlinked Base Color
    4. Legacy / viewport diffuse_color
    """
    if not mat:
        return {"type": "solid", "color": [0.67, 0.70, 0.72]}

    # --- 1. Node-based materials ---
    if getattr(mat, "use_nodes", False) and mat.node_tree:
        result = _parse_shader_node_tree(mat.node_tree)
        if result is not None:
            return result

    # --- 2. Fallback to diffuse / viewport color ---
    c = mat.diffuse_color
    return {
        "type": "solid",
        "color": [float(c[0]), float(c[1]), float(c[2])]
    }


def _parse_shader_node_tree(node_tree):
    """
    Walk the shader node tree looking for Gradient Texture + Color Ramp
    combinations (the most common way to create gradients in Blender).
    """
    nodes = node_tree.nodes

    # Prefer Color Ramp nodes that are driven by a Gradient Texture
    for ramp_node in nodes:
        if ramp_node.type != "VALTORGB":
            continue

        gradient_node = None
        fac_socket = ramp_node.inputs.get("Fac")
        if fac_socket and fac_socket.is_linked:
            from_node = fac_socket.links[0].from_node
            if from_node.type == "TEX_GRADIENT":
                gradient_node = from_node

        # Extract color stops
        stops = []
        for elem in ramp_node.color_ramp.elements:
            col = elem.color          # RGBA
            stops.append({
                "position": round(float(elem.position), 5),
                "color": [
                    round(float(col[0]), 5),
                    round(float(col[1]), 5),
                    round(float(col[2]), 5),
                ],
                # "alpha": round(float(col[3]), 5),   # optional
            })
        stops.sort(key=lambda s: s["position"])

        # Map Blender gradient type → Lottie-friendly type
        grad_type = "linear"
        if gradient_node is not None:
            gtype = gradient_node.gradient_type
            if gtype in {"SPHERICAL", "QUADRATIC_SPHERE", "RADIAL"}:
                grad_type = "radial"
            # LINEAR / QUADRATIC / EASING / DIAGONAL → linear

        return {
            "type": grad_type,
            "colors": stops,
            "gradient_type_blender": getattr(gradient_node, "gradient_type", None),
        }

    # Fallback: unlinked Base Color on Principled BSDF
    for node in nodes:
        if node.type == "BSDF_PRINCIPLED":
            base = node.inputs.get("Base Color")
            if base and not base.is_linked:
                col = base.default_value
                return {
                    "type": "solid",
                    "color": [float(col[0]), float(col[1]), float(col[2])]
                }

    return None

def export_projected_frames(scene):
    cam = scene.camera
    depsgraph = bpy.context.evaluated_depsgraph_get()
    output = {
        "width": WIDTH, "height": HEIGHT, "fps": FPS,
        "frame_start": START, "frame_end": END,
        "faces": {}
    }

    mesh_objects = [o for o in scene.objects if o.type == "MESH" and o.name not in ("")]
    for frame in range(START, END + 1):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for original in mesh_objects:
            obj = original.evaluated_get(depsgraph)
            mesh = obj.to_mesh()
            if not mesh:
                continue
            mesh.calc_loop_triangles()
            matrix = obj.matrix_world
            # Export each evaluated polygon as a stable face key.
            for poly in mesh.polygons:
                key = f"{original.name}__face_{poly.index}"
                mat = obj.material_slots[poly.material_index].material if poly.material_index < len(obj.material_slots) else None
                color = export_material(mat)
                world_pts = [matrix @ mesh.vertices[i].co for i in poly.vertices]
                center = sum(world_pts, Vector()) / len(world_pts)
                normal = (matrix.to_3x3() @ poly.normal).normalized()
                to_camera = (cam.matrix_world.translation - center).normalized()
                visible = normal.dot(to_camera) > 0.015

                pts = []
                depths = []
                for p in world_pts:
                    ndc = world_to_camera_view(scene, cam, p)
                    pts.append([round(ndc.x * WIDTH, 3), round((1.0 - ndc.y) * HEIGHT, 3)])
                    depths.append(float(ndc.z))

                face = {
                    "frame": frame, "points": pts, "color": color,
                    "visible": bool(visible), "depth": sum(depths) / len(depths),
                    "object": original.name
                }
                output["faces"].setdefault(key, {})[str(frame)] = face
            obj.to_mesh_clear()

    OUT.write_text(json.dumps(output, separators=(",", ":")), encoding="utf-8")
    print(f"Exported projected geometry to: {OUT}")

scene = make_scene()

# Save the generated Blender project
blend_path = os.path.join(BLENDER_DIR, "printer_scene.blend")

# Remove previous Blender project
if os.path.exists(blend_path):
    os.remove(blend_path)
    print(f"Removed existing project: {blend_path}")

# Save the newly generated scene
bpy.ops.wm.save_as_mainfile(filepath=blend_path)

print(f"Saved new Blender project: {blend_path}")

export_projected_frames(scene)
