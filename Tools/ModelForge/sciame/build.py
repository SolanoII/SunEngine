# Sciame: modelli d'autore delle creature (tier I-III) per il gioco.
#
#   python3 Tools/ModelForge/sciame/build.py [--only sciamante,predone] [--preview <cartella>] [--size 1024]
#
# Per ogni creatura scrive in Sandbox/GameData/Models/Creatures/<id>/:
#   model.glb   mesh a pezzi rigidi (ogni pezzo pesa 1 su un osso), armatura, texture cotte (colore, normali,
#               rugosita', emissione) in un atlante solo
#   rig.json    ossa, zampe, braccia e hitbox nelle coordinate del gioco (metri, Y su, muso verso -Z, origine a terra):
#               le muove il motore (CreatureRig.h: zampe procedurali)
# e Sandbox/GameData/Skeletons/sciame_<id>.json (blocchi a cubi: hitbox, ingombro, ragdoll).
#
# In Blender la creatura guarda +Y, Z in su, X a destra. Disegni originali: dalle immagini di riferimento si prendono
# solo proprieta' generali (zampe a lama, carapace a placche, cranio allungato, sacche di bile, bipede digitigrado).
import bpy, bmesh, math, os, sys, json
from mathutils import Vector, Matrix
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GD = os.path.join(ROOT, 'Sandbox', 'GameData')
V = Vector

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default
ONLY = [s for s in (arg('--only', '') or '').split(',') if s]
PREVIEW = arg('--preview', '')
TEX = int(arg('--size', '1024'))

# ======================================================================== materiali (procedurali, per la cottura)
MATS = {}

def _nodes(m):
    m.use_nodes = True
    return m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes['Principled BSDF']

def mat_chitin(name, dark, light, edge, rough=0.32, scale=7.0, bump=0.55, crack=0.35, dust=0.0):
    """chitina: macchie fra 'dark' e 'light', spigoli consumati verso 'edge', crepe e pori in rilievo"""
    m = bpy.data.materials.new(name); N, L, b = _nodes(m)
    tc = N.new('ShaderNodeTexCoord')
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 9.0; nz.inputs['Roughness'].default_value = 0.6
    vo = N.new('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = scale * 3.2; vo.feature = 'DISTANCE_TO_EDGE'
    fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = scale * 14; fine.inputs['Detail'].default_value = 4.0
    for t in (nz, vo, fine): L.new(tc.outputs['Object'], t.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.72; ramp.color_ramp.elements[1].color = (*light, 1)
    L.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    geo = N.new('ShaderNodeNewGeometry')
    pr = N.new('ShaderNodeValToRGB')   # spigoli (pointiness) piu' chiari: usura
    pr.color_ramp.elements[0].position = 0.5; pr.color_ramp.elements[0].color = (0, 0, 0, 1)
    pr.color_ramp.elements[1].position = 0.62; pr.color_ramp.elements[1].color = (1, 1, 1, 1)
    L.new(geo.outputs['Pointiness'], pr.inputs['Fac'])
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    L.new(pr.outputs['Color'], mix.inputs['Factor']); L.new(ramp.outputs['Color'], mix.inputs[6]); mix.inputs[7].default_value = (*edge, 1)
    cr = N.new('ShaderNodeMapRange'); cr.inputs['From Min'].default_value = 0.0; cr.inputs['From Max'].default_value = 0.06
    L.new(vo.outputs['Distance'], cr.inputs['Value'])
    mul = N.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = crack
    L.new(mix.outputs[2], mul.inputs[6]); L.new(cr.outputs['Result'], mul.inputs[7])
    rr = N.new('ShaderNodeMapRange'); rr.inputs['To Min'].default_value = rough * 0.7; rr.inputs['To Max'].default_value = min(1.0, rough * 1.6)
    L.new(fine.outputs['Fac'], rr.inputs['Value'])
    if dust > 0:   # polvere opaca sulle superfici rivolte in alto, a chiazze
        sp = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], sp.inputs['Vector'])
        up = N.new('ShaderNodeMapRange'); up.inputs['From Min'].default_value = 0.3; up.inputs['From Max'].default_value = 0.95
        L.new(sp.outputs['Z'], up.inputs['Value'])
        dn = N.new('ShaderNodeTexNoise'); dn.inputs['Scale'].default_value = scale * 0.7; dn.inputs['Detail'].default_value = 3.0
        L.new(tc.outputs['Object'], dn.inputs['Vector'])
        dm = N.new('ShaderNodeMapRange'); dm.inputs['From Min'].default_value = 0.38; dm.inputs['From Max'].default_value = 0.68
        L.new(dn.outputs['Fac'], dm.inputs['Value'])
        mk = N.new('ShaderNodeMath'); mk.operation = 'MULTIPLY'; L.new(up.outputs['Result'], mk.inputs[0]); L.new(dm.outputs['Result'], mk.inputs[1])
        mk2 = N.new('ShaderNodeMath'); mk2.operation = 'MULTIPLY'; mk2.inputs[1].default_value = dust; L.new(mk.outputs[0], mk2.inputs[0])
        dc = N.new('ShaderNodeMix'); dc.data_type = 'RGBA'; dc.inputs[7].default_value = (0.11, 0.1, 0.088, 1)
        L.new(mk2.outputs[0], dc.inputs['Factor']); L.new(mul.outputs[2], dc.inputs[6]); L.new(dc.outputs[2], b.inputs['Base Color'])
        dr = N.new('ShaderNodeMix'); dr.data_type = 'FLOAT'; dr.inputs[3].default_value = 0.93
        L.new(mk2.outputs[0], dr.inputs['Factor']); L.new(rr.outputs['Result'], dr.inputs[2]); L.new(dr.outputs[0], b.inputs['Roughness'])
    else:
        L.new(mul.outputs[2], b.inputs['Base Color']); L.new(rr.outputs['Result'], b.inputs['Roughness'])
    h = N.new('ShaderNodeMath'); h.operation = 'ADD'
    L.new(cr.outputs['Result'], h.inputs[0]); L.new(fine.outputs['Fac'], h.inputs[1])
    bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = 0.004
    L.new(h.outputs[0], bp.inputs['Height']); L.new(bp.outputs['Normal'], b.inputs['Normal'])
    MATS[name] = m
    return m

def mat_glow(name, col, emit, strength, rough=0.25, veins=False):
    m = bpy.data.materials.new(name); N, L, b = _nodes(m)
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = strength
    if veins:   # vene scure sulla sacca: la luce esce fra le vene
        tc = N.new('ShaderNodeTexCoord'); vo = N.new('ShaderNodeTexVoronoi'); vo.feature = 'DISTANCE_TO_EDGE'; vo.inputs['Scale'].default_value = 16.0
        L.new(tc.outputs['Object'], vo.inputs['Vector'])
        mr = N.new('ShaderNodeMapRange'); mr.inputs['From Max'].default_value = 0.05
        L.new(vo.outputs['Distance'], mr.inputs['Value'])
        mc = N.new('ShaderNodeMix'); mc.data_type = 'RGBA'; mc.inputs[6].default_value = (0.04, 0.0, 0.05, 1); mc.inputs[7].default_value = (*col, 1)
        L.new(mr.outputs['Result'], mc.inputs['Factor']); L.new(mc.outputs[2], b.inputs['Base Color'])
        me = N.new('ShaderNodeMix'); me.data_type = 'RGBA'; me.inputs[6].default_value = (*emit, 1); me.inputs[7].default_value = (0.02, 0.0, 0.03, 1)
        L.new(mr.outputs['Result'], me.inputs['Factor']); L.new(me.outputs[2], b.inputs['Emission Color'])
        bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.6; bp.invert = True
        L.new(mr.outputs['Result'], bp.inputs['Height']); L.new(bp.outputs['Normal'], b.inputs['Normal'])
    MATS[name] = m
    return m

def mat_folium(name):
    """addome da ragno vero: fondo scuro con il disegno a chevron (folium) piu' chiaro lungo il dorso, macchie, peli"""
    m = mat_chitin(name, (0.02, 0.014, 0.01), (0.07, 0.045, 0.03), (0.16, 0.12, 0.09), 0.62, 11.0, 0.45, 0.08)
    N, L, b = m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes['Principled BSDF']
    tc = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
    ax = N.new('ShaderNodeMath'); ax.operation = 'ABSOLUTE'; L.new(sep.outputs['X'], ax.inputs[0])
    ch = N.new('ShaderNodeMath'); ch.operation = 'MULTIPLY_ADD'; ch.inputs[1].default_value = 1.6
    L.new(ax.outputs[0], ch.inputs[0]); L.new(sep.outputs['Y'], ch.inputs[2])           # y + 1.6|x|: a chevron
    wv = N.new('ShaderNodeMath'); wv.operation = 'SINE'
    sc = N.new('ShaderNodeMath'); sc.operation = 'MULTIPLY'; sc.inputs[1].default_value = 38.0
    L.new(ch.outputs[0], sc.inputs[0]); L.new(sc.outputs[0], wv.inputs[0])
    band = N.new('ShaderNodeMapRange'); band.inputs['From Min'].default_value = 0.55; band.inputs['From Max'].default_value = 0.9
    L.new(wv.outputs[0], band.inputs['Value'])
    mid = N.new('ShaderNodeMapRange'); mid.inputs['From Min'].default_value = 0.12; mid.inputs['From Max'].default_value = 0.03   # solo vicino al dorso
    L.new(ax.outputs[0], mid.inputs['Value'])
    mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; L.new(band.outputs['Result'], mul.inputs[0]); L.new(mid.outputs['Result'], mul.inputs[1])
    base = b.inputs['Base Color'].links[0].from_socket
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.inputs[7].default_value = (0.2, 0.13, 0.08, 1)
    L.new(mul.outputs[0], mix.inputs['Factor']); L.new(base, mix.inputs[6]); L.new(mix.outputs[2], b.inputs['Base Color'])
    return m

def make_mats():
    MATS.clear()
    # chitina opaca e polverosa; il bagnato resta solo su bocca, occhi e bava
    mat_chitin('chitin', (0.012, 0.009, 0.008), (0.055, 0.04, 0.03), (0.2, 0.18, 0.16), 0.55, 6.0, 0.45, 0.1, 0.22)
    mat_chitin('brown', (0.03, 0.017, 0.009), (0.11, 0.065, 0.032), (0.24, 0.19, 0.14), 0.6, 9.0, 0.5, 0.15, 0.25)
    mat_chitin('plate', (0.03, 0.029, 0.028), (0.1, 0.095, 0.09), (0.3, 0.28, 0.26), 0.5, 8.0, 0.5, 0.22, 0.2)
    mat_chitin('bone', (0.07, 0.06, 0.048), (0.24, 0.21, 0.165), (0.38, 0.35, 0.29), 0.6, 12.0, 0.3, 0.35, 0.15)
    mat_chitin('flesh', (0.035, 0.01, 0.028), (0.09, 0.025, 0.07), (0.15, 0.06, 0.12), 0.4, 16.0, 0.6, 0.25)
    mat_chitin('seta', (0.015, 0.012, 0.01), (0.05, 0.04, 0.03), (0.12, 0.1, 0.08), 0.7, 20.0, 0.2, 0.0)
    mat_folium('folium')
    mat_glow('eye', (0.3, 0.03, 0.45), (0.55, 0.08, 0.9), 4.0, 0.1)
    mat_glow('compound', (0.03, 0.003, 0.04), (0.38, 0.03, 0.6), 0.9, 0.06, veins=True)
    mat_glow('sac', (0.028, 0.01, 0.032), (0.22, 0.03, 0.36), 0.45, 0.4, veins=True)
    mat_glow('seam', (0.02, 0.003, 0.03), (0.4, 0.05, 0.65), 1.6, 0.2)   # fessure luminose sul dorso: il segno della fazione
    # volto: denti d'avorio sporco, zanne nere lucide, gengive bagnate, gola scura, lenti degli occhi, bava
    mat_chitin('tooth', (0.17, 0.13, 0.08), (0.38, 0.33, 0.24), (0.5, 0.46, 0.37), 0.3, 14.0, 0.15, 0.3)
    mat_chitin('fang', (0.008, 0.006, 0.006), (0.04, 0.02, 0.018), (0.16, 0.09, 0.06), 0.25, 10.0, 0.2, 0.0)
    mat_chitin('gum', (0.05, 0.012, 0.03), (0.13, 0.035, 0.08), (0.2, 0.08, 0.12), 0.12, 18.0, 0.5, 0.2)
    mat_glow('throat', (0.006, 0.0, 0.008), (0.06, 0.0, 0.1), 0.6, 0.35)
    mat_glow('lens', (0.003, 0.002, 0.004), (0.1, 0.01, 0.16), 0.08, 0.02)
    mat_glow('drool', (0.18, 0.06, 0.22), (0.12, 0.02, 0.2), 0.35, 0.02)

