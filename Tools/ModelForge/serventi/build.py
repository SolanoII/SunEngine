# Fratelli Serventi dell'Ordo Domus Humilitatis (Dienende Brüder, "Graumäntler"): tecnici, ingegneri, artiglieri.
#
#   python Tools/ModelForge/serventi/build.py --variant knecht           -> footman/variants/ordo_knecht.glb
#   python Tools/ModelForge/serventi/build.py --variant halbbruder       -> footman/variants/ordo_halbbruder.glb
#   python Tools/ModelForge/serventi/build.py --variant buechsenmeister  -> footman/variants/ordo_buechsenmeister.glb
#   --fast (senza cottura)
#
# Non hanno passato la Trascrizione (il DNA riscritto dal Vanguardio dell'Ordine): sono umani, sul corpo umano del gioco,
# con armature da umano. Il segno della casta e' il mantello grigio con la croce a tau (mezza croce) nera.
#  - Knecht: servo e manovale, il gradino piu' basso. Niente mantello (il grigio si guadagna): camiciotto di tela,
#    passamontagna e berretto di lana, cordone in vita, sacco sulla schiena. Sbloccabili: cappuccio con gli occhialoni,
#    gerla dei mattoni, grembiule di cuoio.
#  - Halbbruder: tuta da lavoro, giubba di lana grigia, cappuccio con gli occhialoni e il respiratore, mantelletta grigia,
#    cinturone degli attrezzi. Sbloccabili: elmetto da cantiere, grembiule di cuoio, ginocchiere, bracciali isolanti.
#  - Büchsenmeister: maestro d'artiglieria. Giubba grigia, corazza a piastre col tau, spallacci, elmetto con le cuffie
#    contro lo scoppio, mantello grigio lungo, schinieri, zaino delle munizioni. Sbloccabili: elmetto pesante,
#    bandoliera dei proiettili, bracciali rigidi, cosciali.
# Costruito con gli stessi attrezzi della League Security (Tools/ModelForge/security/build.py, copiati qui).
import sys, os, json, math
import numpy as np
import bpy, bmesh
from mathutils import Vector
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import photo_lib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '../../..'))
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
def arg(n, d=None): return ARGV[ARGV.index(n) + 1] if n in ARGV else d

VAR = arg('--variant', 'halbbruder')
assert VAR in ('knecht', 'halbbruder', 'buechsenmeister'), VAR
BM = VAR == 'buechsenmeister'
KN = VAR == 'knecht'
UNIT = 'ordo_' + VAR
CHARS = os.path.join(ROOT, 'Sandbox/GameData/Models/Characters/footman')
OUT = os.path.abspath(arg('--out', os.path.join(CHARS, 'variants', UNIT + '.glb')))
TEX = int(arg('--tex', '2048'))
FAST = '--fast' in ARGV
TEXOUT = arg('--textures')
PREFIX = 'mixamorig1:'

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
COL = SC.collection
PARTS = []      # [oggetto, pesi ({osso: peso} | 'near' | funzione), materiale, da specchiare]
PART_TAG = {}
TAGS = ['']


class tagged:
    """parte accendibile: i pezzi costruiti qui dentro finiscono in mesh 'SC_<materiale>@<parte>'"""
    def __init__(self, tag): self.tag = tag
    def __enter__(self): self.n = len(PARTS)
    def __exit__(self, *a):
        if self.tag not in TAGS: TAGS.append(self.tag)
        for p in PARTS[self.n:]: PART_TAG[p[0].name] = self.tag


def activate(ob):
    for o in bpy.context.view_layer.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob


def link(name, verts, faces):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(int(i) for i in f) for f in faces]); me.update()
    ob = bpy.data.objects.new(name, me); COL.objects.link(ob)
    return ob


def bake_modifiers(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data; ob.modifiers.clear(); ob.data = me; bpy.data.meshes.remove(old)


def norm(v): v = np.asarray(v, float); return v / max(np.linalg.norm(v), 1e-9)


def frame(z, hint=(0, 0, 1)):
    ez = norm(z); h = np.asarray(hint, float)
    if abs(ez @ norm(h)) > 0.95: h = np.array([0, -1.0, 0]) if abs(ez[1]) < 0.9 else np.array([1.0, 0, 0])
    ex = norm(np.cross(h, ez)); ey = np.cross(ez, ex)
    return ex, ey, ez


def sp(t, e): return np.sign(t) * np.abs(t) ** e
def mid(a, b, t=0.5): return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t
def smooth01(x): x = np.clip(x, 0.0, 1.0); return x * x * (3 - 2 * x)


FWD = np.array([0, -1.0, 0]); RIGHT = np.array([1.0, 0, 0]); UP = np.array([0, 0, 1.0]); BACK = -FWD
AX = (RIGHT, BACK, UP)      # assi del mondo come terna (x, y, z) per i gusci


def add_part(ob, w, mat, mirror=False):
    PARTS.append([ob, w, mat, mirror])
    return ob


# ------------------------------------------------------------------ corpo del gioco
def import_body():
    bpy.ops.import_scene.gltf(filepath=os.path.join(CHARS, 'model.glb'))
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    body = bpy.data.objects['Body']
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o is not body: bpy.data.objects.remove(o, do_unlink=True)
    return arm, body


ARM, BODY = import_body()
J = {b.name.split(':')[1]: np.array(ARM.matrix_world @ b.head_local) for b in ARM.data.bones}
BV = np.array([v.co[:] for v in BODY.data.vertices])
BN = np.array([v.normal[:] for v in BODY.data.vertices])
_bnames = [g.name.split(':')[-1] for g in BODY.vertex_groups]
BDOM = []
for v in BODY.data.vertices:
    gs = sorted(v.groups, key=lambda g: -g.weight)
    BDOM.append(_bnames[gs[0].group] if gs else '')
BDOM = np.array(BDOM)
from scipy.spatial import cKDTree
BKD = cKDTree(BV)
ORIG_GROUPS = [[(BODY.vertex_groups[g.group].name, g.weight) for g in v.groups] for v in BODY.data.vertices]
TORSO_B = {'Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'LeftShoulder', 'RightShoulder'}
IS_TORSO = np.array([d in TORSO_B for d in BDOM])
print('corpo', len(BV), 'vertici; testa', J['Head'], 'anca', J['Hips'])


def torso_ext(z, h=0.014, xmax=0.17):
    """mezza larghezza, y davanti, y dietro del busto alla quota z"""
    m = (np.abs(BV[:, 2] - z) < h) & IS_TORSO & (np.abs(BV[:, 0]) < xmax)
    P = BV[m]
    if len(P) < 4: return None
    return abs(P[:, 0]).max(), P[:, 1].min(), P[:, 1].max()


def hug(z, n=32, off=0.02, h=0.016, mask=None, yc=None, xc=0.0, minr=0.0):
    """anello che abbraccia il corpo alla quota z (angolo 0 = davanti, poi verso +x), staccato di 'off'"""
    m = np.abs(BV[:, 2] - z) < h
    if mask is not None: m &= mask
    P = BV[m]
    if yc is None: yc = 0.5 * (P[:, 1].min() + P[:, 1].max())
    d = P[:, :2] - np.array([xc, yc])
    ang = np.arctan2(d[:, 0], -d[:, 1]) % (2 * math.pi)
    rad = np.linalg.norm(d, axis=1)
    R = np.zeros(n)
    for k in range(n):
        a = 2 * math.pi * k / n
        dd = np.abs((ang - a + math.pi) % (2 * math.pi) - math.pi)
        sel = dd < 2.2 * math.pi / n
        R[k] = rad[sel].max() if sel.any() else 0.0
    for k in range(n):
        if R[k] <= 0: R[k] = max(R[(k - 1) % n], R[(k + 1) % n])
    for _ in range(2): R = np.maximum(R, 0.5 * (np.roll(R, 1) + np.roll(R, -1)))   # niente rientranze strette
    R = np.maximum(R + off, minr)
    out = []
    for k in range(n):
        a = 2 * math.pi * k / n
        out.append((xc + math.sin(a) * R[k], yc - math.cos(a) * R[k], z))
    return np.array(out)


def limb_fit(bone, P0, P1, ts, kd, margin=0.02, band=0.02):
    """sezioni misurate attorno a un osso: per ogni t (centro, mezza larghezza, mezza profondita') nel piano (sd, kd)"""
    P0 = np.asarray(P0, float); P1 = np.asarray(P1, float); ax = P1 - P0; L = np.linalg.norm(ax); ax = ax / L
    kd = norm(np.asarray(kd, float) - ax * (np.asarray(kd) @ ax)); sd = np.cross(ax, kd)
    sel = np.array([d.startswith(bone) for d in BDOM]) if bone else np.ones(len(BV), bool)
    Q = BV[sel] - P0; tt = Q @ ax / L
    out = []
    for t in ts:
        m = np.abs(tt - t) < band / L
        if m.sum() < 4: m = np.abs(tt - t) < 2.5 * band / L
        q = Q[m]; u = q @ sd; w = q @ kd
        cu = 0.5 * (u.min() + u.max()); cw = 0.5 * (w.min() + w.max())
        c = P0 + ax * t * L + sd * cu + kd * cw
        out.append((c, 0.5 * (u.max() - u.min()) + margin, 0.5 * (w.max() - w.min()) + margin))
    return out, kd, sd, ax


# ------------------------------------------------------------------ primitive
def superq(center, axes, r, pu=3.0, pv=3.0, u=(-math.pi, math.pi), v=(-math.pi / 2, math.pi / 2), nu=48, nv=24, taper=(0.0, 0.0), keel=0.0, flare=0.0):
    ex, ey, ez = axes; a, b, c = r
    full = abs((u[1] - u[0]) - 2 * math.pi) < 1e-6
    U = np.linspace(u[0], u[1], nu, endpoint=not full)
    W = np.linspace(v[0], v[1], nv + 1)
    V = []
    for w in W:
        cw = sp(math.cos(w), 2 / pv); sw = sp(math.sin(w), 2 / pv)
        for uu in U:
            lx = a * cw * sp(math.cos(uu), 2 / pu); ly = b * cw * sp(math.sin(uu), 2 / pu); lz = c * sw
            t = lz / c
            lx *= 1 + taper[0] * t + flare * t * t; ly *= 1 + taper[1] * t + flare * t * t
            if keel and ly < 0: ly -= keel * max(0.0, 1 - abs(lx) / a) ** 1.3 * (1 - 0.6 * t * t)
            V.append(np.asarray(center) + ex * lx + ey * ly + ez * lz)
    F = []
    n = len(U)
    for i in range(nv):
        for j in range(n if full else n - 1):
            j2 = (j + 1) % n
            F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
    return np.array(V), F, full


def orient_out(ob, center):
    me = ob.data; me.update()
    s = 0.0
    for p in me.polygons: s += (Vector(p.center) - Vector(center)).dot(p.normal) * p.area
    if s < 0:
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()


def shade(ob, angle=0.6):
    for p in ob.data.polygons: p.use_smooth = True
    activate(ob)
    try: bpy.ops.object.shade_smooth_by_angle(angle=angle)
    except Exception: pass


def finish(ob, thick=0.0, bevel=0.0, smooth=0.6, offset=-1.0):
    if thick > 0:
        m = ob.modifiers.new('s', 'SOLIDIFY'); m.thickness = thick; m.offset = offset; m.use_even_offset = True; m.use_rim = True
    if bevel > 0:
        m = ob.modifiers.new('b', 'BEVEL'); m.width = bevel; m.segments = 3; m.limit_method = 'ANGLE'; m.angle_limit = math.radians(30); m.profile = 0.6
    bake_modifiers(ob)
    shade(ob, smooth)


def hard(ob, thick, bevel, smooth=0.35, rnd=0.0):
    """lamiera: pieghe arrotondate, spessore verso l'interno, smusso netto sui bordi"""
    if rnd > 0:
        m = ob.modifiers.new('r', 'BEVEL'); m.width = rnd; m.segments = 3; m.limit_method = 'ANGLE'; m.angle_limit = math.radians(18)
        m.profile = 0.5; m.use_clamp_overlap = True
    if thick > 0:
        m = ob.modifiers.new('s', 'SOLIDIFY'); m.thickness = thick; m.offset = -1.0; m.use_even_offset = True; m.use_rim = True
        bevel = min(bevel, thick * 0.3)
    if bevel > 0:
        m = ob.modifiers.new('b', 'BEVEL'); m.width = bevel; m.segments = 2; m.limit_method = 'ANGLE'; m.angle_limit = math.radians(25 if rnd <= 0 else 50)
        m.profile = 0.7; m.miter_outer = 'MITER_ARC'
    bake_modifiers(ob)
    shade(ob, smooth)


def shell(name, w, center, axes, r, pu=3, pv=3, u=(-math.pi, math.pi), v=(-math.pi / 2, math.pi / 2), thick=0.02, bevel=0.004,
          mat='Plate', nu=40, nv=20, closed=False, taper=(0.0, 0.0), keel=0.0, flare=0.0, mirror=False, smooth=0.6):
    center = np.asarray(center, float)
    V, F, full = superq(center, axes, r, pu, pv, u, v, nu, nv, taper, keel, flare)
    ob = link(name, V, F)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(ob.data); bm.free()
    orient_out(ob, center)
    finish(ob, 0.0 if closed else thick, bevel, smooth)
    return add_part(ob, w, mat, mirror)


def block(name, w, center, axes, r, p=8.0, mat='Trim', bevel=0.0, taper=(0.0, 0.0), keel=0.0, mirror=False, nu=28, nv=14):
    return shell(name, w, center, axes, r, pu=p, pv=p, closed=True, bevel=bevel, mat=mat, nu=nu, nv=nv, taper=taper, keel=keel, mirror=mirror)


def cylinder(name, w, a, b, r, mat='Steel', mirror=False, sides=20, bevel=0.002):
    """cilindro chiuso da a a b"""
    a = np.asarray(a, float); b = np.asarray(b, float)
    ex, ey, ez = frame(b - a)
    V, F = [], []
    for end in (a, b):
        for k in range(sides):
            t = 2 * math.pi * k / sides
            V.append(end + (ex * math.cos(t) + ey * math.sin(t)) * r)
    for k in range(sides):
        F.append((k, (k + 1) % sides, sides + (k + 1) % sides, sides + k))
    F.append(tuple(range(sides))[::-1]); F.append(tuple(range(sides, 2 * sides)))
    ob = link(name, V, F); orient_out(ob, mid(a, b))
    finish(ob, 0, bevel, 0.7)
    return add_part(ob, w, mat, mirror)


def ring(name, w, center, axes, r, tube_r, mat='Trim', nu=40, mirror=False):
    ex, ey, ez = axes; V = []; F = []; nv = 10
    for i in range(nu):
        a = 2 * math.pi * i / nu; d = ex * math.cos(a) + ey * math.sin(a)
        for j in range(nv):
            b = 2 * math.pi * j / nv
            V.append(np.asarray(center) + d * (r + tube_r * math.cos(b)) + ez * tube_r * math.sin(b))
    for i in range(nu):
        for j in range(nv):
            F.append((i * nv + j, i * nv + (j + 1) % nv, ((i + 1) % nu) * nv + (j + 1) % nv, ((i + 1) % nu) * nv + j))
    ob = link(name, V, F); finish(ob, 0, 0, 1.0)
    return add_part(ob, w, mat, mirror)


def tube(name, pts, r, w='near', mat='Trim', sides=10, ribs=0, mirror=False, closed=False):
    pts = [np.asarray(q, float) for q in pts]
    if closed: pts = pts + [pts[0]]
    P = []
    for a_, b_ in zip(pts[:-1], pts[1:]):
        for t in np.linspace(0, 1, 5, endpoint=False): P.append(a_ * (1 - t) + b_ * t)
    P.append(pts[-1]); P = np.array(P)
    V, F = [], []
    for i, c in enumerate(P):
        tng = norm(P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)])
        ex, ey, _ = frame(tng)
        rr = r * (1.3 if ribs and i % ribs == 0 else 1.0)
        for k in range(sides):
            a_ = 2 * math.pi * k / sides
            V.append(c + (ex * math.cos(a_) + ey * math.sin(a_)) * rr)
    for i in range(len(P) - 1):
        for k in range(sides):
            F.append((i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k))
    ob = link(name, V, F); finish(ob, 0, 0, 1.0)
    return add_part(ob, w, mat, mirror)


