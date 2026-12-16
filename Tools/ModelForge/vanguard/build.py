# Modello d'autore della Vanguard Armor: un umano potenziato chiuso in un'armatura pesante a piastre.
#
#   python Tools/ModelForge/vanguard/build.py                    -> Models/Characters/vanguard/model.glb (armatura generica)
#   python Tools/ModelForge/vanguard/build.py --variant ordo     -> Models/Characters/vanguard/variants/vanguard_konrad.glb
#
# Com'e' fatto (vedi README.md):
#   - tuta sotto (campo di distanza -> marching cubes): si vede solo ai giunti, pesi di Blender (calore)
#   - armatura a piastre rigide: lamiere spesse a sfaccettature (loft di sezioni ottagonali con la chiglia), pieghe
#     arrotondate e bordi smussati netti, ognuna sul suo osso (le piastre non si stirano, scorrono una sull'altra);
#     spallacci a cupola con lame, collare alto, zaino-reattore, pistoni idraulici, cintura con tasche
#   - nucleo di pietra sul petto: ossidiana viola (generica) o nera incastonata nella pietra bianca (Ordo)
#   - texture cotte con Cycles: colore (usura sugli spigoli, sporco negli incavi), rugosita'/metallo, normali fini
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

VAR = arg('--variant', 'generic')
# Varianti dell'Ordo Domus Humilitatis: stesso corpo, pietra bianca (o grigio dei Serventi), croci nere, cotta di maglia.
# Ogni casta cambia elmo, stoffa, mantello e accessori (STY).
#   ordo            Konrad, Landmeister: elmo a secchio con le corna, cappa lunga, teschio e ossa
#   schildknappe    Cavalieri, grado III: elmo a cappello di ferro con la tesa, mantelletta corta, sopravveste bianca
#   novize          Preti Guerrieri, grado III: cappuccio ocra sull'elmo a secchio, finiture dorate, catene e corda
#   akoleth         Sacerdoti, grado III: elmo a mitra con la feritoia a croce e il camaglio, tonaca viola fino alle caviglie, astucci delle pergamene
# (I Fratelli Serventi non hanno passato la Trascrizione: sono umani, vedi Tools/ModelForge/serventi.)
STYLES = {
    'ordo': dict(unit='vanguard_konrad', helm='bucket', horns=True, cape='long', skull=True, tabard=0.56, stone=True, pack=False,
                 cloth=(0.62, 0.6, 0.55), cape_cloth=(0.62, 0.6, 0.55)),
    'schildknappe': dict(unit='ordo_schildknappe', helm='kettle', horns=False, cape='short', skull=False, tabard=0.5, stone=True, pack=False,
                         cloth=(0.66, 0.64, 0.6), cape_cloth=(0.66, 0.64, 0.6)),
    'novize': dict(unit='ordo_novize', helm='hood', horns=False, cape='long', skull=False, tabard=0.62, stone=True, pack=False, rope=True,
                   cloth=(0.36, 0.23, 0.08), cape_cloth=(0.06, 0.04, 0.018)),
    'akoleth': dict(unit='ordo_akoleth', helm='mitre', horns=False, cape=None, skull=False, tabard=0.86, stone=True, pack=False, scrolls=True,
                    cloth=(0.24, 0.17, 0.42), cape_cloth=(0.24, 0.17, 0.42)),
}
STY = STYLES.get(VAR, {})
ORDO = VAR in STYLES
CHARS = os.path.join(ROOT, 'Sandbox/GameData/Models/Characters/vanguard')
OUT = os.path.abspath(arg('--out', os.path.join(CHARS, 'variants', STY['unit'] + '.glb') if ORDO else os.path.join(CHARS, 'model.glb')))
TEX = int(arg('--tex', '2048'))
FAST = '--fast' in ARGV
TEXOUT = arg('--textures')   # cartella dove salvare le texture cotte come PNG          # senza cottura (anteprime veloci)

R = json.load(open(os.path.join(HERE, 'rig.json')))
J = {k: np.array(v, float) for k, v in R['joints'].items()}
PAR = R['parent']
PREFIX = R['prefix']

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
COL = SC.collection
PARTS = []      # (oggetto, pesi {osso: peso} o 'near', materiale)


# Parti accendibili del modello (SkinnedMesh::part nel motore): i pezzi costruiti dentro `with tagged('vg_helm_beak'):`
# finiscono in mesh a parte di nome "VG_<materiale>@vg_helm_beak", che il gioco mostra solo se un pezzo d'armatura indossato
# (o il suo aspetto) le chiede ("model_parts" nel JSON). Senza etichetta = sempre visibile.
PART_TAG = {}
TAGS = ['']


class tagged:
    def __init__(self, tag): self.tag = tag
    def __enter__(self): self.n = len(PARTS)
    def __exit__(self, *a):
        if self.tag not in TAGS: TAGS.append(self.tag)
        for ob, w, m in PARTS[self.n:]: PART_TAG[ob.name] = self.tag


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
    """terna ortonormale con ez lungo z"""
    ez = norm(z); h = np.asarray(hint, float)
    if abs(ez @ norm(h)) > 0.95: h = np.array([0, -1.0, 0]) if abs(ez[1]) < 0.9 else np.array([1.0, 0, 0])
    ex = norm(np.cross(h, ez)); ey = np.cross(ez, ex)
    return ex, ey, ez


AXES = (np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]))


def sp(t, e): return np.sign(t) * np.abs(t) ** e


# ------------------------------------------------------------------ primitive: superellissoide
def superq(center, axes, r, pu=3.0, pv=3.0, u=(-math.pi, math.pi), v=(-math.pi / 2, math.pi / 2), nu=48, nv=24, taper=(0.0, 0.0), keel=0.0, flare=0.0):
    """griglia di punti sulla superficie (u attorno all'asse z locale, v dal basso in alto). Ritorna V, F, chiuso_u"""
    ex, ey, ez = axes; a, b, c = r
    full = abs((u[1] - u[0]) - 2 * math.pi) < 1e-6
    U = np.linspace(u[0], u[1], nu, endpoint=not full)
    W = np.linspace(v[0], v[1], nv + 1)
    V = []
    for w in W:
        cw = sp(math.cos(w), 2 / pv); sw = sp(math.sin(w), 2 / pv)
        for uu in U:
            lx = a * cw * sp(math.cos(uu), 2 / pu); ly = b * cw * sp(math.sin(uu), 2 / pu); lz = c * sw
            t = lz / c                                         # -1 in basso, +1 in alto
            lx *= 1 + taper[0] * t + flare * t * t; ly *= 1 + taper[1] * t + flare * t * t
            if keel and ly < 0: ly -= keel * max(0.0, 1 - abs(lx) / a) ** 1.3 * (1 - 0.6 * t * t)   # prua in avanti (-y locale)
            V.append(center + ex * lx + ey * ly + ez * lz)
    F = []
    n = len(U)
    for i in range(nv):
        for j in range(n if full else n - 1):
            j2 = (j + 1) % n
            F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
    return np.array(V), F, full


def orient_out(ob, center):
    """normali verso l'esterno (rispetto al centro del guscio)"""
    me = ob.data; me.update()
    s = 0.0
    for p in me.polygons: s += (Vector(p.center) - Vector(center)).dot(p.normal) * p.area
    if s < 0:
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()


def finish(ob, thick=0.0, bevel=0.0, smooth=0.6, inward=True):
    if thick > 0:
        m = ob.modifiers.new('s', 'SOLIDIFY'); m.thickness = thick; m.offset = -1.0 if inward else 0.0; m.use_even_offset = True; m.use_rim = True
    if bevel > 0:
        m = ob.modifiers.new('b', 'BEVEL'); m.width = bevel; m.segments = 3; m.limit_method = 'ANGLE'; m.angle_limit = math.radians(30); m.profile = 0.6
    bake_modifiers(ob)
    for p in ob.data.polygons: p.use_smooth = True
    activate(ob)
    try: bpy.ops.object.shade_smooth_by_angle(angle=smooth)
    except Exception: pass


def shell(name, bone, center, axes, r, pu=3, pv=3, u=(-math.pi, math.pi), v=(-math.pi / 2, math.pi / 2), thick=0.025, bevel=0.005,
          mat='Plate', nu=40, nv=20, closed=False, weights=None, taper=(0.0, 0.0), keel=0.0, flare=0.0):
    center = np.asarray(center, float)
    V, F, full = superq(center, axes, r, pu, pv, u, v, nu, nv, taper, keel, flare)
    ob = link(name, V, F)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(ob.data); bm.free()
    orient_out(ob, center)
    finish(ob, 0.0 if closed else thick, bevel)
    PARTS.append((ob, weights or {bone: 1.0}, mat))
    return ob


def block(name, bone, center, axes, r, p=8.0, mat='Trim', weights=None, bevel=0.0, taper=(0.0, 0.0), keel=0.0):
    """blocco chiuso dagli spigoli arrotondati"""
    return shell(name, bone, center, axes, r, pu=p, pv=p, closed=True, bevel=bevel, mat=mat, nu=28, nv=14, weights=weights, taper=taper, keel=keel)


def limb_axes(a, b, hint=(0, 0, 1)):
    ex, ey, ez = frame(np.asarray(b) - np.asarray(a), hint)
    return ex, ey, ez


def mid(a, b, t=0.5): return np.asarray(a) * (1 - t) + np.asarray(b) * t


# ------------------------------------------------------------------ tuta sotto (campo di distanza)
def sdf_body(P):
    def caps(p, a, b, ra, rb):
        a = np.asarray(a); b = np.asarray(b); pa = p - a; ba = b - a
        h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
        return np.linalg.norm(pa - h[:, None] * ba, axis=1) - (ra + (rb - ra) * h)
    def ell(p, c, r):
        q = (p - np.asarray(c)) / np.asarray(r)
        return (np.linalg.norm(q, axis=1) - 1) * min(r)
    def smin(a, b, k=0.05):
        h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1); return b * (1 - h) + a * h - k * h * (1 - h)
    d = ell(P, (0, 0.0, 1.66), (0.27, 0.17, 0.20))
    for prim in (ell(P, (0, 0.0, 1.48), (0.22, 0.15, 0.20)), ell(P, (0, -0.01, 1.27), (0.20, 0.15, 0.14)),
                 caps(P, (0, 0.03, 1.78), (0, 0.02, 1.96), 0.085, 0.08), ell(P, (0, 0.005, 2.02), (0.105, 0.125, 0.13))):
        d = smin(d, prim, 0.06)
    for s in (1, -1):
        L = lambda n: J[n] * np.array([s, 1, 1])
        for prim in (caps(P, L('LeftShoulder') + [0.06 * s, 0, -0.02], L('LeftArm'), 0.09, 0.09), caps(P, L('LeftArm'), L('LeftForeArm'), 0.085, 0.072),
                     caps(P, L('LeftForeArm'), L('LeftHand'), 0.07, 0.052), caps(P, L('LeftHand'), L('LeftHandMiddle1') + [0.02 * s, 0, 0], 0.045, 0.04),
                     caps(P, L('LeftUpLeg') + [0, 0, 0.04], L('LeftLeg'), 0.12, 0.085), caps(P, L('LeftLeg'), L('LeftFoot'), 0.08, 0.058),
                     caps(P, L('LeftFoot') + [0, 0.02, -0.06], L('LeftToeBase') + [0, -0.03, 0.03], 0.058, 0.045)):
            d = smin(d, prim, 0.04)
        # dita: tubi sottili lungo le falangi
        for f in ('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'):
            ch = [L(f'LeftHand{f}{k}') for k in (1, 2, 3)]
            tip = ch[2] + (ch[2] - ch[1]) * 0.9
            for a, b in zip(ch + [], ch[1:] + [tip]): d = smin(d, caps(P, a, b, 0.017, 0.015), 0.012)
    return d


def build_suit():
    from skimage import measure
    h = 0.011
    lo = np.array([-1.25, -0.30, -0.02]); hi = np.array([1.25, 0.32, 2.22])
    n = np.ceil((hi - lo) / h).astype(int)
    xs, ys, zs = [lo[i] + np.arange(n[i]) * h for i in range(3)]
    vol = np.empty(n, np.float32)
    for i, x in enumerate(xs):
        Y, Z = np.meshgrid(ys, zs, indexing='ij')
        P = np.stack([np.full(Y.size, x), Y.ravel(), Z.ravel()], 1)
        vol[i] = sdf_body(P).reshape(Y.shape)
    v, f, _, _ = measure.marching_cubes(vol, 0.0, spacing=(h, h, h))
    v += lo
    ob = link('Suit', v, f[:, ::-1])
    activate(ob)
    m = ob.modifiers.new('d', 'DECIMATE'); m.ratio = 0.22
    m = ob.modifiers.new('sm', 'SMOOTH'); m.factor = 0.5; m.iterations = 4
    bake_modifiers(ob)
    for p in ob.data.polygons: p.use_smooth = True
    print('tuta', len(ob.data.vertices), len(ob.data.polygons))
    return ob