# ======================================================================== forme
PARTS = []          # (oggetto, osso)
SHARP = {'bone', 'eye', 'compound', 'seta', 'tooth', 'fang', 'lens', 'drool', 'seam'}
FACE = {'Head', 'MandL', 'MandR'}   # ossa del volto: scolpite piu' fini e decimate meno del resto   # punte, lame, denti, occhi: restano pezzi netti, non si fondono col resto

def _finish(o, mat, bone, smooth=True):
    o.data.materials.append(MATS[mat])
    o['bone'] = bone
    o['mat'] = mat
    if smooth:
        for p in o.data.polygons: p.use_smooth = True
    PARTS.append(o)
    return o

def _apply_mods(o):
    bpy.context.view_layer.objects.active = o
    for md in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=md.name)

def shell(c, r, rot=(0, 0, 0), bone='Thorax', mat='chitin', seg=(24, 14), noise=0.02, sub=1, nscale=1.6):
    """guscio organico: ellissoide con un po' di rumore, liscio"""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg[0], ring_count=seg[1], location=c, rotation=[math.radians(a) for a in rot])
    o = bpy.context.object; o.scale = r
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if noise > 0:
        t = bpy.data.textures.new('n', 'CLOUDS'); t.noise_scale = nscale * max(r) ; t.noise_depth = 2
        d = o.modifiers.new('d', 'DISPLACE'); d.texture = t; d.strength = noise * max(r); d.texture_coords = 'GLOBAL'
    if sub:
        s = o.modifiers.new('s', 'SUBSURF'); s.levels = sub; s.render_levels = sub
    _apply_mods(o)
    return _finish(o, mat, bone)

