# Forgia delle armi, seconda versione: armi modellate per archetipo (arch.py) sulle misure dei modelli a blocchi,
# con texture cotte (colore, ruvidita'/metallo, normal map con venature, butterature, martellature, cuoio).
#
#   python Tools/WeaponForge/forge2.py                                   # tutte
#   python Tools/WeaponForge/forge2.py --only footman_auto_rifle --preview anteprime/
#
# Le armi che non hanno un archetipo (barricate, muri, stendardi, basi) restano quelle della forgia v1 (forge.py).
import os, sys, json, glob, math, argparse, zlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy, bmesh
from mathutils import Vector, Matrix
import kit
from kit import MATS
sys.path.insert(0, os.path.join(HERE, '..', 'ModelForge'))
import photo_lib
import arch
import arch2
import arch3
import arch_vrep
import arch_vrep2
import arch_vrep3
import arch_equip
import arch_ordo
from arch import Lay

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BLOCKS = os.path.join(ROOT, 'Sandbox', 'GameData', 'BlockModels')
OUT = os.path.join(ROOT, 'Sandbox', 'GameData', 'Models', 'Weapons')

FACTION = {'k': ('meatshield', 'footman', 'cadet', 'levy', 'recruit', 'auto_rifle_mg', 'combat_knife', 'standard_toothsword'),
           'v': ('candidate', 'defender', 'explorer', 'konrad'),
           'x': ('gunner', 'pighcib', 'raider', 'tusker', 'kragh', 'vrepigh', 'zhelvar')}
SKIP = ('banner', '_base', 'wall', 'barricade', 'pillar')


def style_of(wid):
    for s, keys in FACTION.items():
        if any(wid.startswith(k) for k in keys): return s
    return 'k'