# ------------------------------------------------------------------ carapace
def cross_pattee(name, bone, center, axes, size, depth=0.008, mat='Cross'):
    """croce patente (bracci che si allargano), in rilievo sulla piastra: asse x/y nel piano, z verso fuori"""
    ex, ey, ez = axes; s = size
    out = []
    for k in range(4):
        a = k * math.pi / 2
        dx = ex * math.cos(a) + ey * math.sin(a); dy = -ex * math.sin(a) + ey * math.cos(a)
        out += [center + dy * 0.10 * s, center + dx * 0.5 * s + dy * 0.24 * s, center + dx * 0.5 * s - dy * 0.24 * s, center - dy * 0.10 * s]
    pts = np.array(out)
    V = list(pts) + list(pts + ez * depth)
    n = len(pts)
    F = [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    ob = link(name, V, F)
    finish(ob, 0, 0.0015)
    PARTS.append((ob, {bone: 1.0}, mat))


def gem(name, bone, center, axes, r, mat='Core'):
    """pietra sfaccettata (bipiramide ottagonale) incastonata"""
    ex, ey, ez = axes
    V = [center + ez * r * 0.55, center - ez * r * 0.25]
    ring = []
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 8
        ring.append(center + (ex * math.cos(a) + ey * math.sin(a)) * r * (1.25 if k % 2 == 0 else 1.0) + ez * r * 0.05)
    V += ring
    F = [(0, 2 + k, 2 + (k + 1) % 8) for k in range(8)] + [(1, 2 + (k + 1) % 8, 2 + k) for k in range(8)]
    ob = link(name, V, F)
    finish(ob, 0, 0, smooth=0.1)
    PARTS.append((ob, {bone: 1.0}, mat))
    return ob


def ring(name, bone, center, axes, r, tube, mat='Trim', nu=40):
    """anello (toro) nel piano xy delle assi"""
    ex, ey, ez = axes; V = []; F = []; nv = 10
    for i in range(nu):
        a = 2 * math.pi * i / nu; d = ex * math.cos(a) + ey * math.sin(a)
        for j in range(nv):
            b = 2 * math.pi * j / nv
            V.append(center + d * (r + tube * math.cos(b)) + ez * tube * math.sin(b))
    for i in range(nu):
        for j in range(nv):
            F.append((i * nv + j, i * nv + (j + 1) % nv, ((i + 1) % nu) * nv + (j + 1) % nv, ((i + 1) % nu) * nv + j))
    ob = link(name, V, F); finish(ob, 0, 0); PARTS.append((ob, {bone: 1.0}, mat))


def rivets(name, bone, pts, normals, r=0.0085, weights=None, mat='Trim'):
    """chiodi a testa tonda (mezze sfere schiacciate) nei punti dati"""
    V, F = [], []
    for p_, n_ in zip(pts, normals):
        ex, ey, ez = frame(n_)
        base = len(V)
        for i in range(4):
            vv = (i / 3) * math.pi / 2
            for k in range(8):
                a_ = 2 * math.pi * k / 8
                V.append(p_ + (ex * math.cos(a_) + ey * math.sin(a_)) * r * math.cos(vv) + ez * r * 0.6 * math.sin(vv))
        for i in range(3):
            for k in range(8):
                F.append((base + i * 8 + k, base + i * 8 + (k + 1) % 8, base + (i + 1) * 8 + (k + 1) % 8, base + (i + 1) * 8 + k))
    ob = link(name, V, F)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.to_mesh(ob.data); bm.free()
    finish(ob, 0, 0)
    PARTS.append((ob, weights or {bone: 1.0}, mat))


def rivet_row(name, bone, center, axes, r, u0, u1, n, v, weights=None, pu=3, pv=3, taper=(0.0, 0.0), out=0.004):
    """fila di chiodi lungo il bordo di un guscio (stessa forma del guscio, alla quota v)"""
    pts, nrm = [], []
    for k in range(n):
        uu = u0 + (u1 - u0) * (k + 0.5) / n
        V, _, _ = superq(np.asarray(center, float), axes, r, pu, pv, (uu, uu + 1e-3), (v, v + 1e-3), 2, 1, taper)
        p_ = V[0]; d_ = norm(p_ - np.asarray(center, float))
        pts.append(p_ + d_ * out); nrm.append(d_)
    rivets(name, bone, pts, nrm, weights=weights)


def tube(name, pts, r, weights='near', mat='Trim', sides=10, ribs=0):
    """tubo lungo una polilinea (cavi, tubi del fluido); ribs = anelli di rinforzo"""
    pts = [np.asarray(q, float) for q in pts]
    P = []
    for a_, b_ in zip(pts[:-1], pts[1:]):
        for t in np.linspace(0, 1, 6, endpoint=False): P.append(a_ * (1 - t) + b_ * t)
    P.append(pts[-1]); P = np.array(P)
    V, F = [], []
    for i, c in enumerate(P):
        tng = norm(P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)])
        ex, ey, _ = frame(tng)
        rr = r * (1.25 if ribs and i % ribs == 0 else 1.0)
        for k in range(sides):
            a_ = 2 * math.pi * k / sides
            V.append(c + (ex * math.cos(a_) + ey * math.sin(a_)) * rr)
    for i in range(len(P) - 1):
        for k in range(sides):
            F.append((i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k))
    ob = link(name, V, F); finish(ob, 0, 0)
    PARTS.append((ob, weights, mat))


def chain(name, pts, link_r=0.016, weights='near'):
    """catena: anelli alternati lungo una polilinea"""
    pts = [np.asarray(q, float) for q in pts]
    P = []
    for a_, b_ in zip(pts[:-1], pts[1:]):
        n_ = max(1, int(np.linalg.norm(b_ - a_) / (link_r * 1.6)))
        for t in np.linspace(0, 1, n_, endpoint=False): P.append(a_ * (1 - t) + b_ * t)
    for i, c in enumerate(P):
        tng = norm(P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)])
        ex, ey, ez = frame(tng)
        ax_ = (ez, ex if i % 2 else ey, ey if i % 2 else ex)
        ring(f'{name}{i}', None, c, ax_, link_r, link_r * 0.28, mat='Trim', nu=12)
        PARTS[-1] = (PARTS[-1][0], weights, 'Trim')


# ------------------------------------------------------------------ piastre sfaccettate (armatura pesante)
# Le piastre sono lamiere spesse piegate a sfaccettature (sezione ottagonale con la chiglia davanti), con spigoli
# smussati netti: niente cuscini arrotondati. Ogni pezzo e' un loft di anelli (o di archi aperti) con spessore vero.
FWD = np.array([0, -1.0, 0]); RIGHT = np.array([1.0, 0, 0]); UP = np.array([0, 0, 1.0])
FRONT_IDX = [7, 8, 9, 0, 1, 2, 3]     # da un fianco, per il davanti, all'altro fianco
BACK_IDX = [3, 4, 5, 6, 7]


def octo(a, b, c=0.36, keel=0.0):
    """sezione a rettangolo smussato con la chiglia: 0 = centro davanti (-y), poi in senso +x"""
    ca, cb = a * c, b * c
    return np.array([(0, -b - keel), (a - ca, -b), (a, -b + cb), (a, b - cb), (a - ca, b), (0, b),
                     (-a + ca, b), (-a, b - cb), (-a, -b + cb), (-a + ca, -b)], float)


def sect(c, kd, sd, a, b, cc=0.36, keel=0.0):
    c = np.asarray(c, float)
    return np.array([c + sd * x - kd * y for x, y in octo(a, b, cc, keel)])


def hard(ob, thick, bevel, smooth=0.35, rnd=0.0):
    """pieghe della lamiera arrotondate (rnd), spessore verso l'interno, smusso netto (due segmenti) sui bordi"""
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
    for p in ob.data.polygons: p.use_smooth = True
    activate(ob)
    try: bpy.ops.object.shade_smooth_by_angle(angle=smooth)
    except Exception: pass


RIM = 'Cross' if ORDO else 'Steel'      # bordi arrotolati: neri sull'Ordo (pietra bianca bordata di nero), acciaio nudo sulla generica


def loft(name, bone, rings, closed=True, thick=0.03, bevel=0.004, mat='Plate', weights=None, center=None, cap_top=False, smooth=0.35, rnd=0.014,
         rims=None, rim_r=None, rim_mat=None):
    rings = [np.asarray(r, float) for r in rings]; n = len(rings[0]); nr = len(rings)
    V = np.concatenate(rings); F = []
    for i in range(nr - 1):
        for j in range(n if closed else n - 1):
            j2 = (j + 1) % n
            F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
    if cap_top and closed: F.append(tuple(range((nr - 1) * n, nr * n)))
    ob = link(name, V, F)
    orient_out(ob, np.asarray(center, float) if center is not None else V.mean(0))
    hard(ob, thick, bevel, smooth, rnd)
    PARTS.append((ob, weights or {bone: 1.0}, mat))
    if rims:   # bordo arrotolato e rialzato lungo i lati della lamiera: e' quello che prende la luce e la fa sembrare metallo battuto
        rr = rim_r or max(0.0065, thick * 0.42)
        lines = []
        if rims in ('all', 'ends', 'bottom'): lines.append(list(rings[0]) + ([rings[0][0]] if closed else []))
        if rims in ('all', 'ends', 'top'): lines.append(list(rings[-1]) + ([rings[-1][0]] if closed else []))
        if rims in ('all', 'sides') and not closed: lines += [[r_[0] for r_ in rings], [r_[-1] for r_ in rings]]
        for k_, l_ in enumerate(lines): tube(f'{name}Rim{k_}', l_, rr, weights=weights or {bone: 1.0}, mat=rim_mat or RIM, sides=8)
    return ob


def limb(name, bone, P0, P1, kd, specs, idx=None, cc=0.36, thick=0.03, bevel=0.004, mat='Plate', weights=None, rnd=0.012, rims=None, rim_mat=None, cap_top=False):
    """piastra lungo un arto: specs = [(t lungo l'arto, mezza larghezza, mezza profondita', chiglia)]"""
    P0 = np.asarray(P0, float); P1 = np.asarray(P1, float); ax = norm(P1 - P0)
    kd = np.asarray(kd, float); kd = norm(kd - ax * (kd @ ax)); sd = np.cross(ax, kd)
    rings = []
    for t, a, b, k in specs:
        pts = sect(P0 + (P1 - P0) * t, kd, sd, a, b, cc, k)
        rings.append(pts if idx is None else pts[idx])
    return loft(name, bone, rings, closed=idx is None, thick=thick, bevel=bevel, mat=mat, weights=weights, center=mid(P0, P1), rnd=rnd, rims=rims, rim_mat=rim_mat, cap_top=cap_top)


def tring(z, y, a, b, keel, cc=0.38, idx=None, x=0.0):
    pts = sect((x, y, z), FWD, RIGHT, a, b, cc, keel)
    return pts if idx is None else pts[idx]


def arc(x, cy, zc, ry, rz, th0=200.0, th1=-25.0, n=8, ridge=0.0):
    """arco sfaccettato nel piano y-z (spallacci): da davanti in basso, sopra, a dietro in basso"""
    out = []
    for k in range(n):
        th = math.radians(th0 + (th1 - th0) * k / (n - 1))
        out.append((x, cy + ry * math.cos(th), zc + rz * math.sin(th) + ridge * max(0.0, math.cos(th - math.pi / 2)) ** 14))
    return np.array(out)


def edge_rivets(name, bone, pts, center, weights=None, r=0.0075, out=0.006):
    pts = np.asarray(pts, float); c = np.asarray(center, float)
    nrm = [norm(p - c) for p in pts]
    rivets(name, bone, [p + n_ * out for p, n_ in zip(pts, nrm)], nrm, r=r, weights=weights, mat='Steel')


def strap(name, bone, P0, P1, kd, t, a, b):
    """cinghia di cuoio attorno all'arto con la fibbia d'acciaio sul fianco esterno"""
    limb(name, bone, P0, P1, kd, [(t - 0.035, a, b, 0.0), (t + 0.035, a, b, 0.0)], thick=0.006, bevel=0.0015, mat='Leather', rnd=0.004)
    P0 = np.asarray(P0, float); P1 = np.asarray(P1, float); ax = norm(P1 - P0); kd = norm(np.asarray(kd, float) - ax * (np.asarray(kd, float) @ ax))
    sd = np.cross(ax, kd); c = P0 + (P1 - P0) * t - sd * (a + 0.006)
    block(name + 'Buckle', bone, c, (ax, kd, -sd), (0.03, 0.022, 0.006), p=8, mat='Steel', bevel=0.001)