def _spline(pts, sub=4):
    """Catmull-Rom: curva morbida che passa per i punti"""
    pts = [V(p) for p in pts]
    if len(pts) < 3: return [pts[0] + (pts[-1] - pts[0]) * t for t in np.linspace(0, 1, sub * 2 + 1)]
    ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out = []
    for k in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[k - 1], ext[k], ext[k + 1], ext[k + 2]
        for t in np.linspace(0, 1, sub, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return out

def sweep(pts, radii, bone, mat='chitin', sides=18, flat=1.0, up=None, round_start=True, round_end=True, sub=4):
    """tubo organico liscio lungo una curva morbida, col raggio che varia punto per punto; estremi arrotondati
    (o a punta se il raggio finale e' ~0). 'flat' schiaccia la sezione lungo il lato (normale a 'up')"""
    P = _spline(pts, sub)
    rr = np.interp(np.linspace(0, 1, len(P)), np.linspace(0, 1, len(radii)), radii)
    bm = bmesh.new()
    u0 = V(up) if up is not None else V((0, 0, 1))
    rings = []
    def tangent(i):
        a = P[max(0, i - 1)]; b = P[min(len(P) - 1, i + 1)]
        t = b - a
        return t.normalized() if t.length > 1e-7 else V((0, 0, 1))
    def ring(c, t, r):
        x = u0 - t * u0.dot(t)
        if x.length < 1e-5: x = V((1, 0, 0)) - t * t.x
        x.normalize(); y = t.cross(x)
        return [bm.verts.new(c + (y * math.cos(a) * flat + x * math.sin(a)) * r) for a in np.linspace(0, 2 * math.pi, sides, endpoint=False)]
    # calotta d'inizio
    t0 = tangent(0)
    if round_start and rr[0] > 1e-4:
        for k in (3, 2, 1):
            th = k / 4 * math.pi / 2
            rings.append(ring(P[0] - t0 * rr[0] * math.sin(th) * 0.8, t0, rr[0] * math.cos(th)))
    for i, c in enumerate(P):
        if rr[i] < 1e-4: rings.append([bm.verts.new(c)]); break
        rings.append(ring(c, tangent(i), rr[i]))
    if len(rings[-1]) > 1:
        tn = tangent(len(P) - 1)
        if round_end:
            for k in (1, 2, 3):
                th = k / 4 * math.pi / 2
                rings.append(ring(P[-1] + tn * rr[-1] * math.sin(th) * 0.8, tn, rr[-1] * math.cos(th)))
        rings.append([bm.verts.new(P[-1] + tn * rr[-1] * (0.8 if round_end else 0.0))])
    if len(rings[0]) > 1:
        rings.insert(0, [bm.verts.new(P[0] - t0 * rr[0] * (0.8 if round_start else 0.0))])
    for a, b in zip(rings[:-1], rings[1:]):
        if len(a) == 1 and len(b) > 1:
            for k in range(sides): bm.faces.new((a[0], b[(k + 1) % sides], b[k]))
        elif len(b) == 1 and len(a) > 1:
            for k in range(sides): bm.faces.new((a[k], a[(k + 1) % sides], b[0]))
        elif len(a) > 1:
            for k in range(sides): bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('tubo'); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new('tubo', me); bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    return _finish(o, mat, bone, smooth=True)

def seg(p0, p1, r0, r1, bone, mat='chitin', sides=7, flat=0.72, bevel=True, up=None):
    """segmento organico: rigonfio nel mezzo come un vero segmento di zampa, liscio"""
    p0, p1 = V(p0), V(p1)
    if (p1 - p0).length < 1e-4: return None
    m = (p0 + p1) / 2
    bulge = max(r0, r1) * 1.08 if bevel else (r0 + r1) / 2
    return sweep([p0, m, p1], [r0, bulge, r1], bone, mat, 18, flat, up)

def spike(p, q, r, bone, mat='bone', sides=8):
    """spina/artiglio liscio e appena ricurvo, a punta"""
    p, q = V(p), V(q); d = q - p
    if d.length < 1e-4: return None
    side = d.cross(V((0, 0, 1)));
    if side.length < 1e-4: side = d.cross(V((1, 0, 0)))
    bendv = d.cross(side).normalized() * d.length * 0.06
    return sweep([p, p + d * 0.5 + bendv, q], [r, r * 0.45, 0.0], bone, mat, 8 if mat == 'seta' else 10, 1.0, None, True, False, 2 if mat == 'seta' else 3)

def horn(p, q, r, bone, bend=0.25, up=V((0, 0, 1)), n=4, mat='bone'):
    """corno ricurvo, liscio e a punta: la punta piega verso 'up'"""
    p, q = V(p), V(q); d = q - p; u = V(up).normalized()
    pts = [p + d * t + u * math.sin(t * math.pi * 0.5) * d.length * bend * t for t in np.linspace(0, 1, 5)]
    return sweep(pts, [r, r * 0.8, r * 0.55, r * 0.28, 0.0], bone, mat, 14, 1.0, None, True, False, 4)

def blade(p0, p1, width, bone, bend=0.18, n=7, thick=0.35, teeth=0, side=V((0, 0, -1)), mat='bone'):
    """lama ricurva d'osso, una superficie sola e liscia, con denti uncinati sul filo (verso 'side')"""
    p0, p1 = V(p0), V(p1); d = p1 - p0
    side = V(side).normalized()
    pts = [p0 + d * k - side * math.sin(k * math.pi) * d.length * bend for k in np.linspace(0, 1, n)]
    radii = [width * (1.0 - 0.15 * k) if k < 0.7 else width * (1 - k) * 2.8 for k in np.linspace(0, 1, n)]
    radii[-1] = 0.0
    sweep(pts, radii, bone, mat, 16, thick, side, True, False, 3)
    for k in range(teeth):
        t = (k + 1) / (teeth + 1); i = min(n - 2, int(t * (n - 1)))
        p = pts[i] + (pts[i + 1] - pts[i]) * ((t * (n - 1)) - i)
        spike(p + side * width * 0.3 * thick, p + side * width * 1.5 + d.normalized() * width * 0.8, width * 0.3, bone)

def ball(c, r, bone, mat='flesh'):
    return shell(c, (r, r, r), bone=bone, mat=mat, seg=(10, 6), noise=0.0, sub=1)

def plates(p0, p1, n, w, l, h, bone, mat='plate', lift=0.0):
    """placche dorsali sovrapposte, dalla piu' larga in avanti"""
    p0, p1 = V(p0), V(p1)
    for i in range(n):
        t = i / max(1, n - 1); c = p0 + (p1 - p0) * t
        k = 1 - 0.35 * abs(t - 0.45)
        shell(c + V((0, 0, lift)), (w * k, l, h), (-12, 0, 0), bone, mat, (14, 8), 0.01, 1)

def ribs_band(c, r, n, spacing, bone, mat='plate', axis='y', thick=0.08):
    """anelli di chitina attorno a una sacca o a un addome"""
    c = V(c)
    for i in range(n):
        off = (i - (n - 1) / 2) * spacing
        k = math.sqrt(max(0.05, 1 - (off / (r[1] * 1.05)) ** 2))
        bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=thick, major_segments=32, minor_segments=8,
                                         location=c + V((0, off, 0)), rotation=(math.radians(90), 0, 0))
        o = bpy.context.object; o.scale = (r[0] * k * 1.02, r[2] * k * 1.02, 1.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        _finish(o, mat, bone)

def eyes(c, fwd, size, n, bone, spread=0.55):
    c = V(c); f = V(fwd).normalized(); x = f.cross(V((0, 0, 1))).normalized()
    for k in range(n):
        a = (k - (n - 1) / 2) * spread
        p = c + f * size * 0.92 + x * math.sin(a) * size * 0.62 + V((0, 0, size * 0.25 + abs(a) * size * 0.1))
        ball(p, size * 0.085, bone, 'eye')

# ======================================================================== rig
class Rig:
    def __init__(self, cid):
        self.id = cid; self.bones = []; self.legs = []; self.arms = []; self.extra = {}; self.hit = []
    def bone(self, name, head, tail, parent=None):
        self.bones.append(dict(name=name, head=V(head), tail=V(tail), parent=parent)); return name
    def leg(self, bones, foot, group, side, kind='spider'):
        self.legs.append(dict(bones=bones, foot=V(foot), group=group, side=side, kind=kind))
    def arm(self, bones, side, kind='scythe'):
        self.arms.append(dict(bones=bones, side=side, kind=kind))
    def hitbox(self, name, bone, c, size):
        self.hit.append(dict(name=name, bone=bone, c=V(c), size=V(size)))

def g(v):
    """Blender (X destra, Y avanti, Z su) -> gioco (X destra, Y su, -Z avanti)"""
    return [round(v.x, 4), round(v.z, 4), round(-v.y, 4)]
def gsize(s):
    return [round(s.x, 4), round(s.z, 4), round(s.y, 4)]

# ======================================================================== anatomia aliena
# Non ragni: crani lunghi e lisci senza occhi a vista, fauci con la mascella interna, costole e vertebre esposte,
# tubi dorsali, tendini viola fra le placche, zampe spesse e piegate all'indietro con l'artiglio a uncino.
def warhead(c, size, bone, horns=True, rig=None):
    """testa corazzata incassata nel petto: fronte a cuneo aggrottata a V sopra gli occhi, occhi composti infossati e una
    fila di occhi da ragno, fauci sotto il muso, corna avanti. c = centro del cranio; la testa guarda +Y"""
    c = V(c)
    shell(c + V((0, -size * 0.3, size * 0.05)), (size * 1.0, size * 0.95, size * 0.6), (-12, 0, 0), bone, 'chitin', (24, 14), 0.02, 2)   # cranio basso, entra nel torace
    shell(c + V((0, size * 0.35, -size * 0.02)), (size * 0.75, size * 0.6, size * 0.42), (-18, 0, 0), bone, 'chitin', (20, 12), 0.01, 2)  # muso
    seg(c + V((0, -size * 0.2, size * 0.55)), c + V((0, size * 0.75, size * 0.28)), size * 0.14, size * 0.05, bone, 'plate', 6, 1.3, True)   # cresta del naso
    for s in (1, -1):
        # arcata aggrottata: placca spessa che scende verso il centro sopra l'occhio (sguardo incazzato)
        shell(c + V((s * size * 0.42, size * 0.42, size * 0.36)), (size * 0.5, size * 0.3, size * 0.13), (-20, s * 14, s * -30), bone, 'plate', (16, 8), 0.0, 1)
        horn(c + V((s * size * 0.8, size * 0.3, size * 0.42)), c + V((s * size * 1.25, -size * 0.45, size * 0.75)), size * 0.13, bone, 0.35, V((0, 0, 1)))
        # occhio composto, infossato sotto l'arcata
        shell(c + V((s * size * 0.52, size * 0.55, size * 0.17)), (size * 0.17, size * 0.15, size * 0.12), (0, 0, s * 24), bone, 'compound', (14, 8), 0.0, 1)
        # occhi semplici da ragno sotto l'occhio composto, piccoli e rossi di viola
        for k in range(2):
            ball(c + V((s * size * (0.28 + 0.16 * k), size * (0.72 - 0.08 * k), size * (0.06 - 0.03 * k))), size * (0.06 - 0.012 * k), bone, 'eye')
        if horns:   # corna sulle guance, in avanti e in basso
            b0 = c + V((s * size * 0.7, size * 0.3, -size * 0.12))
            horn(b0, b0 + V((s * size * 0.35, size * 1.0, -size * 0.3)), size * 0.15, bone, 0.3, V((0, 0, 1)))
    for k in range(3):   # spine della nuca, corte e all'indietro
        q = c + V(((k - 1) * size * 0.35, -size * 0.55, size * 0.45))
        horn(q, q + V(((k - 1) * size * 0.25, -size * 0.7, size * 0.3)), size * 0.12, bone, 0.3, V((0, 0, 1)))
    maw(c + V((0, size * 0.78, -size * 0.28)), size * 0.82, bone, True, rig)

def _frame(n):
    n = V(n).normalized(); a = V((0, 0, 1)) if abs(n.z) < 0.9 else V((1, 0, 0))
    u = n.cross(a).normalized(); return u, n.cross(u).normalized()

def face(c, S, bone, rig=None, horns=True, seed=1):
    """Volto scolpito, non montato: una capsula cefalica sola su cui si appoggiano fronte aggrottata, guance,
    orbite, pieghe della pelle e labbra, tutte dello stesso materiale cosi' la rimesh a voxel le fonde in un'unica
    superficie. Sopra, a pelo della pelle: otto occhi da ragno (due grandi frontali) incassati in orbite rialzate,
    bocca a imbuto con labbra bagnate, due corone di denti irregolari e ricurvi verso l'interno, bava; ai lati
    mandibole a uncino seghettate che si aprono di lato (ossa MandL / MandR); sotto, i cheliceri con le zanne.
    c = centro del cranio, S = scala; la testa guarda +Y."""
    import random
    R = random.Random(seed)
    c = V(c); X = V((1, 0, 0))
    head = sweep([c + V((0, -S * 0.62, S * 0.06)), c + V((0, -S * 0.12, S * 0.14)), c + V((0, S * 0.4, S * 0.02)), c + V((0, S * 0.8, -S * 0.2))],
                 [S * 0.74, S * 0.84, S * 0.64, S * 0.34], bone, 'chitin', 24, 0.6, X)
    bpy.context.view_layer.update()
    def on(d):
        """punto sulla pelle della capsula nella direzione d dal centro, con la normale"""
        d = V(d).normalized()
        ok, loc, nor, _ = head.ray_cast(c + d * S * 4, -d)
        return (V(loc), V(nor).normalized()) if ok else (c + d * S * 0.6, d)
    def crease(d0, d1, r, depth=0.35, mat='chitin', n=4):
        """piega della pelle che corre sulla superficie da d0 a d1"""
        pts, rr = [], []
        for t in np.linspace(0, 1, n):
            p, nn = on(V(d0).lerp(V(d1), t)); pts.append(p - nn * r * depth); rr.append(r * (0.55 + 0.45 * math.sin(t * math.pi)))
        sweep(pts, rr, bone, mat, 12)
    # --- fronte aggrottata: due masse che scendono a V fra gli occhi, con il solco in mezzo
    for s in (1, -1):
        pts, rr = [], []
        for t in np.linspace(0, 1, 5):
            p, nn = on((s * (0.95 - 0.8 * t), 0.15 + 0.85 * t, 0.85 - 0.45 * t)); pts.append(p + nn * S * 0.05 * math.sin(t * math.pi)); rr.append(S * (0.18 - 0.08 * t))
        sweep(pts, rr, bone, 'chitin', 16)
        crease((s * 0.15, 0.5, 1.0), (s * 0.06, 0.9, 0.55), S * 0.035, 0.6)        # solco verticale sulla glabella
        # guance / masseteri: masse gonfie dietro le mandibole
        p, nn = on((s * 1.0, 0.75, -0.35)); shell(p - nn * S * 0.06, (S * 0.2, S * 0.26, S * 0.17), (0, 0, -s * 20), bone, 'chitin', (18, 10), 0.04, 1)
        # rughe sotto l'occhio e sul muso, verso la bocca
        for k in range(3):
            crease((s * (0.9 - 0.12 * k), 0.55 + 0.1 * k, 0.15 - 0.12 * k), (s * (0.5 - 0.08 * k), 0.95, -0.25 - 0.12 * k), S * (0.03 - 0.005 * k), 0.4)
        # placche della nuca che scivolano nel torace
        for k in range(2):
            p, nn = on((s * 0.45, -0.6 - 0.3 * k, 0.8)); shell(p - nn * S * 0.05, (S * 0.3, S * 0.22, S * 0.08), (-25, 0, s * 15), bone, 'plate', (16, 8), 0.03, 1)
    # --- occhi: lenti nere bagnate in orbite rialzate, col fondo viola che si accende; due grandi frontali (AME),
    #     due laterali, quattro piccoli sopra e dietro: la disposizione del ragno, ma piu' infossata e cattiva
    for s in (1, -1):
        for (dx, dy, dz, er) in ((0.22, 1.0, 0.4, 0.12), (0.72, 0.75, 0.3, 0.085), (0.3, 0.45, 1.0, 0.055), (0.85, 0.15, 0.6, 0.065)):
            p, nn = on((s * dx, dy, dz)); er *= S
            bpy.ops.mesh.primitive_torus_add(major_radius=er * 1.12, minor_radius=er * 0.42, major_segments=28, minor_segments=10, location=p + nn * er * 0.05)
            o = bpy.context.object; o.rotation_euler = nn.to_track_quat('Z', 'Y').to_euler()
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False); _finish(o, 'chitin', bone)   # orbita rialzata
            shell(p - nn * er * 0.1, (er, er, er), (0, 0, 0), bone, 'lens', (24, 14), 0.0, 1)
            shell(p + nn * er * 0.78, (er * 0.17, er * 0.17, er * 0.17), (0, 0, 0), bone, 'eye', (12, 8), 0.0, 1)   # bagliore in fondo alla lente
    # --- bocca a imbuto sotto il muso
    M, nM = on((0, 1.0, -0.38)); u, v = _frame(nM)
    rl = S * 0.24
    sweep([M - nM * S * 0.4, M - nM * S * 0.06], [rl * 1.55, rl * 1.4], bone, 'chitin', 28, 0.85, X, True, False, 3)   # muso carnoso attorno alla bocca
    sweep([M - nM * S * 0.1, M - nM * S * 0.035], [rl * 0.98, rl * 0.96], bone, 'throat', 24, 0.85, X, False, False, 2)   # gola
    for k in range(4):   # labbra: quattro lembi carnosi un po' aperti
        a0 = k * math.pi / 2 + math.pi / 4
        pts, rr = [], []
        for t in np.linspace(-0.6, 0.6, 5):
            a = a0 + t; rad = u * math.cos(a) + v * math.sin(a)
            pts.append(M - nM * S * 0.04 + rad * rl * (1.05 + 0.1 * (1 - abs(t))) + nM * S * 0.015 * (1 - abs(t))); rr.append(S * (0.07 - 0.03 * abs(t)) * R.uniform(0.85, 1.1))
        sweep(pts, rr, bone, 'gum', 14)
    for k in range(8):   # pieghe raggiate attorno alla bocca
        a = k * math.pi / 4 + 0.2; rad = u * math.cos(a) + v * math.sin(a)
        p0 = M + rad * rl * 1.3; p1 = M + rad * rl * 2.0 - nM * S * 0.06
        sweep([p0, (p0 + p1) / 2 + nM * S * 0.01, p1], [S * 0.025, S * 0.03, S * 0.015], bone, 'chitin', 12)
    tips = []
    for ring, (rr0, nt, L0, L1, depth) in enumerate(((rl * 0.98, 16, 0.09, 0.2, 0.0), (rl * 0.62, 11, 0.06, 0.12, 0.07))):
        for k in range(nt):
            a = k * 2 * math.pi / nt + R.uniform(-0.12, 0.12); rad = u * math.cos(a) + v * math.sin(a)
            L = S * R.uniform(L0, L1) * (1.25 if abs(math.sin(a)) > 0.85 else 1.0)   # i canini in alto e in basso
            b = M + rad * rr0 - nM * S * (depth + 0.03)
            d = (-rad * 0.75 + nM * 0.65).normalized()
            tip = b + d * L - rad * L * 0.25
            sweep([b - d * S * 0.03, b + d * L * 0.5 + nM * L * 0.12, tip], [S * R.uniform(0.022, 0.03), S * 0.016, 0.0], bone, 'tooth', 12, R.uniform(0.7, 0.9), rad, True, False, 4)
            if ring == 0: tips.append(tip)
    for tip in R.sample(tips, 3):   # bava che cola
        Ld = S * R.uniform(0.15, 0.3)
        sweep([tip, tip + V((0, S * 0.01, -Ld * 0.5)), tip + V((R.uniform(-1, 1) * S * 0.02, S * 0.02, -Ld))], [S * 0.008, S * 0.005, S * 0.012], bone, 'drool', 8, 1.0, None, True, True, 3)
    # --- mandibole laterali a uncino (si aprono di lato), seghettate sul filo interno
    for s, nm in ((1, 'MandR'), (-1, 'MandL')):
        b0 = M + X * s * S * 0.4 - nM * S * 0.28 + V((0, 0, -S * 0.04))
        if rig is not None: rig.bone(nm, b0, b0 + V((0, S * 0.6, -S * 0.08)), bone)
        mb = nm if rig is not None else bone
        P = [b0, b0 + V((s * S * 0.12, S * 0.22, -S * 0.03)), b0 + V((s * S * 0.05, S * 0.42, -S * 0.06)), b0 + V((-s * S * 0.15, S * 0.5, -S * 0.08))]
        sweep(P, [S * 0.18, S * 0.15, S * 0.1, S * 0.05], mb, 'chitin', 20, 0.6, X)
        sweep([P[-1], P[-1] + V((-s * S * 0.13, S * 0.02, -S * 0.02))], [S * 0.05, 0.0], mb, 'fang', 12, 0.6, X, True, False, 3)   # punta dell'uncino
        for k in range(3):
            t = 0.35 + 0.2 * k; i = min(2, int(t * 3)); q = P[i].lerp(P[i + 1], t * 3 - i)
            inward = V((-s, 0.25, 0)).normalized(); L = S * (0.13 - 0.015 * k) * R.uniform(0.85, 1.15)
            sweep([q - inward * S * 0.02, q + inward * L * 0.6 + V((0, L * 0.15, 0)), q + inward * L + V((0, L * 0.35, 0))], [S * 0.024, S * 0.014, 0.0], mb, 'tooth', 10, 0.75, V((0, 0, 1)), True, False, 3)
    # --- cheliceri con le zanne, sotto la bocca, ripiegati all'indietro
    for s in (1, -1):
        B = M + X * s * S * 0.17 - nM * S * 0.1 + V((0, -S * 0.04, -S * 0.2))
        B2 = B + V((s * S * 0.02, S * 0.12, -S * 0.2))
        sweep([B, (B + B2) / 2 + V((0, S * 0.03, 0)), B2], [S * 0.11, S * 0.12, S * 0.08], bone, 'chitin', 16)
        sweep([B2, B2 + V((-s * S * 0.04, S * 0.06, -S * 0.12)), B2 + V((-s * S * 0.12, -S * 0.04, -S * 0.26))], [S * 0.06, S * 0.04, 0.0], bone, 'fang', 14, 0.8, X, True, False, 4)
    if horns:   # corna delle tempie, all'indietro
        for s in (1, -1):
            p, nn = on((s * 0.8, 0.0, 0.75))
            horn(p - nn * S * 0.05, p + V((s * S * 0.35, -S * 0.85, S * 0.35)), S * 0.12, bone, 0.3, V((0, 0, 1)))