def archetype(wid, style):
    """id -> (funzione, argomenti extra)"""
    A = arch
    has = lambda *k: any(x in wid for x in k)
    if has(*SKIP): return None
    V = arch_vrep    # armi dei Vrepigh: ferro rimasticato e risputato montato
    VREP = {'gunner_crude_rifle': (V.crude_rifle, {}), 'zhelvar_rifle': (V.old_rifle, {}), 'raider_burst_rifle': (V.burst_rifle, {}),
            'gunner_heavy_crude_gun': (V.heavy_gun, {}), 'tusker_heavy_crude_gun': (V.heavy_gun, {'shield': True}),
            'raider_beam_rifle': (V.jar_rifle, {'kind': 'beam'}), 'raider_discharge_rifle': (V.jar_rifle, {'kind': 'discharge'}),
            'gunner_rocket_launcher': (V.rocket_tube, {}), 'pighcib_blunderbuss': (V.scrap_blunderbuss, {}),
            'tusker_crude_pistol': (V.crude_pistol, {'kind': 'tusker'}), 'kragh_pistol': (V.crude_pistol, {'kind': 'kragh'}),
            'pighcib_pistol': (V.crude_pistol, {'kind': 'pighcib'}),
            'tusker_cleaver': (V.scrap_cleaver, {'kind': 'plate'}), 'gunner_cleaver': (V.scrap_cleaver, {'kind': 'saw'}),
            'vrepigh_cleaver_1h': (V.scrap_cleaver, {'kind': 'brute'}), 'zhelvar_cleaver': (V.scrap_cleaver, {'kind': 'spring'}),
            'tusker_heavy_cleaver': (V.heavy_slab, {}), 'pighcib_knife_small': (V.shiv, {}), 'pighcib_wrench': (V.scrap_wrench, {})}
    if wid in arch_vrep3.REDO: return arch_vrep3.REDO[wid][0], {}   # le quattro armi di linea rifatte
    if wid in arch_equip.NEW: return arch_equip.NEW[wid][0], {}       # equipaggiamenti di campo
    if wid in arch_ordo.NEW: return arch_ordo.NEW[wid][0], {}         # armi dell'Ordo Domus Humilitatis
    if wid in VREP: return VREP[wid]
    if wid in arch_vrep2.NEW: return arch_vrep2.NEW[wid][0], {}   # armi nuove dei Vrepigh (non ancora assegnate)
    if has('meatshield_lead_pipe'): return arch3.lead_pipe, {}
    if has('meatshield_scrap_pistol'): return arch3.scrap_pistol, {}
    if has('meatshield_scrap_rifle'): return arch3.scrap_rifle, {}
    if has('pike'): return A.pike, {}
    if has('knife'): return A.knife, {}
    if has('toothsword'): return A.toothsword, {}
    if has('heavy_cleaver'): return A.cleaver, {'heavy': True}
    if has('cleaver'): return A.cleaver, {}
    if has('wrench'): return A.wrench, {}
    if has('nail_grenade'): return A.grenade, {'kind': 'stick'}
    if has('scrap_grenade'): return A.grenade, {'kind': 'scrap'}
    if has('frag', 'piercing_grenade'): return A.grenade, {'kind': 'frag'}
    if has('mines'): return A.mine, {}
    if has('demolition_bomb'): return A.kit_box, {'kind': 'bomb'}
    if has('medkit'): return A.kit_box, {'kind': 'medkit'}
    if has('radio'): return A.kit_box, {'kind': 'radio'}
    if has('scanner'): return A.kit_box, {'kind': 'scanner'}
    if has('power_pack'): return A.kit_box, {'kind': 'power'}
    if has('cloak'): return A.kit_box, {'kind': 'cloak'}
    if has('backpack'): return A.crate, {'kind': 'backpack'}
    if has('ammo'): return A.crate, {'kind': 'ammo'}
    if has('footman_auto_pistol'): return arch3.pistol_infantry, {}
    if has('defender_heavy_round_pistol'): return arch3.heavy_pistol_vanguard, {}
    if has('candidate_impulse_pistol'): return arch3.heavy_pistol_vanguard, {'energy': True}
    if has('footman_revolver'): return arch3.revolver5, {}
    if has('explorer_heavy_round_pistol'): return arch3.revolver5, {'heavy': True}
    if has('footman_flamer_heavy_pack'): return arch3.fuel_pack, {}
    if has('footman_flamer_heavy'): return arch3.flamer_heavy, {}
    if has('footman_flamer'): return arch3.flamer_light, {}
    if has('flamer'): return A.flamer, {}
    if has('footman_grenade_launcher_heavy'): return arch3.gl_heavy, {}
    if has('footman_grenade_launcher_auto'): return arch3.gl_auto, {}
    if has('footman_grenade_launcher'): return arch3.gl_single, {}
    if has('grenade_launcher'): return A.launcher, {'kind': 'grenade'}
    if has('rocket'): return A.launcher, {'kind': 'rocket'}
    if has('blunderbuss'): return A.blunderbuss, {}
    E, H = arch3.energy3, arch3.pistol3
    if has('footman_impulse_pistol'): return arch3.impulse_pistol_infantry, {}
    if has('cadet_high_power_pistol'): return arch3.impulse_pistol_infantry, {'hotshot': True}
    if has('impulse_rifle_standard'): return arch3.impulse_standard, {}
    if has('cadet_high_power_rifle'): return arch3.impulse_standard, {'hotshot': True}
    if has('footman_precision_rifle'): return arch3.impulse_standard, {'precision': True}
    if has('footman_shotgun'): return arch3.infantry_shotgun, {}
    if has('footman_fusion_rifle'): return arch3.fusion_infantry, {}
    if has('footman_discharge_rifle'): return arch3.plasma_infantry, {}
    if has('auto_rifle_mg'): return arch3.heavy_mg, {}
    if has('footman_auto_rifle'): return arch3.auto_standard, {}
    if has('explorer_shotgun'): return arch3.vanguard_shotgun, {}
    if has('defender_heavy_round_rifle'): return arch3.heavy_rifle_vanguard, {}
    if has('defender_auto_heavy_round_rifle'): return arch3.heavy_rifle_vanguard, {}
    if has('konrad_auto_heavy_round_rifle'): return arch3.heavy_rifle_vanguard, {'kind': 'ordo'}
    if has('explorer_heavy_round_mg'): return arch3.heavy_mg_vanguard, {}
    if has('defender_ultra_heavy_round_mg'): return arch3.heavy_mg_vanguard, {'ultra': True}
    if has('explorer_sniper'): return arch3.heavy_rifle_vanguard, {'kind': 'sniper'}
    if has('candidate_impulse_rifle'): return arch3.heavy_rifle_vanguard, {'kind': 'laser'}
    if has('impulse_cannon'): return E, {'kind': 'cannon'}
    if has('beam'): return E, {'kind': 'beam'}
    if has('discharge'): return E, {'kind': 'discharge'}
    if has('fusion'): return E, {'kind': 'fusion'}
    if has('pistol'):
        if has('impulse'): return H, {'kind': 'energy'}
        if has('heavy_round', 'high_power'): return H, {'kind': 'heavy'}
        if style == 'x': return H, {'kind': 'crude'}
        return H, {'kind': 'auto'}
    if has('impulse'): return E, {'kind': 'impulse'}
    T = arch3.rifle3     # armi da fuoco "vere" (arch3): misure delle armi storiche, meccanica pezzo per pezzo
    if has('_mg', 'heavy_crude_gun'): return T, {'kind': 'mg'}
    if has('shotgun'): return T, {'kind': 'shotgun'}
    if has('sniper'): return T, {'kind': 'sniper'}
    if has('precision', 'high_power'): return T, {'kind': 'bolt'}
    if has('heavy_round'): return T, {'kind': 'heavy'}
    if style == 'x': return T, {'kind': 'crude'}
    return T, {'kind': 'auto', 'drum': has('levy')}


