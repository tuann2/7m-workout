"""blender -b -P render_views.py -- IN.glb OUT.png [yaw_degrees]"""
import sys, math, bpy
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
yaw = float(a[2]) if len(a) > 2 else 0.0
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
ms = [o for o in bpy.context.scene.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
c = (lo + hi) / 2; h = hi.z - lo.z
sc = bpy.context.scene
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.8, 0.82, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.55
# glTF imports are +Y forward after Blender's axis conversion is -Y facing camera; try -Y.
d = Vector((math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)), 0))
loc = c + d * h * 2.2
bpy.ops.object.camera_add(location=loc); cam = bpy.context.object
cam.rotation_euler = (c - loc).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = 50; sc.camera = cam
bpy.ops.object.light_add(type="AREA", location=loc + Vector((1, 0, 2))); L = bpy.context.object
L.data.energy = 250; L.data.size = 4; L.rotation_euler = (c - L.location).to_track_quat("-Z", "Y").to_euler()
sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 540, 960
sc.view_settings.view_transform = "Standard"; sc.render.filepath = a[1]
bpy.ops.render.render(write_still=True)