def cranium(c, length, width, height, bone, tilt=-8, crest=True):
    """cranio allungato all'indietro, liscio e lucido, con la cresta"""
    c = V(c)
    shell(c, (width, length * 0.5, height), (tilt, 0, 0), bone, 'chitin', (28, 16), 0.01, 2)
    back = c + V((0, -length * 0.55, height * 0.6))
    shell(back, (width * 0.55, length * 0.42, height * 0.55), (tilt + 28, 0, 0), bone, 'chitin', (22, 12), 0.01, 2)
    shell(c + V((0, length * 0.15, height * 0.35)), (width * 0.8, length * 0.3, height * 0.35), (tilt - 6, 0, 0), bone, 'plate', (18, 10), 0.01, 1)
    if crest:
        for k in range(4):
            q = c + V((0, -length * (0.05 + 0.22 * k), height * (0.9 + 0.12 * k)))
            spike(q, q + V((0, -length * 0.35, height * (0.45 - 0.08 * k))), width * 0.12, bone)
    for s in (1, -1):   # fessura viola (sensore) al posto degli occhi
        shell(c + V((s * width * 0.72, length * 0.18, height * 0.15)), (width * 0.12, length * 0.16, height * 0.06), (tilt, 0, s * 18), bone, 'eye', (10, 6), 0.0, 1)

def maw(c, size, bone, mand=True, rig=None, prefix=''):
    """fauci: labbra di chitina, due file di denti, mascella interna che sporge, carne viola dentro"""
    c = V(c)
    shell(c + V((0, -size * 0.1, 0)), (size * 0.55, size * 0.5, size * 0.38), (0, 0, 0), bone, 'flesh', (16, 10), 0.0, 1)
    for k in range(9):   # denti superiori
        a = math.radians(-70 + k * 17.5)
        p = c + V((math.sin(a) * size * 0.5, math.cos(a) * size * 0.45, size * 0.12))
        spike(p, p + V((0, size * 0.05, -size * 0.28)), size * 0.06, bone)
    inner = c + V((0, size * 0.25, -size * 0.04))
    seg(c, inner, size * 0.18, size * 0.15, bone, 'flesh', 8, 1.0, False)
    for k in range(5):
        a = k * 2 * math.pi / 5
        p = inner + V((math.cos(a) * size * 0.12, 0, math.sin(a) * size * 0.12))
        spike(p, p + V((math.cos(a) * size * 0.04, size * 0.14, math.sin(a) * size * 0.04)), size * 0.035, bone)
    if mand and rig is not None:   # mascella inferiore a due valve (ossa MandL / MandR)
        for s, nm in ((1, 'MandR'), (-1, 'MandL')):
            b0 = c + V((s * size * 0.25, -size * 0.15, -size * 0.25))
            rig.bone(nm, b0, b0 + V((0, size * 0.8, -size * 0.1)), bone)
            shell(b0 + V((s * size * 0.05, size * 0.35, -size * 0.05)), (size * 0.22, size * 0.45, size * 0.12), (8, 0, -s * 10), nm, 'chitin', (14, 8), 0.0, 1)
            for k in range(4):
                p = b0 + V((-s * size * 0.08, size * (0.2 + 0.15 * k), size * 0.02))
                spike(p, p + V((-s * size * 0.06, size * 0.03, size * 0.22)), size * 0.045, nm)

def vertebrae(p0, p1, n, r, bone, proc=1.0):
    """spina dorsale esposta: vertebre a cuscino con i processi spinosi"""
    p0, p1 = V(p0), V(p1); d = p1 - p0
    for i in range(n):
        t = i / max(1, n - 1); c = p0 + d * t
        shell(c, (r * 1.2, r * 0.7, r * 0.55), (0, 0, 0), bone, 'plate', (14, 8), 0.0, 1)
        horn(c + V((0, 0, r * 0.4)), c + V((0, -r * 1.6, r * (1.8 + 0.9 * proc * math.sin(t * math.pi)))), r * 0.4, bone, 0.25, V((0, -1, 0)), 3)

def ribcage(c, rx, ry, rz, n, bone, open_=0.6):
    """costole esposte sui fianchi, sopra un nucleo di tendini viola"""
    c = V(c)
    shell(c, (rx * 0.82, ry * 0.95, rz * 0.8), (0, 0, 0), bone, 'flesh', (20, 12), 0.03, 1)
    for i in range(n):
        y = c.y + (i - (n - 1) / 2) * (ry * 1.7 / n)
        k = math.sqrt(max(0.1, 1 - ((y - c.y) / (ry * 1.05)) ** 2))
        bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.05, major_segments=28, minor_segments=6,
                                         location=(c.x, y, c.z), rotation=(math.radians(90), 0, 0))
        o = bpy.context.object; o.scale = (rx * k, rz * k, 1.0)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        # apre il fondo della costola: via i vertici sotto la pancia (coordinate relative al centro)
        bm = bmesh.new(); bm.from_mesh(o.data)
        rm = [v for v in bm.verts if v.co.z < -rz * k * open_]
        bmesh.ops.delete(bm, geom=rm, context='VERTS'); bm.to_mesh(o.data); bm.free()
        _finish(o, 'bone' if i % 2 else 'plate', bone)

def tubes(p0, n, length, bone, spread=0.18, r=0.03):
    """tubi dorsali biomeccanici che escono dalla schiena all'indietro"""
    p0 = V(p0)
    for k in range(n):
        s = (k - (n - 1) / 2) * spread
        a = p0 + V((s, -abs(s) * 0.5, 0)); b = a + V((s * 0.9, -length * 0.85, length * 0.16)); c2 = b + V((s * 0.4, -length * 0.6, -length * 0.12))
        seg(a, b, r, r * 0.85, bone, 'chitin', 8, 1.0, False); seg(b, c2, r * 0.85, r * 0.6, bone, 'chitin', 8, 1.0, False)
        ball(b, r * 1.05, bone, 'plate')
        shell(c2, (r * 0.75, r * 0.75, r * 0.75), (0, 0, 0), bone, 'sac', (10, 6), 0.0, 1)   # sfiato viola

def setae(p0, p1, n, r, bone, out, length):
    """peli rigidi e spine sottili lungo un segmento di zampa (come nei ragni veri)"""
    p0, p1 = V(p0), V(p1); d = (p1 - p0)
    out = V(out).normalized()
    for k in range(n):
        t = (k + 0.5) / n
        a = (k * 2.39996) % (2 * math.pi)
        side = d.normalized().cross(out).normalized()
        dirv = (out * math.cos(a * 0.35) + side * math.sin(a) * 0.6).normalized()
        b0 = p0 + d * t + dirv * r * 0.9
        spike(b0, b0 + dirv * length + d.normalized() * length * 0.9, r * 0.1, bone, 'seta')

def spider_leg(rig, name, hip, ang, span, knee, r, side, group, parent='Thorax', hairy=True, spurs=False):
    """zampa di ragno vero su due ossa d'IK: coxa e femore arcuato fino alla patella (ginocchio alto), poi tibia,
    metatarso e tarso che scendono con un piccolo gomito, due unghie in punta, peli e spine lungo i segmenti"""
    hip = V(hip); a = math.radians(ang)
    d = V((side * math.sin(a), math.cos(a), 0))
    up = V((0, 0, 1))
    kneeP = hip + d * span * 0.4 + up * knee
    foot = V((hip.x + d.x * span, hip.y + d.y * span, 0.0))
    fb = rig.bone(name + '_femur', hip, kneeP, parent); tb = rig.bone(name + '_tibia', kneeP, foot, fb)
    rig.leg([fb, tb], foot, group, side)
    coxa = hip + d * r * 1.6 + up * r * 0.3
    fmid = hip + (kneeP - hip) * 0.55 + up * r * 0.8
    sweep([hip, coxa], [r * 1.35, r * 1.25], fb, 'chitin', 16)                       # coxa e trocantere
    sweep([coxa, fmid, kneeP], [r * 1.15, r * 1.25, r * 0.95], fb, 'chitin', 18)       # femore arcuato
    sweep([kneeP - (kneeP - hip).normalized() * r * 0.4, kneeP + (foot - kneeP).normalized() * r * 0.6], [r * 1.0, r * 0.9], fb, 'brown', 16)  # patella
    tib_end = kneeP + (foot - kneeP) * 0.55 + d * r * 0.8                              # gomito tibia-metatarso, appena in fuori
    meta = tib_end + (foot + up * r * 0.5 - tib_end) * 0.85
    sweep([kneeP, kneeP + (tib_end - kneeP) * 0.5, tib_end], [r * 0.9, r * 0.82, r * 0.68], tb, 'chitin', 16)   # tibia
    sweep([tib_end, meta, foot + up * r * 0.35], [r * 0.6, r * 0.45, r * 0.32], tb, 'chitin', 14)              # metatarso e tarso
    for k in (-1, 1):   # unghie del tarso
        spike(foot + up * r * 0.35, foot + d * r * 1.0 + d.cross(up) * k * r * 0.5, r * 0.18, tb, 'bone')
    if hairy:
        setae(coxa, kneeP, 8, r * 1.1, fb, up, r * 1.4)
        setae(kneeP, tib_end, 6, r * 0.8, tb, up + d * 0.5, r * 1.2)
        setae(tib_end, foot, 5, r * 0.5, tb, d - up * 0.3, r * 1.0)
    if spurs:   # alieno: speroni d'osso sul femore e sulla patella
        horn(fmid + up * r * 0.9, fmid + up * r * 3.6 - d * r * 1.2, r * 0.35, fb, 0.3, -d, 3)
        horn(kneeP + up * r * 0.6, kneeP + up * r * 2.6 + d * r * 1.4, r * 0.3, fb, 0.3, d, 3)
    return foot

def alien_leg(rig, name, hip, ang, span, knee, r, side, group, parent='Thorax'):
    """zampa spessa piegata all'indietro: coscia muscolosa con tendini, piastre sovrapposte, stinco a lama, uncino"""
    hip = V(hip); a = math.radians(ang)
    d = V((side * math.sin(a), math.cos(a), 0))
    # passo da rettile: il ginocchio esce di lato quasi all'altezza dell'anca, lo stinco scende verticale
    kneeP = hip + d * span * 0.62 + V((0, 0, knee))
    foot = V((hip.x + d.x * span * 0.82, hip.y + d.y * span * 0.82, 0.0))
    fb = rig.bone(name + '_femur', hip, kneeP, parent); tb = rig.bone(name + '_tibia', kneeP, foot, fb)
    rig.leg([fb, tb], foot, group, side)
    up = V((0, 0, 1))
    mid = hip + (kneeP - hip) * 0.5
    seg(hip, mid, r * 1.2, r * 1.5, fb, 'flesh', 9, 0.9, False, up)              # tendini
    seg(mid, kneeP, r * 1.5, r * 0.9, fb, 'flesh', 9, 0.9, False, up)
    for k in range(3):                                                         # piastre sovrapposte
        p = hip + (kneeP - hip) * (0.12 + 0.3 * k)
        q = p + (kneeP - hip) * 0.34
        seg(p + up * r * 0.6, q + up * r * 0.5, r * 1.35, r * 1.05, fb, 'chitin', 7, 0.75, True, up)
    ball(kneeP, r * 0.95, fb, 'plate')
    horn(kneeP, kneeP + (kneeP - hip).normalized() * r * 3.0 + up * r * 1.8, r * 0.45, fb, 0.3, V((0, 0, 1)), 3)   # sperone del ginocchio
    t1 = kneeP + (foot - kneeP) * 0.62
    seg(kneeP, t1, r * 0.95, r * 0.7, tb, 'chitin', 7, 0.7, True, up)
    seg(kneeP + (foot - kneeP) * 0.1, t1, r * 0.5, r * 0.25, tb, 'plate', 5, 1.7, True, d)   # lama sul davanti
    hook = foot + V((0, 0, r * 1.6))
    seg(t1, hook, r * 0.7, r * 0.5, tb, 'chitin', 7, 0.8, True, up)
    spike(hook, foot + d * r * 1.8, r * 0.5, tb)                                # uncino a terra
    spike(hook, hook - d * r * 1.6 + up * r * 0.6, r * 0.3, tb)                # sperone dietro

def tail(rig, pts, r, parent, blade_len=0.3):
    prev = parent
    names = []
    for i in range(len(pts) - 1):
        nm = 'Tail' + str(i + 1)
        rig.bone(nm, pts[i], pts[i + 1], prev); prev = nm; names.append(nm)
        r0 = r * (1 - i / (len(pts) - 0.5)); r1 = r * (1 - (i + 1) / (len(pts) - 0.5))
        seg(pts[i], pts[i + 1], r0, r1, nm, 'chitin', 9, 0.9, True)
        for k in range(2):
            p = pts[i] + (pts[i + 1] - pts[i]) * (0.25 + 0.5 * k)
            shell(p + V((0, 0, r0 * 0.45)), (r0 * 0.9, r0 * 0.6, r0 * 0.35), (0, 0, 0), nm, 'plate', (12, 8), 0.0, 1)
    d = (pts[-1] - pts[-2]).normalized()
    blade(pts[-1], pts[-1] + d * blade_len + V((0, 0, blade_len * 0.3)), r * 0.6, names[-1], 0.15, 5, 0.35, 0, V((0, 0, 1)))
    rig.extra['tail'] = names

