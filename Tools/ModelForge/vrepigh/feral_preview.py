# Anteprima delle clip del Feral: python feral_preview.py <nome azione> <out.png> [fotogrammi] [angolo] [modello.glb]
# Mette il modello del Feral sulle ossa della clip (feral_anims.blend) e fa una fila di fotogrammi.
import sys, os, math, bpy, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
clip, out = a[0], a[1]; n = int(a[2]) if len(a) > 2 else 6; ang = float(a[3]) if len(a) > 3 else 90.0
model = a[4] if len(a) > 4 else os.path.join(HERE, '../../../Sandbox/GameData/Models/Characters/vrepigh/variants/vrepighs_feral_pig.glb')
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, 'feral_anims.blend'))
act = bpy.data.actions['feral ' + clip]
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=model)
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
arm.animation_data_create(); arm.animation_data.action = act
try: arm.animation_data.action_slot = act.slots[0]
except Exception: pass
sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.35, 0.35, 0.38, 1)
for nm, rot, en in (('k', (50, 0, 30), 4.0), ('f', (60, 0, -120), 1.5)):
    l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, 'SUN')); l.data.energy = en; l.rotation_euler = [math.radians(x) for x in rot]; sc.collection.objects.link(l)
bpy.ops.mesh.primitive_plane_add(size=6)
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
ar = math.radians(ang); look = np.array([0, -0.2, 0.7]); dist = 3.4
loc = look + np.array([math.sin(ar) * dist, -math.cos(ar) * dist, 0.25]); cam.location = loc; dd = look - loc
cam.rotation_euler = (math.pi / 2 + math.atan2(dd[2], math.hypot(dd[0], dd[1])), 0, math.atan2(-dd[0], dd[1]))
sc.render.resolution_x, sc.render.resolution_y = 380, 520
from PIL import Image
f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
tiles = []
for i in range(n):
    fr = f0 + round((f1 - f0) * i / n)
    sc.frame_set(fr)
    p = f'/tmp/_fp{i}.png'; sc.render.filepath = p; bpy.ops.render.render(write_still=True); tiles.append(Image.open(p).convert('RGB'))
im = Image.new('RGB', (sum(t.width for t in tiles), 520)); x = 0
for t in tiles: im.paste(t, (x, 0)); x += t.width
im.save(out); print('anteprima', out)