def build_armor_left():
    """piastre del lato sinistro (poi specchiate) e del centro"""
    j = J; PI = math.pi
    # ---- corazza: botte sfaccettata con la chiglia, larga alle spalle, stretta in vita
    CU = [(1.50, 0.0, 0.24, 0.185, 0.03), (1.60, -0.005, 0.28, 0.205, 0.045), (1.72, -0.01, 0.315, 0.22, 0.06),
          (1.84, 0.0, 0.315, 0.215, 0.05), (1.935, 0.02, 0.235, 0.175, 0.02)]
    loft('Cuirass', 'Spine2', [tring(*s) for s in CU], thick=0.024, bevel=0.004, center=(0, 0.0, 1.7), rims='bottom')
    # pettorali sovrapposti, divisi da una fessura sulla chiglia
    PE = [(1.62, -0.005, 0.30, 0.23, 0.05), (1.73, -0.01, 0.335, 0.245, 0.065), (1.86, 0.0, 0.325, 0.235, 0.05)]
    for s_ in (1, -1):
        rings = []
        for i_, (z, y, a, b, k) in enumerate(PE):
            p = tring(z, y, a, b, k)
            q = p[[0, 1, 2, 3]] if s_ > 0 else p[[0, 9, 8, 7]]
            r_ = np.array([q[0] + (q[1] - q[0]) * 0.13, q[1], q[2], q[2] + (q[3] - q[2]) * 0.3])
            if i_ == 0: r_[:, 2] += np.array([-0.045, -0.02, 0.025, 0.04])     # bordo inferiore a V: punta in basso verso il centro
            rings.append(r_)
        loft('Pec' + ('L' if s_ > 0 else 'R'), 'Spine2', rings, closed=False, thick=0.02, bevel=0.004, center=(0, 0.05, 1.74), rims='all')
        edge_rivets('RivPec' + str(s_), 'Spine2', [r_[3] + (r_[2] - r_[3]) * 0.12 for r_ in rings] , (0, 0.05, 1.74))
    # nucleo: alloggiamento d'acciaio sulla chiglia, anello, pietra, due sbarre di protezione
    gax = (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0]))
    gc = np.array([0, -0.345, 1.725]) if not ORDO else np.array([0, -0.31, 1.548])     # Ordo: nucleo all'altezza del diaframma
    block('CoreHousing', 'Spine2', gc + [0, 0.03, 0], AXES, (0.078, 0.035, 0.078 if not ORDO else 0.066), p=10, mat='Plate' if ORDO else 'Steel', bevel=0.003)
    if ORDO:   # placca in mezzo al petto, a filo dei pettorali: ci si monta la croce
        block('CrossPlate', 'Spine2', (0, -0.312, 1.75), AXES, (0.072, 0.04, 0.085), p=10, mat='Plate', bevel=0.003)
    ring('CoreRing', 'Spine2', gc + [0, -0.008, 0], gax, 0.06, 0.011, mat='Trim')
    gem('Core', 'Spine2', gc + [0, -0.01, 0], gax, 0.046, mat='Core')
    if not ORDO:
        for x_ in (-0.024, 0.024): block(f'CoreBar{x_}', 'Spine2', gc + [x_, -0.03, 0], AXES, (0.0055, 0.006, 0.07), p=8, mat='Steel')
    # fianchi sotto le ascelle
    for s_ in (1, -1):
        loft('Flank' + str(s_), 'Spine2', [tring(z, 0.02, 0.33, 0.2, 0.0, idx=([2, 3, 4] if s_ > 0 else [8, 7, 6])) for z in (1.56, 1.76)],
             closed=False, thick=0.02, bevel=0.003, mat='Steel', center=(0, 0.02, 1.66))
    # addome: tre lame a embrice davanti, una piastra dietro
    for k, (z0, bn) in enumerate(((1.535, 'Spine1'), (1.47, 'Spine1'), (1.405, 'Spine'))):
        loft(f'Ab{k}', bn, [tring(z0, 0.0, 0.215 - 0.01 * k, 0.175, 0.03, idx=FRONT_IDX), tring(z0 - 0.078, 0.0, 0.228 - 0.01 * k, 0.185, 0.036, idx=FRONT_IDX)],
             closed=False, thick=0.016, bevel=0.003, center=(0, 0.03, z0), rims='bottom')
    loft('AbBack', 'Spine1', [tring(1.53, 0.0, 0.22, 0.175, 0.0, idx=BACK_IDX), tring(1.37, 0.0, 0.215, 0.17, 0.0, idx=BACK_IDX)],
         closed=False, thick=0.022, bevel=0.003, mat='Steel', center=(0, 0.0, 1.45))
    # cintura pesante, fibbia, tasche
    loft('Belt', 'Hips', [tring(1.335, -0.01, 0.25, 0.2, 0.02, cc=0.42), tring(1.245, -0.01, 0.255, 0.205, 0.022, cc=0.42)], thick=0.03, bevel=0.004,
         mat='Steel', center=(0, 0, 1.29))
    if not ORDO: block('Buckle', 'Hips', (0, -0.238, 1.29), AXES, (0.07, 0.018, 0.042), p=10, mat='Trim', bevel=0.003)
    for x_, y_ in ((0.205, -0.15), (0.258, 0.02), (0.13, 0.2), (-0.205, -0.15), (-0.258, 0.02), (-0.13, 0.2)):
        r_ = norm((x_, y_, 0)); t_ = np.cross(UP, r_)
        c_ = np.array([x_, y_, 1.0]) + r_ * 0.045; c_[2] = 1.27
        block(f'Pouch{x_}{y_}', 'Hips', c_ - r_ * 0.008, (t_, r_, UP), (0.038, 0.024, 0.042), p=10, mat='Leather', bevel=0.003)
        block(f'PouchLid{x_}{y_}', 'Hips', c_ + UP * 0.038, (t_, r_, UP), (0.041, 0.027, 0.01), p=10, mat='Leather')
    loft('Cod', 'Hips', [tring(1.235, -0.01, 0.1, 0.2, 0.04, idx=[9, 0, 1]), tring(1.08, 0.0, 0.065, 0.17, 0.03, idx=[9, 0, 1])],
         closed=False, thick=0.02, bevel=0.004, center=(0, 0, 1.16), rims='all')
    if not ORDO:
      with tagged('vg_drape'):   # drappo di battaglia: pezzo sbloccabile del bacino (waist_defender_drape)
        for side, y, sg in (('F', -0.255, -1), ('B', 0.235, 1)):
            V, F = [], []
            nz, nx = 12, 7
            for i in range(nz + 1):
                z = 1.23 - i * (0.62 / nz)
                for k in range(nx + 1):
                    x = -0.12 + 0.24 * k / nx
                    tear = 0.04 * math.sin(k * 2.7 + 1.3) if i == nz else 0.0
                    V.append((x * (1 + 0.15 * i / nz), y + sg * (0.01 + 0.02 * math.cos(math.pi * (k / nx - 0.5)) + 0.03 * i / nz), z + tear))
            for i in range(nz):
                for k in range(nx): F.append((i * (nx + 1) + k, i * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k))
            ob = link('Loin' + side, np.array(V), F); orient_out(ob, (0, 0, 1.0)); finish(ob, 0.006, 0.0)
            PARTS.append((ob, {'Hips': 1.0}, 'Cloth'))
        chain('BeltChain', [(-0.24, -0.17, 1.24), (-0.12, -0.25, 1.2), (0.05, -0.255, 1.21), (0.2, -0.2, 1.24)])
    # collare alto: basso davanti, sale ai lati e dietro a proteggere l'elmo; bordo d'ottone
    bot = tring(1.885, 0.02, 0.215, 0.19, 0.0)
    top = tring(1.95, 0.02, 0.2, 0.185, 0.0)
    top[:, 2] = 1.945 + 0.095 * np.clip((top[:, 1] + 0.17) / 0.32, 0, 1)
    loft('Collar', 'Spine2', [bot, top], thick=0.03, bevel=0.005, center=(0, 0.02, 1.9))
    tube('CollarRim', list(top) + [top[0]], 0.012, weights={'Spine2': 1.0}, mat=RIM, sides=8)
    shell('NeckGuard', 'Neck', (0, 0.03, 1.915), AXES, (0.12, 0.12, 0.045), pu=3, pv=4, v=(-1.0, 1.0), thick=0.02, bevel=0.004, mat='Steel')
    # zaino: alloggiamento, cappa alta dietro l'elmo, alette, scarichi; reattore in gabbia (generica)
    block('Pack', 'Spine2', (0, 0.33, 1.67), AXES, (0.24, 0.12, 0.23), p=10, mat='Plate', bevel=0.004, taper=(0.08, 0.0))
    if not ORDO or STY.get('pack'): block('PackCowl', 'Spine2', (0, 0.31, 1.925), AXES, (0.2, 0.1, 0.06), p=10, mat='Plate', bevel=0.004)
    for s_ in ((1, -1) if (not ORDO or STY.get('pack')) else ()):
        for k in range(6 if not ORDO else 0): block(f'Fin{k}{s_}', 'Spine2', (0.255 * s_, 0.33, 1.52 + 0.05 * k), AXES, (0.03, 0.095, 0.008), p=10, mat='Steel')
        a0 = np.array([0.15 * s_, 0.39, 1.9]); a1 = np.array([0.185 * s_, 0.47, 2.03])
        tube('Exhaust' + str(s_), [a0, a1], 0.036, weights={'Spine2': 1.0}, mat='Steel', sides=10, ribs=3)
        ring('ExhaustLip' + str(s_), 'Spine2', a1, frame(a1 - a0), 0.036, 0.009, mat='Trim', nu=16)
    if not ORDO:
        rc = np.array([0, 0.47, 1.67])
        tube('Reactor', [rc - UP * 0.16, rc + UP * 0.16], 0.075, weights={'Spine2': 1.0}, mat='Steel', sides=12, ribs=0)
        for z_ in (-0.16, 0.16):
            block(f'ReactorCap{z_}', 'Spine2', rc + UP * z_, AXES, (0.08, 0.08, 0.02), p=3, mat='Steel')
            ring(f'ReactorBand{z_}', 'Spine2', rc + UP * z_ * 0.85, AXES, 0.082, 0.012, mat='Trim', nu=24)
        block('ReactorWindow', 'Spine2', rc + [0, 0.072, 0], AXES, (0.026, 0.008, 0.11), p=8, mat='Glow')
        for th in (-0.75, -0.25, 0.25, 0.75):
            block(f'Cage{th}', 'Spine2', rc + [math.sin(th) * 0.092, math.cos(th) * 0.092, 0], AXES, (0.007, 0.007, 0.14), p=8, mat='Steel')
    # ---- spallaccio sinistro: cupola a sfaccettature, bordo d'ottone, due lame sotto, chiodi
    PW = {'LeftArm': 0.75, 'LeftShoulder': 0.25}
    PR = [(0.17, 0.04, 1.80, 0.2, 0.11), (0.25, 0.04, 1.79, 0.28, 0.21), (0.35, 0.045, 1.785, 0.305, 0.235),
          (0.44, 0.045, 1.78, 0.295, 0.22), (0.49, 0.05, 1.78, 0.285, 0.2)]
    PRG = (0.015, 0.04, 0.05, 0.045, 0.035)
    pr = [arc(*r_, n=9, ridge=g_) for r_, g_ in zip(PR, PRG)]
    pcen = (0.36, 0.045, 1.76)
    loft('Pauldron', None, pr, closed=False, thick=0.042, bevel=0.006, weights=PW, center=pcen)
    tube('PauldronRimO', list(pr[-1]), 0.013, weights=PW, mat=RIM, sides=8)
    tube('PauldronRimF', [r_[0] for r_ in pr], 0.012, weights=PW, mat=RIM, sides=8)
    tube('PauldronRimB', [r_[-1] for r_ in pr], 0.012, weights=PW, mat=RIM, sides=8)
    edge_rivets('RivPauldron', None, [p for p in pr[-1][1:-1]] + [r_[0] for r_ in pr[1:-1]] + [r_[-1] for r_ in pr[1:-1]], pcen, weights=PW, out=0.016)
    # tre lame a embrice sotto la cupola, che scendono lungo il braccio e coprono di piu' davanti e dietro
    for k, (x0, x1, ry, rz) in enumerate(((0.42, 0.5, 0.215, 0.17), (0.475, 0.55, 0.2, 0.155), (0.525, 0.6, 0.185, 0.14))):
        loft(f'PauldronLame{k}', None, [arc(x0, 0.05, 1.80, ry, rz, 218, -42, n=9), arc(x1, 0.05, 1.80, ry - 0.01, rz - 0.01, 218, -42, n=9)], closed=False,
             thick=0.016, bevel=0.003, weights={'LeftArm': min(1.0, 0.85 + 0.075 * k), 'LeftShoulder': max(0.0, 0.15 - 0.075 * k)}, center=(0.5, 0.05, 1.8),
             rims='top')
    # ---- braccio
    A, E, W, Hn = j['LeftArm'], j['LeftForeArm'], j['LeftHand'], j['LeftHandMiddle1']
    limb('Rerebrace', 'LeftArm', A, E, UP, [(0.45, 0.1, 0.1, 0.015), (0.95, 0.09, 0.095, 0.01)], thick=0.03, bevel=0.004)
    ax = limb_axes(A, E, (0, 0, 1))
    tube('ArmPiston', [mid(A, E, 0.45) + [0, -0.108, -0.02], mid(A, E, 0.86) + [0, -0.108, -0.02]], 0.016, weights={'LeftArm': 1.0}, mat='Steel', sides=10)
    tube('ArmRod', [mid(A, E, 0.86) + [0, -0.108, -0.02], mid(A, E, 1.0) + [0, -0.105, -0.02]], 0.008, weights={'LeftArm': 1.0}, mat='Trim', sides=8)
    ring('ElbowRing', 'LeftArm', mid(A, E, 0.95), ax, 0.08, 0.014, mat='Steel')
    shell('Couter', 'LeftForeArm', E + [0.0, 0.06, 0.0], frame((0, 1.0, 0.0), (0, 0, 1)), (0.085, 0.08, 0.07), pu=8, pv=2.4, v=(0.0, PI / 2), thick=0.024,
          bevel=0.004, mat='Plate')
    limb('Vambrace', 'LeftForeArm', E, W, UP, [(0.08, 0.085, 0.09, 0.01), (0.5, 0.106, 0.106, 0.03), (0.97, 0.122, 0.116, 0.028)], thick=0.022, bevel=0.004,
         rims='ends')
    strap('ForeStrap', 'LeftForeArm', E, W, UP, 0.3, 0.112, 0.112)
    limb('VambraceTop', 'LeftForeArm', E, W, UP, [(0.2, 0.116, 0.116, 0.06), (0.85, 0.117, 0.112, 0.05)], idx=[8, 9, 0, 1, 2], thick=0.016, bevel=0.003)
    wm = mid(E, W, 0.62) + [0, -0.118, 0]
    block('WristBox', 'LeftForeArm', wm, AXES, (0.055, 0.022, 0.032), p=10, mat='Steel', bevel=0.002)
    hax = limb_axes(W, Hn, (0, 0, 1))
    shell('Cuff', 'LeftHand', W + (W - E) * 0.05, hax, (0.08, 0.085, 0.04), pu=6, pv=6, v=(-1.2, 1.2), thick=0.018, bevel=0.003, mat='Steel')
    block('HandBack', 'LeftHand', mid(W, Hn, 0.55) + [0, 0, 0.028], hax, (0.062, 0.03, 0.082), p=10, mat='Plate', bevel=0.003)
    block('Knuckles', 'LeftHand', Hn + [-0.01, 0, 0.024], hax, (0.064, 0.022, 0.024), p=10, mat='Steel', bevel=0.002)
    block('Palm', 'LeftHand', mid(W, Hn, 0.55) + [0, 0, -0.012], hax, (0.055, 0.022, 0.075), p=3.5, mat='Suit')
    for f in ('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'):
        chn = [j[f'LeftHand{f}{k}'] for k in (1, 2, 3)]
        tip = chn[2] + (chn[2] - chn[1]) * 0.9
        pts = chn + [tip]
        for k in range(3):
            a_, b_ = pts[k], pts[k + 1]
            fa = limb_axes(a_, b_, (0, 0, 1)); L_ = np.linalg.norm(b_ - a_)
            block(f'{f}{k}', f'LeftHand{f}{k + 1}', mid(a_, b_), fa, (0.022, 0.021, L_ * 0.5 + 0.005), p=8, mat='Steel' if k == 0 else 'Plate', bevel=0.0015)
    # ---- gamba
    Hp, K, F, T = j['LeftUpLeg'], j['LeftLeg'], j['LeftFoot'], j['LeftToeBase']
    TW = {'LeftUpLeg': 0.7, 'Hips': 0.3}
    for k, (z0, z1, a0, a1) in enumerate(((1.27, 1.16, 0.275, 0.29), (1.19, 1.08, 0.29, 0.305), (1.11, 1.0, 0.302, 0.315))):
        loft(f'Tasset{k}', None, [tring(z0, -0.01, a0, 0.215, 0.03, idx=[1, 2, 3]), tring(z1, -0.01, a1, 0.225, 0.035, idx=[1, 2, 3])], closed=False,
             thick=0.016, bevel=0.003, weights=TW, center=(0.05, 0, 1.17), rims='bottom')
    limb('Cuisse', 'LeftUpLeg', Hp, K, FWD, [(0.08, 0.155, 0.155, 0.02), (0.5, 0.15, 0.15, 0.035), (0.9, 0.12, 0.12, 0.02)], thick=0.022, bevel=0.004, rims='bottom')
    strap('ThighStrap', 'LeftUpLeg', Hp, K, FWD, 0.62, 0.142, 0.142)
    limb('CuisseOuter', 'LeftUpLeg', Hp, K, FWD, [(0.2, 0.172, 0.168, 0.0), (0.72, 0.158, 0.152, 0.0)], idx=[9, 8, 7, 6], thick=0.016, bevel=0.003, mat='Steel')
    shell('Poleyn', 'LeftLeg', K + [0, -0.098, 0.012], frame((0, -1.0, 0), (0, 0, 1)), (0.105, 0.11, 0.085), pu=8, pv=2.6, v=(0.0, PI / 2), thick=0.03, bevel=0.005,
          keel=0.035)
    block('KneeRidge', 'LeftLeg', K + [0, -0.19, 0.012], AXES, (0.014, 0.016, 0.07), p=10, mat='Steel')
    gax2 = limb_axes(K, F, (0, 1, 0))
    ring('KneeRing', 'LeftLeg', K + (F - K) * 0.12, gax2, 0.09, 0.013, mat='Steel')
    limb('Greave', 'LeftLeg', K, F, FWD, [(0.08, 0.115, 0.12, 0.01), (0.45, 0.13, 0.135, 0.05), (0.92, 0.1, 0.105, 0.02)], thick=0.024, bevel=0.004, rims='ends')
    strap('CalfStrap', 'LeftLeg', K, F, FWD, 0.72, 0.112, 0.118)
    FI = [8, 9, 0, 1, 2]
    limb('KneeLameUp', 'LeftUpLeg', Hp, K, FWD, [(0.8, 0.136, 0.136, 0.04), (0.93, 0.13, 0.13, 0.05)], idx=FI, thick=0.014, bevel=0.003, rims='top')
    limb('KneeLameDn', 'LeftLeg', K, F, FWD, [(0.05, 0.126, 0.132, 0.05), (0.16, 0.13, 0.136, 0.052)], idx=FI, thick=0.014, bevel=0.003, rims='bottom')
    for k_, (t0, t1) in enumerate(((0.2, 0.36), (0.33, 0.49), (0.46, 0.62))):     # lamelle sullo stinco, a embrice verso il basso
        limb(f'ShinLame{k_}', 'LeftLeg', K, F, FWD, [(t0, 0.139, 0.144, 0.058), (t1, 0.137, 0.142, 0.055)], idx=FI, thick=0.012, bevel=0.0025, rims='top')
    tube('CalfPiston', [mid(K, F, 0.15) + [0, 0.145, 0], mid(K, F, 0.72) + [0, 0.128, 0]], 0.018, weights={'LeftLeg': 1.0}, mat='Steel', sides=10)
    tube('CalfRod', [mid(K, F, 0.72) + [0, 0.128, 0], mid(K, F, 0.9) + [0, 0.12, 0]], 0.009, weights={'LeftLeg': 1.0}, mat='Trim', sides=8)
    block('Boot', 'LeftFoot', (F[0], F[1] + 0.045, 0.1), AXES, (0.1, 0.09, 0.095), p=10, mat='Plate', bevel=0.004, taper=(-0.06, 0.0))   # tallone e caviglia
    block('Sole', 'LeftFoot', (F[0], F[1] - 0.05, 0.03), AXES, (0.108, 0.2, 0.018), p=12, mat='Steel', bevel=0.002)
    for k_ in range(8):
        block(f'Lug{k_}', 'LeftFoot' if k_ > 2 else 'LeftToeBase', (F[0], F[1] - 0.22 + 0.055 * k_, 0.007), AXES, (0.1, 0.014, 0.007), p=10, mat='Steel')
    # scarpa: guscio sfaccettato lungo il piede e tre lame a embrice sul collo del piede fino alla punta
    P0 = np.array([F[0], F[1] - 0.02, 0.1]); P1 = np.array([T[0], T[1] - 0.17, 0.045])
    limb('BootShell', 'LeftFoot', P0, P1, UP, [(0.0, 0.1, 0.085, 0.0), (0.55, 0.098, 0.066, 0.012), (1.0, 0.078, 0.036, 0.0)], thick=0.02, bevel=0.003, cap_top=True)
    for k_, (t0, t1) in enumerate(((0.0, 0.38), (0.32, 0.7), (0.64, 1.02))):
        limb(f'Sabaton{k_}', 'LeftFoot' if k_ == 0 else 'LeftToeBase', P0, P1, UP,
             [(t0, 0.108, 0.094 - 0.03 * t0, 0.01), (t1, 0.104, 0.09 - 0.03 * t1 - 0.012, 0.012)], idx=FI, thick=0.012, bevel=0.0025, rims='top')

    shell('AnkleGuard', 'LeftFoot', F + [0, 0, 0.05], gax2, (0.105, 0.115, 0.055), pu=8, pv=5, v=(-1.1, 1.1), thick=0.02, bevel=0.003, mat='Steel')
    build_helmet()