# ======================================================================== creature
def prosoma(c, rx, ry, rz, bone):
    """cefalotorace da ragno: scudo dorsale basso con la fovea, i solchi raggiati e le placche dell'armatura aliena"""
    c = V(c)
    shell(c, (rx, ry, rz), (-4, 0, 0), bone, 'chitin', (28, 16), 0.01, 2)
    shell(c + V((0, 0, rz * 0.45)), (rx * 0.85, ry * 0.88, rz * 0.6), (-4, 0, 0), bone, 'brown', (24, 14), 0.01, 1)
    for k in range(6):   # costole radiali dello scudo
        a = math.radians(-150 + k * 60 + 30)
        p0 = c + V((0, -ry * 0.05, rz * 0.85))
        p1 = c + V((math.sin(a) * rx * 0.9, math.cos(a) * ry * 0.85, rz * 0.35))
        sweep([p0, (p0 + p1) / 2 + V((0, 0, rz * 0.12)), p1], [rx * 0.08, rx * 0.07, rx * 0.04], bone, 'plate', 10)
    def top(x, y):   # quota della placca dorsale (ellissoide di sopra) nel punto x, y
        q = 1 - (x / (rx * 0.85)) ** 2 - (y / (ry * 0.88)) ** 2
        return c.z + rz * 0.45 + rz * 0.6 * math.sqrt(max(0.0, q))
    for k in range(3):   # fessure luminose a chevron lungo il dorso: il segno comune della fazione
        y0 = c.y + ry * (0.42 - 0.32 * k); w = rx * (0.035 - 0.006 * k)
        for s in (1, -1):
            pts = [V((s * rx * x, y0 + ry * (-0.16 * x), 0)) for x in (0.03, 0.2, 0.36)]
            pts = [V((p.x, p.y, top(p.x - c.x, p.y - c.y) - w * 0.2)) for p in pts]
            sweep(pts, [w * 0.7, w, w * 0.5], bone, 'seam', 10, 0.6, V((0, 0, 1)))

def opisthosoma(c, rx, ry, rz, bone, spines=5, slits=True):
    """addome da ragno: grande ovale col disegno a chevron, le filiere in fondo e (alieno) spine dorsali e fessure viola"""
    c = V(c)
    shell(c, (rx, ry, rz), (10, 0, 0), bone, 'folium', (32, 20), 0.015, 2)
    for k in range(3):   # filiere
        a = math.radians(-30 + k * 30)
        b0 = c + V((math.sin(a) * rx * 0.2, -ry * 0.92, -rz * 0.15))
        sweep([b0, b0 + V((math.sin(a) * rx * 0.1, -ry * 0.15, -rz * 0.05))], [rx * 0.09, rx * 0.05], bone, 'chitin', 12)
    for k in range(spines):
        t = (k + 0.5) / spines
        q = c + V((0, ry * (0.55 - 1.1 * t), rz * (0.92 - 0.25 * (t - 0.4) ** 2)))
        horn(q, q + V((0, -ry * 0.25, rz * (0.55 - 0.2 * t))), rx * 0.09, bone, 0.3, V((0, -1, 0)), 3)
    if slits:   # polmoni a libro: fessure viola sotto i fianchi
        for s in (1, -1):
            for k in range(2):
                shell(c + V((s * rx * 0.78, ry * (0.3 - 0.25 * k), -rz * 0.35)), (rx * 0.05, ry * 0.12, rz * 0.04), (0, 0, s * 10), bone, 'sac', (12, 6), 0.0, 1)

def pedipalp(rig, side, base, length, r, parent='Head'):
    """pedipalpo: piccola zampa vicino alla bocca, sul cranio"""
    base = V(base)
    p1 = base + V((side * length * 0.25, length * 0.45, length * 0.25)); p2 = p1 + V((side * length * 0.05, length * 0.5, -length * 0.3))
    sweep([base, p1], [r, r * 0.85], parent, 'chitin', 12)
    sweep([p1, p2], [r * 0.8, r * 0.5], parent, 'chitin', 12)
    setae(base, p2, 5, r * 0.8, parent, V((0, 0, 1)), r * 1.2)

def sciamante(rig):
    """T1 Sciamante: un ragno vero grande come un cane, alterato: il primo paio di zampe e' diventato un paio di
    uncini da presa, la testa e' una corazza aggrottata con occhi composti e fauci, spine sull'addome. Solo mischia."""
    z = 0.3
    rig.bone('Thorax', (0, -0.12, z), (0, 0.18, z))
    prosoma((0, 0.02, z), 0.15, 0.17, 0.09, 'Thorax')
    rig.bone('Abdomen', (0, -0.12, z + 0.02), (0, -0.6, z + 0.1), 'Thorax')
    opisthosoma((0, -0.34, z + 0.08), 0.17, 0.24, 0.15, 'Abdomen', 4)
    rig.bone('Head', (0, 0.14, z + 0.02), (0, 0.36, z), 'Thorax')
    face((0, 0.2, z + 0.03), 0.12, 'Head', rig, False, 1)
    for i, (ang, yy) in enumerate(((62, 0.08), (96, 0.02), (128, -0.05))):
        for sd in (1, -1):
            nm = ('R' if sd > 0 else 'L') + str(i + 1)
            spider_leg(rig, 'Leg' + nm, (sd * 0.09, yy, z - 0.01), ang, 0.56, 0.2, 0.022, sd, (i + (sd < 0)) % 2)
    for sd in (1, -1):   # primo paio: uncini da presa
        nm = 'Arm' + ('R' if sd > 0 else 'L')
        a0 = V((sd * 0.08, 0.12, z + 0.01)); a1 = V((sd * 0.16, 0.24, z + 0.2)); a2 = V((sd * 0.11, 0.42, z + 0.05))
        u = rig.bone(nm + '_upper', a0, a1, 'Thorax'); f = rig.bone(nm + '_fore', a1, a2, u)
        rig.arm([u, f], sd, 'hook')
        sweep([a0, (a0 + a1) / 2 + V((0, 0, 0.02)), a1], [0.022, 0.025, 0.02], u, 'chitin', 14)
        setae(a0, a1, 5, 0.022, u, V((0, -0.3, 1)), 0.025)
        blade(a1, a2, 0.02, f, 0.25, 7, 0.5, 3, V((0, 0, -1)))
    rig.hitbox('Torso', 'Thorax', (0, 0.02, z), (0.3, 0.36, 0.2))
    rig.hitbox('Abdomen', 'Abdomen', (0, -0.34, z + 0.08), (0.34, 0.48, 0.3))
    rig.hitbox('Head', 'Head', (0, 0.24, z + 0.02), (0.24, 0.24, 0.17))
    rig.extra.update(stride=0.34, step_height=0.08, step_time=0.15, body_height=z)

def artigliante(rig):
    """T2 Artigliante: il ragno cresciuto e armato. Sei zampe pelose con speroni, due enormi falci da mantide,
    addome corazzato con le spine, testa a cuneo con le corna."""
    z = 0.55
    rig.bone('Thorax', (0, -0.2, z), (0, 0.3, z + 0.04))
    prosoma((0, 0.04, z + 0.02), 0.25, 0.29, 0.15, 'Thorax')
    vertebrae((0, 0.22, z + 0.18), (0, -0.14, z + 0.18), 4, 0.05, 'Thorax', 1.1)
    rig.bone('Abdomen', (0, -0.2, z + 0.05), (0, -1.0, z + 0.15), 'Thorax')
    opisthosoma((0, -0.56, z + 0.12), 0.3, 0.42, 0.26, 'Abdomen', 6)
    ribs_band((0, -0.56, z + 0.12), (0.3, 0.42, 0.26), 4, 0.17, 'Abdomen', 'plate', thick=0.04)
    rig.bone('Head', (0, 0.28, z + 0.06), (0, 0.62, z + 0.02), 'Thorax')
    face((0, 0.36, z + 0.08), 0.2, 'Head', rig, True, 2)
    for i, (ang, yy) in enumerate(((70, 0.12), (100, 0.02), (130, -0.1))):
        for sd in (1, -1):
            nm = ('R' if sd > 0 else 'L') + str(i + 1)
            spider_leg(rig, 'Leg' + nm, (sd * 0.16, yy, z - 0.03), ang, 0.95, 0.34, 0.032, sd, (i + (sd < 0)) % 2, spurs=True)
    for sd in (1, -1):
        nm = 'Arm' + ('R' if sd > 0 else 'L')
        a0 = V((sd * 0.15, 0.24, z + 0.08)); a1 = V((sd * 0.3, 0.5, z + 0.74)); a2 = V((sd * 0.22, 1.15, z + 0.04))
        u = rig.bone(nm + '_upper', a0, a1, 'Thorax'); f = rig.bone(nm + '_fore', a1, a2, u)
        rig.arm([u, f], sd, 'scythe')
        sweep([a0, (a0 + a1) / 2 + V((sd * 0.02, -0.03, 0)), a1], [0.05, 0.06, 0.045], u, 'chitin', 18)
        setae(a0, a1, 8, 0.055, u, V((0, -0.3, 1)), 0.05)
        horn(a1, a1 + V((sd * 0.05, -0.16, 0.26)), 0.03, u, 0.3, V((0, -1, 0)), 3)
        blade(a1, a2, 0.085, f, 0.18, 9, 0.38, 6, V((0, -0.4, -1)))
    rig.hitbox('Torso', 'Thorax', (0, 0.04, z + 0.02), (0.5, 0.58, 0.34))
    rig.hitbox('Abdomen', 'Abdomen', (0, -0.56, z + 0.12), (0.6, 0.84, 0.52))
    rig.hitbox('Head', 'Head', (0, 0.42, z + 0.06), (0.4, 0.38, 0.28))
    rig.extra.update(stride=0.55, step_height=0.13, step_time=0.19, body_height=z)

def insect_leg(rig, name, hip, ang, span, knee, r, side, group, parent='Thorax'):
    """zampa da coleottero su due ossa d'IK: coxa corta, femore a clava che sale in fuori fino al ginocchio, tibia
    piatta con le spine sul filo esterno che scende a terra, tarso a cinque perle e due unghie"""
    hip = V(hip); a = math.radians(ang)
    d = V((side * math.sin(a), math.cos(a), 0)); up = V((0, 0, 1)); out = d.cross(up).normalized() * (-1 if side < 0 else 1)
    kneeP = hip + d * span * 0.42 + up * knee
    ankle = hip + d * span * 0.78 + up * r * 1.2
    foot = V((hip.x + d.x * span, hip.y + d.y * span, 0.0))
    fb = rig.bone(name + '_femur', hip, kneeP, parent); tb = rig.bone(name + '_tibia', kneeP, foot, fb)
    rig.leg([fb, tb], foot, group, side)
    coxa = hip + d * r * 1.4
    sweep([hip, coxa, hip.lerp(kneeP, 0.55) + up * r * 0.4, kneeP], [r * 1.4, r * 1.3, r * 1.6, r * 0.95], fb, 'chitin', 18, 0.8, up)   # femore a clava
    tm = kneeP.lerp(ankle, 0.5) + d * r * 0.5
    sweep([kneeP, tm, ankle], [r * 0.9, r * 0.85, r * 0.6], tb, 'chitin', 16, 0.6, up)   # tibia piatta
    for k in range(4):   # spine sul filo della tibia
        p = kneeP.lerp(ankle, 0.25 + 0.2 * k) + d * r * 0.4
        spike(p, p + (d * 0.7 - up * 0.3 + out * 0.3).normalized() * r * (1.6 - 0.2 * k), r * 0.22, tb, 'bone')
    pts = [ankle.lerp(foot + up * r * 0.3, t) for t in np.linspace(0, 1, 9)]
    sweep(pts, [r * 0.5, r * 0.34, r * 0.46, r * 0.32, r * 0.42, r * 0.3, r * 0.38, r * 0.28, r * 0.3], tb, 'chitin', 12)   # tarso a perle
    for k in (-1, 1):
        spike(foot + up * r * 0.3, foot + d * r * 1.1 + out * k * r * 0.5 - up * r * 0.2, r * 0.16, tb, 'bone')
    setae(coxa, kneeP, 4, r * 1.2, fb, up, r * 1.0)
    return foot