def rivets(name, w, pts, normals, r=0.0065, mat='Steel', mirror=False):
    V, F = [], []
    for p_, n_ in zip(pts, normals):
        ex, ey, ez = frame(n_)
        base = len(V)
        for i in range(4):
            vv = (i / 3) * math.pi / 2
            for k in range(8):
                a_ = 2 * math.pi * k / 8
                V.append(np.asarray(p_) + (ex * math.cos(a_) + ey * math.sin(a_)) * r * math.cos(vv) + ez * r * 0.6 * math.sin(vv))
        for i in range(3):
            for k in range(8):
                F.append((base + i * 8 + k, base + i * 8 + (k + 1) % 8, base + (i + 1) * 8 + (k + 1) % 8, base + (i + 1) * 8 + k))
    ob = link(name, V, F)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.to_mesh(ob.data); bm.free()
    finish(ob, 0, 0, 1.0)
    return add_part(ob, w, mat, mirror)


def loft(name, w, rings, closed=True, thick=0.02, bevel=0.003, mat='Plate', center=None, cap_top=False, smooth=0.35, rnd=0.012,
         rims=None, rim_r=None, rim_mat='Steel', mirror=False, soft=False):
    rings = [np.asarray(r, float) for r in rings]; n = len(rings[0]); nr = len(rings)
    V = np.concatenate(rings); F = []
    for i in range(nr - 1):
        for j in range(n if closed else n - 1):
            j2 = (j + 1) % n
            F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
    if cap_top and closed: F.append(tuple(range((nr - 1) * n, nr * n)))
    ob = link(name, V, F)
    orient_out(ob, np.asarray(center, float) if center is not None else V.mean(0))
    if soft:
        if thick > 0:
            m = ob.modifiers.new('s', 'SOLIDIFY'); m.thickness = thick; m.offset = -1.0; m.use_even_offset = True; m.use_rim = True
        m = ob.modifiers.new('sub', 'SUBSURF'); m.levels = 1
        bake_modifiers(ob); shade(ob, 1.2)
    else:
        hard(ob, thick, bevel, smooth, rnd)
    add_part(ob, w, mat, mirror)
    if rims:
        rr = rim_r or max(0.005, thick * 0.45)
        lines = []
        if rims in ('all', 'ends', 'bottom'): lines.append(list(rings[0]) + ([rings[0][0]] if closed else []))
        if rims in ('all', 'ends', 'top'): lines.append(list(rings[-1]) + ([rings[-1][0]] if closed else []))
        if rims in ('all', 'sides') and not closed: lines += [[r_[0] for r_ in rings], [r_[-1] for r_ in rings]]
        for k_, l_ in enumerate(lines): tube(f'{name}Rim{k_}', l_, rr, w=w, mat=rim_mat, sides=8, mirror=mirror)
    return ob


def octo(a, b, c=0.36, keel=0.0):
    """sezione a rettangolo smussato con la chiglia: 0 = centro davanti (-y), poi verso +x"""
    ca, cb = a * c, b * c
    return np.array([(0, -b - keel), (a - ca, -b), (a, -b + cb), (a, b - cb), (a - ca, b), (0, b),
                     (-a + ca, b), (-a, b - cb), (-a, -b + cb), (-a + ca, -b)], float)


def sect(c, kd, sd, a, b, cc=0.36, keel=0.0):
    c = np.asarray(c, float)
    return np.array([c + sd * x - kd * y for x, y in octo(a, b, cc, keel)])


FRONT_IDX = [8, 9, 0, 1, 2]          # davanti, da fianco a fianco
FRONT_WIDE = [7, 8, 9, 0, 1, 2, 3]
BACK_IDX = [3, 4, 5, 6, 7]


def body_shell(name, keep, off, mat, thick=0.0, smooth_iter=6, smooth_fac=0.6, w='near', drop_small=True):
    """guscio preso dalla pelle del corpo (facce con tutti i vertici dentro 'keep'), staccato di 'off' lungo le normali,
    lisciato (niente muscoli sotto il cuoio) e con lo spessore: giubba, guanti, stivali"""
    keepv = keep(BV)
    me = BODY.data
    faces = [p for p in me.polygons if all(keepv[i] for i in p.vertices)]
    used = sorted({i for p in faces for i in p.vertices})
    remap = {o: k for k, o in enumerate(used)}
    V = BV[used] + BN[used] * off
    F = [tuple(remap[i] for i in p.vertices) for p in faces]
    ob = link(name, V, F)
    if drop_small:   # via le isole minuscole lasciate dal taglio
        bm = bmesh.new(); bm.from_mesh(ob.data)
        seen = set(); kill = []
        for f in bm.faces:
            if f.index in seen: continue
            stack = [f]; isl = []
            seen.add(f.index)
            while stack:
                g = stack.pop(); isl.append(g)
                for e in g.edges:
                    for h in e.link_faces:
                        if h.index not in seen: seen.add(h.index); stack.append(h)
            if len(isl) < 40: kill += isl
        bmesh.ops.delete(bm, geom=list(set(kill)), context='FACES'); bm.to_mesh(ob.data); bm.free()
    if smooth_iter:
        m = ob.modifiers.new('sm', 'SMOOTH'); m.factor = smooth_fac; m.iterations = smooth_iter
    if thick > 0:
        m = ob.modifiers.new('s', 'SOLIDIFY'); m.thickness = thick; m.offset = 1.0; m.use_even_offset = True; m.use_rim = True
    bake_modifiers(ob); shade(ob, 1.0)
    return add_part(ob, w, mat)


def band(name, w, pts, outs, width, thick=0.006, mat='Strap', mirror=False):
    """cinghia piatta lungo una polilinea: 'outs' = verso fuori in ogni punto"""
    pts = [np.asarray(p, float) for p in pts]; outs = [norm(o) for o in outs]
    V, F = [], []
    for i, (p, o) in enumerate(zip(pts, outs)):
        t = norm(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        s = norm(np.cross(o, t))
        V += [p - s * width / 2, p + s * width / 2]
    for i in range(len(pts) - 1): F.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    ob = link(name, V, F)
    orient_out(ob, np.mean(pts, 0) - np.mean(outs, 0) * 0.2)
    finish(ob, thick, 0.0015, 0.8, offset=1.0)
    return add_part(ob, w, mat, mirror)


def star8(name, w, center, normal, up, r_out, r_in, depth=0.005, mat='Trim', mirror=False):
    """stella a otto punte in rilievo (le otto regioni della galassia): emblema della Lega"""
    ez = norm(normal); ey = norm(np.asarray(up) - ez * (np.asarray(up) @ ez)); ex = np.cross(ey, ez)
    pts = []
    for k in range(16):
        a = math.pi / 2 + k * math.pi / 8
        rr = (r_out if k % 4 == 0 else r_out * 0.62) if k % 2 == 0 else r_in
        pts.append(np.asarray(center) + (ex * math.cos(a) + ey * math.sin(a)) * rr)
    pts = np.array(pts); n = len(pts)
    top = pts + ez * depth
    V = [np.asarray(center) + ez * depth * 1.6] + list(top) + list(pts)
    F = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)] + [(1 + i, 1 + n + i, 1 + n + (i + 1) % n, 1 + (i + 1) % n) for i in range(n)]
    ob = link(name, V, F); orient_out(ob, np.asarray(center) - ez * 0.05)
    finish(ob, 0, 0.0008, 0.3)
    return add_part(ob, w, mat, mirror)


# ================================================================== pezzi
def W(**k): return {b: float(x) for b, x in k.items()}