def cut(ob, boxes):
    """fori nella lamiera: differenza booleana con scatole (centro, mezze misure)"""
    bm = bmesh.new()
    for c, h in boxes:
        r_ = bmesh.ops.create_cube(bm, size=1.0)
        for v in r_['verts']: v.co = Vector((c[0] + v.co.x * 2 * h[0], c[1] + v.co.y * 2 * h[1], c[2] + v.co.z * 2 * h[2]))
    me = bpy.data.meshes.new('cutter'); bm.to_mesh(me); bm.free()
    bt = bmesh.new(); bt.from_mesh(ob.data)   # normali coerenti verso l'esterno: con il solido rovesciato la booleana lo svuota
    bmesh.ops.recalc_face_normals(bt, faces=bt.faces[:]); bt.to_mesh(ob.data); bt.free()
    co = bpy.data.objects.new('cutter', me); COL.objects.link(co)
    m = ob.modifiers.new('cut', 'BOOLEAN'); m.operation = 'DIFFERENCE'; m.object = co; m.solver = 'EXACT'
    m.use_self = True; m.use_hole_tolerant = True   # lamiere smussate: gli smussi possono toccarsi
    bake_modifiers(ob); bpy.data.objects.remove(co, do_unlink=True)
    for p in ob.data.polygons: p.use_smooth = True
    activate(ob)
    try: bpy.ops.object.shade_smooth_by_angle(angle=0.35)
    except Exception: pass