def antenna(base, dirv, length, r, bone, n=11):
    """antenna da coleottero a perline, con l'ultimo tratto a uncino (alieno)"""
    base = V(base); dirv = V(dirv).normalized(); up = V((0, 0, 1))
    pts = [base + dirv * length * t + up * length * 0.25 * math.sin(t * math.pi * 0.8) for t in np.linspace(0, 1, n)]
    rr = [r * (1.0 - 0.45 * t) * (1.0 if k % 2 == 0 else 0.7) for k, t in enumerate(np.linspace(0, 1, n))]
    sweep(pts, rr, bone, 'chitin', 10, 1.0, None, True, True, 2)
    spike(pts[-1], pts[-1] + dirv * length * 0.1 - up * length * 0.08, r * 0.4, bone, 'bone')

def sputacido(rig):
    """T3 Sputacido: un coleottero bombardiere alterato in mortaio vivente. Testa bassa con otto occhi e fauci,
    antenne a perline, pronoto largo come uno scudo, sei zampe da insetto; le elitre si sono aperte a ventaglio sulle
    ghiandole della bile, e la punta dell'addome, ripiegata in avanti sopra il dorso, e' la canna: una camera di
    reazione rigonfia alla base, la bocca coronata di spine. Lancia bile in arco."""
    z = 0.42
    X = V((1, 0, 0)); UP = V((0, 0, 1))
    rig.bone('Thorax', (0, -0.1, z), (0, 0.36, z))
    shell((0, 0.02, z - 0.02), (0.2, 0.18, 0.13), (0, 0, 0), 'Thorax', 'chitin', (22, 12), 0.02, 2)        # mesotorace
    shell((0, 0.24, z + 0.04), (0.3, 0.2, 0.14), (-8, 0, 0), 'Thorax', 'chitin', (26, 14), 0.02, 2)        # pronoto
    shell((0, 0.25, z + 0.1), (0.27, 0.17, 0.08), (-8, 0, 0), 'Thorax', 'plate', (22, 12), 0.02, 1)        # scudo del pronoto
    for sgn in (1, -1):   # orli rialzati del pronoto
        sweep([V((sgn * 0.22, 0.36, z + 0.06)), V((sgn * 0.3, 0.24, z + 0.07)), V((sgn * 0.26, 0.1, z + 0.06))], [0.022, 0.03, 0.02], 'Thorax', 'plate', 12)
    for k in range(2):   # fessure luminose sul pronoto
        for sgn in (1, -1):
            y0 = 0.3 - 0.1 * k
            sweep([V((sgn * 0.02, y0, z + 0.175)), V((sgn * 0.09, y0 - 0.03, z + 0.17)), V((sgn * 0.15, y0 - 0.07, z + 0.155))], [0.006, 0.009, 0.005], 'Thorax', 'seam', 10, 0.6, UP)
    rig.bone('Head', (0, 0.36, z), (0, 0.6, z - 0.06), 'Thorax')
    face((0, 0.44, z - 0.02), 0.13, 'Head', rig, False, 3)
    for sgn in (1, -1):
        antenna(V((sgn * 0.07, 0.5, z + 0.05)), V((sgn * 0.55, 1.0, 0.25)), 0.6, 0.014, 'Head')
    rig.bone('Abdomen', (0, -0.08, z + 0.04), (0, -0.82, z + 0.06), 'Thorax')
    shell((0, -0.42, z - 0.01), (0.26, 0.42, 0.14), (0, 0, 0), 'Abdomen', 'brown', (24, 14), 0.02, 2)    # ventre a sterniti
    for k in range(5):
        y = -0.12 - 0.15 * k
        sweep([V((-0.22 + 0.02 * k, y, z - 0.07)), V((0, y - 0.02, z - 0.13)), V((0.22 - 0.02 * k, y, z - 0.07))], [0.018, 0.022, 0.018], 'Abdomen', 'plate', 12)
    # ghiandole della bile fra le elitre aperte
    shell((0, -0.5, z + 0.13), (0.17, 0.3, 0.14), (6, 0, 0), 'Abdomen', 'sac', (28, 18), 0.05, 2)
    for sgn in (1, -1):   # elitre: dure, a coste, aperte a ventaglio verso il fondo
        cx, cy, cz, rx, ry, rz = sgn * 0.17, -0.38, z + 0.12, 0.17, 0.44, 0.12
        shell((cx, cy, cz), (rx, ry, rz), (4, 0, sgn * 9), 'Abdomen', 'chitin', (26, 16), 0.015, 2)
        ang = math.radians(sgn * 9)
        def surf(u, w):   # punto sul dorso dell'elitra: u in [-1, 1] di traverso, w in [-1, 1] dalla coda alla spalla
            lx, ly = u * rx * 0.85, w * ry * 0.88
            q = max(0.0, 1 - (lx / rx) ** 2 - (ly / ry) ** 2)
            p = V((lx * math.cos(ang) - ly * math.sin(ang), lx * math.sin(ang) + ly * math.cos(ang), rz * math.sqrt(q)))
            return V((cx, cy, cz)) + p
        for u in (-0.55, -0.15, 0.25, 0.6):   # coste longitudinali
            sweep([surf(u, w) for w in np.linspace(0.85, -0.8, 6)], [0.008, 0.011, 0.012, 0.011, 0.009, 0.005], 'Abdomen', 'brown', 10)
        sweep([surf(-sgn * 0.95, w) for w in np.linspace(0.9, -0.85, 6)], [0.012, 0.015, 0.016, 0.015, 0.012, 0.008], 'Abdomen', 'plate', 10)   # orlo interno
        p = surf(0.0, 0.55); sweep([p, p + V((sgn * 0.02, -0.12, 0.0)), p + V((sgn * 0.05, -0.26, -0.02))], [0.006, 0.009, 0.005], 'Abdomen', 'seam', 10, 0.6, UP)
        for k in range(3):   # spine sull'orlo posteriore
            q = surf(sgn * (0.2 + 0.3 * k), -0.75)
            horn(q, q + V((sgn * 0.04, -0.12, 0.08)), 0.02, 'Abdomen', 0.25, UP, 3)
    # la coda-mortaio: la punta dell'addome sale dietro e si piega in avanti sopra il dorso
    T = [V((0, -0.72, z + 0.06)), V((0, -0.9, z + 0.26)), V((0, -0.86, z + 0.56)), V((0, -0.68, z + 0.78))]
    P = _spline(T, 5)   # segmenti scolpiti: il raggio si gonfia e si stringe lungo la coda
    rr = [(0.125 - 0.03 * k / (len(P) - 1)) * (1.0 if k % 3 else 0.84) for k in range(len(P))]
    sweep(P, rr, 'Abdomen', 'chitin', 22, 0.92, X, True, True, 2)
    for k in range(1, len(P) - 2, 3):   # placche dorsali dei segmenti
        tng = (P[k + 1] - P[k - 1]).normalized(); nb = X.cross(tng).normalized() * -1
        shell(P[k] + nb * rr[k] * 0.55, (rr[k] * 0.9, rr[k] * 0.55, rr[k] * 0.35), (math.degrees(math.atan2(tng.z, tng.y)), 0, 0), 'Abdomen', 'plate', (16, 8), 0.02, 1)
    s0 = T[-1]; s1 = s0 + V((0, 0.26, 0.22))
    rig.bone('Siphon', s0, s1, 'Abdomen')
    dd = (s1 - s0).normalized(); u, v = _frame(dd)
    for sgn in (1, -1):   # camera di reazione: due ghiandole rigonfie alla base della canna
        shell(s0 + u * sgn * 0.09 - dd * 0.02, (0.075, 0.075, 0.075), (0, 0, 0), 'Siphon', 'sac', (18, 12), 0.04, 1)
    sweep([s0 - dd * 0.04, s0.lerp(s1, 0.5), s1], [0.1, 0.09, 0.115], 'Siphon', 'chitin', 22, 1.0, None, True, False)   # canna, svasata
    bpy.ops.mesh.primitive_torus_add(major_radius=0.105, minor_radius=0.026, major_segments=32, minor_segments=10, location=s1)
    o = bpy.context.object; o.rotation_euler = dd.to_track_quat('Z', 'Y').to_euler()
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False); _finish(o, 'plate', 'Siphon')   # labbro della bocca
    sweep([s1 - dd * 0.06, s1 + dd * 0.005], [0.085, 0.085], 'Siphon', 'throat', 22, 1.0, None, False, False, 2)   # gola scura
    bpy.ops.mesh.primitive_torus_add(major_radius=0.075, minor_radius=0.009, major_segments=28, minor_segments=6, location=s1 - dd * 0.025)
    o = bpy.context.object; o.rotation_euler = dd.to_track_quat('Z', 'Y').to_euler()
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False); _finish(o, 'seam', 'Siphon')   # anello di bile accesa
    for k in range(7):   # corona di spine attorno alla bocca
        a = k * 2 * math.pi / 7; rad = u * math.cos(a) + v * math.sin(a)
        p = s1 + rad * 0.11
        spike(p, p + dd * 0.09 + rad * 0.06, 0.02, 'Siphon')
    rig.extra['muzzle'] = s1 + dd * 0.05
    for i, (ang, yy, span) in enumerate(((40, 0.24, 0.62), (92, 0.04, 0.6), (138, -0.1, 0.7))):
        for sd in (1, -1):
            nm = ('R' if sd > 0 else 'L') + str(i + 1)
            insect_leg(rig, 'Leg' + nm, (sd * 0.2, yy, z - 0.06), ang, span, 0.16, 0.045, sd, (i + (sd < 0)) % 2)
    rig.hitbox('Torso', 'Thorax', (0, 0.12, z + 0.02), (0.6, 0.56, 0.32))
    rig.hitbox('Abdomen', 'Abdomen', (0, -0.45, z + 0.1), (0.66, 0.9, 0.42))
    rig.hitbox('Head', 'Head', (0, 0.5, z - 0.02), (0.28, 0.26, 0.22))
    rig.extra.update(stride=0.42, step_height=0.09, step_time=0.17, body_height=z)