# Foto CC0 sotto i materiali (photo_lib): indice nel canale fx.z -> (foto, scala, forza colore, ruvidita', rilievo)
PHOTO = {1: ('fine_grained_wood', 1.0, 0.85, 0.25, 0.8),      # calci e impugnature di legno
         2: ('rusty_metal_sheet', 2.0, 0.8, 0.35, 0.4),        # acciaio, brunito, ottone, rame
         3: ('green_metal_rust', 1.5, 0.8, 0.3, 0.45),    # vernici di fazione, strisce di pericolo
         4: ('rusty_metal_02', 1.2, 0.8, 0.35, 0.6),          # lamiere dei Vrepigh
         5: ('brown_leather', 1.0, 0.7, 0.3, 0.7),            # cuoio, gomma
         6: ('hessian_230', 1.5, 0.7, 0.2, 0.6)}              # tela
PHOTO_OF = {'parkerized': 2, 'steel': 2, 'blued': 2, 'bare': 2, 'gunmetal': 2, 'brass': 2, 'copper': 2, 'wood': 1, 'wood_dark': 1,
            'leather': 5, 'rubber': 5, 'paint_k': 3, 'paint_v': 3, 'paint_w': 3, 'hazard': 3, 'scrap': 4, 'scrap_red': 4, 'cloth': 6, 'weld': 2, 'chewed': 4}


def g2b(v):
    return (v[0], -v[2], v[1])