def build_suit_and_gloves():
    """tuta balistica = la pelle del corpo; via la testa (sta nell'elmo), mani = guanti, piedi = negli stivali"""
    me = BODY.data
    bm = bmesh.new(); bm.from_mesh(me)
    head = np.array([d in ('Head', 'HeadTop_End') for d in BDOM]) | (BV[:, 2] > 1.585)
    foot = (BV[:, 2] < 0.22) & (np.abs(BV[:, 0]) > 0.03)   # dentro gli stivali
    bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if all(head[v.index] for v in f.verts) or all(foot[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(me); bm.free()
    # due materiali sul corpo: tuta e guanti (mani)
    suit = bpy.data.materials.new('SC_Suit'); glove = bpy.data.materials.new('SC_Glove')
    me.materials.clear(); me.materials.append(suit); me.materials.append(glove)
    vg = {g.index: g.name.split(':')[-1] for g in BODY.vertex_groups}
    for p in me.polygons:
        hand = 0.0
        for i in p.vertices:
            for g in me.vertices[i].groups:
                if 'Hand' in vg[g.group]: hand += g.weight
        p.material_index = 1 if hand / len(p.vertices) > 0.5 else 0
    # la tuta e' un filo piu' grossa della pelle
    for v in me.vertices: v.co += v.normal * 0.004
    # un oggetto per materiale (si uniscono con gli altri pezzi dello stesso materiale)
    BODY.modifiers.clear(); BODY.parent = None
    activate(BODY)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='DESELECT')
    BODY.active_material_index = 1; bpy.ops.object.material_slot_select()
    bpy.ops.mesh.separate(type='SELECTED'); bpy.ops.object.mode_set(mode='OBJECT')
    gl = next(o for o in bpy.context.selected_objects if o is not BODY)
    for o, mt in ((BODY, 'Suit'), (gl, 'Glove')):
        o.data.materials.clear()
        add_part(o, 'keep', mt)


def build_coat():
    """giubba di cuoio cerato: busto e maniche presi dal corpo, collo alto; gambe libere (corazza e schinieri in vista)"""
    def keep(P):
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        neck = (np.abs(x) < 0.095) & (z > 1.43)
        return (z > 0.93) & (z < 1.50) & (np.abs(x) < 0.585) & ~neck
    body_shell('CoatTop', keep, 0.016, 'Webbing', thick=0.006, smooth_iter=10, smooth_fac=0.7)
    # collo alto, aperto davanti
    rings = []
    for z, off, sc in ((1.43, 0.03, 1.0), (1.49, 0.028, 0.94), (1.545, 0.032, 0.97), (1.585, 0.042, 1.02)):
        m = np.array([d in ('Neck', 'Spine2', 'LeftShoulder', 'RightShoulder', 'Head') for d in BDOM]) & (np.abs(BV[:, 0]) < 0.1)
        r = hug(z, n=36, off=off, h=0.02, mask=m)
        c = np.array([0, r[:, 1].mean(), z]); r = c + (r - c) * sc
        rings.append(r[3:-3])     # apertura davanti
    loft('Collar', W(Neck=0.6, Spine2=0.4), rings, closed=False, thick=0.007, mat='Webbing', soft=True)


def build_cuirass():
    """corazza rigida sopra la giubba: petto, schiena, ventre a lame, emblema della Lega"""
    def ext(z):
        e = torso_ext(z)
        if e is None: e = torso_ext(z, h=0.03)
        return e
    def ring_at(z, ma, mf, mb, keel, idx):
        hw, yf, yb = ext(z)
        a = hw + ma; yc = 0.5 * (yf + yb); b = 0.5 * (yb - yf) + 0.5 * (mf + mb); yc += 0.5 * (mb - mf)
        return sect((0, yc, z), FWD, RIGHT, a, b, 0.34, keel)[idx]
    zs = [1.17, 1.22, 1.28, 1.34, 1.40, 1.445]
    front = [ring_at(z, 0.04 - 0.01 * (z > 1.38), 0.05, 0.05, 0.022, FRONT_WIDE) for z in zs]
    loft('Chest', W(Spine2=0.75, Spine1=0.25), front, closed=False, thick=0.022, mat='Plate', rims='ends', rnd=0.016)
    back = [ring_at(z, 0.035, 0.05, 0.048, 0.0, BACK_IDX) for z in zs[1:]]
    loft('Back', W(Spine2=0.8, Spine1=0.2), back, closed=False, thick=0.02, mat='Plate', rims='ends', rnd=0.014)
    # lame del ventre: tre fasce che si sovrappongono a embrice
    for k, (z0, z1) in enumerate(((1.115, 1.175), (1.06, 1.12), (1.005, 1.065))):
        rr = [ring_at(z, 0.042 + 0.004 * k, 0.05 + 0.006 * (2 - k), 0.05, 0.012, FRONT_IDX) for z in (z0, mid(z0, z1)[()] if False else (z0 + z1) / 2, z1)]
        loft(f'Lame{k}', W(Spine1=0.5 - 0.15 * k, Spine=0.5 + 0.15 * k), rr, closed=False, thick=0.014, mat='Plate', rims='bottom', rnd=0.01)
    # croce a tau nera al centro del petto: il segno dei Serventi
    hw, yf, yb = ext(1.33)
    c = np.array([0.0, yf - 0.05 - 0.02, 1.33])
    block('TauChestV', W(Spine2=1), c + np.array([0, 0, -0.02]), AX, (0.014, 0.005, 0.055), p=6, mat='Cross')
    block('TauChestH', W(Spine2=1), c + np.array([0, 0, 0.035]), AX, (0.06, 0.005, 0.013), p=6, mat='Cross')
    # rivetti sui bordi della corazza
    pts, nrm = [], []
    for x in (-0.12, -0.06, 0.06, 0.12):
        hw, yf, yb = ext(1.43); pts.append((x, yf - 0.07 + 0.004 * abs(x) * 10, 1.425)); nrm.append(FWD)
    rivets('ChestRivets', W(Spine2=1), pts, nrm, r=0.006)


def build_rebreather():
    """scatola del respiratore sul petto sinistro, il tubo sale alla maschera"""
    hw, yf, yb = torso_ext(1.33)
    c = np.array([0.085, yf - 0.05 - 0.03, 1.32])
    block('BreathBox', W(Spine2=1), c, AX, (0.034, 0.022, 0.042), p=6, mat='Steel', bevel=0.002)
    for k in range(4):
        cylinder(f'BreathFin{k}', W(Spine2=1), c + np.array([-0.026 + 0.017 * k, -0.023, -0.03]), c + np.array([-0.026 + 0.017 * k, -0.023, 0.03]), 0.0035, mat='Trim', sides=8)
    tube('Hose', [c + np.array([0, -0.005, 0.04]), (0.07, -0.205, 1.42), (0.055, -0.215, 1.5), (0.03, -0.205, 1.545)], 0.011,
         w='near', mat='Rubber', sides=10, ribs=2)


def build_pauldrons():
    """spallacci a cupola con due lame; sul sinistro la placca del grado della Lega (metallo e gemma)"""
    S = J['LeftArm'] + np.array([0.01, 0.0, 0.0])
    w = W(LeftArm=0.65, LeftShoulder=0.35)
    shell('Pauldron', w, S + np.array([0.02, 0.0, 0.035]), (BACK, UP, RIGHT), (0.135, 0.105, 0.125), pu=2.6, pv=2.4,
          u=(-math.pi, math.pi), v=(0.12, math.pi / 2), thick=0.02, bevel=0.004, mat='Plate', nu=48, nv=16, mirror=True, smooth=0.5)
    for k in range(2):
        shell(f'PauldronLame{k}', w, S + np.array([0.06 + 0.035 * k, 0.0, 0.0]), (BACK, UP, RIGHT), (0.12 - 0.012 * k, 0.095 - 0.01 * k, 0.05),
              pu=2.6, pv=2.4, u=(-math.pi, math.pi), v=(0.0, 0.9), thick=0.014, bevel=0.003, mat='Plate', nu=40, nv=6, mirror=True)
    # bordo d'acciaio della cupola
    pts = []
    for k in range(41):
        u = -math.pi + 2 * math.pi * k / 40
        V, _, _ = superq(S + np.array([0.02, 0.0, 0.035]), (BACK, UP, RIGHT), (0.135, 0.105, 0.125), 2.6, 2.4, (u, u + 1e-3), (0.12, 0.1201), 2, 1)
        pts.append(V[0])
    tube('PauldronRim', pts, 0.0065, w=w, mat='Steel', sides=8, mirror=True)


def build_rank_plate():
    """placca del grado: lamina di metallo (grado metallico) con la gemma incastonata (grado gemmologico)"""
    c = J['LeftArm'] + np.array([0.01 + 0.02 + 0.125 + 0.004, 0.0, 0.05])     # faccia esterna della cupola
    block('RankPlate', W(LeftArm=0.65, LeftShoulder=0.35), c, (FWD, UP, RIGHT), (0.038, 0.03, 0.006), p=5, mat='Trim')
    shell('RankGem', W(LeftArm=0.65, LeftShoulder=0.35), c + RIGHT * 0.008, (FWD, UP, RIGHT), (0.012, 0.012, 0.008), pu=2, pv=2,
          closed=True, mat='Gem', nu=8, nv=4, smooth=0.1)


def build_arms():
    """bracciale sull'avambraccio, gomitiera, fascia d'identificazione ocra sul braccio sinistro, nocche sui guanti"""
    E = J['LeftForeArm']; Wr = J['LeftHand']
    secs, kd, sd, ax = limb_fit('LeftForeArm', E, Wr, [0.18, 0.4, 0.62, 0.84, 0.97], UP, margin=0.022)
    rings = [sect(c, kd, sd, a, b, 0.4, 0.012 if i in (1, 2) else 0.0) for i, (c, a, b) in enumerate(secs)]
    loft('Vambrace', W(LeftForeArm=1), rings, closed=True, thick=0.016, mat='Plate', rims='ends', rnd=0.01, mirror=True)
    # gomitiera (il gomito in posa T guarda indietro, +y)
    shell('Elbow', W(LeftForeArm=0.5, LeftArm=0.5), E + np.array([0.0, 0.045, 0.0]), (RIGHT, UP, BACK), (0.05, 0.048, 0.03),
          pu=2.4, pv=2.4, v=(0.0, math.pi / 2), thick=0.012, mat='Steel', nu=24, nv=8, mirror=True)
    # fascia ocra della sicurezza (braccio sinistro soltanto: non si specchia)
    A = J['LeftArm']
    secs, kd, sd, ax = limb_fit('LeftArm', A, E, [0.48, 0.56, 0.64], UP, margin=0.03)
    loft('Armband', 'near', [sect(c, kd, sd, a, b, 0.5) for c, a, b in secs], closed=True, thick=0.004, mat='Band', soft=True)
    # nocche corazzate sul dorso del guanto (palmo in basso in posa T: il dorso guarda in alto)
    H = J['LeftHand']; M1 = J['LeftHandMiddle1']
    block('Knuckle', W(LeftHand=1), mid(H, M1, 0.78) + np.array([0.0, 0.0, 0.028]), (RIGHT, BACK, UP), (0.028, 0.045, 0.008), p=4, mat='Plate', bevel=0.002, mirror=True)


def build_gloves_cuffs():
    """polsini dei guanti a imbuto"""
    Wr = J['LeftHand']
    secs, kd, sd, ax = limb_fit('LeftForeArm', J['LeftForeArm'], Wr, [0.93, 1.0], UP, margin=0.03, band=0.03)
    loft('Cuff', 'near', [sect(c, kd, sd, a, b, 0.5) for c, a, b in secs], closed=True, thick=0.006, mat='Glove', soft=True, mirror=True)


def build_legs():
    """stivali alti, ginocchiere e schinieri"""
    K = J['LeftLeg']; A = J['LeftFoot']; T = J['LeftToeBase']
    # stivale: anelli attorno a piede e caviglia (in basso l'anello prende tutto il piede, dalla punta al tallone)
    legm = (BV[:, 0] > 0.03) & (BV[:, 2] < 0.40)
    rings = []
    for z, off in ((0.012, 0.014), (0.03, 0.016), (0.055, 0.016), (0.08, 0.015), (0.105, 0.014), (0.14, 0.014), (0.2, 0.015), (0.27, 0.016), (0.34, 0.02)):
        hz = 0.02 if z < 0.1 else 0.04
        mk = legm & (np.abs(BV[:, 2] - z) < hz)
        xc = 0.5 * (BV[mk, 0].min() + BV[mk, 0].max())
        r = hug(z, n=32, off=off, h=hz, mask=legm, xc=xc)
        rings.append(r)
    loft('Boot', W(LeftFoot=1) if False else 'near', rings, closed=True, thick=0.006, mat='Leather', soft=True, mirror=True)
    # suola: un filo piu' larga della scarpa, tacco e punta
    sole = []
    for z in (-0.004, 0.016):
        r = rings[0].copy(); c = r.mean(0); r = c + (r - c) * np.array([1.08, 1.04, 1.0]); r[:, 2] = z; sole.append(r)
    loft('Sole', 'near', sole, closed=True, thick=0.0, mat='Rubber', cap_top=True, rnd=0.004, mirror=True)
    if not BM: return build_boot_straps()
    # schiniere (davanti alla tibia)
    secs, kd, sd, ax = limb_fit('LeftLeg', K, A, [0.14, 0.35, 0.58, 0.8], FWD, margin=0.03)
    rings = [sect(c, kd, sd, a + 0.004, b, 0.4, 0.016)[FRONT_WIDE] for c, a, b in secs]
    loft('Greave', W(LeftLeg=1), rings, closed=False, thick=0.016, mat='Plate', rims='ends', rnd=0.01, mirror=True)
    # ginocchiera a cupola con la cinghia
    kc = K + np.array([0.0, -0.075, 0.0])
    shell('Knee', W(LeftLeg=0.6, LeftUpLeg=0.4), kc, (RIGHT, UP, FWD), (0.058, 0.07, 0.04), pu=2.3, pv=2.3, v=(0.0, math.pi / 2),
          thick=0.016, bevel=0.004, mat='Plate', nu=28, nv=10, mirror=True)
    ring('KneeBoss', W(LeftLeg=0.6, LeftUpLeg=0.4), kc + FWD * 0.04, (RIGHT, UP, FWD), 0.018, 0.004, mat='Steel', nu=20, mirror=True)
    secs, kd, sd, ax = limb_fit('LeftLeg', K, A, [0.06, 0.1], FWD, margin=0.02, band=0.03)
    loft('KneeStrap', 'near', [sect(c, kd, sd, a, b, 0.5) for c, a, b in secs], closed=True, thick=0.004, mat='Strap', soft=True, mirror=True)
    build_boot_straps()


def build_boot_straps():
    for k, z in enumerate((0.16, 0.24)):
        mk = (BV[:, 0] > 0.04) & (np.abs(BV[:, 2] - z) < 0.02)
        r = hug(z, n=28, off=0.018, h=0.02, mask=(BV[:, 0] > 0.04), xc=0.5 * (BV[mk, 0].min() + BV[mk, 0].max()))
        loft(f'BootStrap{k}', 'near', [r + np.array([0, 0, -0.012]), r + np.array([0, 0, 0.012])], closed=True, thick=0.004, mat='Strap', soft=True, mirror=True)


def build_belt_pack():
    """cinturone con fibbia e tasche, zaino radio con l'antenna"""
    rings = []
    for z in (0.95, 0.99):
        rings.append(hug(z, n=48, off=0.042, h=0.02, mask=IS_TORSO | (BV[:, 2] > 0.9)))
    loft('Belt', 'near', rings, closed=True, thick=0.008, mat='Strap', soft=True)
    hw, yf, yb = torso_ext(0.97, h=0.03)
    bc = np.array([0.0, yf - 0.05, 0.97])
    block('Buckle', W(Hips=1), bc, AX, (0.034, 0.008, 0.026), p=5, mat='Trim', bevel=0.001)
    ring('BuckleRing', W(Hips=1), bc + FWD * 0.009, (RIGHT, UP, FWD), 0.012, 0.003, mat='Steel', nu=20)
    # tasche sui fianchi e dietro
    r0 = hug(0.97, n=48, off=0.06, h=0.02, mask=IS_TORSO | (BV[:, 2] > 0.9))
    for k, i in enumerate((8, 13, 19)):
        p = r0[i]; d = norm(np.array([p[0], p[1] + 0.035, 0.0]))
        ax_ = (np.cross(UP, d) * -1, UP, d)
        block(f'Pouch{k}', W(Hips=1), p + d * 0.012 + np.array([0, 0, -0.012]), (norm(np.cross(d, UP)), d, UP), (0.034, 0.02, 0.04), p=5, mat='Webbing', bevel=0.002, mirror=True)
    # zaino radio
    hw, yf, yb = torso_ext(1.3)
    pc = np.array([0.0, yb + 0.05 + 0.065, 1.27])
    block('Pack', W(Spine2=0.7, Spine1=0.3), pc, AX, (0.12, 0.06, 0.15), p=6, mat='Plate', bevel=0.003)
    block('PackLid', W(Spine2=0.7, Spine1=0.3), pc + np.array([0, 0.008, 0.14]), AX, (0.125, 0.066, 0.025), p=6, mat='Steel', bevel=0.002)
    for k in range(5):
        cylinder(f'PackVent{k}', W(Spine2=1), pc + np.array([-0.06 + 0.03 * k, 0.062, -0.07]), pc + np.array([-0.06 + 0.03 * k, 0.062, 0.05]), 0.005, mat='Steel', sides=8)
    cylinder('AntennaBase', W(Spine2=1), pc + np.array([0.085, 0.02, 0.15]), pc + np.array([0.085, 0.02, 0.2]), 0.012, mat='Steel', sides=12)
    tube('Antenna', [pc + np.array([0.085, 0.02, 0.2]), pc + np.array([0.09, 0.03, 0.42]), pc + np.array([0.1, 0.045, 0.6])], 0.0028, w=W(Spine2=1), mat='Steel', sides=6)
    # spallacci dello zaino: dal petto sopra le spalle
    for s in (1,):
        pts, outs = [], []
        for t in np.linspace(0, 1, 9):
            ang = math.pi * t
            x = 0.105
            y = -0.035 - 0.15 * math.cos(ang) * 0.82 + 0.035 * t
            z = 1.385 + 0.1 * math.sin(ang) + 0.035
            pts.append((x, y, z)); outs.append((0, -math.cos(ang), math.sin(ang)))
        band('PackStrap', 'near', pts, outs, 0.042, thick=0.006, mat='Webbing', mirror=True)


def carve(ob, center, half):
    """incavo: toglie dal pezzo una scatola (booleana), per gli elementi incassati"""
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=tuple(map(float, center)))
    cut = bpy.context.active_object; cut.scale = tuple(map(float, half))
    m = ob.modifiers.new('cut', 'BOOLEAN'); m.operation = 'DIFFERENCE'; m.object = cut; m.solver = 'EXACT'
    bake_modifiers(ob)
    bpy.data.objects.remove(cut, do_unlink=True)
    shade(ob, 0.5)