def predone(rig):
    """T3 Predone: predatore bipede pesante, ingobbito in avanti come pronto a scattare. Busto a botte corazzato con le
    spalle larghe, testa bassa davanti al petto, due grandi falci ripiegate, braccini a tenaglia sotto, gambe
    digitigrade possenti; dietro, a far da contrappeso, un addome da ragno con le spine. Le fessure viola sul dorso
    sono il segno della fazione."""
    hip_z = 1.0
    X = V((1, 0, 0))
    rig.bone('Pelvis', (0, 0.0, hip_z), (0, 0.1, hip_z + 0.12))
    sweep([V((0, -0.14, hip_z + 0.02)), V((0, 0.0, hip_z)), V((0, 0.12, hip_z + 0.06))], [0.17, 0.21, 0.18], 'Pelvis', 'chitin', 22, 0.8, X)
    rig.bone('Abdomen', (0, -0.12, hip_z + 0.04), (0, -0.7, hip_z + 0.12), 'Pelvis')
    opisthosoma((0, -0.44, hip_z + 0.12), 0.24, 0.33, 0.22, 'Abdomen', 4)
    c0 = V((0, 0.06, hip_z + 0.1)); c1 = V((0, 0.5, hip_z + 0.52))
    rig.bone('Thorax', c0, c1, 'Pelvis')
    d = (c1 - c0).normalized(); nb = X.cross(d).normalized()   # nb: verso il dorso
    mid = (c0 + c1) / 2
    sweep([c0 - d * 0.12, mid + nb * 0.04, c1 + d * 0.06], [0.22, 0.3, 0.24], 'Thorax', 'chitin', 24, 0.82, X)   # busto a botte
    sweep([c0 - d * 0.05 - nb * 0.1, mid - nb * 0.16, c1 - nb * 0.12], [0.12, 0.17, 0.12], 'Thorax', 'flesh', 18, 0.9, X)   # ventre molle
    for k in range(4):   # carapace dorsale a placche sovrapposte, dalla nuca in giu'
        t = k / 3.0; p = c1.lerp(c0, t) + nb * (0.25 - 0.02 * k) + d * 0.02
        shell(p, (0.3 - 0.03 * k, 0.17, 0.08), (math.degrees(math.atan2(d.z, d.y)) - 12, 0, 0), 'Thorax', 'plate', (18, 10), 0.02, 1)
    for k in range(3):   # fessure luminose fra le placche
        p = c1.lerp(c0, (k + 0.5) / 3.0) + nb * 0.3
        for sgn in (1, -1):
            sweep([p + X * sgn * 0.02, p + X * sgn * 0.12 - d * 0.04, p + X * sgn * 0.2 - d * 0.1 - nb * 0.03], [0.008, 0.012, 0.006], 'Thorax', 'seam', 10, 0.6, nb)
    for k in range(5):   # spine dorsali
        p = c1.lerp(c0 - d * 0.1, k / 4.0) + nb * 0.3
        horn(p, p + nb * (0.2 - 0.025 * k) - d * 0.14, 0.03, 'Thorax', 0.3, -d, 3)
    for sgn in (1, -1):   # spalle larghe e corazzate
        sh = c1 + X * sgn * 0.27 - d * 0.06
        shell(sh, (0.17, 0.2, 0.14), (0, 0, sgn * 10), 'Thorax', 'chitin', (20, 12), 0.03, 1)
        shell(sh + nb * 0.08 + X * sgn * 0.03, (0.18, 0.2, 0.08), (math.degrees(math.atan2(d.z, d.y)), 0, sgn * 25), 'Thorax', 'plate', (18, 10), 0.02, 1)
        horn(sh + nb * 0.1 + X * sgn * 0.08, sh + nb * 0.3 + X * sgn * 0.2 - d * 0.2, 0.04, 'Thorax', 0.3, -d, 3)
    h0 = c1 + d * 0.14 + V((0, 0.02, -0.08)); h1 = h0 + V((0, 0.3, -0.08))
    rig.bone('Head', h0, h1, 'Thorax')
    face(h0 + V((0, 0.06, -0.02)), 0.2, 'Head', rig, True, 4)
    for sgn in (1, -1):   # falci
        sd = 'R' if sgn > 0 else 'L'
        a0 = c1 + X * sgn * 0.3 - d * 0.04; a1 = a0 + V((sgn * 0.16, 0.2, 0.24)); a2 = a1 + V((-sgn * 0.05, 0.85, -0.5))
        u = rig.bone('Arm' + sd + '_upper', a0, a1, 'Thorax'); f = rig.bone('Arm' + sd + '_fore', a1, a2, u)
        rig.arm([u, f], sgn, 'scythe')
        sweep([a0, a0.lerp(a1, 0.5) + V((sgn * 0.02, -0.03, 0)), a1], [0.09, 0.1, 0.07], u, 'chitin', 20, 0.85)
        shell(a0.lerp(a1, 0.45) + V((sgn * 0.04, -0.03, 0.03)), (0.07, 0.08, 0.15), (0, 0, 0), u, 'plate', (14, 8), 0.02, 1)
        horn(a1, a1 + V((sgn * 0.04, -0.2, 0.22)), 0.04, u, 0.3, V((0, -1, 0)), 3)
        blade(a1, a2, 0.08, f, 0.2, 9, 0.4, 5, V((0, 0, -1)))
        b0 = mid - nb * 0.12 + X * sgn * 0.17 + d * 0.06; b1 = b0 + V((sgn * 0.06, 0.2, -0.1)); b2 = b1 + V((-sgn * 0.03, 0.17, 0.04))
        u2 = rig.bone('Claw' + sd + '_upper', b0, b1, 'Thorax'); f2 = rig.bone('Claw' + sd + '_fore', b1, b2, u2)
        rig.arm([u2, f2], sgn, 'claw')
        sweep([b0, b1], [0.035, 0.03], u2, 'chitin', 14)
        for k in (-1, 0, 1): spike(b1, b2 + V((k * 0.03, 0, k * 0.02)), 0.016, f2)
    for sgn in (1, -1):   # gambe digitigrade possenti
        sd = 'R' if sgn > 0 else 'L'
        hp = V((sgn * 0.19, 0.0, hip_z - 0.04)); kn = V((sgn * 0.25, 0.32, 0.56)); hk = V((sgn * 0.26, -0.18, 0.22)); toe = V((sgn * 0.27, 0.1, 0.0))
        t = rig.bone('Leg' + sd + '_thigh', hp, kn, 'Pelvis'); sh = rig.bone('Leg' + sd + '_shin', kn, hk, t); mt = rig.bone('Leg' + sd + '_meta', hk, toe, sh)
        rig.leg([t, sh, mt], toe, 0 if sgn > 0 else 1, sgn, 'digitigrade')
        sweep([hp + V((0, -0.03, 0.04)), hp.lerp(kn, 0.4) + V((sgn * 0.03, 0.03, 0)), kn], [0.14, 0.16, 0.08], t, 'chitin', 22, 0.85)   # coscia
        sweep([hp.lerp(kn, 0.15) + V((0, 0.1, 0)), hp.lerp(kn, 0.55) + V((0, 0.13, 0)), hp.lerp(kn, 0.92) + V((0, 0.06, 0))], [0.07, 0.09, 0.05], t, 'plate', 16, 0.6, X)   # placca davanti
        shell(kn, (0.08, 0.08, 0.08), (0, 0, 0), t, 'plate', (14, 8), 0.02, 1)
        sweep([kn, kn.lerp(hk, 0.4) + V((0, -0.02, 0)), hk], [0.075, 0.07, 0.05], sh, 'chitin', 18, 0.85)   # stinco
        horn(hk, hk + V((0, -0.2, 0.08)), 0.03, sh, 0.25, V((0, 0, 1)), 3)   # sperone
        sweep([hk, hk.lerp(toe, 0.5), toe + V((0, -0.03, 0.04))], [0.05, 0.045, 0.045], mt, 'chitin', 16, 0.85)   # metatarso
        for k in (-1, 0, 1): spike(toe + V((0, -0.03, 0.04)), toe + V((k * 0.07, 0.17, -0.02)), 0.026, mt)
        spike(toe + V((0, -0.05, 0.05)), toe + V((sgn * 0.03, -0.14, -0.02)), 0.018, mt)   # sperone posteriore
    rig.hitbox('Torso', 'Thorax', mid + nb * 0.04, (0.6, 0.62, 0.5))
    rig.hitbox('Abdomen', 'Abdomen', (0, -0.44, hip_z + 0.12), (0.46, 0.64, 0.42))
    rig.hitbox('Head', 'Head', h0 + V((0, 0.1, -0.02)), (0.36, 0.38, 0.28))
    rig.hitbox('Arm_L', 'ArmL_upper', c1 + V((-0.38, 0.1, 0.1)), (0.16, 0.3, 0.3))
    rig.hitbox('Arm_R', 'ArmR_upper', c1 + V((0.38, 0.1, 0.1)), (0.16, 0.3, 0.3))
    rig.hitbox('Leg_L', 'LegL_thigh', V((-0.22, 0.15, 0.74)), (0.24, 0.3, 0.5))
    rig.hitbox('Leg_R', 'LegR_thigh', V((0.22, 0.15, 0.74)), (0.24, 0.3, 0.5))
    rig.extra.update(stride=0.75, step_height=0.16, step_time=0.28, body_height=hip_z, biped=True)


LOD_TRIS = {'sciamante': 6000, 'artigliante': 9000, 'sputacido': 9000, 'predone': 9000}
FACE_TRIS = {'sciamante': 7000, 'artigliante': 10000, 'sputacido': 10000, 'predone': 10000}
TRIS = {'sciamante': 22000, 'artigliante': 32000, 'sputacido': 32000, 'predone': 32000}
CREATURES = {
    'sciamante': (sciamante, 'Sciamante'), 'artigliante': (artigliante, 'Artigliante'),
    'sputacido': (sputacido, 'Sputacido'), 'predone': (predone, 'Predone'),
}

# ======================================================================== cottura ed esportazione
def _detail(o, mat, scale):
    """rilievo fine sul modello alto: crepe e placchette sulla chitina, fibre sui tendini, vene sulle sacche"""
    if mat in ('chitin', 'brown', 'plate'):
        t = bpy.data.textures.new('crepe', 'VORONOI'); t.distance_metric = 'DISTANCE'; t.color_mode = 'INTENSITY'
        t.noise_scale = 0.035 * scale; t.noise_intensity = 1.0; t.weight_1 = 1.0; t.weight_2 = -1.0   # F2-F1: solchi fra le placchette
        d = o.modifiers.new('crepe', 'DISPLACE'); d.texture = t; d.strength = 0.004 * scale; d.mid_level = 0.9; d.texture_coords = 'GLOBAL'
        n = bpy.data.textures.new('pori', 'STUCCI'); n.noise_scale = 0.012 * scale; n.turbulence = 4.0
        d2 = o.modifiers.new('pori', 'DISPLACE'); d2.texture = n; d2.strength = 0.0015 * scale; d2.texture_coords = 'GLOBAL'
    elif mat == 'flesh':
        t = bpy.data.textures.new('fibre', 'WOOD'); t.wood_type = 'BANDNOISE'; t.noise_scale = 0.02 * scale; t.turbulence = 6.0
        d = o.modifiers.new('fibre', 'DISPLACE'); d.texture = t; d.strength = 0.003 * scale; d.texture_coords = 'GLOBAL'
    elif mat == 'sac':
        t = bpy.data.textures.new('vene', 'VORONOI'); t.distance_metric = 'DISTANCE'; t.weight_1 = 1.0; t.weight_2 = -1.0; t.noise_scale = 0.08 * scale
        d = o.modifiers.new('vene', 'DISPLACE'); d.texture = t; d.strength = -0.008 * scale; d.mid_level = 0.95; d.texture_coords = 'GLOBAL'