# ---------------------------------------------------------------------------------------------- materiale da cuocere
def bake_material(size):
    m = bpy.data.materials.new('bake'); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; Lk = nt.links
    for n in list(N): N.remove(n)
    out = N.new('ShaderNodeOutputMaterial'); out.name = 'out'
    emit = N.new('ShaderNodeEmission'); emit.name = 'emit'
    base = N.new('ShaderNodeAttribute'); base.attribute_name = 'base'
    rm = N.new('ShaderNodeAttribute'); rm.attribute_name = 'rm'      # ruvidita', metallo, nudo sotto
    fx = N.new('ShaderNodeAttribute'); fx.attribute_name = 'fx'      # tipo di rilievo, ruggine, -
    geo = N.new('ShaderNodeNewGeometry')
    ao = N.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = size * 0.05; ao.samples = 8
    tc = N.new('ShaderNodeTexCoord')
    S = 1.0 / max(size, 0.05)

    def M(op, a, b=None, clamp=True):
        n = N.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        for i, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, (int, float)): n.inputs[i].default_value = x
            else: Lk.new(x, n.inputs[i])
        return n.outputs[0]

    def noise(scale, detail=4, vec=None, rough=0.55):
        n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        Lk.new(vec or tc.outputs['Object'], n.inputs['Vector']); return n.outputs['Fac']

    def voronoi(scale, vec=None):
        n = N.new('ShaderNodeTexVoronoi'); n.inputs['Scale'].default_value = scale
        Lk.new(vec or tc.outputs['Object'], n.inputs['Vector']); return n.outputs['Distance']

    def stretched(sc):
        mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = sc
        Lk.new(tc.outputs['Object'], mp.inputs['Vector']); return mp.outputs['Vector']

    def mix(fac, a, b):
        n = N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.clamp_factor = True
        Lk.new(fac, n.inputs['Factor'])
        for slot, x in (('A', a), ('B', b)):
            if isinstance(x, tuple): n.inputs[slot].default_value = (*x, 1)
            else: Lk.new(x, n.inputs[slot])
        return n.outputs['Result']

    rsep = N.new('ShaderNodeSeparateXYZ'); Lk.new(rm.outputs['Vector'], rsep.inputs[0])
    fsep = N.new('ShaderNodeSeparateXYZ'); Lk.new(fx.outputs['Vector'], fsep.inputs[0])

    def _cmp(t):
        n = N.new('ShaderNodeMath'); n.operation = 'COMPARE'
        Lk.new(fsep.outputs[0], n.inputs[0]); n.inputs[1].default_value = float(t); n.inputs[2].default_value = 0.4
        return n.outputs[0]

    bare = rsep.outputs[2]
    # --- maschere d'usura
    bev = N.new('ShaderNodeBevel'); bev.inputs['Radius'].default_value = min(0.004, size * 0.006); bev.samples = 8
    dp = N.new('ShaderNodeVectorMath'); dp.operation = 'DOT_PRODUCT'
    Lk.new(bev.outputs['Normal'], dp.inputs[0]); Lk.new(geo.outputs['Normal'], dp.inputs[1])
    pt = M('MULTIPLY', M('SUBTRACT', 0.985, dp.outputs['Value']), 14.0)
    edge = M('MULTIPLY', M('MULTIPLY', pt, M('ADD', noise(70 * S, 6), 0.1)), bare)
    dirt = M('MULTIPLY', M('SUBTRACT', 1.0, ao.outputs['AO']), M('ADD', noise(45 * S, 5), 0.5))
    nz = N.new('ShaderNodeSeparateXYZ'); Lk.new(geo.outputs['Normal'], nz.inputs[0])
    dust = M('MULTIPLY', M('SUBTRACT', nz.outputs[2], 0.5), M('MULTIPLY', noise(28 * S, 3), 1.5))
    scratch = M('MULTIPLY', M('MULTIPLY', M('SUBTRACT', noise(120 * S ** 0.5 * 4, 2, stretched((1.0, 16.0, 1.0))), 0.68), 6.0), bare)
    # ruggine: chiazze grandi + puntini, quantita' dal materiale, piu' forte negli incavi
    rn = M('ADD', M('ADD', M('MULTIPLY', noise(26 * S, 8, None, 0.65), 0.75), M('MULTIPLY', noise(110 * S, 4), 0.25)), M('MULTIPLY', M('SUBTRACT', 1.0, ao.outputs['AO']), 0.35))
    thr = M('SUBTRACT', 0.78, M('MULTIPLY', fsep.outputs[1], 0.36))
    rust = M('MULTIPLY', M('SUBTRACT', rn, thr), 4.0)
    rust = M('MULTIPLY', rust, M('GREATER_THAN', fsep.outputs[1], 0.001))
    rust_tone = mix(noise(60 * S, 4), (0.13, 0.04, 0.012), (0.05, 0.016, 0.006))
    # --- legno: venature lungo l'arma (asse Y di Blender)
    grain = noise(260 * S ** 0.5, 4, stretched((1.0, 0.05, 1.0)))
    isw = _cmp(1)
    col = base.outputs['Color']
    # --- foto: colore relativo, scarto di ruvidita' e altezza, ognuna solo sul suo gruppo di materiali
    def cmpz(i):
        n = N.new('ShaderNodeMath'); n.operation = 'COMPARE'
        Lk.new(fsep.outputs[2], n.inputs[0]); n.inputs[1].default_value = float(i); n.inputs[2].default_value = 0.4
        return n.outputs[0]
    ph_rough = None; ph_h = None
    for i, (pid, mult, kc, kr, kh) in PHOTO.items():
        P = photo_lib.nodes(nt, tc.outputs['Object'], pid, mult)
        if P is None: continue
        w = cmpz(i)
        fac = M('MULTIPLY', w, kc)
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.clamp_result = False
        Lk.new(fac, mx.inputs['Factor']); Lk.new(col, mx.inputs['A']); Lk.new(P['rel'], mx.inputs['B'])
        col = mx.outputs['Result']
        if 'rough' in P:
            r_ = M('MULTIPLY', M('MULTIPLY', P['rough'], kr, False), w, False)
            ph_rough = r_ if ph_rough is None else M('ADD', ph_rough, r_, False)
        if 'disp' in P:
            h_ = M('MULTIPLY', M('MULTIPLY', P['disp'], kh), w)
            ph_h = h_ if ph_h is None else M('ADD', ph_h, h_)
    col = mix(M('MULTIPLY', M('MULTIPLY', M('SUBTRACT', grain, 0.42), 2.2), isw), col, (0.008, 0.004, 0.002))
    # --- lamiera martellata: chiazze di tono
    ham = _cmp(3)
    col = mix(M('MULTIPLY', M('MULTIPLY', noise(30 * S, 3), 0.6), ham), col, (0.03, 0.022, 0.016))
    col = mix(rust, col, rust_tone)
    col = mix(M('MULTIPLY', dirt, 0.9), col, (0.008, 0.007, 0.006))
    col = mix(M('MULTIPLY', dust, 0.45), col, (0.075, 0.064, 0.05))
    col = mix(M('MULTIPLY', scratch, 0.4), col, (0.15, 0.148, 0.142))
    col = mix(M('MULTIPLY', edge, 0.85), col, (0.25, 0.245, 0.235))
    # --- ruvidita' e metallo
    rough = M('ADD', rsep.outputs[0], M('MULTIPLY', dirt, 0.2))
    rough = M('SUBTRACT', rough, M('MULTIPLY', edge, 0.3))
    rough = M('ADD', rough, M('MULTIPLY', rust, 0.35))
    rough = M('ADD', rough, M('MULTIPLY', M('SUBTRACT', noise(90 * S, 3), 0.5), 0.15))
    if ph_rough is not None: rough = M('ADD', rough, ph_rough)
    metal = M('SUBTRACT', rsep.outputs[1], M('MULTIPLY', rust, 0.85))
    metal = M('MAXIMUM', metal, M('MULTIPLY', edge, 0.95))
    metal = M('SUBTRACT', metal, M('MULTIPLY', dust, 0.6))
    comb = N.new('ShaderNodeCombineColor'); comb.inputs[0].default_value = 1.0
    Lk.new(rough, comb.inputs[1]); Lk.new(metal, comb.inputs[2])
    sw = N.new('ShaderNodeMix'); sw.data_type = 'RGBA'; sw.name = 'switch'; sw.inputs['Factor'].default_value = 0.0
    Lk.new(col, sw.inputs['A']); Lk.new(comb.outputs[0], sw.inputs['B'])
    Lk.new(sw.outputs['Result'], emit.inputs['Color'])
    Lk.new(emit.outputs[0], out.inputs['Surface'])
    # --- rilievo per la normal map
    h_wood = M('MULTIPLY', grain, isw)
    pits = M('MULTIPLY', M('SUBTRACT', 1.0, M('MULTIPLY', voronoi(220 * S ** 0.5 * 3), 4.0)), _cmp(2))
    h_ham = M('MULTIPLY', voronoi(40 * S), ham)
    h_lea = M('MULTIPLY', noise(500 * S ** 0.5, 8, None, 0.7), _cmp(4))
    h = M('ADD', M('ADD', M('MULTIPLY', h_wood, 0.6), M('MULTIPLY', pits, 0.25)), M('ADD', M('MULTIPLY', h_ham, 1.0), M('MULTIPLY', h_lea, 0.5)))
    h = M('ADD', h, M('MULTIPLY', rust, 0.4))
    if ph_h is not None: h = M('ADD', h, ph_h)
    h = M('SUBTRACT', h, M('MULTIPLY', scratch, 0.3))
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.6; bump.inputs['Distance'].default_value = 0.0015
    Lk.new(h, bump.inputs['Height'])
    bsdf = N.new('ShaderNodeBsdfPrincipled'); bsdf.name = 'bsdf'
    Lk.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m