def build_helmet(heavy=False):
    """elmetto da combattimento sopra la maschera: calotta squadrata e bassa con la tesa che si allarga sui fianchi e
    dietro, visiera vera sopra le lenti (su due perni, si alza), maschera chiusa con due lenti tonde ambrate,
    respiratore con la griglia incassata nel muso e due filtri. Pesante: cresta, guanciali e paranuca a tre lame"""
    tag = 'H' if heavy else 'h'
    w = W(Head=1)
    c = np.array([0.0, -0.06, 1.655])
    # maschera sotto l'elmetto (dalla fronte al mento)
    RM = (0.108, 0.13, 0.12)
    shell(f'Mask{tag}', w, c, AX, RM, pu=2.6, pv=2.4, v=(-0.6, 0.35), thick=0.01, bevel=0.002, mat='Plate', nu=48, nv=16, keel=0.014, smooth=0.55)
    # calotta: squadrata in pianta, cima piatta, fianchi dritti
    cd = c + np.array([0.0, 0.004, 0.012])
    RD = (0.128, 0.152, 0.122)
    shell(f'Dome{tag}', w, cd, AX, RD, pu=3.4, pv=3.4, v=(0.0, math.pi / 2), thick=0.012, bevel=0.003, mat='Plate', nu=60, nv=16, keel=0.008, smooth=0.6)
    # tesa: fascia che si allarga sui fianchi e dietro, bordo arrotolato
    shell(f'Flare{tag}', w, cd + np.array([0, 0.008, -0.012]), AX, (RD[0] + 0.006, RD[1] + 0.004, 0.06), pu=3.4, pv=3.4,
          u=(-0.08 * math.pi, 1.08 * math.pi), v=(-0.45, 0.0), thick=0.01, mat='Plate', nu=40, nv=5, flare=0.0, taper=(-0.22, -0.16))
    pts = []
    for k in range(31):
        u = -0.08 * math.pi + 1.16 * math.pi * k / 30
        V, _, _ = superq(cd + np.array([0, 0.008, -0.012]), AX, (RD[0] + 0.006, RD[1] + 0.004, 0.06), 3.4, 3.4, (u, u + 1e-3), (-0.45, -0.4499), 2, 1, taper=(-0.22, -0.16))
        pts.append(V[0])
    tube(f'FlareRim{tag}', pts, 0.006, w=w, mat='Steel', sides=8)
    # visiera: lamiera curva davanti alla fronte, sporge sopra le lenti, imperniata ai lati
    vc = cd + np.array([0.0, -0.012, -0.004])
    RV = (RD[0] + 0.016, RD[1] + 0.03, 0.05)
    shell(f'Visor{tag}', w, vc, AX, RV, pu=3.0, pv=3.0, u=(-0.97 * math.pi, -0.03 * math.pi), v=(-0.1, 0.6),
          thick=0.012, bevel=0.003, mat='Plate', nu=44, nv=8, keel=0.016, taper=(-0.05, -0.18))
    pts = []
    for k in range(31):
        u = -0.97 * math.pi + 0.94 * math.pi * k / 30
        V, _, _ = superq(vc, AX, RV, 3.0, 3.0, (u, u + 1e-3), (-0.1, -0.0999), 2, 1, taper=(-0.05, -0.18), keel=0.016)
        pts.append(V[0])
    tube(f'VisorEdge{tag}', pts, 0.005, w=w, mat='Steel', sides=8)
    for s in (1, -1):
        p0 = np.array([s * (RV[0] + 0.004), vc[1] + 0.01, vc[2]])
        cylinder(f'VisorPivot{tag}{s}', w, p0, p0 + RIGHT * s * 0.012, 0.016, mat='Steel', sides=16)
        cylinder(f'VisorBolt{tag}{s}', w, p0 + RIGHT * s * 0.011, p0 + RIGHT * s * 0.016, 0.007, mat='Trim', sides=12)
    # lenti
    for s in (1, -1):
        ez = norm(np.array([0.22 * s, -1.0, 0.05]))
        lc = np.array([0.044 * s, -0.19, 1.642])
        ring(f'LensRim{tag}{s}', w, lc, frame(ez)[:2] + (ez,), 0.023, 0.0065, mat='Trim', nu=32)
        shell(f'Lens{tag}{s}', w, lc - ez * 0.004, frame(ez)[:2] + (ez,), (0.021, 0.021, 0.009), pu=2, pv=2, closed=True, mat='Glow', nu=20, nv=8, smooth=1.2)
    # respiratore: muso con la griglia incassata
    mc = np.array([0.0, -0.198, 1.58])
    RMZ = (0.052, 0.046, 0.044)
    mz = block(f'Muzzle{tag}', w, mc, AX, RMZ, p=3.4, mat='Plate', keel=0.01, bevel=0.002, nu=40, nv=20)
    front = mc[1] - RMZ[1] - 0.01
    carve(mz, (0.0, front, mc[2] - 0.004), (0.032, 0.022, 0.026))
    back = front + 0.02                                    # fondo dell'incavo
    block(f'GrillBack{tag}', w, (0.0, back, mc[2] - 0.004), AX, (0.033, 0.003, 0.027), p=6, mat='Rubber')
    for k in range(5):
        z = mc[2] - 0.004 - 0.02 + 0.01 * k
        block(f'Slat{tag}{k}', w, (0.0, back - 0.006, z), AX, (0.031, 0.004, 0.0022), p=5, mat='Steel')
    for s in (1, -1):
        a = np.array([0.056 * s, -0.182, 1.57]); b = a + norm(np.array([0.7 * s, -0.5, -0.45])) * 0.048
        cylinder(f'Filter{tag}{s}', w, a, b, 0.025, mat='Steel', sides=24, bevel=0.003)
        cylinder(f'FilterCap{tag}{s}', w, b - norm(b - a) * 0.004, b + norm(b - a) * 0.006, 0.021, mat='Rubber', sides=24)
        ring(f'FilterRing{tag}{s}', w, mid(a, b, 0.5), frame(b - a)[:2] + (norm(b - a),), 0.0255, 0.003, mat='Trim', nu=24)
    # paranuca a lame (dietro)
    for k in range(3 if heavy else 2):
        z = 1.548 - 0.026 * k
        r = (0.128 + 0.008 * k, 0.118 + 0.008 * k, 0.045)
        shell(f'Nape{tag}{k}', W(Head=0.6 - 0.2 * k, Neck=0.4 + 0.2 * k), (0.0, -0.03 + 0.006 * k, z), AX, r, pu=3.0, pv=2.5,
              u=(0.15 * math.pi, 0.85 * math.pi), v=(-0.35, 0.35), thick=0.01, mat='Plate', nu=28, nv=6)
    if heavy:
        cr = []
        for k in range(13):
            th = math.radians(10 + 125 * k / 12)
            cr.append(cd + np.array([0, -math.cos(th) * (RD[1] + 0.004), math.sin(th) * (RD[2] + 0.004)]))
        tube('CrestH', cr, 0.011, w=w, mat='Steel', sides=6)
        for s in (1, -1):
            shell(f'CheekH{s}', w, (0.1 * s, -0.115, 1.6), (FWD, UP, RIGHT * s), (0.062, 0.06, 0.03), pu=3.0, pv=3.0,
                  v=(0.0, math.pi / 2), thick=0.012, mat='Plate', nu=20, nv=8)


