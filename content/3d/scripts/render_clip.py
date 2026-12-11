"""Render an animated GLB as transparent PNG frames with a contact shadow, for a portrait
loop clip on a plain background.

    blender -b -P render_clip.py -- IN.glb OUT_DIR [--stand] [--first 2] [--size 540x960]
                                    [--samples 24] [--light 0.2] [--still-only]
                                    [--stand-yaw 35] [--props JSON]

Writes OUT_DIR/frames/f_####.png (RGBA). The floor is a Cycles shadow catcher at the
lowest point of the clip, so only the character and its shadow are opaque; the caller
lays the frames on one flat colour (retarget_render.sh), which leaves no horizon line.

Views (fixed per kind of exercise; the retargeted character faces -Y, its left is +X):
  floor (default): from the character's left, 55 degrees toward the head, 28 degrees up
  --stand:         from the front, 35 degrees toward the character's left, 8 degrees up
The camera distance is fitted so every frame of the clip stays inside the picture.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = Path(argv[0]), Path(argv[1])


def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


FIRST = int(opt("--first", 2))
LAST = int(opt("--last", 0))  # 0 = to the end of the clip
STILL_ONLY = "--still-only" in argv
STAND = "--stand" in argv
W, H = (int(v) for v in opt("--size", "540x960").split("x"))
SAMPLES = int(opt("--samples", 24))
LIGHT = float(opt("--light", 0.2))  # overall light level; 0.2 matches the source photo's cloth values
MARGIN = 0.07  # share of the half-frame kept free around the character
OUT.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30  # glTF keys are seconds; import at the clip rate
bpy.ops.import_scene.gltf(filepath=str(SRC))
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
meshes = [o for o in scene.objects if o.type == "MESH"]
# Cloth and skin are not metal. AssetFurnace's Finish bakes a metallic map (about 0.25
# everywhere), which made dark cloth reflect the room and read grey; render it at 0.
for m in bpy.data.materials:
    if m.use_nodes:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                for link in list(n.inputs["Metallic"].links):
                    m.node_tree.links.remove(link)
                n.inputs["Metallic"].default_value = 0.0
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)
act = arm.animation_data.action if arm and arm.animation_data and arm.animation_data.action else None
last = int(act.frame_range[1]) if act else 1
scene.frame_start, scene.frame_end = (FIRST, LAST or last) if act else (1, 1)


def world_verts():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in meshes:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        verts = me.vertices
        pts += [mw @ verts[i].co for i in range(0, len(verts), 4)]
        ev.to_mesh_clear()
    return pts


# Every second frame: the union of the body over the clip, for the floor and the framing.
pts = []
for f in range(scene.frame_start, scene.frame_end + 1, 2):
    scene.frame_set(f)
    pts += world_verts()
floor_z = min(p.z for p in pts)
if act and (scene.frame_start, scene.frame_end) != (FIRST, last):
    # Rendering part of the clip (a check still): the floor is still the whole clip's.
    for f in range(FIRST, last + 1, 4):
        scene.frame_set(f)
        floor_z = min([floor_z] + [p.z for p in world_verts()])
if "--props" in argv:
    # A wall or a chair placed where the body touches it (props.py); framed with the body.
    import json
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import props
    pts += props.build(json.loads(opt("--props", "[]")), scene, arm, meshes[0], floor_z,
                       max(p.z for p in pts))
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), floor_z))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
size = max(hi - lo)

# Camera direction.
front, left = Vector((0, -1, 0)), Vector((1, 0, 0))
if STAND:
    yaw, elev = math.radians(float(opt("--stand-yaw", 35))), math.radians(float(opt("--stand-elev", 8)))
    horiz = front * math.cos(yaw) + left * math.sin(yaw)
else:
    yaw, elev = math.radians(float(opt("--floor-yaw", 55))), math.radians(float(opt("--floor-elev", 28)))
    horiz = left * math.cos(yaw) + front * math.sin(yaw)  # the head end is -Y for floor work
view = (horiz * math.cos(elev) + Vector((0, 0, 1)) * math.sin(elev)).normalized()

bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.lens = 50
cam.data.sensor_fit = "AUTO"
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = W, H
sensor = cam.data.sensor_width
half_long = math.atan(sensor / 2 / cam.data.lens)
tan_x = math.tan(half_long) * (W / max(W, H))
tan_y = math.tan(half_long) * (H / max(W, H))


def fits(dist):
    loc = center + view * dist
    fwd = (center - loc).normalized()
    right = fwd.cross(Vector((0, 0, 1))).normalized()
    upv = right.cross(fwd)
    for p in pts[::3]:
        v = p - loc
        z = v.dot(fwd)
        if z <= 0:
            return False
        if abs(v.dot(right)) / z > tan_x * (1 - MARGIN) or abs(v.dot(upv)) / z > tan_y * (1 - MARGIN):
            return False
    return True


near, far = size * 0.2, size * 20
for _ in range(40):
    mid = (near + far) / 2
    if fits(mid):
        far = mid
    else:
        near = mid
cam.location = center + view * far
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()

# Shadow-catcher floor: invisible itself, it keeps only the shadows on it.
bpy.ops.mesh.primitive_plane_add(size=size * 40, location=(center.x, center.y, floor_z))
floor = bpy.context.object
floor.is_shadow_catcher = True

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.76, 0.78, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.35 * LIGHT


def area(name, loc, energy, sz):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.object
    light.name = name
    light.data.energy = energy
    light.data.size = sz
    light.rotation_euler = (center - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


h = max(hi.z - floor_z, 0.3)
side = Vector((-horiz.y, horiz.x, 0))
area("key", center + horiz * 2.6 * h + side * 0.6 * h + Vector((0, 0, 3.0 * h)), LIGHT * 450 * h * h / 0.72, 3.5 * h)
area("fill", center - side * 3.0 * h + horiz * 1.0 * h + Vector((0, 0, 1.6 * h)), LIGHT * 120 * h * h / 0.72, 4.5 * h)
area("rim", center - horiz * 3.0 * h + Vector((0, 0, 3.4 * h)), LIGHT * 200 * h * h / 0.72, 2.4 * h)

scene.render.engine = "CYCLES"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.denoising_use_gpu = True
scene.render.use_persistent_data = True
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    # Background compiling of specialised Metal kernels crashed Blender 5.2.3 mid-render.
    prefs.kernel_optimization_level = "OFF"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    scene.cycles.device = "GPU"
except Exception as exc:  # CPU still works, only slower
    print("GPU not available:", exc)
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"

scene.frame_set(scene.frame_start)
scene.render.filepath = str(OUT / "still.png")
bpy.ops.render.render(write_still=True)
if not STILL_ONLY and act:
    scene.render.filepath = str(OUT / "frames" / "f_")
    bpy.ops.render.render(animation=True)
print("RENDER_DONE", f"floor {floor_z:.4f}", f"camera distance {far:.3f}", scene.frame_start, scene.frame_end)
