# Pezzi della metropolitana per le mappe, presi dal pacchetto Fab "Modular Subway Tunnels" (Abandoned World,
# licenza Standard, preso gratis il 15/12/2026 sull'account di Leonardo) e rivestiti con materiali di TSDH.
#
#   python3 Tools/ModelForge/fab/subway.py --zip <percorso>/modular_subway_tunnels_meshes.zip
#   python3 Tools/ModelForge/fab/subway.py --zip ... --only metro_tubing,metro_portal
#
# Lo zip FBX di Fab contiene solo le mesh (le texture originali stanno nel .unitypackage): qui ogni materiale del
# pacchetto diventa una delle nostre famiglie (cemento, ghisa arrugginita, vernice scrostata, legno, gomma) con foto
# scansionate di Poly Haven (CC0, scaricate in _photo/) scurite secondo ../ART_DIRECTION.md, proiettate a cubo in metri
# (texture ripetute: nitide anche sui pezzi lunghi 11 m).
#
# Uscita: Sandbox/GameData/Models/Props/metro_*.glb. NON vanno nel repository (e' pubblico e la licenza di Fab non
# permette di ridistribuire gli asset da soli): sono esclusi da .gitignore e si rifanno con questo script. Nel gioco
# finito (la demo) possono stare, dentro il pacchetto del gioco.
#
# Regole dei prop (come ../props): metri, Y in alto nel .glb, lato lungo su X, base all'origine. I pezzi dei tunnel
# sono abbassati di 0.29 m: nel pacchetto il pavimento calpestabile e' a +0.30, nel gioco e' il terreno (y = 0).
import sys, os, math, json, zipfile, tempfile, urllib.request
import numpy as np
import bpy, bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '../../..'))
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
def arg(n, d=None): return ARGV[ARGV.index(n) + 1] if n in ARGV else d
OUTDIR = os.path.join(ROOT, 'Sandbox/GameData/Models/Props')
PHOTO_DIR = os.path.join(HERE, '_photo')
ONLY = arg('--only')
FLOOR = -0.29   # pavimento del pacchetto (+0.30) sul terreno del gioco, 1 cm sopra per non sfarfallare

# famiglia -> (foto Poly Haven, luminosita', saturazione): niente superfici grandi sopra 0.5 lineare, colori spenti
TEX = {
    'Concrete': ('concrete_wall_006', 0.62, 0.55),
    'Floor': ('concrete_floor_worn_001', 0.55, 0.5),
    'Iron': ('rusty_metal_02', 0.4, 0.45),
    'Paint': ('green_metal_rust', 0.5, 0.4),
    'Wood': ('old_planks_02', 0.6, 0.75),
}
RUBBER = (0.018, 0.017, 0.016)

# materiale del pacchetto -> famiglia (per pezzi del nome, minuscolo; il primo che corrisponde)
MATMAP = [
    ('concrete_3', 'Floor'), ('plite', 'Floor'),
    ('concrete', 'Concrete'), ('stucco', 'Concrete'), ('vsh_stairs', 'Concrete'), ('brick', 'Concrete'),
    ('wall_paint', 'Concrete'), ('blackyellow', 'Paint'),
    ('wire', 'Rubber'), ('provod', 'Rubber'), ('light_pack_light', 'Rubber'),
    ('furniture', 'Wood'), ('wood', 'Wood'),
    ('electrical', 'Paint'), ('control', 'Paint'), ('#576', 'Paint'), ('#82', 'Paint'), ('#84', 'Iron'),
    ('disel', 'Paint'), ('pump', 'Paint'), ('fan', 'Paint'), ('metal_shelf', 'Paint'), ('cistern', 'Paint'),
    ('mk2', 'Paint'), ('train', 'Paint'),
]
def family(matname):
    n = (matname or '').lower()
    for key, fam in MATMAP:
        if key in n: return fam
    return 'Iron'   # acciaio arrugginito, ghisa dei tubbing, binari, cancelli