def build_heavy_torso():
    """corazza rigida della League (sbloccabile): gorgiera e cosciali appesi al cinturone"""
    rr = []
    for z, off in ((1.445, 0.06), (1.49, 0.045)):
        m = np.array([d in ('Neck', 'Spine2', 'LeftShoulder', 'RightShoulder') for d in BDOM]) & (np.abs(BV[:, 0]) < 0.14)
        rr.append(hug(z, n=36, off=off, h=0.02, mask=m))
    loft('Gorget', W(Spine2=0.6, Neck=0.4), rr, closed=True, thick=0.014, mat='Plate', rims='top', rnd=0.01)
    for k in range(2):
        z0 = 0.93 - 0.075 * k
        def tw(p): return {'Hips': 0.45, 'LeftUpLeg': 0.55}
        rings = []
        for z in (z0, z0 - 0.085):
            r = hug(z, n=40, off=0.07 + 0.012 * k, h=0.03, mask=(BV[:, 0] > 0.0) & (BV[:, 2] < 1.0), xc=0.085, yc=-0.035)
            rings.append(r[[36, 37, 38, 39, 0, 1, 2, 3, 4, 5]])
        loft(f'Tasset{k}', tw, rings, closed=False, thick=0.014, mat='Plate', rims='bottom', rnd=0.008, mirror=True)


def build_heavy_arms():
    A = J['LeftArm']; E = J['LeftForeArm']
    secs, kd, sd, ax = limb_fit('LeftArm', A, E, [0.3, 0.52, 0.74, 0.88], UP, margin=0.042)
    rings = [sect(c, kd, sd, a, b, 0.4, 0.01) for c, a, b in secs]
    loft('Rerebrace', W(LeftArm=1), rings, closed=True, thick=0.014, mat='Plate', rims='ends', rnd=0.01, mirror=True)


def build_heavy_legs():
    H = J['LeftUpLeg']; K = J['LeftLeg']
    secs, kd, sd, ax = limb_fit('LeftUpLeg', H, K, [0.3, 0.5, 0.7, 0.86], FWD, margin=0.03)
    rings = [sect(c, kd, sd, a + 0.004, b, 0.4, 0.016)[FRONT_WIDE] for c, a, b in secs]
    loft('Cuisse', W(LeftUpLeg=1), rings, closed=False, thick=0.016, mat='Plate', rims='ends', rnd=0.01, mirror=True)


# ================================================================== pezzi dei Serventi
def build_hood_parts():
    """sotto il cappuccio o l'elmetto c'e' sempre la stessa faccia coperta: si costruisce dentro le parti della testa"""
    return


HEADV = np.array([d in ('Head', 'HeadTop_End') for d in BDOM]) | (BV[:, 2] > 1.585)
HC = BV[HEADV].mean(0)
HYF = BV[HEADV][:, 1].min()           # punta del naso


def head_rings(off, z0=1.5, n=32, top_extra=0.0):
    """anelli attorno alla testa (angolo 0 = davanti), dalla quota z0 alla cima"""
    zt = BV[HEADV][:, 2].max()
    zs = list(np.linspace(z0, zt - 0.03, 9)) + [zt - 0.012, zt + 0.004]
    out = []
    for k, z in enumerate(zs):
        r = hug(z, n=n, off=off, h=0.018, mask=HEADV | ((BV[:, 2] < 1.6) & np.array([d in ('Neck', 'Head') for d in BDOM])))
        if k == len(zs) - 1:   # cima: anello stretto
            c = r.mean(0); r = c + (r - c) * 0.35
        r[:, 2] = z + (top_extra if k == len(zs) - 1 else 0.0)
        out.append(r)
    return out


def build_face(tag):
    """passamontagna di lana, occhialoni a tubo con le lenti ambrate, mezza maschera col filtro (sotto ogni copricapo)"""
    w = W(Head=1)
    loft(f'Balaclava{tag}', w, head_rings(0.008), closed=True, thick=0.004, mat='Suit', cap_top=True, soft=True)
    for s_ in (1, -1):
        ez = norm(np.array([0.18 * s_, -1.0, 0.0]))
        lc = np.array([0.036 * s_, HYF + 0.03, 1.655])
        cylinder(f'Goggle{tag}{s_}', w, lc - ez * 0.012, lc + ez * 0.012, 0.024, mat='Trim', sides=18)
        shell(f'GoggleLens{tag}{s_}', w, lc + ez * 0.012, frame(ez)[:2] + (ez,), (0.02, 0.02, 0.006), pu=2, pv=2, closed=True, mat='Glow', nu=16, nv=6, smooth=1.2)
    strap_ = hug(1.66, n=32, off=0.014, h=0.02, mask=HEADV)
    loft(f'GoggleStrap{tag}', w, [strap_ + np.array([0, 0, -0.009]), strap_ + np.array([0, 0, 0.009])], closed=True, thick=0.003, mat='Strap', soft=True)
    mc = np.array([0.0, HYF + 0.015, 1.585])
    block(f'Respirator{tag}', w, mc, AX, (0.05, 0.035, 0.04), p=3.2, mat='Rubber', keel=0.012, nu=30, nv=16)
    cylinder(f'Filter{tag}', w, mc + np.array([0, -0.03, -0.005]), mc + np.array([0, -0.06, -0.012]), 0.026, mat='Steel', sides=20, bevel=0.003)
    ring(f'FilterRing{tag}', w, mc + np.array([0, -0.05, -0.01]), (RIGHT, UP, FWD), 0.027, 0.003, mat='Trim', nu=20)


def build_hood():
    """cappuccio di lana grigia, aperto sul viso, che ricade sulle spalle"""
    build_face('h')
    rings = head_rings(0.03, z0=1.47, n=32, top_extra=0.02)
    zt = rings[-1][0, 2]
    # sotto la fronte il cappuccio e' aperto davanti (angoli 29..3 tolti); sopra si chiude
    low = [r[4:29] for r in rings if r[0, 2] < 1.705]
    loft('Hood', 'near', low, closed=False, thick=0.008, mat='Band', soft=True)
    high = [r for r in rings if r[0, 2] >= 1.69]
    loft('HoodTop', W(Head=1), high, closed=True, thick=0.008, mat='Band', cap_top=True, soft=True)
    # giro del cappuccio sulle spalle
    rr = []
    for z, off in ((1.44, 0.07), (1.5, 0.05)):
        m = np.array([d in ('Neck', 'Spine2', 'LeftShoulder', 'RightShoulder', 'Head') for d in BDOM]) & (np.abs(BV[:, 0]) < 0.16)
        rr.append(hug(z, n=32, off=off, h=0.025, mask=m)[4:29])
    loft('HoodCowl', W(Spine2=0.5, Neck=0.5), rr, closed=False, thick=0.008, mat='Band', soft=True)


def build_site_helmet():
    """elmetto da cantiere: calotta liscia con la cresta, tesa stretta tutto attorno, la croce a tau davanti"""
    build_face('s')
    w = W(Head=1)
    cd = np.array([0.0, HC[1] + 0.005, 1.7])
    RD = (0.122, 0.142, 0.11)
    shell('SiteDome', w, cd, AX, RD, pu=2.4, pv=2.4, v=(0.0, math.pi / 2), thick=0.01, bevel=0.003, mat='Plate', nu=48, nv=14, smooth=0.6)
    shell('SiteBrim', w, cd + np.array([0, 0.0, 0.004]), AX, (RD[0] + 0.035, RD[1] + 0.04, 0.012), pu=2.4, pv=2.4, v=(-0.05, 0.05), thick=0.006, mat='Plate', nu=48, nv=3)
    cr = [cd + np.array([0, -math.cos(t) * (RD[1] + 0.004), math.sin(t) * (RD[2] + 0.004)]) for t in np.linspace(0.3, 2.8, 12)]
    tube('SiteCrest', cr, 0.01, w=w, mat='Steel', sides=6)
    f = cd + np.array([0, -RD[1] - 0.002, 0.05])
    block('SiteTauV', w, f + np.array([0, 0, -0.008]), AX, (0.007, 0.004, 0.025), p=6, mat='Cross')
    block('SiteTauH', w, f + np.array([0, 0, 0.018]), AX, (0.028, 0.004, 0.006), p=6, mat='Cross')
    lamp = cd + np.array([0.0, -RD[1] - 0.01, 0.075])
    cylinder('SiteLamp', w, lamp + FWD * -0.01, lamp + FWD * 0.012, 0.016, mat='Steel', sides=14)
    shell('SiteLampGlass', w, lamp + FWD * 0.012, (RIGHT, UP, FWD), (0.013, 0.013, 0.004), pu=2, pv=2, closed=True, mat='Glow', nu=12, nv=6)


def build_ear_muffs(tag):
    """cuffie contro lo scoppio del pezzo (sopra l'elmetto), archetto d'acciaio sulla calotta"""
    w = W(Head=1)
    for s_ in (1, -1):
        c = np.array([0.135 * s_, HC[1] + 0.005, 1.63])
        cylinder(f'Muff{tag}{s_}', w, c - RIGHT * s_ * 0.012, c + RIGHT * s_ * 0.03, 0.04, mat='Rubber', sides=20, bevel=0.005)
        ring(f'MuffRing{tag}{s_}', w, c + RIGHT * s_ * 0.03, (FWD, UP, RIGHT), 0.036, 0.004, mat='Trim', nu=20)
    arc_ = [np.array([0.16 * math.cos(t), HC[1] + 0.005, 1.63 + 0.17 * math.sin(t)]) for t in np.linspace(0.05, math.pi - 0.05, 14)]
    tube(f'MuffBand{tag}', arc_, 0.007, w=w, mat='Steel', sides=6)


def cape_ext(z):
    """dietro del corpo alla quota z per il mantello: sotto le anche resta quello del bacino, che si allarga"""
    e = torso_ext(max(z, 0.97), h=0.03) or torso_ext(1.1, h=0.05)
    hw, yf, yb = e
    drop = max(0.0, 0.97 - z)
    return hw, yb + 0.035 + 0.12 * drop


def build_mantle(long_):
    """mantello di lana grigia dalle spalle (lungo fino al polpaccio per il Büchsenmeister, a meta' schiena per
    l'Halbbruder) con la croce a tau nera sulla schiena; pende dalla schiena, non dalle gambe"""
    z0 = 0.42 if long_ else 1.0
    zs = np.linspace(z0, 1.47, 30)
    nx = 18
    def grid(name, xr, zr, off, mat, nxx=nx, nzz=None):
        zz = np.linspace(zr[0], zr[1], nzz or max(3, int((zr[1] - zr[0]) / 0.035)))
        V, F = [], []
        for i, z in enumerate(zz):
            hw, yb = cape_ext(z)
            half = hw + 0.06 + 0.04 * max(0.0, 1.0 - (z - z0) / 0.5) if long_ else hw + 0.06
            for k in range(nxx + 1):
                t = -1 + 2 * k / nxx
                x = t * half if xr is None else xr[0] + (xr[1] - xr[0]) * k / nxx
                tt = x / max(half, 1e-6)
                y = yb - 0.06 * tt * tt + off
                tear = 0.03 * abs(math.sin(k * 2.1 + 0.3)) if (i == 0 and xr is None) else 0.0
                V.append((x, y, z + tear))
        for i in range(len(zz) - 1):
            for k in range(nxx):
                F.append((i * (nxx + 1) + k, i * (nxx + 1) + k + 1, (i + 1) * (nxx + 1) + k + 1, (i + 1) * (nxx + 1) + k))
        ob = link(name, np.array(V), F)
        orient_out(ob, (0, -0.2, 1.0))
        finish(ob, 0.007 if mat == 'Band' else 0.0, 0.0, 0.8, offset=-1.0)
        return ob
    def mw(p):
        z = p[2]
        if z > 1.3: return {'Spine2': 1.0}
        if z > 1.1: t = (1.3 - z) / 0.2; return {'Spine2': 1 - t, 'Spine1': t}
        t = min(1.0, (1.1 - z) / 0.3); return {'Spine1': 1 - t * 0.7, 'Hips': t * 0.7}
    add_part(grid('Mantle', None, (z0, 1.47), 0.0, 'Band'), mw, 'Band')
    # tau sulla schiena
    zc = 1.12 if long_ else 1.22
    add_part(grid('MantleTauV', (-0.045, 0.045), (zc - 0.32 if long_ else zc - 0.16, zc + 0.12), 0.004, 'Cross', 4, 10), mw, 'Cross')
    add_part(grid('MantleTauH', (-0.19 if long_ else -0.14, 0.19 if long_ else 0.14), (zc + 0.04, zc + 0.13), 0.005, 'Cross', 8, 4), mw, 'Cross')
    # sulle spalle: giro del mantello che passa sopra le spalle, fermato da una fibbia d'ottone sul petto
    rr = []
    for z, off in ((1.42, 0.05), (1.47, 0.04)):
        m = np.array([d in ('Neck', 'Spine2', 'LeftShoulder', 'RightShoulder') for d in BDOM]) & (np.abs(BV[:, 0]) < 0.2)
        rr.append(hug(z, n=40, off=off, h=0.025, mask=m))
    loft('MantleShoulders', W(Spine2=1), rr, closed=True, thick=0.007, mat='Band', soft=True)
    hw, yf, yb = torso_ext(1.42)
    ring('MantleClasp', W(Spine2=1), np.array([0.0, yf - 0.06, 1.42]), (RIGHT, UP, FWD), 0.02, 0.005, mat='Trim', nu=20)