def horn(name, bone, pts, r0, r1, mat='Cross', sides=12):
    """corno: anelli che si stringono lungo una curva"""
    pts = [np.asarray(p, float) for p in pts]; rings = []
    for i, c in enumerate(pts):
        t = i / (len(pts) - 1); r = r0 + (r1 - r0) * t ** 0.85
        tng = norm(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]); ex, ey, _ = frame(tng)
        rings.append([c + (ex * math.cos(a) + ey * math.sin(a)) * r for a in np.linspace(0, 2 * math.pi, sides, endpoint=False)])
    ob = loft(name, bone, rings, thick=0.0, bevel=0.0, mat=mat, center=pts[len(pts) // 2], rnd=0.0, smooth=1.2)
    return ob


def bezier(p0, p1, p2, n=14):
    p0, p1, p2 = (np.asarray(p, float) for p in (p0, p1, p2))
    return [(1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2 for t in np.linspace(0, 1, n)]


def build_helmet():
    PI = math.pi
    hc = np.array([0, 0.0, 2.025])
    if ORDO and STY['helm'] in ('kettle', 'round', 'goggles', 'mitre'):
        return build_helmet_ordo(hc)
    if ORDO:
        # elmo a secchio teutonico: fianchi quasi dritti, cima piatta, croce nera sul viso (banda della fronte + nasale),
        # due feritoie, fori di respirazione, chiodi sul bordo, cimiero a corna nere
        def hr(dz, y, a, b, k, idx=None): return tring(hc[2] + dz, y, a, b, k, cc=0.28, idx=idx)
        HR = [(-0.205, -0.025, 0.228, 0.232, 0.045), (-0.15, -0.008, 0.172, 0.187, 0.03), (-0.06, 0.0, 0.153, 0.168, 0.026), (0.06, 0.0, 0.151, 0.166, 0.026),
              (0.15, 0.0, 0.143, 0.158, 0.02), (0.176, 0.0, 0.12, 0.134, 0.012), (0.186, 0.0, 0.055, 0.065, 0.0)]
        helm = loft('Helm', 'Head', [hr(*h) for h in HR], thick=0.032, bevel=0.005, cap_top=True, center=hc, rnd=0.012)
        # feritoie e fori di respirazione tagliati davvero nella lamiera: la luce sta dentro, in fondo alla visiera
        holes = [((0.062 * s_, -0.18, hc[2] + 0.03), (0.042, 0.035, 0.0065)) for s_ in (1, -1)]
        for s_ in (1, -1):
            for k in range(3):
                for q in range(2 if k != 1 else 3):
                    dx = (0.0 if k != 1 else -0.014) + 0.014 * q
                    holes.append((((0.075 + dx) * s_, -0.17, hc[2] - 0.06 - 0.022 * k), (0.0045, 0.035, 0.0045)))
        cut(helm, holes)
        rim = hr(-0.205, -0.025, 0.228, 0.232, 0.045)
        tube('HelmRim', list(rim) + [rim[0]], 0.011, weights={'Head': 1.0}, mat='Trim', sides=8)
        band = hr(-0.15, -0.008, 0.177, 0.192, 0.031)
        tube('HelmBand', list(band) + [band[0]], 0.009, weights={'Head': 1.0}, mat='Cross', sides=8)
        loft('BrowBand', 'Head', [hr(0.052, 0.0, 0.158, 0.173, 0.03, FRONT_IDX), hr(0.088, 0.0, 0.157, 0.172, 0.03, FRONT_IDX)], closed=False,
             thick=0.01, bevel=0.002, mat='Cross', center=hc, rnd=0.004)
        block('Nasal', 'Head', hc + [0, -0.198, -0.045], AXES, (0.019, 0.008, 0.135), p=8, mat='Cross', bevel=0.002)
        for s_ in (1, -1):
            block('Slit' + str(s_), 'Head', hc + [0.062 * s_, -0.152, 0.03], AXES, (0.044, 0.004, 0.0075), p=8, mat='Glow')
            if not STY['horns']: continue
            hp = bezier(hc + [0.115 * s_, 0.0, 0.15], hc + [0.29 * s_, -0.02, 0.15], hc + [0.37 * s_, -0.07, 0.31])
            horn('Horn' + str(s_), 'Head', hp, 0.045, 0.004)
            ring('HornBand' + str(s_), 'Head', hp[1], frame(hp[2] - hp[0]), 0.04, 0.007, mat='Trim', nu=18)
        rim2 = hr(-0.178, -0.017, 0.2, 0.21, 0.038)
        edge_rivets('RivHelm', 'Head', [rim2[i] for i in range(len(rim2))], hc + [0, 0, -0.1], out=0.006)
        cross_pattee('CrossHelm', 'Head', hc + [0, 0.0, 0.189], (np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])), 0.11)
        if STY['helm'] == 'hood': build_hood(hc)
        return
    # Elmo della Vanguard: calotta, guance, tubi, cresta e lame della nuca in comune; il viso cambia con l'elmo indossato.
    #  - vg_helm_base (head_defender): viso piatto e squadrato, fronte dritta, due feritoie tagliate nella lamiera con la luce
    #    in fondo, respiratore a feritoie orizzontali sotto
    #  - vg_helm_beak (head_defender_assault, sbloccabile): fronte a becco che scende sul viso, feritoie inclinate, mascella a prua
    def hr(dz, y, a, b, k, idx=None): return tring(hc[2] + dz, y, a, b, k, cc=0.4, idx=idx)
    loft('Dome', 'Head', [hr(-0.05, 0.01, 0.15, 0.168, 0.03), hr(0.04, 0.01, 0.158, 0.178, 0.05), hr(0.10, 0.015, 0.14, 0.165, 0.045),
                          hr(0.14, 0.02, 0.095, 0.125, 0.03), hr(0.157, 0.02, 0.04, 0.055, 0.0)], thick=0.03, bevel=0.005, cap_top=True,
         center=hc + [0, 0.01, 0.0], rnd=0.006)
    for s_ in (1, -1):
        block('Cheek' + str(s_), 'Head', hc + [0.166 * s_, 0.005, -0.015], AXES, (0.03, 0.09, 0.085), p=10, mat='Plate', bevel=0.003, keel=0.02)
        block('CheekFin' + str(s_), 'Head', hc + [0.19 * s_, 0.06, 0.03], frame((0, 0.5, 1.0)), (0.01, 0.03, 0.06), p=10, mat='Steel', bevel=0.002)
        tube('Hose' + str(s_), [hc + [0.10 * s_, 0.15, -0.08], (0.15 * s_, 0.27, 1.99), (0.14 * s_, 0.35, 1.95)], 0.016, ribs=3, mat='Steel')
    block('Crest', 'Head', hc + [0, -0.01, 0.152], AXES, (0.01, 0.12, 0.012), p=10, mat='Plate')
    for k, (z0, z1) in enumerate(((-0.06, -0.14), (-0.12, -0.19))):
        loft(f'Nape{k}', 'Head', [hr(z0, 0.0, 0.152 - 0.008 * k, 0.172 - 0.008 * k, 0.0, BACK_IDX), hr(z1, 0.0, 0.145 - 0.008 * k, 0.165 - 0.008 * k, 0.0, BACK_IDX)],
             closed=False, thick=0.024, bevel=0.004, center=hc)
    with tagged('vg_helm_base'):
        loft('BrowFlat', 'Head', [hr(0.03, 0.0, 0.166, 0.186, 0.03, FRONT_IDX), hr(0.072, 0.0, 0.163, 0.181, 0.026, FRONT_IDX)], closed=False,
             thick=0.028, bevel=0.005, center=hc, rnd=0.004, rims='bottom')
        loft('FacePlate', 'Head', [hr(0.034, 0.0, 0.153, 0.173, 0.022, FRONT_IDX), hr(-0.08, -0.004, 0.141, 0.176, 0.03, FRONT_IDX),
                                          hr(-0.178, 0.0, 0.092, 0.142, 0.02, FRONT_IDX)], closed=False, thick=0.026, bevel=0.004,
                    center=hc + [0, 0.02, -0.06], rnd=0.004, rims='bottom')
        # occhi: lenti dentro cornici d'acciaio (la lente sta 2 mm indietro rispetto alla cornice: non sporge)
        for s_ in (1, -1):
            ec = hc + [0.054 * s_, -0.193, 0.006]
            for dz in (0.0115, -0.0115): block(f'EyeFrameH{dz}{s_}', 'Head', ec + [0, 0, dz], AXES, (0.037, 0.006, 0.003), p=8, mat='Steel')
            for dx in (0.034, -0.034): block(f'EyeFrameV{dx}{s_}', 'Head', ec + [dx, 0, 0], AXES, (0.0035, 0.006, 0.0135), p=8, mat='Steel')
            block('EyeLens' + str(s_), 'Head', hc + [0.054 * s_, -0.194, 0.006], AXES, (0.03, 0.004, 0.0085), p=10, mat='Glow')
        # respiratore: griglia a lamelle orizzontali al centro, sfiati piccoli sui lati del viso
        block('Breather', 'Head', hc + [0, -0.202, -0.108], AXES, (0.046, 0.013, 0.042), p=10, mat='Steel', bevel=0.002)
        for k in range(4):
            block(f'BreathSlat{k}', 'Head', hc + [0, -0.216, -0.08 - 0.018 * k], AXES, (0.041, 0.0045, 0.0045), p=10, mat='Plate')
        for s_ in (1, -1):
            ex_ = norm((0.5 * s_, 0.86, 0)); ey_ = norm((0.86 * s_, -0.5, 0))
            for k in range(3):
                block(f'SideVent{k}{s_}', 'Head', hc + [0.104 * s_, -0.16, -0.075 - 0.02 * k], (ex_, ey_, UP), (0.022, 0.005, 0.0045), p=10, mat='Steel')
    with tagged('vg_helm_beak'):
        b0 = hr(0.03, 0.0, 0.17, 0.19, 0.065, FRONT_IDX); b1 = hr(0.075, 0.0, 0.165, 0.184, 0.05, FRONT_IDX)
        b0[3, 2] -= 0.042; b0[2, 2] -= 0.017; b0[4, 2] -= 0.017
        loft('Brow', 'Head', [b0, b1], closed=False, thick=0.032, bevel=0.005, center=hc, rnd=0.004)
        block('VisorPit', 'Head', hc + [0, -0.15, -0.01], AXES, (0.112, 0.02, 0.032), p=10, mat='Steel', bevel=0.002)
        for s_ in (1, -1):
            a_ = math.radians(17); ex_ = np.array([math.cos(a_), 0, s_ * math.sin(a_)]); ey_ = np.array([0, 1.0, 0]); ez_ = np.cross(ex_, ey_)
            block('Eye' + str(s_), 'Head', hc + [0.05 * s_, -0.171, -0.012], (ex_, ey_, ez_), (0.034, 0.004, 0.0042), p=12, mat='Glow')
        loft('Jaw', 'Head', [hr(-0.025, 0.0, 0.15, 0.172, 0.045, FRONT_IDX), hr(-0.10, -0.01, 0.122, 0.18, 0.1, FRONT_IDX),
                             hr(-0.178, 0.0, 0.06, 0.125, 0.065, FRONT_IDX)], closed=False, thick=0.028, bevel=0.005, center=hc + [0, 0.02, -0.06], rnd=0.004)
        for s_ in (1, -1):
            ex_ = norm((0.5 * s_, 0.86, 0)); ey_ = norm((0.86 * s_, -0.5, 0))
            for k in range(4):
                block(f'Slat{k}{s_}', 'Head', hc + [0.112 * s_, -0.158, -0.05 - 0.024 * k], (ex_, ey_, UP), (0.04, 0.006, 0.0065), p=10, mat='Steel')


def cape_y(x, z):
    yb = np.interp(z, [0.58, 1.0, 1.6, 1.86, 1.92, 1.96], [0.53, 0.48, 0.50, 0.49, 0.40, 0.22])
    return yb - 0.09 * (x / 0.45) ** 2


def cape_w(z): return np.interp(z, [0.58, 1.5, 1.85, 1.96], [0.47, 0.39, 0.34, 0.2])


def cape_weights(p):
    z = p[2]
    if z > 1.55: return {'Spine2': 1.0}
    if z > 1.25:
        t = (1.55 - z) / 0.3; return {'Spine2': 1 - t, 'Spine1': t}
    t = min(1.0, (1.25 - z) / 0.4); return {'Spine1': 1 - t * 0.6, 'Hips': t * 0.6}


def surface_grid(name, xr, zr, yfun, off, nx, nz, mat, weights, jag=0.0):
    V, F = [], []
    zs = np.linspace(zr[0], zr[1], nz + 1)
    for i, z in enumerate(zs):
        x0, x1 = xr(z) if callable(xr) else xr
        for k in range(nx + 1):
            x = x0 + (x1 - x0) * k / nx
            zz = z + (jag * abs(math.sin(k * 1.9 + 0.4)) if (jag and i == 0) else 0.0)
            V.append((x, yfun(x, zz) + off, zz))
    for i in range(nz):
        for k in range(nx): F.append((i * (nx + 1) + k, i * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k))
    ob = link(name, np.array(V), F)
    orient_out(ob, (0, 0.0, 1.3))
    return ob


def build_tabard(length):
    """sopravveste davanti e dietro dalla cintura in giu' (lunga 'length' m), con la croce nera; piu' larga in basso
    se e' lunga (la tonaca dell'Akoleth arriva sotto il polpaccio e si apre per lasciar camminare)"""
    long_ = length > 0.65
    for side, y, sgn in (('F', -0.262, -1), ('B', 0.245, 1)):
        V, F = [], []
        nz, nx = (20 if long_ else 14), 9
        for i in range(nz + 1):
            t = i / nz
            z = 1.22 - t * length
            w = 0.19 + t * (0.06 if long_ else 0.022)
            for k in range(nx + 1):
                x = -w + 2 * w * k / nx
                bulge = 0.03 * math.cos(math.pi * (k / nx - 0.5))
                tear = 0.05 * abs(math.sin(k * 2.3 + 0.7)) if i == nz else 0.0
                V.append((x, y + sgn * (0.012 + bulge) + sgn * (0.02 + (0.07 if long_ else 0.0)) * t, z + tear))
        for i in range(nz):
            for k in range(nx):
                F.append((i * (nx + 1) + k, i * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k))
        ob = link('Tabard' + side, np.array(V), F)
        orient_out(ob, (0, 0, 1.0)); finish(ob, 0.006, 0.0)
        PARTS.append((ob, {'Hips': 1.0}, 'Cloth'))
        cross_pattee('CrossTabard' + side, 'Hips', np.array([0, y + sgn * (0.05 if not long_ else 0.085), 1.05]), (np.array([1.0 * -sgn, 0, 0]), np.array([0, 0, 1.0]), np.array([0, sgn * 1.0, 0])), 0.2, depth=0.004)
        PARTS[-1] = (PARTS[-1][0], {'Hips': 1.0}, 'Cross')
    if long_:   # fianchi della tonaca: due teli stretti che chiudono i lati fino a mezza coscia
        for s_ in (1, -1):
            V, F = [], []
            nz, nx = 10, 4
            for i in range(nz + 1):
                t = i / nz; z = 1.22 - t * 0.5
                for k in range(nx + 1):
                    yy = -0.2 + 0.4 * k / nx
                    V.append((s_ * (0.27 + 0.05 * t), yy * (1 + 0.2 * t), z))
            for i in range(nz):
                for k in range(nx): F.append((i * (nx + 1) + k, i * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k + 1, (i + 1) * (nx + 1) + k))
            ob = link('RobeSide' + str(s_), np.array(V), F); orient_out(ob, (0, 0, 1.0)); finish(ob, 0.006, 0.0)
            PARTS.append((ob, {'Hips': 1.0}, 'Cloth'))


def build_mantlet():
    """Schildknappe: mantelletta bianca sulle spalle (fino a meta' schiena) con la croce nera"""
    ob = surface_grid('Mantlet', lambda z: (-cape_w(z) - 0.03, cape_w(z) + 0.03), (1.3, 1.96), cape_y, 0.01, 20, 16, 'Cape', cape_weights, jag=0.03)
    finish(ob, 0.008, 0.0)
    PARTS.append((ob, cape_weights, 'Cape'))
    for nm, xr, zr, off in (('MantCrossV', (-0.05, 0.05), (1.42, 1.8), 0.014), ('MantCrossH', (-0.17, 0.17), (1.6, 1.68), 0.0147)):
        o2 = surface_grid(nm, xr, zr, cape_y, off, 10, 12, 'Cross', cape_weights)
        finish(o2, 0.0, 0.0)
        PARTS.append((o2, cape_weights, 'Cross'))


def build_rope():
    """Novize: cordone del penitente in vita con due capi che pendono, e catene a tracolla"""
    belt = tring(1.3, -0.01, 0.262, 0.212, 0.02, cc=0.42)
    tube('Rope', list(belt) + [belt[0]], 0.014, weights={'Hips': 1.0}, mat='Leather', sides=8, ribs=12)
    for x_ in (0.06, 0.11):
        tube(f'RopeEnd{x_}', [(x_, -0.27, 1.3), (x_ + 0.01, -0.29, 1.12), (x_ - 0.005, -0.29, 0.95)], 0.012, weights={'Hips': 1.0}, mat='Leather', sides=8, ribs=6)
    chain('Bandolier', [(0.25, -0.2, 1.86), (0.08, -0.33, 1.62), (-0.12, -0.3, 1.42), (-0.24, -0.2, 1.3)], weights={'Spine2': 1.0})


def build_scrolls():
    """Akoleth: tre astucci delle pergamene sulla schiena (cuoio e finiture), libro incatenato al fianco"""
    for k, (x_, h_) in enumerate(((-0.13, 0.36), (0.0, 0.42), (0.13, 0.36))):
        a0 = np.array([x_, 0.5, 1.5]); a1 = a0 + [0, 0.03, h_]
        tube(f'Scroll{k}', [a0, a1], 0.05, weights={'Spine2': 1.0}, mat='Leather', sides=12, ribs=0)
        for t_ in (0.1, 0.9):
            ring(f'ScrollBand{k}{t_}', 'Spine2', a0 + (a1 - a0) * t_, frame(a1 - a0), 0.052, 0.008, mat='Trim', nu=18)
        block(f'ScrollCap{k}', 'Spine2', a1 + [0, 0, 0.012], AXES, (0.055, 0.055, 0.018), p=3, mat='Trim')
    block('Book', 'Hips', (0.29, -0.06, 1.12), AXES, (0.03, 0.09, 0.12), p=10, mat='Leather', bevel=0.004)
    block('BookClasp', 'Hips', (0.322, -0.06, 1.12), AXES, (0.004, 0.06, 0.02), p=10, mat='Trim')
    chain('BookChain', [(0.25, -0.12, 1.26), (0.3, -0.1, 1.2), (0.31, -0.07, 1.24)], link_r=0.011, weights={'Hips': 1.0})


def build_tau_back():
    """Büchsenmeister: mantello grigio dei Serventi con la croce a tau (mezza croce) nera sulla schiena"""
    for nm, xr, zr, off in (('TauV', (-0.055, 0.055), (0.95, 1.5), 0.004), ('TauH', (-0.25, 0.25), (1.42, 1.53), 0.0047)):
        o2 = surface_grid(nm, xr, zr, cape_y, off, 12, 16, 'Cross', cape_weights)
        finish(o2, 0.0, 0.0)
        PARTS.append((o2, cape_weights, 'Cross'))


def build_hood(hc):
    """Novize: cappuccio di stoffa ocra calato sull'elmo a secchio, aperto davanti (si vedono croce e feritoie)"""
    def hd(dz, a, b, y=0.03):
        pts = tring(hc[2] + dz, y, a, b, 0.0, cc=0.45)
        return pts[[1, 2, 3, 4, 5, 6, 7, 8, 9]]   # dai lati alla nuca: il davanti resta aperto
    rings = [hd(-0.28, 0.33, 0.3, 0.06), hd(-0.21, 0.27, 0.27, 0.04), hd(-0.08, 0.245, 0.25, 0.03), hd(0.06, 0.235, 0.245, 0.03),
             hd(0.17, 0.215, 0.235, 0.035), hd(0.24, 0.17, 0.2, 0.05), hd(0.285, 0.09, 0.12, 0.07)]
    loft('Hood', 'Head', rings, closed=False, thick=0.02, bevel=0.0, mat='Cloth', center=hc + [0, 0.04, 0], rnd=0.03)
    # cowl: giro di stoffa sulle spalle sotto il cappuccio
    cw = [tring(1.86, 0.03, 0.33, 0.3, 0.02, cc=0.5), tring(1.95, 0.03, 0.25, 0.24, 0.02, cc=0.5)]
    loft('Cowl', 'Spine2', cw, thick=0.012, bevel=0.0, mat='Cloth', center=(0, 0.03, 1.9), rnd=0.02)


def build_helmet_ordo(hc):
    """elmi dell'Ordo diversi dal secchio di Konrad:
       kettle  (Schildknappe) cappello di ferro: calotta bassa, tesa larga, visiera con una feritoia, croce sulla fronte
       round   (Akoleth)      elmo tondo e liscio, due lenti rotonde, griglia del respiratore, croce in cima
       goggles (Büchsenmeister) calotta da tecnico, occhialoni a tubo sporgenti, maschera con i filtri ai lati"""
    st = STY['helm']
    def hr(dz, y, a, b, k, idx=None, cc=0.34): return tring(hc[2] + dz, y, a, b, k, cc=cc, idx=idx)
    if st == 'kettle':
        KR = [(-0.205, -0.02, 0.215, 0.225, 0.04), (-0.12, -0.01, 0.18, 0.195, 0.034), (-0.02, 0.0, 0.165, 0.18, 0.03), (0.06, 0.0, 0.16, 0.175, 0.026),
              (0.12, 0.0, 0.148, 0.163, 0.018), (0.17, 0.0, 0.1, 0.112, 0.008), (0.19, 0.0, 0.04, 0.048, 0.0)]
        helm = loft('Kettle', 'Head', [hr(*k) for k in KR], thick=0.03, bevel=0.005, cap_top=True, center=hc, rnd=0.012)
        holes = [((0.0, -0.2, hc[2] + 0.0), (0.105, 0.04, 0.008))]
        for s_ in (1, -1):
            for k in range(3): holes.append(((0.06 * s_, -0.2, hc[2] - 0.1 - 0.024 * k), (0.022, 0.04, 0.0045)))
        cut(helm, holes)
        block('SlitGlow', 'Head', hc + [0, -0.168, 0.0], AXES, (0.1, 0.004, 0.007), p=8, mat='Glow')
        loft('Brim', 'Head', [hr(0.05, 0.0, 0.172, 0.187, 0.026), hr(0.02, 0.0, 0.29, 0.3, 0.03)], thick=0.014, bevel=0.003, center=hc, rnd=0.008, rims='bottom')
        brim = hr(0.02, 0.0, 0.29, 0.3, 0.03)
        tube('BrimRim', list(brim) + [brim[0]], 0.009, weights={'Head': 1.0}, mat='Cross', sides=8)
        rim = hr(-0.205, -0.02, 0.215, 0.225, 0.04)
        tube('KettleRim', list(rim) + [rim[0]], 0.01, weights={'Head': 1.0}, mat='Cross', sides=8)
        cross_pattee('CrossBrow', 'Head', hc + [0, -0.2, -0.06], (np.array([-1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.075, depth=0.006)
        block('Plume', 'Head', hc + [0, 0.02, 0.21], AXES, (0.014, 0.12, 0.045), p=4, mat='Cloth')
        return
    if st == 'mitre':
        # elmo a mitra: bacinetto che sale a punta come la mitria di un vescovo (largo visto davanti, sottile di
        # fianco), visiera liscia con la feritoia a croce (luce viola dentro), fascia viola dal mento alla punta,
        # camaglio di maglia sulle spalle e due nastri (infule) che pendono dietro
        MR = [(-0.205, -0.02, 0.212, 0.222, 0.05), (-0.12, -0.01, 0.182, 0.198, 0.045), (-0.02, 0.0, 0.17, 0.186, 0.04),
              (0.07, 0.0, 0.165, 0.176, 0.03), (0.15, 0.0, 0.15, 0.14, 0.02), (0.23, 0.0, 0.122, 0.085, 0.01), (0.3, 0.0, 0.08, 0.04, 0.0),
              (0.34, 0.0, 0.025, 0.012, 0.0)]
        helm = loft('Mitre', 'Head', [hr(*m) for m in MR], thick=0.03, bevel=0.005, cap_top=True, center=hc, rnd=0.012)
        yf = -0.212   # davanti della visiera all'altezza degli occhi
        cut(helm, [((0.0, yf, hc[2] - 0.035), (0.011, 0.05, 0.085)), ((0.0, yf, hc[2] + 0.005), (0.075, 0.05, 0.01))])
        block('CrossGlowV', 'Head', hc + [0, -0.175, -0.035], AXES, (0.009, 0.004, 0.08), p=8, mat='Glow')
        block('CrossGlowH', 'Head', hc + [0, -0.175, 0.005], AXES, (0.072, 0.004, 0.008), p=8, mat='Glow')
        # fascia viola (aurifrigio) davanti e dietro, dal bordo fino alla punta, con il bordo d'argento
        for sgn in (-1, 1):
            pts = []
            for dz, y, a, b, k in MR[:-1]:
                pts.append(hc + [0, sgn * (b + (k if sgn < 0 else 0.0)) + y + sgn * 0.012, dz])
            band = []
            for q, p_ in enumerate(pts):
                if sgn < 0 and p_[2] - hc[2] < 0.06: continue   # davanti la fascia parte sopra la croce (dalla fronte alla punta)
                band.append(p_)
            for i0 in range(len(band) - 1):
                c0, c1 = band[i0], band[i0 + 1]
                ax_ = norm(c1 - c0)
                block(f'Orphrey{sgn}{i0}', 'Head', (c0 + c1) / 2, (np.array([1.0, 0, 0]), np.cross(ax_, np.array([1.0, 0, 0])), ax_),
                      (0.034, 0.006, np.linalg.norm(c1 - c0) / 2 + 0.004), p=8, mat='Cloth')
        rim = hr(-0.205, -0.02, 0.212, 0.222, 0.05)
        tube('MitreRim', list(rim) + [rim[0]], 0.011, weights={'Head': 1.0}, mat='Trim', sides=8)
        tube('MitreBrow', list(hr(0.07, 0.0, 0.172, 0.183, 0.032)) + [hr(0.07, 0.0, 0.172, 0.183, 0.032)[0]], 0.008, weights={'Head': 1.0}, mat='Trim', sides=8)
        gem('MitreGem', 'Head', hc + [0, -0.2, 0.07], (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.018, mat='Core')
        # camaglio: gonna di maglia dal bordo dell'elmo alle spalle (sul collo, sopra il collare)
        loft('Aventail', 'Neck', [tring(1.83, 0.02, 0.215, 0.22, 0.04, cc=0.45), tring(1.94, 0.02, 0.3, 0.27, 0.04, cc=0.45)], thick=0.012,
             bevel=0.0, mat='Suit', center=(0, 0.02, 1.9), rnd=0.02)
        # infule: due nastri viola dietro, dalla nuca alle scapole
        for s_ in (1, -1):
            V, F = [], []
            for i in range(9):
                z = hc[2] - 0.12 - i * 0.045
                for k in range(3):
                    V.append((s_ * (0.05 + 0.03 * k), 0.255 + 0.01 * i, z))
            for i in range(8):
                for k in range(2): F.append((i * 3 + k, i * 3 + k + 1, (i + 1) * 3 + k + 1, (i + 1) * 3 + k))
            ob = link('Lappet' + str(s_), np.array(V), F); orient_out(ob, (0, 0, 1.6)); finish(ob, 0.005, 0.0)
            PARTS.append((ob, {'Head': 0.5, 'Spine2': 0.5}, 'Cloth'))
        return
    if st == 'round':
        loft('Dome', 'Head', [hr(-0.205, -0.02, 0.21, 0.22, 0.03), hr(-0.08, 0.0, 0.175, 0.19, 0.03), hr(0.05, 0.0, 0.165, 0.182, 0.028),
                              hr(0.14, 0.0, 0.13, 0.145, 0.015), hr(0.19, 0.0, 0.06, 0.07, 0.0)], thick=0.03, bevel=0.005, cap_top=True, center=hc, rnd=0.016)
        for s_ in (1, -1):
            ec = hc + [0.058 * s_, -0.208, 0.01]
            ring('Lens' + str(s_), 'Head', ec, (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.03, 0.008, mat='Trim', nu=20)
            gem('LensGlow' + str(s_), 'Head', ec + [0, 0.004, 0], (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.024, mat='Glow')
        block('Grille', 'Head', hc + [0, -0.21, -0.1], AXES, (0.05, 0.014, 0.05), p=10, mat='Trim', bevel=0.002)
        for k in range(4): block(f'GrilleSlat{k}', 'Head', hc + [0, -0.225, -0.07 - 0.02 * k], AXES, (0.045, 0.004, 0.004), p=10, mat='Cross')
        rim = hr(-0.205, -0.02, 0.21, 0.22, 0.03)
        tube('DomeRim', list(rim) + [rim[0]], 0.01, weights={'Head': 1.0}, mat='Trim', sides=8)
        cross_pattee('CrossTop', 'Head', hc + [0, 0.0, 0.193], AXES, 0.1)
        return
    # goggles
    loft('Cap', 'Head', [hr(-0.05, 0.01, 0.155, 0.17, 0.02), hr(0.06, 0.01, 0.155, 0.172, 0.025), hr(0.14, 0.01, 0.11, 0.13, 0.01),
                         hr(0.165, 0.01, 0.05, 0.06, 0.0)], thick=0.028, bevel=0.005, cap_top=True, center=hc, rnd=0.008)
    loft('Mask', 'Head', [hr(-0.03, 0.0, 0.16, 0.178, 0.03, FRONT_IDX), hr(-0.205, -0.02, 0.2, 0.215, 0.05, FRONT_IDX)], closed=False,
         thick=0.026, bevel=0.004, mat='Steel', center=hc + [0, 0.02, -0.08], rnd=0.004)
    for s_ in (1, -1):
        g0 = hc + [0.056 * s_, -0.15, 0.01]; g1 = g0 + [0.0, -0.06, 0.0]
        tube('Goggle' + str(s_), [g0, g1], 0.033, weights={'Head': 1.0}, mat='Trim', sides=14, ribs=2)
        gem('GoggleLens' + str(s_), 'Head', g1 + [0, -0.002, 0], (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.028, mat='Glow')
        f0 = hc + [0.1 * s_, -0.2, -0.12]; f1 = f0 + [0.045 * s_, -0.03, -0.01]
        tube('Filter' + str(s_), [f0, f1], 0.03, weights={'Head': 1.0}, mat='Steel', sides=12, ribs=3)
    strap_ = hr(0.01, 0.01, 0.168, 0.182, 0.02)
    tube('GoggleStrap', list(strap_) + [strap_[0]], 0.012, weights={'Head': 1.0}, mat='Leather', sides=6)
    block('CapRidge', 'Head', hc + [0, 0.0, 0.16], AXES, (0.012, 0.13, 0.012), p=10, mat='Steel')



def build_cape():
    """cappa bianca dell'Ordo, dalle spalle ai polpacci, con la croce nera sulla schiena (segue la piega della stoffa)"""
    ob = surface_grid('Cape', lambda z: (-cape_w(z), cape_w(z)), (0.58, 1.96), cape_y, 0.0, 24, 40, 'Cape', cape_weights, jag=0.035)
    finish(ob, 0.008, 0.0)
    PARTS.append((ob, cape_weights, 'Cape'))
    for nm, xr, zr, off in ((('CapeCrossV', (-0.06, 0.06), (0.92, 1.58), 0.004), ('CapeCrossH', (-0.27, 0.27), (1.29, 1.41), 0.0047)) if not STY.get('tau') else ()):
        o2 = surface_grid(nm, xr, zr, cape_y, off, 12, 18, 'Cross', cape_weights)
        finish(o2, 0.0, 0.0)
        PARTS.append((o2, cape_weights, 'Cross'))


BACK_ = (0.25, math.pi - 0.25)


def ordo_extras():
    """Ordo: croci patenti, ossa, teschio, sopravveste"""
    ch = AXES
    # croci nere: sul petto sopra il nucleo, sul fianco alto degli spallacci; sulla schiena c'e' quella della cappa
    cross_pattee('CrossChest', 'Spine2', np.array([0, -0.351, 1.75]), (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0])), 0.11)
    th = math.radians(138); n = np.array([0, math.cos(th), math.sin(th)]); ax_ = np.array([1.0, 0, 0]); ay_ = np.cross(n, ax_)
    cross_pattee('CrossPauldronL', 'LeftArm', np.array([0.37, 0.045 + 0.305 * math.cos(th), 1.783 + 0.235 * math.sin(th)]) + n * 0.006, (ax_, ay_, n), 0.12)
    PARTS[-1] = (PARTS[-1][0], {'LeftArm': 0.75, 'LeftShoulder': 0.25}, 'Cross')
    # scanalature gotiche: costole in rilievo che seguono la curva degli spallacci e scendono sui pettorali
    PR = [(0.17, 0.04, 1.80, 0.2, 0.11), (0.25, 0.04, 1.79, 0.28, 0.21), (0.35, 0.045, 1.785, 0.305, 0.235),
          (0.44, 0.045, 1.78, 0.295, 0.22), (0.49, 0.05, 1.78, 0.285, 0.2)]
    PRG = (0.015, 0.04, 0.05, 0.045, 0.035)
    for xr in (0.29, 0.39, 0.46):
        prm = [np.interp(xr, [p[0] for p in PR], [p[i] for p in PR]) for i in range(1, 5)]
        g_ = np.interp(xr, [p[0] for p in PR], PRG)
        ap = arc(xr, prm[0], prm[1], prm[2] + 0.004, prm[3] + 0.004, n=9, ridge=g_)[1:-1]
        tube(f'Flute{xr}', list(ap), 0.0055, weights={'LeftArm': 0.75, 'LeftShoulder': 0.25}, mat='Plate', sides=6)
    PE = [(1.62, -0.005, 0.30, 0.23, 0.05), (1.73, -0.01, 0.335, 0.245, 0.065), (1.86, 0.0, 0.325, 0.235, 0.05)]
    for s_ in (1, -1):
        for t_ in (0.35, 0.7):
            pts = []
            for i_, (z, y, a, b, k) in enumerate(PE):
                p = tring(z, y, a, b, k); q = p[[0, 1, 2]] if s_ > 0 else p[[0, 9, 8]]
                c_ = q[1] + (q[2] - q[1]) * t_ if t_ > 0.5 else q[0] + (q[1] - q[0]) * (0.25 + t_)
                if i_ == 0: c_[2] += -0.022 if t_ < 0.5 else 0.012
                pts.append(c_ + norm(c_ - np.array([0, 0.05, c_[2]])) * 0.004)
            tube(f'PecFlute{s_}{t_}', pts, 0.005, weights={'Spine2': 1.0}, mat='Plate', sides=6)
    if STY['cape'] == 'long': build_cape()
    elif STY['cape'] == 'short':   # Schildknappe: la mantelletta e' l'armatura sbloccabile "Mantelletta dell'Ordine"
        with tagged('ok_mantlet'): build_mantlet()
    if STY.get('rope'):            # Novize: "Catene della Penitenza"
        with tagged('ok_chains'): build_rope()
    if STY.get('scrolls'):         # Akoleth: "Astucci dell'Archivio"
        with tagged('ok_scrolls'): build_scrolls()
    if STY.get('tau'): build_tau_back()
    if STY['tabard'] > 0: build_tabard(STY['tabard'])
    if not STY['skull']: return
    sk = np.array([0, -0.265, 1.268])
    shell('Skull_', 'Hips', sk + [0, 0, 0.012], ch, (0.046, 0.05, 0.056), pu=2, pv=2.3, closed=True, mat='Bone', nu=24, nv=12)
    block('SkullCheek', 'Hips', sk + [0, -0.012, -0.03], ch, (0.04, 0.036, 0.02), p=2.6, mat='Bone')
    block('SkullJaw', 'Hips', sk + [0, -0.02, -0.058], ch, (0.03, 0.03, 0.014), p=3, mat='Bone')
    for t in range(6): block(f'Tooth{t}', 'Hips', sk + [-0.0175 + t * 0.007, -0.05, -0.046], ch, (0.0028, 0.006, 0.006), p=3, mat='Bone')
    block('Nose', 'Hips', sk + [0, -0.05, -0.016], ch, (0.007, 0.008, 0.01), p=2, mat='Cross')
    for s in (1, -1):
        block('Eye' + str(s), 'Hips', sk + [0.018 * s, -0.044, 0.006], ch, (0.013, 0.012, 0.012), p=2, mat='Cross')
        fa = frame((s, 0, 0.42))
        c0 = sk + [0, 0.012, -0.075]
        block('Femur' + str(s), 'Hips', c0, (fa[0], fa[1], fa[2]), (0.011, 0.011, 0.1), p=2.4, mat='Bone')
        for e in (1, -1):
            for q in (1, -1): block(f'FemurEnd{s}{e}{q}', 'Hips', c0 + fa[2] * 0.1 * e + fa[0] * 0.008 * q, ch, (0.012, 0.012, 0.012), p=2, mat='Bone')
    chain('BeltChain', [(-0.24, -0.17, 1.24), (-0.12, -0.25, 1.2), (0.05, -0.255, 1.21), (0.2, -0.2, 1.24)])


# ------------------------------------------------------------------ specchio e scheletro
def mirror_left():
    out = []
    for ob, w, mat in list(PARTS):
        if not any(k in ob.name for k in ()) and not (isinstance(w, dict) and any('Left' in b for b in w if b)):
            continue
        me = ob.data.copy(); me.name = ob.name + '_R'
        for v in me.vertices: v.co.x = -v.co.x
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
        o2 = bpy.data.objects.new(ob.name + '_R', me); COL.objects.link(o2)
        if ob.name in PART_TAG: PART_TAG[o2.name] = PART_TAG[ob.name]
        w2 = {b.replace('Left', 'Right'): x for b, x in w.items()}
        out.append((o2, w2, mat))
    PARTS.extend(out)


def build_armature():
    """lo scheletro originale del corpo Vanguard (vanguard_master.fbx): stesse ossa, stesse rotazioni di riposo che le
    clip del gioco si aspettano (uno ricostruito dalle sole posizioni piega il busto nelle animazioni)"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(ROOT, 'Sandbox/GameData/Models/Characters/vanguard_master.fbx'))
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE')
    for o in new:
        if o is not arm: bpy.data.objects.remove(o, do_unlink=True)
    activate(arm)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    arm.name = 'Armature'
    print('scheletro', len(arm.data.bones), 'ossa dal FBX')
    return arm


# ------------------------------------------------------------------ materiali (nodi per la cottura)
PAL = {
    # generica: vernice da campo grigio-oliva scuro (scheggiata fino all'acciaio), finiture d'ottone brunito, meccanica in acciaio scuro
    'generic': dict(plate=(0.034, 0.039, 0.029), plate_metal=0.3, plate_rough=0.48, edge=(0.36, 0.355, 0.34), trim=(0.26, 0.16, 0.055),
                    trim_edge=(0.72, 0.52, 0.24), tarnish=(0.03, 0.035, 0.02), steel=(0.2, 0.2, 0.21),
                    core=(0.12, 0.02, 0.22), core_emit=(0.45, 0.06, 0.85), glow=(0.55, 0.12, 0.95), rust=(0.2, 0.075, 0.025)),
    'ordo': dict(plate=(0.74, 0.72, 0.68), plate_metal=0.0, plate_rough=0.6, edge=(0.82, 0.8, 0.76), trim=(0.02, 0.02, 0.022),
                 trim_edge=(0.3, 0.29, 0.28), tarnish=(0.2, 0.15, 0.09), steel=(0.02, 0.02, 0.022),
                 core=(0.8, 0.79, 0.76), core_emit=(1.0, 0.95, 0.86), glow=(1.0, 0.78, 0.42), rust=(0.2, 0.15, 0.09)),
    # Schildknappe: la stessa pietra bianca di Konrad, rifinita in ferro nero, luce bianca
    'schildknappe': dict(plate=(0.76, 0.74, 0.7), plate_metal=0.0, plate_rough=0.62, edge=(0.84, 0.82, 0.78), trim=(0.03, 0.03, 0.032),
                         trim_edge=(0.32, 0.31, 0.3), tarnish=(0.2, 0.15, 0.09), steel=(0.03, 0.03, 0.032),
                         core=(0.8, 0.79, 0.76), core_emit=(1.0, 0.97, 0.92), glow=(0.95, 0.92, 0.85), rust=(0.2, 0.15, 0.09)),
    # Novize: pietra bianca appena calda, finiture d'oro brunito, luce ambra
    'novize': dict(plate=(0.72, 0.68, 0.6), plate_metal=0.0, plate_rough=0.6, edge=(0.82, 0.78, 0.7), trim=(0.42, 0.29, 0.08),
                   trim_edge=(0.85, 0.66, 0.3), tarnish=(0.14, 0.09, 0.03), steel=(0.04, 0.035, 0.03),
                   core=(0.85, 0.6, 0.25), core_emit=(1.0, 0.62, 0.2), glow=(1.0, 0.55, 0.15), rust=(0.2, 0.13, 0.06)),
    # Akoleth: pietra bianca, finiture d'argento brunito, luce viola chiara
    'akoleth': dict(plate=(0.75, 0.73, 0.72), plate_metal=0.0, plate_rough=0.58, edge=(0.84, 0.82, 0.82), trim=(0.36, 0.35, 0.38),
                    trim_edge=(0.75, 0.74, 0.78), tarnish=(0.08, 0.07, 0.1), steel=(0.05, 0.045, 0.06),
                    core=(0.6, 0.5, 0.85), core_emit=(0.75, 0.6, 1.0), glow=(0.72, 0.58, 1.0), rust=(0.15, 0.12, 0.16)),
}[VAR if VAR in ('ordo', 'schildknappe', 'novize', 'akoleth') else 'generic']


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
    """ritorna (colore, rugosita', metallo, altezza del rilievo, forza del rilievo)"""
    L = nt.links.new
    tc = node(nt, 'ShaderNodeTexCoord')
    geo = node(nt, 'ShaderNodeNewGeometry')
    obj = tc.outputs['Object']
    nbig = node(nt, 'ShaderNodeTexNoise', Scale=3.0, Detail=4.0); L(obj, nbig.inputs['Vector'])
    nfine = node(nt, 'ShaderNodeTexNoise', Scale=60.0, Detail=8.0, Roughness=0.7); L(obj, nfine.inputs['Vector'])
    # spigoli e incavi dalla geometria vera (Bevel e occlusione), non dalla Pointiness: sui gusci fitti la Pointiness
    # cambia da un vertice all'altro e sporcava le piastre di puntini chiari
    bev = node(nt, 'ShaderNodeBevel', Radius=0.006); bev.samples = 8
    dp = node(nt, 'ShaderNodeVectorMath', operation='DOT_PRODUCT')
    L(bev.outputs['Normal'], dp.inputs[0]); L(geo.outputs['Normal'], dp.inputs[1])
    edge = mrange(nt, dp.outputs['Value'], 0.985, 0.94)    # spigoli vivi
    ao = node(nt, 'ShaderNodeAmbientOcclusion', Distance=0.05); ao.samples = 8
    cav = mrange(nt, ao.outputs['AO'], 0.85, 0.45)        # incavi
    nmid = node(nt, 'ShaderNodeTexNoise', Scale=14.0, Detail=3.0); L(obj, nmid.inputs['Vector'])
    wear = mul(nt, edge, mrange(nt, nmid.outputs['Fac'], 0.42, 0.62))
    scr = node(nt, 'ShaderNodeTexWave', wave_type='BANDS', bands_direction='DIAGONAL'); scr.inputs['Scale'].default_value = 90.0
    scr.inputs['Distortion'].default_value = 25.0; scr.inputs['Detail'].default_value = 3.0; L(obj, scr.inputs['Vector'])
    scratch = mrange(nt, scr.outputs['Fac'], 0.93, 1.0)
    p = PAL
    if kind == 'Plate':
        if ORDO and STY['stone']:
            vein = node(nt, 'ShaderNodeTexWave', wave_type='BANDS'); vein.inputs['Scale'].default_value = 4.0
            vein.inputs['Distortion'].default_value = 14.0; vein.inputs['Detail'].default_value = 6.0; L(obj, vein.inputs['Vector'])
            c = mixc(nt, mul(nt, mrange(nt, vein.outputs['Fac'], 0.96, 1.0), 0.5), p['plate'], (0.5, 0.5, 0.5))
            c = mixc(nt, mrange(nt, nbig.outputs['Fac'], 0.3, 0.7, 0.0, 0.15), c, (0.66, 0.63, 0.57))
            mp = node(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (22.0, 22.0, 1.6); L(obj, mp.inputs['Vector'])
            drip = node(nt, 'ShaderNodeTexNoise', Scale=1.0, Detail=5.0); L(mp.outputs['Vector'], drip.inputs['Vector'])
            c = mixc(nt, mul(nt, mrange(nt, drip.outputs['Fac'], 0.5, 0.62), 0.25), c, (0.35, 0.32, 0.27))
            zs = node(nt, 'ShaderNodeSeparateXYZ'); L(obj, zs.inputs['Vector'])
            c = mixc(nt, mul(nt, mrange(nt, zs.outputs['Z'], 0.6, 0.05), 0.3), c, (0.3, 0.27, 0.22))
            chip = node(nt, 'ShaderNodeTexVoronoi'); chip.inputs['Scale'].default_value = 40.0; L(obj, chip.inputs['Vector'])
            c = mixc(nt, mul(nt, mul(nt, edge, mrange(nt, chip.outputs['Distance'], 0.18, 0.05)), 0.6), c, (0.45, 0.43, 0.4))
        else:
            c = mixc(nt, 0.35, p['plate'], mrange(nt, nbig.outputs['Fac'], 0, 1, 0.8, 1.2), 'MULTIPLY')
            # vernice scheggiata: le zone chiare di una foto di lamiera arrugginita decidono dove la vernice e' saltata,
            # molto di piu' sugli spigoli che sulle facce piane
            P2 = photo_lib.nodes(nt, obj, 'rusty_metal_04', 2.2) if not FAST else None
            if P2 is not None:
                chip = mrange(nt, mul(nt, P2['rel'], add(nt, 0.3, mul(nt, edge, 0.75))), 1.15, 1.3)
                mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; _set(nt, mx.inputs[0], wear); _set(nt, mx.inputs[1], chip)
                wear = mx.outputs[0]
        rustm = mul(nt, add(nt, cav, mrange(nt, nbig.outputs['Fac'], 0.58, 0.78, 0.0, 0.5)), mrange(nt, nmid.outputs['Fac'], 0.35, 0.65))
        c = mixc(nt, wear, c, p['edge'])
        c = mixc(nt, mul(nt, rustm, 0.2 if ORDO else 0.75), c, p['rust'])
        c = mixc(nt, mul(nt, cav, 0.35 if ORDO else 0.6), c, (0.02, 0.018, 0.015))
        c = mixc(nt, mul(nt, scratch, 0.18), c, p['edge'])
        r = mixf(nt, wear, mrange(nt, nmid.outputs['Fac'], 0, 1, p['plate_rough'] - 0.08, p['plate_rough'] + 0.1), 0.25 if not ORDO else 0.45)
        r = mixf(nt, mul(nt, rustm, 0.75), r, 0.9)
        m = mixf(nt, wear, p['plate_metal'], 1.0 if not ORDO else 0.0)
        m = mixf(nt, mul(nt, rustm, 0.75), m, 0.15)
        dent = node(nt, 'ShaderNodeTexVoronoi', feature='SMOOTH_F1'); dent.inputs['Scale'].default_value = 16.0; L(obj, dent.inputs['Vector'])
        hgt = add(nt, add(nt, mul(nt, nmid.outputs['Fac'], 0.15), mul(nt, scratch, 0.5)), mul(nt, dent.outputs['Distance'], 0.9))
        return c, r, m, hgt, 0.1
    if kind == 'Leather':
        c = mixc(nt, mrange(nt, nfine.outputs['Fac'], 0.3, 0.7), (0.035, 0.022, 0.015), (0.07, 0.045, 0.03))
        c = mixc(nt, mul(nt, wear, 0.6), c, (0.2, 0.15, 0.1))
        return c, mrange(nt, nfine.outputs['Fac'], 0, 1, 0.55, 0.8), 0.0, nmid.outputs['Fac'], 0.1
    if kind == 'Trim':
        c = mixc(nt, mrange(nt, nbig.outputs['Fac'], 0.3, 0.7, 0.0, 0.35), p['trim'], p['tarnish'])
        c = mixc(nt, wear, c, p['trim_edge'])
        c = mixc(nt, mul(nt, mul(nt, cav, mrange(nt, nfine.outputs['Fac'], 0.3, 0.6)), 0.85), c, p['tarnish'])
        c = mixc(nt, mul(nt, scratch, 0.4), c, p['trim_edge'])
        return c, mrange(nt, nfine.outputs['Fac'], 0, 1, 0.3, 0.5), 1.0, add(nt, mul(nt, nmid.outputs['Fac'], 0.5), mul(nt, scratch, 0.25)), 0.06
    if kind == 'Steel':
        # acciaio nudo: lucido sugli spigoli (li consuma l'uso), opaco e ossidato negli incavi
        c = mixc(nt, wear, p['steel'], (0.58, 0.57, 0.55))
        c = mixc(nt, mul(nt, mul(nt, cav, mrange(nt, nfine.outputs['Fac'], 0.3, 0.6)), 0.8), c, p['rust'])
        c = mixc(nt, mul(nt, scratch, 0.5), c, (0.5, 0.5, 0.5))
        r = mixf(nt, wear, mrange(nt, nfine.outputs['Fac'], 0, 1, 0.32, 0.5), 0.18)
        r = mixf(nt, mul(nt, cav, 0.7), r, 0.75)
        return c, r, 1.0, add(nt, mul(nt, nmid.outputs['Fac'], 0.5), mul(nt, scratch, 0.35)), 0.09
    if kind == 'Suit' and ORDO:
        # cotta di maglia: anelli d'acciaio (Voronoi: il bordo di ogni cella e' l'anello, il centro e' il buco)
        vor = node(nt, 'ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 330.0; L(obj, vor.inputs['Vector'])
        rng = mul(nt, mrange(nt, vor.outputs['Distance'], 0.16, 0.26), mrange(nt, vor.outputs['Distance'], 0.48, 0.38))
        c = mixc(nt, rng, (0.012, 0.012, 0.013), (0.2, 0.2, 0.21))
        c = mixc(nt, mul(nt, cav, 0.6), c, (0.05, 0.035, 0.02))
        return c, mixf(nt, rng, 0.8, 0.42), mixf(nt, rng, 0.3, 0.95), rng, 0.5
    if kind == 'Suit':
        rib = node(nt, 'ShaderNodeTexWave', wave_type='BANDS', bands_direction='Z'); rib.inputs['Scale'].default_value = 55.0; L(obj, rib.inputs['Vector'])
        c = mixc(nt, rib.outputs['Fac'], (0.028, 0.028, 0.032), (0.06, 0.06, 0.065))
        return c, 0.72, 0.15, rib.outputs['Fac'], 0.3
    if kind in ('Cloth', 'Cape'):
        weave = node(nt, 'ShaderNodeTexNoise', Scale=420.0, Detail=2.0); L(obj, weave.inputs['Vector'])
        sep = node(nt, 'ShaderNodeSeparateXYZ'); L(obj, sep.inputs['Vector'])
        cloth = (STY['cape_cloth'] if kind == 'Cape' else STY['cloth']) if ORDO else (0.075, 0.018, 0.014)
        c = mixc(nt, mrange(nt, nbig.outputs['Fac'], 0.3, 0.7, 0.0, 0.5 if not ORDO else 0.7), cloth, (0.1, 0.08, 0.06))
        c = mixc(nt, mul(nt, mrange(nt, sep.outputs['Z'], 1.0 if not ORDO else 0.85, 0.8 if not ORDO else 0.66), 0.7), c, (0.08, 0.06, 0.04))
        return c, 0.92, 0.0, weave.outputs['Fac'], 0.08
    if kind == 'Bone':
        crack = node(nt, 'ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE'); crack.inputs['Scale'].default_value = 35.0; L(obj, crack.inputs['Vector'])
        c = mixc(nt, mrange(nt, crack.outputs['Distance'], 0.0, 0.04), (0.25, 0.2, 0.14), (0.74, 0.67, 0.52))
        return c, 0.6, 0.0, crack.outputs['Distance'], 0.12
    raise ValueError(kind)


# Foto CC0 sotto i materiali (photo_lib): tipo -> (foto, scala, forza colore, ruvidita', rilievo)
PHOTO = {'Plate': ('marble_rock_01', 1.5, 0.45, 0.2, 0.3) if (ORDO and STY['stone']) else ('green_metal_rust', 1.3, 0.85, 0.2, 0.2),
         'Trim': ('rusty_metal_sheet', 2.0, 0.5, 0.2, 0.3),
         'Steel': ('rusty_metal_sheet', 2.0, 0.8, 0.25, 0.4),
         'Leather': ('brown_leather', 1.0, 0.75, 0.3, 0.7),
         'Cloth': ('hessian_230', 1.5, 0.7, 0.2, 0.6),
         'Cape': ('hessian_230', 1.5, 0.7, 0.2, 0.6),
         'Suit': ('rubberized_track', 3.0, 0.6, 0.3, 0.5)}


def grime(nt, kind, col, rough):
    """campo di battaglia (solo generica): fango secco sulle gambe, colature scure dall'alto, fuliggine negli incavi"""
    if ORDO or kind not in ('Plate', 'Steel', 'Trim', 'Leather', 'Cloth'): return col, rough
    L = nt.links.new
    obj = node(nt, 'ShaderNodeTexCoord').outputs['Object']
    zs = node(nt, 'ShaderNodeSeparateXYZ'); L(obj, zs.inputs['Vector'])
    nb = node(nt, 'ShaderNodeTexNoise', Scale=6.0, Detail=6.0, Roughness=0.65); L(obj, nb.inputs['Vector'])
    mud = mul(nt, mrange(nt, zs.outputs['Z'], 0.6, 0.1), mrange(nt, nb.outputs['Fac'], 0.35, 0.6, 0.35, 1.0))
    col = mixc(nt, mul(nt, mud, 0.85), col, (0.05, 0.037, 0.025))
    rough = mixf(nt, mul(nt, mud, 0.8), rough, 0.92)
    mp = node(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (26.0, 26.0, 1.4); L(obj, mp.inputs['Vector'])
    st = node(nt, 'ShaderNodeTexNoise', Scale=1.0, Detail=5.0); L(mp.outputs['Vector'], st.inputs['Vector'])
    col = mixc(nt, mul(nt, mrange(nt, st.outputs['Fac'], 0.52, 0.64), 0.45), col, (0.012, 0.011, 0.009))
    ao = node(nt, 'ShaderNodeAmbientOcclusion', Distance=0.08); ao.samples = 8
    col = mixc(nt, mul(nt, mrange(nt, ao.outputs['AO'], 0.8, 0.35), 0.55), col, (0.008, 0.007, 0.006))
    return col, rough


def photo_layer(nt, kind, col, rough, height):
    """foto proiettata sulle coordinate oggetto: colore relativo, scarto di ruvidita', rilievo"""
    if kind not in PHOTO or (kind == 'Suit' and ORDO): return col, rough, height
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


def bake_material(ob, kind):
    """UV, cottura con Cycles (colore, ORM, normali) e materiale finale a texture"""
    name = 'VG_' + kind
    activate(ob)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    size = TEX if kind in ('Plate', 'Steel', 'Trim') else TEX // 2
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
        return im

    SC.render.engine = 'CYCLES'; SC.cycles.samples = 8; SC.cycles.device = 'CPU'
    SC.render.bake.margin = 4
    # colore
    target('BaseColor', False)
    _set(nt, emis.inputs['Color'], col)
    L(emis.outputs[0], out.inputs['Surface'])
    bpy.ops.object.bake(type='EMIT')
    # ORM: R=1, G=rugosita', B=metallo
    comb = node(nt, 'ShaderNodeCombineColor'); comb.inputs['Red'].default_value = 1.0
    for ch_, src in (('Green', rough), ('Blue', metal)): _set(nt, comb.inputs[ch_], float(src) if isinstance(src, (int, float)) else src)
    L(comb.outputs[0], emis.inputs['Color'])
    target('ORM', True)
    bpy.ops.object.bake(type='EMIT')
    # normali fini (rilievo dal rumore e dai graffi)
    bump = node(nt, 'ShaderNodeBump', Strength=min(1.0, strength * 3.0), Distance=0.003)   # rilievo deciso: graffi, ammaccature e grana devono prendere la luce
    _set(nt, bump.inputs['Height'], height)
    L(bump.outputs['Normal'], bs.inputs['Normal'])
    L(bs.outputs[0], out.inputs['Surface'])
    target('Normal', True)
    SC.render.bake.normal_space = 'TANGENT'
    bpy.ops.object.bake(type='NORMAL')
    # materiale finale: solo texture
    for n in list(nt.nodes):
        if n not in (out, bs) and n.bl_idname != 'ShaderNodeTexImage': nt.nodes.remove(n)
    for n in [n for n in nt.nodes if n.bl_idname == 'ShaderNodeTexImage']: nt.nodes.remove(n)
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
    if TEXOUT:   # texture anche come PNG a parte, da riusare o ritoccare a mano
        os.makedirs(TEXOUT, exist_ok=True)
        for tag, (im, _) in imgs.items():
            p_ = os.path.join(TEXOUT, f'{name}_{tag}.png'); im.filepath_raw = p_; im.file_format = 'PNG'; im.save()
    print('cotto', name, size)


def quick_material(kind):
    p = PAL
    return {'Plate': flat_material('VG_Plate', p['plate'], p['plate_rough'], p['plate_metal']),
            'Trim': flat_material('VG_Trim', p['trim'], 0.4, 1.0),
            'Steel': flat_material('VG_Steel', p['steel'], 0.45, 0.9),
            'Suit': flat_material('VG_Suit', (0.04, 0.04, 0.045), 0.72, 0.15),
            'Cloth': flat_material('VG_Cloth', tuple(min(1.0, x * 1.2) for x in STY['cloth']) if ORDO else (0.12, 0.028, 0.022), 0.92, 0.0),
            'Cape': flat_material('VG_Cape', tuple(min(1.0, x * 1.2) for x in STY.get('cape_cloth', (0.5, 0.5, 0.5))), 0.92, 0.0),
            'Bone': flat_material('VG_Bone', (0.72, 0.66, 0.52), 0.6, 0.0),
            'Leather': flat_material('VG_Leather', (0.1, 0.07, 0.045), 0.7, 0.0)}[kind]


# ------------------------------------------------------------------ costruzione
if not FAST: photo_lib.ensure(sorted({v[0] for v in PHOTO.values()} | {'rusty_metal_04'}))
suit = build_suit()
build_armor_left()
if ORDO: ordo_extras()
mirror_left()
arm = build_armature()

# pesi: tuta dal calore di Blender, piastre rigide sul loro osso, stoffa dalla tuta vicina
activate(suit); arm.select_set(True); bpy.context.view_layer.objects.active = arm
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
from scipy.spatial import cKDTree
SV = np.array([v.co[:] for v in suit.data.vertices]); KD = cKDTree(SV)
for ob, w, mat in PARTS:
    ob.parent = arm
    mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = arm
    if callable(w):
        for v in ob.data.vertices:
            for b_, x_ in w(np.array(v.co[:])).items():
                gg = ob.vertex_groups.get(PREFIX + b_) or ob.vertex_groups.new(name=PREFIX + b_)
                gg.add([v.index], float(x_), 'REPLACE')
    elif w == 'near':
        pv = np.array([v.co[:] for v in ob.data.vertices]); _, nn = KD.query(pv)
        for vi, bi in enumerate(nn):
            for g in suit.data.vertices[int(bi)].groups:
                gname = suit.vertex_groups[g.group].name
                gg = ob.vertex_groups.get(gname) or ob.vertex_groups.new(name=gname)
                gg.add([vi], g.weight, 'REPLACE')
    else:
        for b, x in w.items():
            g = ob.vertex_groups.new(name=PREFIX + b); g.add(list(range(len(ob.data.vertices))), float(x), 'REPLACE')

# unisce per materiale (un oggetto per materiale: meno chiamate di disegno, una texture per tipo)
groups = {}
for ob, w, mat in PARTS: groups.setdefault(mat, []).append(ob)
groups.setdefault('Suit', []).append(suit)
merged = {}
for mat, obs in groups.items():
    for o in obs:   # etichetta della parte accendibile su ogni faccia (si separa dopo la cottura: stesse texture)
        at = o.data.attributes.new('ptag', 'INT', 'FACE')
        t = TAGS.index(PART_TAG.get(o.name, '')) if PART_TAG.get(o.name, '') in TAGS else 0
        for d in at.data: d.value = t
    for o in bpy.context.view_layer.objects: o.select_set(False)
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1: bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active; ob.name = 'VG_' + mat
    if not ob.modifiers.get('Armature'):
        mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = arm
    ob.parent = arm
    merged[mat] = ob
    print(mat, len(ob.data.vertices), 'vertici', len(ob.data.polygons), 'facce')

p = PAL
for mat, ob in merged.items():
    if mat == 'Cross': ob.data.materials.append(flat_material('VG_Cross', (0.01, 0.01, 0.011), 0.55, 0.05))   # nero laccato opaco
    elif mat == 'Core': ob.data.materials.append(flat_material('VG_Core', p['core'], 0.06, 0.0, p['core_emit'], 2.5 if not ORDO else 1.0))
    elif mat == 'Glow': ob.data.materials.append(flat_material('VG_Glow', tuple(x * 0.2 for x in p['glow']), 0.2, 0.0, p['glow'], 2.5))
    elif FAST: ob.data.materials.append(quick_material(mat))
    else: bake_material(ob, mat)

# parti accendibili: le facce etichettate diventano mesh a parte "VG_<materiale>@<parte>" (stesso materiale e stesse UV)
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

for o in bpy.context.view_layer.objects: o.select_set(o.type in ('MESH', 'ARMATURE'))
blend = os.path.join(HERE, f'vanguard_{VAR}.blend')
bpy.ops.wm.save_as_mainfile(filepath=blend)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
for o in bpy.context.view_layer.objects: o.select_set(o.type in ('MESH', 'ARMATURE'))
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_skins=True, export_animations=False,
                          export_apply=False, export_yup=True, export_image_format='JPEG', export_jpeg_quality=92)
print('esportato', OUT)
