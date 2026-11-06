"""Render an animated GLB as a loop clip, plus a few stills.

    blender -b -P render_clip.py -- IN.glb OUT_DIR [--first 2] [--still-only]

Floor goes under the lowest point of the mesh over the clip. The camera looks at the
body from the side, 35 degrees toward the head, slightly above.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = Path(argv[0]), Path(argv[1])
FIRST = int(argv[argv.index("--first") + 1]) if "--first" in argv else 2
STILL_ONLY = "--still-only" in argv
STAND = "--stand" in argv  # upright exercise: camera from the front, 35 degrees to the side
OUT.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30  # glTF keys are seconds; import at the clip rate
bpy.ops.import_scene.gltf(filepath=str(SRC))
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
meshes = [o for o in scene.objects if o.type == "MESH"]
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)

act = arm.animation_data.action if arm and arm.animation_data and arm.animation_data.action else None
last = int(act.frame_range[1]) if act else 1
scene.frame_start, scene.frame_end = (FIRST, last) if act else (1, 1)
scene.render.fps = 30


def world_verts():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in meshes:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        pts += [mw @ v.co for v in me.vertices]
        ev.to_mesh_clear()
    return pts


# Sample the clip: lowest point, and body extent at the first frame.
lows, samples = [], {}
for f in range(scene.frame_start, scene.frame_end + 1, 3):
    scene.frame_set(f)
    pts = world_verts()
    lows.append(min(p.z for p in pts))
    samples[f] = pts
floor_z = min(lows)
scene.frame_set(scene.frame_start)
pts = samples[scene.frame_start]
xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
center = Vector(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2))
span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
long_axis = Vector((1, 0, 0)) if span_x >= span_y else Vector((0, 1, 0))
# Head end: the end of the long axis whose points sit higher.
proj = [(p - center).dot(long_axis) for p in pts]
pos_hi = max((p.z for p, d in zip(pts, proj) if d > 0), default=0)
neg_hi = max((p.z for p, d in zip(pts, proj) if d < 0), default=0)
head_dir = long_axis if pos_hi > neg_hi else -long_axis
side = Vector((-head_dir.y, head_dir.x, 0))
length = max(span_x, span_y, max(zs) - min(zs))

# Per-frame gap report: lowest point of each end of the body above the floor.
report = []
for f, ps in samples.items():
    hd = [p.z - floor_z for p in ps if (p - center).dot(head_dir) > length * 0.25]
    ft = [p.z - floor_z for p in ps if (p - center).dot(head_dir) < -length * 0.35]
    report.append((f, min(hd) if hd else -1, min(ft) if ft else -1))
with open(OUT / "floor_report.txt", "w") as fh:
    fh.write(f"floor_z {floor_z:.4f}; per sampled frame: lowest head-end point, lowest foot-end point (m above floor)\n")
    for f, h, t in report:
        fh.write(f"{f:4d} {h:.3f} {t:.3f}\n")

# Floor
bpy.ops.mesh.primitive_plane_add(size=200, location=(center.x, center.y, floor_z))
floor = bpy.context.object
mat = bpy.data.materials.new("floor")
mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.28, 0.285, 0.29, 1)
bsdf.inputs["Roughness"].default_value = 0.8
floor.data.materials.append(mat)

# World: soft grey
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.76, 0.78, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.35

# Camera: side view, turned toward the head, a little above (floor work);
# or for upright work, from the front (the rig faces -Y after glTF import), 35 degrees off.
if STAND:
    height = max(zs) - floor_z
    front = Vector((0, -1, 0))
    side = Vector((1, 0, 0))
    head_dir = front
    aim = Vector((center.x, center.y, floor_z + height * 0.5))
    yaw_dir = (front * math.cos(math.radians(35)) + side * math.sin(math.radians(35))).normalized()
    dist = height * 2.9
    cam_loc = aim + yaw_dir * dist + Vector((0, 0, height * 0.12))
else:
    aim = Vector((center.x, center.y, floor_z + 0.3))
    yaw_dir = (side * math.cos(math.radians(35)) + head_dir * math.sin(math.radians(35))).normalized()
    dist = 2.5
    cam_loc = aim + yaw_dir * dist + Vector((0, 0, 0.45))
bpy.ops.object.camera_add(location=cam_loc)
cam = bpy.context.object
cam.data.lens = 42
direction = aim - cam_loc
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam


def area(name, loc, energy, size):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.object
    light.name = name
    light.data.energy = energy
    light.data.size = size
    light.rotation_euler = (aim - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


area("key", aim + yaw_dir * 2.5 + side * 0.5 + Vector((0, 0, 2.5)), 450, 3)
area("fill", aim - side * 3 + head_dir * 1 + Vector((0, 0, 1.5)), 120, 4)
area("rim", aim - yaw_dir * 3 + Vector((0, 0, 3)), 200, 2)

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 960, 540
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "PNG"

# Stills: top and bottom of the first rep.
for label, f in (("still_top", scene.frame_start), ("still_bottom", scene.frame_start + 30)):
    if f <= scene.frame_end:
        scene.frame_set(f)
        scene.render.filepath = str(OUT / f"{label}.png")
        bpy.ops.render.render(write_still=True)

if not STILL_ONLY and act:
    scene.render.filepath = str(OUT / "frames" / "f_")
    bpy.ops.render.render(animation=True)
print("RENDER_DONE", floor_z, scene.frame_start, scene.frame_end)