def build_arms_light():
    build_gloves_cuffs()


def build_belt_tools():
    """cinturone con fibbia e tasche, chiave inglese e martello appesi al fianco"""
    rings = [hug(z, n=48, off=0.042, h=0.02, mask=IS_TORSO | (BV[:, 2] > 0.9)) for z in (0.95, 0.99)]
    loft('Belt', 'near', rings, closed=True, thick=0.008, mat='Strap', soft=True)
    hw, yf, yb = torso_ext(0.97, h=0.03)
    bc = np.array([0.0, yf - 0.05, 0.97])
    block('Buckle', W(Hips=1), bc, AX, (0.034, 0.008, 0.026), p=5, mat='Trim', bevel=0.001)
    r0 = hug(0.97, n=48, off=0.06, h=0.02, mask=IS_TORSO | (BV[:, 2] > 0.9))
    for k, i in enumerate((8, 13, 19)):
        p = r0[i]; d = norm(np.array([p[0], p[1] + 0.035, 0.0]))
        block(f'Pouch{k}', W(Hips=1), p + d * 0.012 + np.array([0, 0, -0.012]), (norm(np.cross(d, UP)), d, UP), (0.034, 0.02, 0.04), p=5, mat='Leather', bevel=0.002, mirror=True)
    # chiave inglese a destra (-x) e martello a sinistra (+x), appesi alla cintura
    p = r0[36] + np.array([0, 0, -0.1])
    cylinder('WrenchShaft', W(Hips=1), p + np.array([0, 0, 0.08]), p + np.array([0, 0, -0.08]), 0.008, mat='Steel', sides=8)
    block('WrenchJaw', W(Hips=1), p + np.array([0, 0, -0.095]), AX, (0.006, 0.026, 0.018), p=6, mat='Steel')
    q = r0[12] + np.array([0, 0, -0.1])
    cylinder('HammerHandle', W(Hips=1), q + np.array([0, 0, 0.07]), q + np.array([0, 0, -0.1]), 0.01, mat='Leather', sides=8)
    block('HammerHead', W(Hips=1), q + np.array([0, 0, 0.075]), AX, (0.012, 0.045, 0.014), p=6, mat='Steel')


def build_tool_satchel():
    """borsa di tela sulla schiena (sotto la mantelletta) e rotolo di cavo a tracolla"""
    hw, yf, yb = torso_ext(1.05, h=0.03)
    pc = np.array([0.1, yb + 0.06, 1.02])
    block('Satchel', W(Hips=0.6, Spine=0.4), pc, AX, (0.08, 0.04, 0.07), p=5, mat='Webbing', bevel=0.003)
    block('SatchelFlap', W(Hips=0.6, Spine=0.4), pc + np.array([0, 0.005, 0.06]), AX, (0.083, 0.044, 0.018), p=5, mat='Leather', bevel=0.002)
    # cavo arrotolato a tracolla, dalla spalla sinistra al fianco destro
    hw, yf, yb2 = torso_ext(1.3)
    pts = [np.array([0.16, (yf + yb2) / 2, 1.45]), np.array([0.05, yf - 0.03, 1.28]), np.array([-0.12, yf - 0.02, 1.05]), np.array([-0.19, 0.0, 0.98]),
           np.array([-0.12, yb2 + 0.03, 1.1]), np.array([0.05, yb2 + 0.04, 1.33]), np.array([0.16, (yf + yb2) / 2, 1.45])]
    tube('Cable', pts, 0.013, w='near', mat='Rubber', sides=8, ribs=10)


def build_apron():
    """grembiule di cuoio da forgia: dal petto alle ginocchia, legato dietro il collo"""
    V, F = [], []
    zz = np.linspace(0.55, 1.36, 20); nx = 10
    for i, z in enumerate(zz):
        e = torso_ext(max(z, 0.97), h=0.03) or torso_ext(1.1, h=0.05)
        hw, yf, yb = e
        half = 0.13 if z > 1.15 else 0.19
        for k in range(nx + 1):
            x = -half + 2 * half * k / nx
            y = yf - 0.06 - 0.012 * math.cos(math.pi * (k / nx - 0.5)) - (0.03 if z < 0.97 else 0.0)
            V.append((x, y, z))
    for i in range(len(zz) - 1):
        for k in range(nx): F.append((i * (nx + 1) + k, i * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k))
    ob = link('Apron', np.array(V), F); orient_out(ob, (0, 0.2, 1.0)); finish(ob, 0.006, 0.0, 0.8)
    def aw(p):
        z = p[2]
        if z > 1.2: return {'Spine2': 1.0}
        if z > 0.97: return {'Spine1': 0.6, 'Spine': 0.4}
        return {'Hips': 1.0}
    add_part(ob, aw, 'Leather')
    hw, yf, yb = torso_ext(1.36)
    for s_ in (1, -1):
        tube(f'ApronTie{s_}', [np.array([0.12 * s_, yf - 0.06, 1.36]), np.array([0.09 * s_, (yf + yb) / 2 - 0.04, 1.5]), np.array([0.0, yb + 0.02, 1.48])], 0.006, w=W(Spine2=1), mat='Strap', sides=6)


def build_insulated_bracers():
    """bracciali di gomma isolante sugli avambracci, con le fasce d'ottone"""
    E = J['LeftForeArm']; Wr = J['LeftHand']
    secs, kd, sd, ax = limb_fit('LeftForeArm', E, Wr, [0.2, 0.45, 0.7, 0.9], UP, margin=0.026)
    rings = [sect(c, kd, sd, a, b, 0.45) for c, a, b in secs]
    loft('Bracer', W(LeftForeArm=1), rings, closed=True, thick=0.012, mat='Rubber', rims='ends', rim_mat='Trim', rnd=0.01, mirror=True)


def build_kneepads():
    K = J['LeftLeg']; A = J['LeftFoot']
    kc = K + np.array([0.0, -0.075, 0.0])
    shell('KneePad', W(LeftLeg=0.6, LeftUpLeg=0.4), kc, (RIGHT, UP, FWD), (0.058, 0.07, 0.04), pu=2.3, pv=2.3, v=(0.0, math.pi / 2),
          thick=0.016, bevel=0.004, mat='Rubber', nu=28, nv=10, mirror=True)
    secs, kd, sd, ax = limb_fit('LeftLeg', K, A, [0.06, 0.1], FWD, margin=0.02, band=0.03)
    loft('KneePadStrap', 'near', [sect(c, kd, sd, a, b, 0.5) for c, a, b in secs], closed=True, thick=0.004, mat='Strap', soft=True, mirror=True)


def build_ammo_pack():
    """zaino delle munizioni del pezzo: cassa d'acciaio con due proiettili in vista e le maniglie"""
    hw, yf, yb = torso_ext(1.3)
    pc = np.array([0.0, yb + 0.05 + 0.07, 1.25])
    block('AmmoBox', W(Spine2=0.7, Spine1=0.3), pc, AX, (0.14, 0.065, 0.16), p=6, mat='Plate', bevel=0.003)
    block('AmmoLid', W(Spine2=0.7, Spine1=0.3), pc + np.array([0, 0.004, 0.155]), AX, (0.145, 0.07, 0.02), p=6, mat='Steel', bevel=0.002)
    for s_ in (1, -1):
        a = pc + np.array([0.07 * s_, 0.0, 0.17]); b = a + np.array([0, 0, 0.11])
        cylinder(f'Shell{s_}', W(Spine2=1), a, b, 0.028, mat='Trim', sides=16)
        shell(f'ShellTip{s_}', W(Spine2=1), b, AX, (0.028, 0.028, 0.05), pu=2, pv=2, v=(0.0, math.pi / 2), closed=False, mat='Steel', nu=16, nv=6)
    block('TauPackV', W(Spine2=1), pc + np.array([0, 0.068, -0.02]), AX, (0.012, 0.004, 0.06), p=6, mat='Cross')
    block('TauPackH', W(Spine2=1), pc + np.array([0, 0.068, 0.05]), AX, (0.06, 0.004, 0.012), p=6, mat='Cross')


def build_shell_bandolier():
    """bandoliera di cuoio a tracolla con i bossoli d'ottone del pezzo"""
    hw, yf, yb = torso_ext(1.3)
    pts, outs = [], []
    for t in np.linspace(0, 1, 11):
        x = 0.17 - 0.36 * t; z = 1.43 - 0.42 * t
        e = torso_ext(max(0.98, min(z, 1.43)), h=0.03) or (hw, yf, yb)
        pts.append(np.array([x, e[1] - 0.07, z])); outs.append(FWD)
    band('Bandolier', 'near', pts, outs, 0.05, thick=0.006, mat='Leather')
    for k in range(1, 10):
        p = pts[k] + FWD * 0.012
        d = norm(pts[k + 1] - pts[k - 1])
        cylinder(f'BShell{k}', W(Spine2=1) if p[2] > 1.2 else W(Spine1=1), p - d * 0.0, p + np.cross(d, FWD) * 0.0 + UP * 0.0 + d * 0.0 + norm(np.cross(FWD, d)) * 0.05, 0.011, mat='Trim', sides=10)


def build_knecht_cap():
    """Knecht: passamontagna di lana grezza col viso scoperto solo agli occhi (una fascia scura), berretto di lana
    floscio con la falda ripiegata"""
    w = W(Head=1)
    loft('BalaclavaK', w, head_rings(0.008), closed=True, thick=0.004, mat='Webbing', cap_top=True, soft=True)
    block('EyeSlitK', w, np.array([0.0, HYF - 0.01, 1.66]), AX, (0.06, 0.012, 0.014), p=4, mat='Suit')
    for s_ in (1, -1):
        shell(f'EyeK{s_}', w, np.array([0.032 * s_, HYF - 0.016, 1.66]), AX, (0.011, 0.006, 0.008), pu=2, pv=2, closed=True, mat='Glow', nu=10, nv=5)
    rings = head_rings(0.022, z0=1.66, n=32, top_extra=0.03)
    loft('CapK', w, rings, closed=True, thick=0.008, mat='Band', cap_top=True, soft=True)
    fold = hug(1.665, n=32, off=0.03, h=0.02, mask=HEADV)
    loft('CapFoldK', w, [fold, fold + np.array([0, 0, 0.03])], closed=True, thick=0.008, mat='Band', soft=True)


def build_sack():
    """sacco di juta legato sulla schiena con una corda"""
    hw, yf, yb = torso_ext(1.25)
    c = np.array([0.0, yb + 0.1, 1.22])
    shell('Sack', W(Spine2=0.6, Spine1=0.4), c, AX, (0.13, 0.08, 0.16), pu=2.3, pv=2.3, closed=True, mat='Webbing', nu=24, nv=12, smooth=0.8)
    tube('SackNeck', [c + np.array([0, 0, 0.15]), c + np.array([0.01, 0.0, 0.21])], 0.03, w=W(Spine2=1), mat='Webbing', sides=10)
    for s_ in (1, -1):
        tube(f'SackRope{s_}', [c + np.array([0.08 * s_, -0.05, 0.14]), np.array([0.11 * s_, (yf + yb) / 2, 1.46]), np.array([0.1 * s_, yf - 0.03, 1.3]),
                               c + np.array([0.09 * s_, -0.06, -0.12])], 0.006, w='near', mat='Strap', sides=6)