# ---------------------------------------------------------------------------------------------- un'arma
def build_mesh(B, wid):
    """fonde i pezzi in un oggetto con gli attributi del materiale, gia' nello spazio di Blender"""
    me_all = bpy.data.meshes.new(wid)
    out = bmesh.new()
    base_l = rm_l = fx_l = None
    for bm, mat, act in B.parts:
        col, rough, metal, bare, bump, rust = MATS[mat]
        tmp = bpy.data.meshes.new('t'); bm.to_mesh(tmp)
        n = len(tmp.vertices)
        tmp.attributes.new('base', 'FLOAT_COLOR', 'POINT').data.foreach_set('color', np.tile([*col, 1.0], n))
        tmp.attributes.new('rm', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', np.tile([rough, metal, bare], n))
        tmp.attributes.new('fx', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', np.tile([bump, rust, float(PHOTO_OF.get(mat, 0))], n))
        tmp.attributes.new('act', 'FLOAT', 'POINT').data.foreach_set('value', np.full(n, 2.0 if act == 'ammo' else (1.0 if act else 0.0)))
        out.from_mesh(tmp); bpy.data.meshes.remove(tmp)
    # spazio del gioco -> Blender
    kit.transform(out, Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    bmesh.ops.triangulate(out, faces=out.faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
    out.to_mesh(me_all); out.free()
    ob = bpy.data.objects.new(wid, me_all); bpy.context.scene.collection.objects.link(ob)
    for p in me_all.polygons: p.use_smooth = True
    if hasattr(me_all, 'set_sharp_from_angle'): me_all.set_sharp_from_angle(angle=math.radians(38))
    return ob


def build_glow(B, wid):
    if not B.glow: return None
    g = kit.merge(B.glow)
    kit.transform(g, Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    me = bpy.data.meshes.new(wid + '_glow'); g.to_mesh(me); g.free()
    ob = bpy.data.objects.new(wid + '_glow', me); bpy.context.scene.collection.objects.link(ob)
    gm = bpy.data.materials.new('Weapon_Glow'); gm.use_nodes = True
    b = gm.node_tree.nodes['Principled BSDF']
    c = B.glow_color
    b.inputs['Base Color'].default_value = (*[x * 0.3 for x in c], 1)
    b.inputs['Emission Color'].default_value = (*c, 1); b.inputs['Emission Strength'].default_value = 1.5
    b.inputs['Roughness'].default_value = 0.2
    me.materials.append(gm)
    for p in me.polygons: p.use_smooth = True
    return ob


def forge_one(path, size_px, preview_dir):
    j = json.load(open(path))
    wid = j['id']
    style = style_of(wid)
    a = archetype(wid, style)
    if a is None: return None, 0
    fn, kw = a
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    lay = Lay(j)
    B = kit.Builder(wid)
    rng = np.random.default_rng(zlib.crc32(wid.encode()))
    fn(B, lay, style, rng, **kw)
    if getattr(B, 'muzzle', None) is not None:   # la canna vera e' lunga quanto deve: il gioco spara dalla bocca nuova
        j.setdefault('anchors', {})['muzzle'] = [round(float(v), 4) for v in B.muzzle]
        for attr, key in (('grip_r', 'grip_right'), ('grip_l', 'grip_left')):   # prese spostate dal modello (es. impugnature dall'alto)
            if getattr(B, attr, None) is not None: j['anchors'][key] = [round(float(v), 4) for v in getattr(B, attr)]
        with open(path, 'w', encoding='utf-8') as f: json.dump(j, f, indent=2, ensure_ascii=False)
    has_action = any(a_ is True for _, _, a_ in B.parts)
    has_ammo = any(a_ == 'ammo' for _, _, a_ in B.parts)
    if has_action or 'action' in j or has_ammo or 'ammo_part' in j:
        if has_action: j['action'] = {'travel': round(float(B.action_travel), 4), 'axis': [0, 0, 1]}   # pompa: corsa verso il calcio
        else: j.pop('action', None)
        if has_ammo:   # munizioni a vista: scendono (o spariscono) col caricatore
            j['ammo_part'] = {'travel': round(float(B.ammo_travel), 4), 'axis': [round(float(v), 4) for v in B.ammo_axis], 'hide_empty': bool(B.ammo_hide_empty)}
        else: j.pop('ammo_part', None)
        with open(path, 'w', encoding='utf-8') as f: json.dump(j, f, indent=2, ensure_ascii=False)
    ob = build_mesh(B, wid)
    me = ob.data
    dims = np.array(ob.dimensions[:])
    size = float(dims.max())
    # UV
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(45), island_margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    # cottura
    bm_mat = bake_material(size)
    me.materials.append(bm_mat)
    res = size_px * 2 if size > 0.7 else (size_px if size > 0.3 else size_px // 2)   # 2048 per i fucili
    nt = bm_mat.node_tree
    tn = nt.nodes.new('ShaderNodeTexImage')
    img_c = bpy.data.images.new(wid + '_BaseColor', res, res)
    img_o = bpy.data.images.new(wid + '_ORM', res, res); img_o.colorspace_settings.name = 'Non-Color'
    img_n = bpy.data.images.new(wid + '_Normal', res, res); img_n.colorspace_settings.name = 'Non-Color'
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 4; sc.render.bake.margin = 8
    for img, sw in ((img_c, 0.0), (img_o, 1.0)):
        tn.image = img; nt.nodes.active = tn
        nt.nodes['switch'].inputs['Factor'].default_value = sw
        bpy.ops.object.bake(type='EMIT'); img.pack()
    nt.links.new(nt.nodes['bsdf'].outputs[0], nt.nodes['out'].inputs['Surface'])
    tn.image = img_n; nt.nodes.active = tn
    sc.render.bake.normal_space = 'TANGENT'
    bpy.ops.object.bake(type='NORMAL'); img_n.pack()
    # materiale finale
    me.materials.clear()
    wm = bpy.data.materials.new('Weapon'); wm.use_nodes = True
    t = wm.node_tree; bs = t.nodes['Principled BSDF']
    tc_ = t.nodes.new('ShaderNodeTexImage'); tc_.image = img_c
    to_ = t.nodes.new('ShaderNodeTexImage'); to_.image = img_o
    tn_ = t.nodes.new('ShaderNodeTexImage'); tn_.image = img_n
    nm = t.nodes.new('ShaderNodeNormalMap')
    sp = t.nodes.new('ShaderNodeSeparateColor')
    t.links.new(tc_.outputs['Color'], bs.inputs['Base Color'])
    t.links.new(to_.outputs['Color'], sp.inputs[0])
    t.links.new(sp.outputs['Green'], bs.inputs['Roughness'])
    t.links.new(sp.outputs['Blue'], bs.inputs['Metallic'])
    t.links.new(tn_.outputs['Color'], nm.inputs['Color'])
    t.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
    me.materials.append(wm)
    for nmn in ('base', 'rm', 'fx'):
        if nmn in me.attributes: me.attributes.remove(me.attributes[nmn])
    act_ob = ammo_ob = None
    if has_action or has_ammo:   # separa la parte mobile e le munizioni: stessa texture, oggetti a parte
        split = [(ob, 0.0)]
        if has_action:
            act_ob = ob.copy(); act_ob.data = me.copy(); act_ob.name = wid + '_action'
            bpy.context.scene.collection.objects.link(act_ob); split.append((act_ob, 1.0))
        if has_ammo:
            ammo_ob = ob.copy(); ammo_ob.data = me.copy(); ammo_ob.name = wid + '_ammo'
            bpy.context.scene.collection.objects.link(ammo_ob); split.append((ammo_ob, 2.0))
        for o_, keep in split:
            bmx = bmesh.new(); bmx.from_mesh(o_.data)
            lay_ = bmx.verts.layers.float.get('act')
            bmesh.ops.delete(bmx, geom=[v for v in bmx.verts if abs(v[lay_] - keep) > 0.5], context='VERTS')
            bmx.to_mesh(o_.data); bmx.free()
            o_.data.attributes.remove(o_.data.attributes['act'])
    elif 'act' in me.attributes: me.attributes.remove(me.attributes['act'])
    objs = [ob]
    g = build_glow(B, wid)
    if g: objs.append(g)
    os.makedirs(OUT, exist_ok=True)
    for o in bpy.context.view_layer.objects: o.select_set(o in objs)
    outp = os.path.join(OUT, wid + '.glb')
    bpy.ops.export_scene.gltf(filepath=outp, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                              export_image_format='JPEG', export_jpeg_quality=90, export_tangents=True)
    act_path = os.path.join(OUT, wid + '_action.glb')
    if act_ob:
        for o in bpy.context.view_layer.objects: o.select_set(o is act_ob)
        bpy.ops.export_scene.gltf(filepath=act_path, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                                  export_image_format='JPEG', export_jpeg_quality=90, export_tangents=True)
        objs.append(act_ob)
    elif os.path.exists(act_path): os.remove(act_path)
    ammo_path = os.path.join(OUT, wid + '_ammo.glb')
    if ammo_ob:
        for o in bpy.context.view_layer.objects: o.select_set(o is ammo_ob)
        bpy.ops.export_scene.gltf(filepath=ammo_path, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                                  export_image_format='JPEG', export_jpeg_quality=90, export_tangents=True)
        objs.append(ammo_ob)
    elif os.path.exists(ammo_path): os.remove(ammo_path)
    if preview_dir: preview(objs, preview_dir, wid, size)
    return outp, len(me.polygons)


def preview(objs, d, wid, big):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 24; sc.cycles.use_denoising = False
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.05, 0.055, 1)
    for nm, rot, en in (('k', (55, 0, 35), 4.0), ('f', (70, 0, -140), 1.0), ('r', (100, 0, 180), 2.0)):
        l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, 'SUN')); l.data.energy = en
        l.rotation_euler = [math.radians(x) for x in rot]; sc.collection.objects.link(l)
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
    bb = np.array([o.matrix_world @ Vector(c) for o in objs for c in o.bound_box])
    ext = np.ptp(bb, 0); elong = ext.max() / max(np.sort(ext)[1], 1e-3)
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = big * ((1.15 if big < 1.0 else 1.32) if elong > 2.5 else 1.9)   # armi oltre il metro: un po' di margine
    ctr = Vector((bb.min(0) + bb.max(0)) / 2)   # centro del riquadro: un pezzo acceso piccolo in punta non sposta l'inquadratura
    cam.location = ctr + Vector((big * 2, big * 0.35, big * 0.45))
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    k_ = float(os.environ.get('FORGE_PREVIEW_SCALE', '1'))   # anteprime piu' grandi per guardare i dettagli
    sc.render.resolution_x, sc.render.resolution_y = int(900 * k_), int(520 * k_)
    sc.view_settings.view_transform = 'AgX' if 'AgX' in [x.identifier for x in sc.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Filmic'
    os.makedirs(d, exist_ok=True)
    sc.render.filepath = os.path.join(d, wid + '.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    photo_lib.ensure(sorted({v[0] for v in PHOTO.values()}))
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--preview', default='')
    ap.add_argument('--size', type=int, default=1024)
    a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
    only = set(filter(None, a.only.split(',')))
    for f in sorted(glob.glob(os.path.join(BLOCKS, '*.json'))):
        wid = os.path.splitext(os.path.basename(f))[0]
        if only and wid not in only: continue
        try:
            outp, nf = forge_one(f, a.size, a.preview)
            if outp is None: print(f'[armi2] {wid}: nessun archetipo, resta la v1', flush=True); continue
            print(f'[armi2] {wid}: {nf} facce -> {os.path.relpath(outp, ROOT)}', flush=True)
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(f'[armi2] {wid}: ERRORE {ex}', flush=True)