# id nel gioco -> (file nel pacchetto, rotazione attorno all'alto in gradi, perno (x, y) o None = centro, spostamento in alto)
# Il perno e' in coordinate del pacchetto (prima della rotazione). Rotazione 90: il lato lungo (Y del pacchetto) va su X.
ASSETS = {
    # galleria a tubbing di ghisa, 11 m: perno al centro della luce interna (x 3.095), pavimento a y 0
    'metro_tubing': ('Tunnel/SM_Tunnel_tubing_1.FBX', 90, (3.095, 5.5), FLOOR),
    'metro_floor': ('Tunnel/SM_Plane_1.FBX', 90, (0.0, 5.5), FLOOR),
    'metro_rail': ('Tunnel/SM_Railway.FBX', 90, None, 0.01),
    'metro_portal': ('Tunnel/SM_Hermetic_Gates_Door_Way.FBX', 0, None, FLOOR),
    'metro_pillar': ('Support_object/SM_support_concrete.FBX', 0, None, 0.0),
    'metro_beam': ('Support_object/SM_support_concrete_elements_1.FBX', 0, None, 0.0),
    'metro_wagon': ('Train/SM_train_3.FBX', 90, None, 0.0),
    'metro_wagon_b': ('Train/SM_MK2-15.FBX', 90, None, 0.0),
    'metro_flatcar': ('Train/SM_train_1.FBX', 90, None, 0.0),
    'metro_generator': ('Electrical_equipment/SM_disel_generator_Full.FBX', 0, None, 0.0),
    'metro_pump': ('Electrical_equipment/SM_pump.FBX', 0, None, 0.0),
    'metro_cistern': ('Pipes_vent/SM_cistern_big_cistern.FBX', 90, None, 0.0),
    'metro_panel': ('Electrical_equipment/SM_Electrical_Panel_2.FBX', 90, None, 0.0),
    'metro_control': ('Electrical_equipment/SM_Control_panel1.FBX', 0, None, 0.0),
    'metro_fan': ('Electrical_equipment/SM_fan_2.FBX', 0, None, 0.0),
    'metro_crate': ('Wood_box_Workshop/SM_wood_box_1.FBX', 0, None, 0.0),
    'metro_crate_long': ('Wood_box_Workshop/SM_wood_box_2.FBX', 90, None, 0.0),
    'metro_shelving': ('Furniture/SM_furniture_shelving_2.FBX', 90, None, 0.0),
}


# ------------------------------------------------------------------ foto (Poly Haven, CC0)
def ensure_photos():
    """diffusa, ARM (occlusione/ruvidita'/metallo) e normali OpenGL a 1k, piu' la misura reale in metri"""
    os.makedirs(PHOTO_DIR, exist_ok=True)
    dims_p = os.path.join(PHOTO_DIR, 'dimensions.json')
    dims = json.load(open(dims_p)) if os.path.exists(dims_p) else {}
    UA = {'User-Agent': 'SunEngine-ModelForge/1.0'}
    get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
    for pid, _, _ in TEX.values():
        want = {k: os.path.join(PHOTO_DIR, f'{pid}_{k}.jpg') for k in ('diff', 'arm', 'nor')}
        if all(os.path.exists(p) for p in want.values()) and pid in dims: continue
        f = json.loads(get(f'https://api.polyhaven.com/files/{pid}'))
        dims[pid] = json.loads(get(f'https://api.polyhaven.com/info/{pid}')).get('dimensions')
        for k, key in (('diff', 'Diffuse'), ('arm', 'arm'), ('nor', 'nor_gl')):
            open(want[k], 'wb').write(get(f[key]['1k']['jpg']['url']))
        print('foto scaricata', pid)
    json.dump(dims, open(dims_p, 'w'))
    return dims


def graded(pid, gain, sat):
    """la diffusa scurita e spenta (in lineare), salvata accanto"""
    out = os.path.join(PHOTO_DIR, f'{pid}_diff_tsdh.png')
    if os.path.exists(out): return out
    im = bpy.data.images.load(os.path.join(PHOTO_DIR, f'{pid}_diff.jpg'))
    w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(-1, 4)
    lin = np.where(px[:, :3] <= 0.04045, px[:, :3] / 12.92, ((px[:, :3] + 0.055) / 1.055) ** 2.4)
    luma = lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lin = (luma[:, None] + (lin - luma[:, None]) * sat) * gain
    lin = np.minimum(lin, 0.5)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    px[:, :3] = srgb
    im2 = bpy.data.images.new(pid + '_tsdh', w, h); im2.pixels.foreach_set(px.ravel())
    im2.filepath_raw = out; im2.file_format = 'PNG'; im2.save()
    bpy.data.images.remove(im); bpy.data.images.remove(im2)
    return out