def build_basket():
    """gerla di vimini sulla schiena con i mattoni dentro (sostituisce il sacco)"""
    hw, yf, yb = torso_ext(1.25)
    c = np.array([0.0, yb + 0.13, 1.2])
    rings = []
    for z, r in ((-0.2, 0.11), (0.0, 0.14), (0.2, 0.17)):
        rings.append(np.array([c + np.array([math.sin(a) * r, math.cos(a) * r * 0.7, z]) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]))
    loft('Basket', W(Spine2=0.6, Spine1=0.4), rings, closed=True, thick=0.008, mat='Strap', soft=True)
    for k in range(5):
        block(f'Brick{k}', W(Spine2=1), c + np.array([-0.08 + 0.04 * k, 0.0, 0.19 + 0.01 * (k % 2)]), AX, (0.03, 0.05, 0.02), p=6, mat='Leather', bevel=0.002)
    for s_ in (1, -1):
        tube(f'BasketStrap{s_}', [c + np.array([0.1 * s_, -0.09, 0.16]), np.array([0.11 * s_, (yf + yb) / 2, 1.46]), np.array([0.1 * s_, yf - 0.03, 1.3]),
                                  c + np.array([0.08 * s_, -0.08, -0.16])], 0.007, w='near', mat='Strap', sides=6)



# ------------------------------------------------------------------ specchio
def mirror_parts():
    out = []
    for ob, w, mat, mir in list(PARTS):
        if not mir: continue
        me = ob.data.copy(); me.name = ob.name + '_R'
        for v in me.vertices: v.co.x = -v.co.x
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
        o2 = bpy.data.objects.new(ob.name + '_R', me); COL.objects.link(o2)
        if ob.name in PART_TAG: PART_TAG[o2.name] = PART_TAG[ob.name]
        if callable(w):
            w2 = (lambda f: (lambda p: {b.replace('Left', 'Right'): x for b, x in f(np.asarray(p) * np.array([-1, 1, 1])).items()}))(w)
        elif isinstance(w, dict): w2 = {b.replace('Left', 'Right'): x for b, x in w.items()}
        else: w2 = w
        out.append([o2, w2, mat, False])
    PARTS.extend(out)


# ------------------------------------------------------------------ materiali
PAL = dict(
    plate=(0.15, 0.15, 0.155),          # vernice grigio cenere sulle piastre
    edge=(0.4, 0.4, 0.39),              # acciaio sotto la vernice saltata
    trim=(0.30, 0.19, 0.07), trim_edge=(0.78, 0.6, 0.3), tarnish=(0.05, 0.04, 0.02),   # ottone d'officina
    steel=(0.16, 0.16, 0.17), rust=(0.14, 0.065, 0.03),
    leather=(0.07, 0.045, 0.028), leather_wear=(0.2, 0.14, 0.09),   # cuoio bruno da lavoro
    suit=(0.05, 0.05, 0.052), webbing=(0.09, 0.085, 0.07), strap=(0.07, 0.05, 0.035),
    band=(0.2, 0.2, 0.2),               # lana grigia del mantello e della giubba (Graumäntler)
    lens=(1.0, 0.45, 0.1), gem=(0.4, 0.02, 0.03),
)