def sculpt(parts):
    groups = {}
    sharp = []
    for o in parts:
        if o['mat'] in SHARP: sharp.append(o)
        else: groups.setdefault((o['bone'], o['mat']), []).append(o)
    out = []
    for (bone, mat), objs in groups.items():
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs: o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        if len(objs) > 1: bpy.ops.object.join()
        o = bpy.context.object
        md = max(o.dimensions)
        scale = max(0.4, min(2.5, md / 0.5))
        rm = o.modifiers.new('fusione', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = max(0.0016, min(0.006, md / 150)) if bone in FACE else max(0.0032, min(0.011, md / 85)); rm.adaptivity = 0.0
        o['bone'] = bone
        sm = o.modifiers.new('leviga', 'SMOOTH'); sm.factor = 0.7; sm.iterations = 4
        _apply_mods(o)
        _detail(o, mat, scale)
        _apply_mods(o)
        o.data.materials.clear(); o.data.materials.append(MATS[mat])
        for p in o.data.polygons: p.use_smooth = True
        o.vertex_groups.clear()
        vg = o.vertex_groups.new(name=bone); vg.add(list(range(len(o.data.vertices))), 1.0, 'REPLACE')
        out.append(o)
    for o in sharp:
        vg = o.vertex_groups.new(name=o['bone']); vg.add(list(range(len(o.data.vertices))), 1.0, 'REPLACE')
    def join(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs: o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.object.join()
        return bpy.context.object
    face = [o for o in out if o['bone'] in FACE]; body = [o for o in out if o['bone'] not in FACE]
    return join(body), join(face), join(sharp)   # corpo e volto morbidi (da decimare) e parte netta (resta com'e')

def bake(obj, size, outdir, cid, high=None):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 8
    bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True); bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    if high is not None:   # dal modello alto al basso: il rilievo scolpito finisce nelle texture
        sc.render.bake.use_selected_to_active = True
        sc.render.bake.cage_extrusion = 0.012
        sc.render.bake.max_ray_distance = 0.04
    bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.006, area_weight=0.6)
    bpy.ops.uv.pack_islands(margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    if high is not None: high.select_set(True); bpy.context.view_layer.objects.active = obj
    imgs = {}
    for k, cs in (('color', 'sRGB'), ('rough', 'Non-Color'), ('normal', 'Non-Color'), ('emit', 'sRGB'), ('ao', 'Non-Color')):
        im = bpy.data.images.new(f'{cid}_{k}', size, size, alpha=False, float_buffer=False)
        im.colorspace_settings.name = cs
        imgs[k] = im
    def target(im):
        for m in obj.data.materials:
            N = m.node_tree.nodes
            n = N.get('_bake') or N.new('ShaderNodeTexImage'); n.name = '_bake'; n.image = im
            for x in N: x.select = False
            n.select = True; N.active = n
    sc.render.bake.margin = 6
    target(imgs['color']); sc.render.bake.use_pass_direct = False; sc.render.bake.use_pass_indirect = False; sc.render.bake.use_pass_color = True
    bpy.ops.object.bake(type='DIFFUSE')
    target(imgs['rough']); bpy.ops.object.bake(type='ROUGHNESS')
    target(imgs['normal']); bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    target(imgs['emit']); bpy.ops.object.bake(type='EMIT')
    sc.cycles.samples = 24
    target(imgs['ao']); bpy.ops.object.bake(type='AO')
    # colore x occlusione (morbida), rugosita' in G e metallo 0 in B
    px = lambda im: np.array(im.pixels[:], dtype=np.float32).reshape(size, size, 4)
    col, ao, ro = px(imgs['color']), px(imgs['ao']), px(imgs['rough'])
    col[..., :3] *= (0.45 + 0.55 * ao[..., :1])
    mr = np.zeros_like(col); mr[..., 0] = 1.0; mr[..., 1] = ro[..., 0]; mr[..., 2] = 0.0; mr[..., 3] = 1.0
    out = {}
    for k, arr in (('BaseColor', col), ('MetalRough', mr)):
        im = bpy.data.images.new(f'{cid}_{k}', size, size, alpha=False)
        im.colorspace_settings.name = 'sRGB' if k == 'BaseColor' else 'Non-Color'
        im.pixels = arr.ravel().tolist(); out[k] = im
    out['Normal'] = imgs['normal']; out['Emissive'] = imgs['emit']
    for k, im in out.items():
        im.filepath_raw = os.path.join(outdir, f'{cid}_{k}.png'); im.file_format = 'PNG'; im.save()
    return out

def final_material(obj, tex):
    m = bpy.data.materials.new('Chitin'); N, L, b = _nodes(m)
    def img(im, cs):
        n = N.new('ShaderNodeTexImage'); n.image = im; im.colorspace_settings.name = cs; return n
    c = img(tex['BaseColor'], 'sRGB'); L.new(c.outputs['Color'], b.inputs['Base Color'])
    mr = img(tex['MetalRough'], 'Non-Color'); sp = N.new('ShaderNodeSeparateColor'); L.new(mr.outputs['Color'], sp.inputs['Color'])
    L.new(sp.outputs['Green'], b.inputs['Roughness']); L.new(sp.outputs['Blue'], b.inputs['Metallic'])
    nm = img(tex['Normal'], 'Non-Color'); nn = N.new('ShaderNodeNormalMap'); L.new(nm.outputs['Color'], nn.inputs['Color']); L.new(nn.outputs['Normal'], b.inputs['Normal'])
    e = img(tex['Emissive'], 'sRGB'); L.new(e.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 1.0
    obj.data.materials.clear(); obj.data.materials.append(m)

def build(cid, preview_dir=''):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_mats(); PARTS.clear()
    rig = Rig(cid)
    CREATURES[cid][0](rig)
    # Scultura: i pezzi morbidi dello stesso osso e materiale si fondono in una superficie organica (rimesh a voxel,
    # levigatura, poi crepe e pori in rilievo); punte, lame, denti e occhi restano netti. Questo e' il modello "alto":
    # il modello del gioco ne e' la versione decimata e il rilievo fine torna con la mappa delle normali cotta dall'alto.
    body_s, face_s, sharp = sculpt(PARTS)
    tris = lambda o: sum(len(p.vertices) - 2 for p in o.data.polygons)
    def dup(o):
        c = o.copy(); c.data = o.data.copy(); bpy.context.scene.collection.objects.link(c); return c
    def decimate(o, target):
        if tris(o) > target:
            dm = o.modifiers.new('dec', 'DECIMATE'); dm.ratio = target / tris(o); dm.use_collapse_triangulate = True; _apply_mods(o)
    # alto (per la cottura) = morbido scolpito + netto; basso (il gioco) = morbido decimato + netto.
    # Il volto ha un budget suo, piu' generoso: e' quello che si guarda da vicino.
    bpy.ops.object.select_all(action='DESELECT'); body_s.select_set(True); face_s.select_set(True)
    high_soft = None
    hb, hf = dup(body_s), dup(face_s)
    bpy.ops.object.select_all(action='DESELECT'); hb.select_set(True); hf.select_set(True)
    bpy.context.view_layer.objects.active = hb; bpy.ops.object.join(); high_soft = bpy.context.object
    decimate(body_s, max(4000, TRIS.get(cid, 20000) - tris(sharp)))
    decimate(face_s, FACE_TRIS.get(cid, 9000))
    bpy.ops.object.select_all(action='DESELECT'); body_s.select_set(True); face_s.select_set(True)
    bpy.context.view_layer.objects.active = body_s; bpy.ops.object.join(); soft = bpy.context.object
    high_sharp = dup(sharp)
    bpy.ops.object.select_all(action='DESELECT'); high_soft.select_set(True); high_sharp.select_set(True)
    bpy.context.view_layer.objects.active = high_soft; bpy.ops.object.join(); high = bpy.context.object
    bpy.ops.object.select_all(action='DESELECT'); soft.select_set(True); sharp.select_set(True)
    bpy.context.view_layer.objects.active = soft; bpy.ops.object.join(); low = bpy.context.object
    low.name = cid; high.name = cid + '_alto'
    nt = tris(low)
    body = low
    outdir = os.path.join(GD, 'Models', 'Creatures', cid); os.makedirs(outdir, exist_ok=True)
    texdir = os.path.join(HERE, 'textures'); os.makedirs(texdir, exist_ok=True)
    tex = bake(body, TEX, texdir, cid, high)
    final_material(body, tex)
    bpy.data.objects.remove(high, do_unlink=True)
    # armatura
    arm = bpy.data.armatures.new(cid + '_rig'); ao = bpy.data.objects.new(cid + '_rig', arm)
    bpy.context.scene.collection.objects.link(ao)
    bpy.context.view_layer.objects.active = ao; bpy.ops.object.mode_set(mode='EDIT')
    for bd in rig.bones:
        eb = arm.edit_bones.new(bd['name']); eb.head = bd['head']; eb.tail = bd['tail']
        if (eb.tail - eb.head).length < 1e-3: eb.tail = eb.head + V((0, 0.02, 0))
    for bd in rig.bones:
        if bd['parent']: arm.edit_bones[bd['name']].parent = arm.edit_bones[bd['parent']]
    bpy.ops.object.mode_set(mode='OBJECT')
    body.parent = ao
    md = body.modifiers.new('arm', 'ARMATURE'); md.object = ao
    bpy.ops.object.select_all(action='DESELECT'); body.select_set(True); ao.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(outdir, 'model.glb'), export_format='GLB', use_selection=True,
                              export_yup=True, export_skins=True, export_animations=False, export_apply=False,
                              export_image_format='AUTO')
    # versione semplificata per la distanza: stessa armatura e stesse texture, molti meno triangoli
    lod = body.copy(); lod.data = body.data.copy(); bpy.context.scene.collection.objects.link(lod)
    for m in list(lod.modifiers): lod.modifiers.remove(m)
    bpy.ops.object.select_all(action='DESELECT'); lod.select_set(True); bpy.context.view_layer.objects.active = lod
    dm = lod.modifiers.new('dec', 'DECIMATE'); dm.ratio = min(1.0, LOD_TRIS.get(cid, 8000) / max(1, tris(lod))); dm.use_collapse_triangulate = True
    _apply_mods(lod)
    lod.parent = ao; ma = lod.modifiers.new('arm', 'ARMATURE'); ma.object = ao
    bpy.ops.object.select_all(action='DESELECT'); lod.select_set(True); ao.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(outdir, 'model_lod.glb'), export_format='GLB', use_selection=True,
                              export_yup=True, export_skins=True, export_animations=False, export_apply=False,
                              export_image_format='AUTO')
    nlod = tris(lod)
    bpy.data.objects.remove(lod, do_unlink=True)
    write_rig(rig, outdir)
    if preview_dir:
        render_preview(body, rig, os.path.join(preview_dir, cid + '.png'))
        hb = next(b for b in rig.bones if b['name'] == 'Head')
        render_preview(body, rig, os.path.join(preview_dir, cid + '_testa.png'), (700, 500), hb['head'] + V((0, 0.1, 0)), max(0.35, (hb['tail'] - hb['head']).length * 2.2))
        render_preview(body, rig, os.path.join(preview_dir, cid + '_volto.png'), (700, 560), hb['head'] + (hb['tail'] - hb['head']) * 0.7 + V((0, 0, -0.01)), (hb['tail'] - hb['head']).length * 1.1, (0.3, 1.0, 0.12))
    print(f'[sciame] {cid}: {nt} triangoli (da lontano {nlod}), {len(rig.bones)} ossa, {len(rig.legs)} zampe', flush=True)

def write_rig(rig, outdir):
    bones = [dict(name=b['name'], parent=b['parent'] or '', head=g(b['head']), tail=g(b['tail'])) for b in rig.bones]
    legs = [dict(bones=l['bones'], foot=g(l['foot']), group=l['group'], side=l['side'], kind=l['kind']) for l in rig.legs]
    arms = [dict(bones=a['bones'], side=a['side'], kind=a['kind']) for a in rig.arms]
    hits = [dict(name=h['name'], bone=h['bone'], center=g(h['c']), size=gsize(h['size'])) for h in rig.hit]
    ex = dict(rig.extra)
    if 'muzzle' in ex: ex['muzzle'] = g(ex['muzzle'])
    names = {b['name'] for b in rig.bones}
    data = dict(id=rig.id, bones=bones, legs=legs, arms=arms, hitboxes=hits,
                root=rig.bones[0]['name'], head='Head', abdomen='Abdomen' if 'Abdomen' in names else '',
                mandibles=[n for n in ('MandL', 'MandR') if n in names], siphon='Siphon' if 'Siphon' in names else '', **ex)
    with open(os.path.join(outdir, 'rig.json'), 'w') as f: json.dump(data, f, indent=1)
    # scheletro a cubi del gioco (hitbox, ingombro, ragdoll): blocchi figli della radice dell'entita'
    blocks = [dict(name=h['name'], parentIndex=-1, offset=g(h['c']), pivotOffset=[0, 0, 0], size=gsize(h['size'])) for h in rig.hit]
    sk = dict(id='sciame_' + rig.id, race='sciame', comment=f'Sciame, {rig.id}: hitbox del modello d\'autore (Tools/ModelForge/sciame/build.py). '
              'I blocchi seguono le ossa (CreatureRig.h), le zampe non sono bersagli.', blocks=blocks)
    with open(os.path.join(GD, 'Skeletons', f'sciame_{rig.id}.json'), 'w') as f: json.dump(sk, f, indent=1)

def render_preview(body, rig, path, res=(900, 640), focus=None, fsize=0.0, view=(0.75, 0.85, 0.42)):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 32; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res
    w = bpy.data.worlds.get('pw') or bpy.data.worlds.new('pw'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.015, 0.014, 0.016, 1)
    for nm, rot, en, col in (('key', (50, 0, 150), 3.5, (1, 0.92, 0.82)), ('rim', (70, 0, -20), 3.0, (0.75, 0.68, 1.0)), ('fill', (100, 0, 60), 0.6, (0.8, 0.85, 1))):
        if nm not in bpy.data.objects:
            l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, 'SUN')); l.data.energy = en; l.data.color = col
            l.rotation_euler = [math.radians(x) for x in rot]; sc.collection.objects.link(l)
    if 'floor' not in bpy.data.objects:
        bpy.ops.mesh.primitive_plane_add(size=30); fl = bpy.context.object; fl.name = 'floor'
        fm = bpy.data.materials.new('floor'); fm.use_nodes = True
        fm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.05, 0.045, 0.04, 1)
        fm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
        fl.data.materials.append(fm)
    lo = V((1e9,) * 3); hi = V((-1e9,) * 3)
    for c in body.bound_box:
        p = body.matrix_world @ V(c); lo = V((min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z))); hi = V((max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)))
    ctr = (lo + hi) / 2; size = max(hi - lo)
    if focus is not None: ctr = V(focus); size = fsize
    cam = bpy.data.objects.get('cam') or bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.lens = 50
    d = V(view).normalized()
    cam.location = ctr + d * size * 2.0
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)

def face_test(path):
    """prova rapida del volto: solo testa e un pezzo di torace, scolpiti, coi materiali procedurali, senza cottura"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_mats(); PARTS.clear()
    rig = Rig('volto')
    rig.bone('Head', (0, 0, 0.5), (0, 0.3, 0.5))
    prosoma((0, -0.3, 0.5), 0.25, 0.29, 0.15, 'Thorax')
    face((0, 0, 0.52), 0.2, 'Head', rig, True, 2)
    b, f, sh = sculpt(PARTS)
    bpy.ops.object.select_all(action='DESELECT'); b.select_set(True); f.select_set(True); sh.select_set(True)
    bpy.context.view_layer.objects.active = f; bpy.ops.object.join(); o = bpy.context.object
    for k, (v, nm) in enumerate((((0.25, 1.0, 0.1), 'fronte'), ((1.0, 0.6, 0.35), 'lato'), ((0.2, 1.0, -0.45), 'sotto'))):
        render_preview(o, rig, path.replace('.png', f'_{nm}.png'), (640, 520), V((0, 0.18, 0.47)), 0.45, v)

if __name__ == '__main__':
    if arg('--face-test'): face_test(arg('--face-test')); sys.exit(0)
    for cid in (ONLY or list(CREATURES)):
        build(cid, PREVIEW)