def make_material(fam, dims):
    m = bpy.data.materials.new('metro_' + fam); m.use_nodes = True
    nt = m.node_tree; L = nt.links.new
    bs = nt.nodes['Principled BSDF']
    if fam == 'Rubber':
        bs.inputs['Base Color'].default_value = (*RUBBER, 1.0); bs.inputs['Roughness'].default_value = 0.7
        bs.inputs['Metallic'].default_value = 0.0
        return m, 1.0
    pid, gain, sat = TEX[fam]
    def img(path, noncolor):
        im = bpy.data.images.load(path, check_existing=True)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = im
        return t
    L(img(graded(pid, gain, sat), False).outputs['Color'], bs.inputs['Base Color'])
    arm = img(os.path.join(PHOTO_DIR, f'{pid}_arm.jpg'), True)
    sp = nt.nodes.new('ShaderNodeSeparateColor'); L(arm.outputs['Color'], sp.inputs['Color'])
    L(sp.outputs['Green'], bs.inputs['Roughness']); L(sp.outputs['Blue'], bs.inputs['Metallic'])
    # occlusione dalla stessa immagine: il gioco la riconosce come mappa ORM unica
    grp = bpy.data.node_groups.get('glTF Material Output')
    if grp is None:
        grp = bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree')
        grp.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
    gn = nt.nodes.new('ShaderNodeGroup'); gn.node_tree = grp
    L(sp.outputs['Red'], gn.inputs['Occlusion'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); L(img(os.path.join(PHOTO_DIR, f'{pid}_nor.jpg'), True).outputs['Color'], nm.inputs['Color'])
    L(nm.outputs['Normal'], bs.inputs['Normal'])
    size = (dims.get(pid) or [2000])[0] / 1000.0
    return m, max(0.5, size)


# ------------------------------------------------------------------ conversione
def box_uv(ob, tile_of_slot):
    """proiezione a cubo in metri: ogni faccia sull'asse della sua normale, divisa per la misura della foto"""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        t = tile_of_slot.get(f.material_index, 2.0)
        n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        a, b = [(1, 2), (0, 2), (0, 1)][ax]
        s = 1.0 if n[ax] >= 0 else -1.0
        for lp in f.loops:
            co = lp.vert.co
            lp[uv].uv = ((co[a] * (s if ax != 2 else 1.0)) / t, co[b] / t)
    bm.to_mesh(ob.data); bm.free()
    while len(ob.data.uv_layers) > 1: ob.data.uv_layers.remove(ob.data.uv_layers[1])


def convert(gid, path, rot, pivot, dz, dims, mats):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats.clear()
    bpy.ops.import_scene.fbx(filepath=path)
    sc = bpy.context.scene
    for o in sc.objects: o.select_set(False)
    meshes = [o for o in sc.objects if o.type == 'MESH']
    for o in meshes: o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in [o for o in sc.objects if o.type != 'MESH']: bpy.data.objects.remove(o)
    if len(meshes) > 1: bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active; ob.name = gid
    # perno, rotazione, base
    V = np.array([v.co[:] for v in ob.data.vertices])
    lo, hi = V.min(0), V.max(0)
    cx, cy = pivot if pivot else ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
    base = dz if pivot else dz - lo[2]   # con il perno: spostamento puro; senza: la base va a dz
    a = math.radians(rot); ca, sa = math.cos(a), math.sin(a)
    for v in ob.data.vertices:
        x, y, z = v.co.x - cx, v.co.y - cy, v.co.z
        v.co = (x * ca - y * sa, x * sa + y * ca, z + base)
    ob.data.update()
    # materiali: ogni slot del pacchetto -> famiglia di TSDH
    fams = [family(s.material.name if s.material else '') for s in ob.material_slots] or ['Iron']
    order = list(dict.fromkeys(fams))
    remap = {i: order.index(f) for i, f in enumerate(fams)}
    for p in ob.data.polygons: p.material_index = remap.get(p.material_index, 0)
    ob.data.materials.clear()
    tiles = {}
    for i, f in enumerate(order):
        if f not in mats: mats[f] = make_material(f, dims)
        m, t = mats[f]; ob.data.materials.append(m); tiles[i] = t
    box_uv(ob, tiles)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    out = os.path.join(OUTDIR, gid + '.glb')
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                              export_image_format='JPEG', export_jpeg_quality=85)
    V = np.array([v.co[:] for v in ob.data.vertices]); lo, hi = V.min(0), V.max(0)
    print(f'esportato {gid}: {len(V)} vertici, {" + ".join(order)}, misure {hi[0]-lo[0]:.2f} x {hi[2]-lo[2]:.2f} x {hi[1]-lo[1]:.2f} m '
          f'(x da {lo[0]:.2f}, alto da {lo[2]:.2f})')


def main():
    src = arg('--zip') or os.path.expanduser('~/Downloads/modular_subway_tunnels_meshes.zip')
    if not os.path.exists(src): sys.exit(f'manca il pacchetto Fab: {src} (scaricalo da fab.com/library, formato FBX)')
    work = src
    if src.lower().endswith('.zip'):
        work = tempfile.mkdtemp(prefix='fab_subway_')
        zipfile.ZipFile(src).extractall(work)
    root = next((os.path.join(d, n) for d, ds, _ in os.walk(work) for n in ds if n == 'Modular Subway Tunnels Meshes'), work)
    dims = ensure_photos()
    os.makedirs(OUTDIR, exist_ok=True)
    mats = {}
    for gid, (rel, rot, pivot, dz) in ASSETS.items():
        if ONLY and gid not in ONLY.split(','): continue
        path = os.path.join(root, rel)
        if not os.path.exists(path): print('manca', rel); continue
        convert(gid, path, rot, pivot, dz, dims, mats)


main()