def node(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items():
        if k in n.inputs: n.inputs[k].default_value = v
        else: setattr(n, k, v)
    return n


def _sock(n, ident):
    for x in n.inputs:
        if x.identifier == ident: return x
    raise KeyError(ident)


def _set(nt, sock, val):
    if hasattr(val, 'node') and hasattr(val, 'is_output'): nt.links.new(val, sock)
    elif isinstance(val, (tuple, list)): sock.default_value = (*val[:3], 1) if len(val) == 3 else tuple(val)
    else: sock.default_value = val


def mixc(nt, fac, a, b, blend='MIX'):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = blend
    _set(nt, _sock(n, 'Factor_Float'), fac); _set(nt, _sock(n, 'A_Color'), a); _set(nt, _sock(n, 'B_Color'), b)
    return next(o for o in n.outputs if o.identifier == 'Result_Color')


def mixf(nt, fac, a, b):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'FLOAT'
    _set(nt, _sock(n, 'Factor_Float'), fac); _set(nt, _sock(n, 'A_Float'), a); _set(nt, _sock(n, 'B_Float'), b)
    return next(o for o in n.outputs if o.identifier == 'Result_Float')


def mrange(nt, val, fmin, fmax, tmin=0.0, tmax=1.0):
    n = nt.nodes.new('ShaderNodeMapRange')
    n.inputs['From Min'].default_value = fmin; n.inputs['From Max'].default_value = fmax
    n.inputs['To Min'].default_value = tmin; n.inputs['To Max'].default_value = tmax
    _set(nt, n.inputs['Value'], val)
    return n.outputs['Result']


def mul(nt, a, b):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = 'MULTIPLY'; _set(nt, n.inputs[0], a); _set(nt, n.inputs[1], b); return n.outputs[0]


def add(nt, a, b):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = 'ADD'; _set(nt, n.inputs[0], a); _set(nt, n.inputs[1], b); return n.outputs[0]


def procedural(nt, kind):
    """(colore, rugosita', metallo, altezza, forza del rilievo)"""
    L = nt.links.new
    tc = node(nt, 'ShaderNodeTexCoord'); geo = node(nt, 'ShaderNodeNewGeometry')
    obj = tc.outputs['Object']
    nbig = node(nt, 'ShaderNodeTexNoise', Scale=3.0, Detail=4.0); L(obj, nbig.inputs['Vector'])
    nfine = node(nt, 'ShaderNodeTexNoise', Scale=60.0, Detail=8.0, Roughness=0.7); L(obj, nfine.inputs['Vector'])
    bev = node(nt, 'ShaderNodeBevel', Radius=0.005); bev.samples = 8
    dp = node(nt, 'ShaderNodeVectorMath', operation='DOT_PRODUCT')
    L(bev.outputs['Normal'], dp.inputs[0]); L(geo.outputs['Normal'], dp.inputs[1])
    edge = mrange(nt, dp.outputs['Value'], 0.985, 0.94)
    ao = node(nt, 'ShaderNodeAmbientOcclusion', Distance=0.04); ao.samples = 8
    cav = mrange(nt, ao.outputs['AO'], 0.85, 0.45)
    nmid = node(nt, 'ShaderNodeTexNoise', Scale=14.0, Detail=3.0); L(obj, nmid.inputs['Vector'])
    wear = mul(nt, edge, mrange(nt, nmid.outputs['Fac'], 0.42, 0.62))
    scr = node(nt, 'ShaderNodeTexWave', wave_type='BANDS', bands_direction='DIAGONAL'); scr.inputs['Scale'].default_value = 90.0
    scr.inputs['Distortion'].default_value = 25.0; scr.inputs['Detail'].default_value = 3.0; L(obj, scr.inputs['Vector'])
    scratch = mrange(nt, scr.outputs['Fac'], 0.93, 1.0)
    p = PAL
    if kind == 'Plate':
        # lacca blu-inchiostro con una leggera variazione, saltata sugli spigoli fino all'acciaio
        c = mixc(nt, 0.35, p['plate'], mrange(nt, nbig.outputs['Fac'], 0, 1, 0.75, 1.25), 'MULTIPLY')
        P2 = photo_lib.nodes(nt, obj, 'rusty_metal_04', 2.4) if not FAST else None
        if P2 is not None:
            chip = mrange(nt, mul(nt, P2['rel'], add(nt, 0.25, mul(nt, edge, 0.8))), 1.2, 1.35)
            mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; _set(nt, mx.inputs[0], wear); _set(nt, mx.inputs[1], chip)
            wear = mx.outputs[0]
        c = mixc(nt, wear, c, p['edge'])
        c = mixc(nt, mul(nt, cav, 0.5), c, (0.008, 0.008, 0.009))
        c = mixc(nt, mul(nt, scratch, 0.22), c, p['edge'])
        r = mixf(nt, wear, mrange(nt, nmid.outputs['Fac'], 0, 1, 0.34, 0.5), 0.28)   # lacca semilucida, acciaio piu' lucido
        m = mixf(nt, wear, 0.15, 1.0)
        dent = node(nt, 'ShaderNodeTexVoronoi', feature='SMOOTH_F1'); dent.inputs['Scale'].default_value = 14.0; L(obj, dent.inputs['Vector'])
        hgt = add(nt, add(nt, mul(nt, nmid.outputs['Fac'], 0.12), mul(nt, scratch, 0.45)), mul(nt, dent.outputs['Distance'], 0.6))
        return c, r, m, hgt, 0.09
    if kind in ('Leather', 'Glove'):
        # cuoio cerato: piu' chiaro e opaco dove si piega e si consuma, lucido dove e' unto
        cr = node(nt, 'ShaderNodeTexNoise', Scale=180.0, Detail=6.0, Roughness=0.8); L(obj, cr.inputs['Vector'])
        c = mixc(nt, mrange(nt, nfine.outputs['Fac'], 0.3, 0.7), p['leather'], tuple(x * 1.6 for x in p['leather']))
        c = mixc(nt, mul(nt, add(nt, wear, mul(nt, mrange(nt, nmid.outputs['Fac'], 0.55, 0.75), 0.4)), 0.55), c, p['leather_wear'])
        c = mixc(nt, mul(nt, cav, 0.5), c, (0.006, 0.005, 0.004))
        r = mixf(nt, mrange(nt, nmid.outputs['Fac'], 0.3, 0.7), 0.38, 0.62)
        return c, r, 0.0, add(nt, mul(nt, cr.outputs['Fac'], 0.6), mul(nt, nmid.outputs['Fac'], 0.3)), 0.12
    if kind == 'Trim':
        c = mixc(nt, mrange(nt, nbig.outputs['Fac'], 0.3, 0.7, 0.0, 0.35), p['trim'], p['tarnish'])
        c = mixc(nt, wear, c, p['trim_edge'])
        c = mixc(nt, mul(nt, mul(nt, cav, mrange(nt, nfine.outputs['Fac'], 0.3, 0.6)), 0.85), c, p['tarnish'])
        c = mixc(nt, mul(nt, scratch, 0.4), c, p['trim_edge'])
        return c, mrange(nt, nfine.outputs['Fac'], 0, 1, 0.28, 0.48), 1.0, add(nt, mul(nt, nmid.outputs['Fac'], 0.5), mul(nt, scratch, 0.25)), 0.06
    if kind == 'Steel':
        c = mixc(nt, wear, p['steel'], (0.5, 0.5, 0.49))
        c = mixc(nt, mul(nt, mul(nt, cav, mrange(nt, nfine.outputs['Fac'], 0.3, 0.6)), 0.7), c, p['rust'])
        c = mixc(nt, mul(nt, scratch, 0.45), c, (0.45, 0.45, 0.45))
        r = mixf(nt, wear, mrange(nt, nfine.outputs['Fac'], 0, 1, 0.34, 0.52), 0.2)
        r = mixf(nt, mul(nt, cav, 0.6), r, 0.75)
        return c, r, 1.0, add(nt, mul(nt, nmid.outputs['Fac'], 0.5), mul(nt, scratch, 0.35)), 0.08
    if kind == 'Suit':
        # tessuto balistico a trama fitta, imbottiture a coste
        weave = node(nt, 'ShaderNodeTexWave', wave_type='BANDS', bands_direction='Z'); weave.inputs['Scale'].default_value = 260.0; L(obj, weave.inputs['Vector'])
        rib = node(nt, 'ShaderNodeTexWave', wave_type='BANDS', bands_direction='Z'); rib.inputs['Scale'].default_value = 34.0; L(obj, rib.inputs['Vector'])
        c = mixc(nt, mul(nt, weave.outputs['Fac'], 0.5), p['suit'], tuple(x * 1.7 for x in p['suit']))
        c = mixc(nt, mul(nt, cav, 0.5), c, (0.008, 0.008, 0.009))
        return c, 0.78, 0.0, add(nt, mul(nt, weave.outputs['Fac'], 0.3), mul(nt, rib.outputs['Fac'], 0.5)), 0.25
    if kind in ('Webbing', 'Strap', 'Band'):
        weave = node(nt, 'ShaderNodeTexNoise', Scale=380.0, Detail=2.0); L(obj, weave.inputs['Vector'])
        col = {'Webbing': p['webbing'], 'Strap': p['strap'], 'Band': p['band']}[kind]
        c = mixc(nt, mrange(nt, nbig.outputs['Fac'], 0.3, 0.7, 0.0, 0.4), col, tuple(x * 0.55 for x in col))
        c = mixc(nt, mul(nt, wear, 0.5), c, tuple(min(1.0, x * 1.8 + 0.03) for x in col))
        c = mixc(nt, mul(nt, cav, 0.55), c, (0.01, 0.009, 0.008))
        return c, 0.85 if kind != 'Strap' else 0.6, 0.0, weave.outputs['Fac'], 0.1
    if kind == 'Rubber':
        c = mixc(nt, mrange(nt, nfine.outputs['Fac'], 0.3, 0.7), (0.012, 0.012, 0.013), (0.03, 0.03, 0.032))
        return c, 0.7, 0.0, nfine.outputs['Fac'], 0.05
    raise ValueError(kind)


PHOTO = {'Plate': ('blue_metal_plate', 1.4, 0.22, 0.12, 0.15),
         'Trim': ('rusty_metal_sheet', 2.0, 0.5, 0.2, 0.3),
         'Steel': ('metal_plate_02', 1.5, 0.7, 0.25, 0.4),
         'Leather': ('fabric_leather_02', 1.2, 0.45, 0.3, 0.7),
         'Glove': ('brown_leather', 2.0, 0.6, 0.3, 0.6),
         'Webbing': ('hessian_230', 2.5, 0.5, 0.2, 0.5),
         'Band': ('hessian_230', 1.6, 0.2, 0.2, 0.6),
         'Suit': ('rubberized_track', 4.0, 0.4, 0.2, 0.3)}


def grime(nt, kind, col, rough):
    """fango secco in basso e polvere negli incavi: sicurezza in servizio, non da parata"""
    if kind not in ('Plate', 'Steel', 'Leather', 'Suit', 'Webbing', 'Strap', 'Rubber'): return col, rough
    L = nt.links.new
    obj = node(nt, 'ShaderNodeTexCoord').outputs['Object']
    zs = node(nt, 'ShaderNodeSeparateXYZ'); L(obj, zs.inputs['Vector'])
    nb = node(nt, 'ShaderNodeTexNoise', Scale=6.0, Detail=6.0, Roughness=0.65); L(obj, nb.inputs['Vector'])
    mud = mul(nt, mrange(nt, zs.outputs['Z'], 0.45, 0.05), mrange(nt, nb.outputs['Fac'], 0.35, 0.6, 0.3, 1.0))
    col = mixc(nt, mul(nt, mud, 0.8), col, (0.045, 0.036, 0.026))
    rough = mixf(nt, mul(nt, mud, 0.8), rough, 0.92)
    mp = node(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (26.0, 26.0, 1.4); L(obj, mp.inputs['Vector'])
    st = node(nt, 'ShaderNodeTexNoise', Scale=1.0, Detail=5.0); L(mp.outputs['Vector'], st.inputs['Vector'])
    col = mixc(nt, mul(nt, mrange(nt, st.outputs['Fac'], 0.55, 0.66), 0.3), col, (0.06, 0.055, 0.05))   # colature di polvere
    return col, rough


def photo_layer(nt, kind, col, rough, height):
    if kind not in PHOTO or FAST: return col, rough, height
    pid, mult, kc, kr, kh = PHOTO[kind]
    tc = node(nt, 'ShaderNodeTexCoord')
    P = photo_lib.nodes(nt, tc.outputs['Object'], pid, mult)
    if P is None: return col, rough, height
    col = mixc(nt, kc, col, P['rel'], 'MULTIPLY')
    if 'rough' in P:
        r = nt.nodes.new('ShaderNodeMath'); r.operation = 'ADD'; r.use_clamp = True
        _set(nt, r.inputs[0], rough); _set(nt, r.inputs[1], mul(nt, P['rough'], kr)); rough = r.outputs[0]
    if 'disp' in P: height = add(nt, height, mul(nt, P['disp'], kh))
    return col, rough, height


def flat_material(name, color, rough, metal, emit=None, strength=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (*color, 1); bs.inputs['Roughness'].default_value = rough; bs.inputs['Metallic'].default_value = metal
    if emit:
        bs.inputs['Emission Color'].default_value = (*emit, 1); bs.inputs['Emission Strength'].default_value = strength
    return m


def bake_material(ob, kind, slot=0):
    name = 'SC_' + kind
    activate(ob)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    size = TEX if kind in ('Plate', 'Leather', 'Suit') else TEX // 2
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; L = nt.links.new
    out = nt.nodes['Material Output']; bs = nt.nodes['Principled BSDF']
    col, rough, metal, height, strength = procedural(nt, kind)
    col, rough, height = photo_layer(nt, kind, col, rough, height)
    col, rough = grime(nt, kind, col, rough)
    emis = node(nt, 'ShaderNodeEmission')
    ob.data.materials.clear(); ob.data.materials.append(m)
    imgs = {}

    def target(tag, noncolor):
        im = bpy.data.images.new(f'{name}_{tag}', size, size, alpha=False, float_buffer=False)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = im
        for n in nt.nodes: n.select = False
        tn.select = True; nt.nodes.active = tn
        imgs[tag] = (im, tn)

    SC.render.engine = 'CYCLES'; SC.cycles.samples = 8; SC.cycles.device = 'CPU'
    SC.render.bake.margin = 4
    target('BaseColor', False)
    _set(nt, emis.inputs['Color'], col)
    L(emis.outputs[0], out.inputs['Surface'])
    bpy.ops.object.bake(type='EMIT')
    comb = node(nt, 'ShaderNodeCombineColor'); comb.inputs['Red'].default_value = 1.0
    for ch_, src in (('Green', rough), ('Blue', metal)): _set(nt, comb.inputs[ch_], float(src) if isinstance(src, (int, float)) else src)
    L(comb.outputs[0], emis.inputs['Color'])
    target('ORM', True)
    bpy.ops.object.bake(type='EMIT')
    bump = node(nt, 'ShaderNodeBump', Strength=min(1.0, strength * 3.0), Distance=0.003)
    _set(nt, bump.inputs['Height'], height)
    L(bump.outputs['Normal'], bs.inputs['Normal'])
    L(bs.outputs[0], out.inputs['Surface'])
    target('Normal', True)
    SC.render.bake.normal_space = 'TANGENT'
    bpy.ops.object.bake(type='NORMAL')
    for n in list(nt.nodes):
        if n not in (out, bs): nt.nodes.remove(n)
    def tex(tag, noncolor):
        im = imgs[tag][0]; im.pack()
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = im
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        return tn
    L(tex('BaseColor', False).outputs['Color'], bs.inputs['Base Color'])
    sep = nt.nodes.new('ShaderNodeSeparateColor'); L(tex('ORM', True).outputs['Color'], sep.inputs['Color'])
    L(sep.outputs['Green'], bs.inputs['Roughness']); L(sep.outputs['Blue'], bs.inputs['Metallic'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); L(tex('Normal', True).outputs['Color'], nm.inputs['Color']); L(nm.outputs['Normal'], bs.inputs['Normal'])
    L(bs.outputs[0], out.inputs['Surface'])
    if TEXOUT:
        os.makedirs(TEXOUT, exist_ok=True)
        for tag, (im, _) in imgs.items():
            p_ = os.path.join(TEXOUT, f'{name}_{tag}.png'); im.filepath_raw = p_; im.file_format = 'PNG'; im.save()
    print('cotto', name, size, flush=True)


QUICK = {'Plate': (PAL['plate'], 0.4, 0.2), 'Trim': (PAL['trim'], 0.4, 1.0), 'Steel': (PAL['steel'], 0.45, 0.9),
         'Leather': (PAL['leather'], 0.55, 0.0), 'Glove': (PAL['leather'], 0.55, 0.0), 'Suit': (PAL['suit'], 0.8, 0.0),
         'Webbing': (PAL['webbing'], 0.85, 0.0), 'Strap': (PAL['strap'], 0.6, 0.0), 'Band': (PAL['band'], 0.85, 0.0),
         'Rubber': ((0.02, 0.02, 0.022), 0.7, 0.0)}


# ================================================================== costruzione
if not FAST: photo_lib.ensure(sorted({v[0] for v in PHOTO.values()} | {'rusty_metal_04'}))
build_coat()
build_hood_parts()
if not KN: build_mantle(long_=BM)
build_arms_light()
build_legs()
build_belt_tools()
if KN:
    with tagged('kn_cap'): build_knecht_cap()
    with tagged('kn_hood'): build_hood()
    with tagged('kn_sack'): build_sack()
    with tagged('kn_basket'): build_basket()
    with tagged('kn_apron'): build_apron()
elif BM:
    build_cuirass()
    build_pauldrons()
    build_ammo_pack()
    with tagged('srv_helm'): build_helmet(False); build_ear_muffs('h')
    with tagged('srv_helm_heavy'): build_helmet(True); build_ear_muffs('H')
    with tagged('srv_bandolier'): build_shell_bandolier()
    with tagged('srv_heavy_arms'): build_heavy_arms()
    with tagged('srv_heavy_legs'): build_heavy_legs()
else:
    build_tool_satchel()
    with tagged('srv_hood'): build_hood()
    with tagged('srv_site_helm'): build_site_helmet()
    with tagged('srv_apron'): build_apron()
    with tagged('srv_bracers'): build_insulated_bracers()
    with tagged('srv_kneepads'): build_kneepads()
mirror_parts()
build_suit_and_gloves()      # dopo: le misure usano la pelle originale

# pesi
for ob, w, mat, _ in PARTS:
    ob.parent = ARM
    mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = ARM
    if callable(w):
        for v in ob.data.vertices:
            for b_, x_ in w(np.array(v.co[:])).items():
                if x_ <= 1e-4: continue
                gg = ob.vertex_groups.get(PREFIX + b_) or ob.vertex_groups.new(name=PREFIX + b_)
                gg.add([v.index], float(x_), 'REPLACE')
    elif w == 'keep':
        pass
    elif w == 'near':
        pv = np.array([v.co[:] for v in ob.data.vertices]); _, nn = BKD.query(pv)
        for vi, bi in enumerate(nn):
            for g in ORIG_GROUPS[int(bi)]:
                gg = ob.vertex_groups.get(g[0]) or ob.vertex_groups.new(name=g[0])
                gg.add([vi], g[1], 'REPLACE')
    else:
        for b, x in w.items():
            g = ob.vertex_groups.new(name=PREFIX + b); g.add(list(range(len(ob.data.vertices))), float(x), 'REPLACE')

# unisce per materiale
groups = {}
for ob, w, mat, _ in PARTS: groups.setdefault(mat, []).append(ob)
merged = {}
for mat, obs in groups.items():
    for o in obs:
        at = o.data.attributes.get('ptag') or o.data.attributes.new('ptag', 'INT', 'FACE')
        t = TAGS.index(PART_TAG.get(o.name, ''))
        for d in at.data: d.value = t
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1: bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active; ob.name = 'SC_' + mat
    for md in list(ob.modifiers):
        if md.type == 'ARMATURE': ob.modifiers.remove(md)
    mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = ARM
    ob.parent = ARM
    merged[mat] = ob
    print(mat, len(ob.data.vertices), 'vertici', len(ob.data.polygons), 'facce', flush=True)

for mat, ob in merged.items():
    if mat == 'Glow': ob.data.materials.append(flat_material('SC_Glow', tuple(x * 0.25 for x in PAL['lens']), 0.15, 0.0, PAL['lens'], 6.0))
    elif mat == 'Cross': ob.data.materials.append(flat_material('SC_Cross', (0.012, 0.012, 0.013), 0.6, 0.0))
    elif mat == 'Gem': ob.data.materials.append(flat_material('SC_Gem', PAL['gem'], 0.08, 0.0, tuple(x * 0.6 for x in PAL['gem']), 1.0))
    elif FAST:
        c, r, m = QUICK[mat]; ob.data.materials.append(flat_material('SC_' + mat, c, r, m))
    else: bake_material(ob, mat)

# parti accendibili: facce etichettate -> mesh "SC_<materiale>@<parte>"
for mat, ob in list(merged.items()):
    at = ob.data.attributes.get('ptag')
    vals = sorted({d.value for d in at.data}) if at else []
    for t in vals:
        if t == 0: continue
        activate(ob)
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_mode(type='FACE'); bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.object.mode_set(mode='OBJECT')
        at = ob.data.attributes.get('ptag')
        for p_, d in zip(ob.data.polygons, at.data): p_.select = d.value == t
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.separate(type='SELECTED'); bpy.ops.object.mode_set(mode='OBJECT')
        for o in bpy.context.selected_objects:
            if o is not ob:
                o.name = ob.name + '@' + TAGS[t]; o.data.name = o.name
                print('parte', o.name, len(o.data.polygons), 'facce')
    ob.data.name = ob.name

blend = os.path.join(HERE, UNIT + '.blend')
bpy.ops.wm.save_as_mainfile(filepath=blend)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
for o in bpy.context.view_layer.objects: o.select_set(o.type in ('MESH', 'ARMATURE'))
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_skins=True, export_animations=False,
                          export_apply=False, export_yup=True, export_image_format='JPEG', export_jpeg_quality=92)
print('esportato', OUT)
