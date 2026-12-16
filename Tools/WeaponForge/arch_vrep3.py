# Armi dei Vrepigh, rifacimento delle quattro di linea nello stile delle armi nuove (arch_vrep2): ogni arma un'idea
# precisa, pezzi riconoscibili presi altrove, munizioni a vista dove si vedono.
#   raider_burst_rifle      Fucile a Raffica Pesante: canna in una marmitta, caricatore a padella di pentola
#   raider_discharge_rifle  Fucile a Scarica: batteria d'auto, binari di rame su isolatori, bobina, spinterometro
#   zhelvar_rifle           Fucile del Vecchio: fucile lungo da cacciatore, borchie d'ottone, cannocchiale, trofei
#   tusker_heavy_crude_gun  Mitragliatore Pesante: camicia d'acqua di un estintore, nastro dalla cassetta, scudo
#                           di un cartello di stop, molla d'ammortizzatore nel calcio
# Spazio dell'arma come i modelli a blocchi: canna verso -z, alto +y, metri.
import math
import numpy as np
from mathutils import Matrix, Vector
from kit import *
from arch3 import ring, hose_clamp, smooth_path
from arch_vrep import (chew, jag, jag_plate, bites, weld, nut, bolt, pipe, rebar, wrap, rag, tape, plank, tooth,
                       receiver_box, scrap_grip, scrap_mag, bent_stock, _common_gun)
from arch_vrep2 import chain, gear, trig_loop, tank


def cartridge(B, base, d, L=0.05, r=0.0055, mat='brass'):
    """cartuccia di fucile: bossolo d'ottone e palla di rame, da base verso d"""
    base = np.array(base, float); d = np.array(d, float); d /= np.linalg.norm(d)
    q = Vector((0, 0, 1)).rotation_difference(Vector(d)).to_matrix().to_4x4()
    M = Matrix.Translation(Vector(base)) @ q
    case = lathe([(0.0, r * 1.05), (0.004, r * 1.05), (0.005, r * 0.92), (L * 0.62, r), (L * 0.7, r * 0.7), (L * 0.74, r * 0.62)], 'z', 10)
    B.add(transform(case, M), mat)
    B.add(transform(lathe([(L * 0.72, r * 0.62), (L * 0.85, r * 0.56), (L, 0.0)], 'z', 10), M), 'copper')


def strap(B, pts, w=0.022, t=0.003, mat='leather'):
    """cinghia piatta lungo una polilinea (larga in x)"""
    for a, b in zip(pts[:-1], pts[1:]):
        a = np.array(a, float); b = np.array(b, float); d = b - a; L = np.linalg.norm(d)
        q = Vector((0, 0, 1)).rotation_difference(Vector(d / L)).to_matrix().to_4x4()
        B.add(transform(box((0, 0, L / 2), (w, t, L * 1.04), 0.001), Matrix.Translation(Vector(a)) @ q), mat)


# ==================================================================================================== raffica pesante
def heavy_burst(B, lay, st, rng):
    """Fucile a Raffica Pesante (Raider). La canna corre dentro la marmitta di un camion (ammaccata, cerchiata,
    il terminale di scarico obliquo in punta) che le fa da camicia; castello di un cilindro da compressore con la
    finestra d'espulsione e la leva d'armamento; sopra, il caricatore a padella fatto con una pentola rovesciata e
    il manico ancora attaccato: le punte delle cartucce si vedono in giro (spariscono a caricatore vuoto).
    Davanti la manopola di una bici per la mano sinistra, sotto la bocca un uncino di balestra affilato
    (per la mischia), calcio a telaio di tubo con il tampone di gomma."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.67
    zs0, zs1 = -0.6, -0.2          # marmitta
    zr0, zr1 = -0.2, gz + 0.03     # castello
    R = 0.046
    # canna che sporge, con il freno di bocca a feritoie
    pipe(B, zm + 0.02, zs0 + 0.02, 0.012, bore, 'steel', 0.004, rng, 2)
    mb = cyl((0, bore, zm + 0.02), 0.018, 0.05, 'z', 14, 0.002)
    mb = boolean_bm(mb, [box((s * 0.016, bore, zm + 0.02), (0.012, 0.008, 0.03)) for s in (1, -1)] + [cyl((0, bore, zm), 0.008, 0.1, 'z', 10)])
    B.add(mb, 'chewed')
    # marmitta: corpo ovale, tre fasce, terminale obliquo
    mf = lathe([(zs0, R * 0.55), (zs0 + 0.02, R), (zs1 - 0.02, R), (zs1, R * 0.6)], 'z', 24)
    transform(mf, Matrix.Scale(0.86, 4, (1, 0, 0)))
    chew(mf, rng, amp=0.0016, dents=9, dent_r=(0.02, 0.04), dent_d=(0.002, 0.006), maxlen=None)
    B.add(translate(mf, (0, bore, 0)), 'scrap')
    for z in (zs0 + 0.05, (zs0 + zs1) / 2, zs1 - 0.05):
        b_ = ring(z, R + 0.004, R - 0.004, 0.012, 24); transform(b_, Matrix.Scale(0.86, 4, (1, 0, 0)))
        B.add(translate(b_, (0, bore, 0)), 'steel')
    for z in np.linspace(zs0 + 0.08, zs1 - 0.08, 5):          # fori di ruggine
        B.add(cyl((R * 0.86 - 0.002, bore + 0.012, z + rng.uniform(-0.01, 0.01)), 0.005, 0.006, 'x', 8), 'rubber')
    tp = lathe([(0, 0.016), (0.07, 0.016)], 'z', 14)
    tp = boolean_bm(tp, [cyl((0, 0, 0.035), 0.013, 0.1, 'z', 14), transform(box((0, 0, 0), (0.06, 0.06, 0.04)), Matrix.Translation((0, 0, 0.07)) @ Matrix.Rotation(0.6, 4, 'X'))])
    B.add(transform(tp, Matrix.Translation((0.0, bore - 0.03, zs0 + 0.06)) @ Matrix.Rotation(math.pi - 0.35, 4, 'X')), 'chewed')
    # castello: cilindro da compressore con le alette, finestra e leva
    rc = lathe([(zr0, 0.036), (zr0 + 0.02, 0.04), (zr1 - 0.02, 0.04), (zr1, 0.034)], 'z', 20)
    chew(rc, rng, amp=0.0008, dents=5, dent_r=(0.015, 0.03), dent_d=(0.001, 0.003), maxlen=None)
    rc = boolean_bm(rc, [box((0.035, 0.006, zr0 + 0.12), (0.02, 0.018, 0.07), 0.002)])
    B.add(translate(rc, (0, bore, 0)), 'scrap')
    for z in np.linspace(zr0 + 0.03, zr0 + 0.09, 4): B.add(translate(ring(z, 0.048, 0.039, 0.006, 20), (0, bore, 0)), 'steel')
    B.add(box((0.0, bore - 0.004, zr0 + 0.12), (0.012, 0.008, 0.06), 0.001), 'bare')        # otturatore in finestra
    rebar(B, [(0.04, bore + 0.01, zr1 - 0.06), (0.068, bore + 0.014, zr1 - 0.064)], 0.004, 'steel', ribs=False)
    B.add(cyl((0.074, bore + 0.014, zr1 - 0.064), 0.008, 0.016, 'x', 10), 'rubber')
    weld(B, [(0.03 * math.cos(a), bore + 0.03 * math.sin(a), zr0 + 0.004) for a in np.linspace(0, 2 * math.pi, 14)], 0.0034, rng)
    # caricatore a padella: pentola rovesciata col perno, le punte delle cartucce in giro, il manico
    pz = zr0 + 0.13
    py = bore + 0.05
    pan = lathe([(0.0, 0.1), (0.008, 0.104), (0.034, 0.098), (0.04, 0.03), (0.046, 0.012)], 'y', 32, (0, py, pz))
    chew(pan, rng, amp=0.0012, dents=7, dent_r=(0.02, 0.04), dent_d=(0.002, 0.005), maxlen=None)
    B.add(pan, 'steel')
    B.add(cyl((0, py + 0.05, pz), 0.012, 0.016, 'y', 12), 'scrap')
    B.add(nut((0, py + 0.06, pz), 0.012, 0.008, 'y'), 'steel')
    B.add(cyl((0, py - 0.006, pz), 0.09, 0.008, 'y', 32), 'scrap')                           # fondo che gira
    hdl = [(0.09, py + 0.02, pz), (0.2, py + 0.03, pz + 0.01)]
    B.add(tube(hdl, 0.009, segs=10), 'wood_dark')
    B.add(box((0.095, py + 0.02, pz), (0.03, 0.012, 0.024), 0.002), 'steel')
    for s in (1, -1): bolt(B, (0.095, py + 0.02, pz + s * 0.008), 0.003, 0.02, 'y')
    B.add(box((0, bore + 0.04, pz), (0.03, 0.02, 0.04), 0.002), 'scrap')                  # bocchetta
    B.ammo = True
    for k in range(20):
        a = 2 * math.pi * k / 20
        if abs(math.cos(a) - 1) < 0.1: continue            # sotto il manico
        p = (0.093 * math.cos(a), py + 0.004, pz + 0.093 * math.sin(a))
        cartridge(B, (p[0] * 0.75, p[1], p[2] * 1.0 - (pz * 0.25) + pz * 0.25), (math.cos(a), 0.0, math.sin(a)), 0.05, 0.0048)
    B.ammo = False
    B.ammo_hide_empty = True; B.ammo_travel = 0.0
    # manopola di bici davanti per la sinistra
    fz = -0.42
    B.add(translate(ring(fz, R * 0.9, R * 0.8, 0.03, 20), (0, bore, 0)), 'scrap')
    rebar(B, [(0, bore - R * 0.85, fz), (0, bore - R - 0.03, fz - 0.01)], 0.008, 'steel', ribs=False)
    grip = lathe([(0.0, 0.017), (0.004, 0.019), (0.09, 0.017), (0.095, 0.019), (0.1, 0.012)], 'y', 14, (0, bore - R - 0.13, fz - 0.016))
    for k in range(6): B.add(transform(ring(0, 0.0195, 0.016, 0.004, 14), Matrix.Translation((0, bore - R - 0.12 + k * 0.014, fz - 0.016)) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'rubber')
    B.add(grip, 'rubber')
    # uncino di balestra affilato sotto la bocca
    hz = zm + 0.07
    hk = jag_plate([(hz + 0.03, bore - 0.02), (hz - 0.04, bore - 0.03), (hz - 0.1, bore - 0.05), (hz - 0.08, bore - 0.06), (hz - 0.03, bore - 0.055), (hz + 0.03, bore - 0.045)], -0.003, 0.003, rng, 0.012, 0.001, 0.0008)
    for v in hk.verts: v.co.x *= 1.0 - 0.7 * min(1.0, abs(v.co.y - (bore - 0.04)) / 0.02)
    B.add(hk, 'chewed')
    B.add(translate(ring(hz + 0.02, 0.016, 0.012, 0.016, 14), (0, bore, 0)), 'steel')
    # impugnatura, ponticello, calcio a telaio di tubo con tampone
    ybot = bore - 0.04
    scrap_grip(B, gz, ybot, 0.12, rng, 'wood_dark', 0.25, 0.04)
    trig_loop(B, gz, ybot)
    zb = float(lay.hi[2])
    for s in (1, -1):
        rebar(B, [(s * 0.016, bore + 0.02, zr1), (s * 0.018, bore + 0.0, zb - 0.03)], 0.008, 'steel', ribs=False)
    rebar(B, [(0, bore - 0.03, zr1 + 0.01), (0, bore - 0.08, zb - 0.03)], 0.008, 'steel', ribs=False)
    B.add(box((0, bore - 0.04, zb - 0.02), (0.044, 0.13, 0.02), 0.004), 'scrap')
    B.add(box((0, bore - 0.04, zb - 0.002), (0.05, 0.14, 0.018), 0.008), 'rubber')
    wrap(B, (0, bore + 0.0, zb - 0.1), 0.036, 0.012, 5, 0.0016, 'z')
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - R - 0.07, fz - 0.016); B.muzzle = (0.0, bore, zm - 0.006)


# ==================================================================================================== a scarica
def spark_rifle(B, lay, st, rng):
    """Fucile a Scarica (Raider). Sotto il castello la batteria di un camion (morsetti di piombo, tappi, cavi rosso
    e nero); sopra la bobina d'accensione con il cappello di porcellana e il cavo d'alta tensione; lungo la canna
    due binari di rame tenuti da isolatori di ceramica da palo della luce, l'avvolgimento di filo di rame in
    culatta; in bocca lo spinterometro: due bacchette di rame a V che sfrigolano. Cassa d'asse fasciata di
    gomma (isolata) per la sinistra, calcio di legno col tampone."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.52
    zr0, zr1 = -0.14, gz + 0.02
    ytop, ybot = bore + 0.04, bore - 0.05
    receiver_box(B, zr0, zr1, ybot, ytop, 0.06, rng, 'scrap', 1)
    # anima: tubo di vetro spesso dentro i binari
    B.add(cyl((0, bore, (zm + zr0) / 2 + 0.02), 0.011, zr0 - zm + 0.02, 'z', 14), 'glass')
    for s in (1, -1):   # binari di rame
        B.add(box((s * 0.016, bore, (zm + zr0) / 2 + 0.01), (0.006, 0.016, zr0 - zm), 0.001), 'copper')
    for z in (zm + 0.05, (zm + zr0) / 2, zr0 - 0.04):   # isolatori a campana e fascette
        B.add(translate(ring(z, 0.026, 0.02, 0.012, 18), (0, bore, 0)), 'steel')
        bolt(B, (0, bore - 0.026, z), 0.004, 0.012, 'y')
        ins = lathe([(0.0, 0.009), (0.006, 0.02), (0.012, 0.014), (0.016, 0.02), (0.022, 0.012), (0.03, 0.008)], 'y', 16, (0, bore + 0.026, z))
        B.add(ins, 'ceramic')
    # avvolgimento di rame in culatta
    B.add(helix((0, bore, zr0 - 0.08), 0.022, 0.0045, 0.12, 0.0022, 'z'), 'copper')
    B.add(helix((0, bore, zr0 - 0.08), 0.026, 0.0045, 0.1, 0.0022, 'z'), 'copper')
    # spinterometro in bocca: due bacchette a V e il bagliore
    for s in (1, -1):
        rebar(B, [(s * 0.016, bore, zm + 0.02), (s * 0.02, bore + 0.02, zm - 0.03), (s * 0.008, bore + 0.06, zm - 0.06)], 0.0032, 'copper', ribs=False)
    B.add(cyl((0, bore + 0.03, zm - 0.04), 0.006, 0.006, 'x', 8), 'glow')
    B.add(cyl((0, bore + 0.052, zm - 0.055), 0.004, 0.006, 'x', 8), 'glow')
    B.glow_color = (0.55, 0.8, 1.0)
    # bobina d'accensione sopra il castello
    cz = zr0 + 0.08
    B.add(cyl((0, ytop + 0.036, cz), 0.026, 0.11, 'z', 18, 0.002), 'rubber')
    B.add(lathe([(0.0, 0.027), (0.012, 0.022), (0.02, 0.012), (0.03, 0.006)], 'z', 16, (0, ytop + 0.036, cz - 0.055)), 'ceramic')
    for z in (cz - 0.03, cz + 0.03): B.add(translate(ring(z, 0.03, 0.026, 0.008, 18), (0, ytop + 0.036, 0)), 'steel')
    B.add(tube(smooth_path([(0, ytop + 0.036, cz - 0.085), (0.0, ytop + 0.05, cz - 0.15), (0.016, bore + 0.03, zr0 - 0.08)], 6), 0.004, segs=8), 'rubber')
    # batteria del camion sotto
    bc = (0, ybot - 0.07, zr0 + 0.1)
    bat = box(bc, (0.085, 0.12, 0.17), 0.006)
    chew(bat, rng, amp=0.001, dents=4, dent_r=(0.02, 0.04), dent_d=(0.002, 0.004), maxlen=0.03)
    B.add(bat, 'rubber')
    B.add(box((bc[0], bc[1] + 0.064, bc[2]), (0.08, 0.01, 0.16), 0.003), 'scrap_red')
    for k in range(5): B.add(cyl((0, bc[1] + 0.071, bc[2] - 0.06 + k * 0.03), 0.008, 0.006, 'y', 10), 'rubber')
    for s, mat in ((1, 'scrap_red'), (-1, 'rubber')):
        tp = (s * 0.026, bc[1] + 0.074, bc[2] + 0.07)
        B.add(cyl(tp, 0.009, 0.018, 'y', 10), 'lead' if 'lead' in MATS else 'steel')
        B.add(box((tp[0], tp[1] + 0.008, tp[2]), (0.02, 0.012, 0.02), 0.002), 'steel')
        B.add(tube(smooth_path([(tp[0], tp[1] + 0.014, tp[2]), (s * 0.05, bc[1] + 0.09, bc[2] + 0.1), (s * 0.04, bore, zr0 + 0.05), (s * 0.02, bore, zr0 - 0.02)], 6), 0.0045, segs=8), mat)
    for s in (1, -1): B.add(box((s * 0.046, bc[1], bc[2]), (0.006, 0.13, 0.02), 0.002), 'scrap')      # staffa
    # cassa isolata per la sinistra, impugnatura, calcio
    gl = lay.gL if lay.gL is not None else np.array([0.0, bore - 0.06, -0.3])
    fz = -0.3
    fo = plank(B, [(fz - 0.09, bore - 0.02), (fz + 0.09, bore - 0.02), (fz + 0.08, bore - 0.056), (fz - 0.08, bore - 0.058)], -0.024, 0.024, rng, 'wood_dark', [])
    for z in np.linspace(fz - 0.07, fz + 0.07, 6): tape(B, z, bore - 0.04, 0.028, 0.014, 'rubber', 0.0, 1.3)
    scrap_grip(B, gz, ybot, 0.11, rng, 'wood_dark', 0.25, 0.038)
    trig_loop(B, gz, ybot)
    zb = float(lay.hi[2])
    st_ = [(zr1 - 0.01, bore + 0.03), (zb, bore + 0.02), (zb, bore - 0.12), (zb - 0.04, bore - 0.125), (zr1 + 0.06, bore - 0.06), (zr1 - 0.01, bore - 0.04)]
    plank(B, st_, -0.022, 0.022, rng, 'wood', [(bore - 0.05, zb - 0.06)], 0.001)
    B.add(box((0, bore - 0.05, zb + 0.008), (0.05, 0.15, 0.016), 0.006), 'rubber')
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.06, fz); B.muzzle = (0.0, bore, zm - 0.02)


# ==================================================================================================== del vecchio
def elder_rifle(B, lay, st, rng):
    """Fucile del Vecchio (Zhelvar). Il fucile lungo di un cacciatore che ha visto troppi inverni: canna lunga e
    sottile col mirino a lama e le fascette d'ottone, cassa intera di legno scuro piena di borchie d'ottone in
    file, il polso crepato legato col filo, guanciale di cuoio allacciato; cannocchiale lungo d'ottone a
    gradini sugli anelli, coi copri-lente di cuoio appesi ai lacci; caricatore dritto sotto; bipiede ripiegato
    lungo la canna; cinghia di cuoio, e dall'anello davanti pendono zanne e denti dei Vrepigh che ha ammazzato."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.71
    zr0, zr1 = -0.1, gz - 0.02
    # canna lunga e mirino
    bm = lathe([(zm, 0.0105), (zm + 0.3, 0.011), (zr0 - 0.02, 0.0135), (zr0 + 0.01, 0.016)], 'z', 16)
    bm = boolean_bm(bm, [cyl((0, 0, zm), 0.005, 0.05, 'z', 10)])
    chew(bm, rng, amp=0.0003, dents=3, dent_r=(0.01, 0.02), dent_d=(0.0005, 0.001), maxlen=None)
    B.add(translate(bm, (0, bore, 0)), 'blued')
    B.add(box((0, bore + 0.018, zm + 0.025), (0.003, 0.016, 0.012), 0.0006), 'steel')
    B.add(box((0, bore + 0.01, zm + 0.025), (0.012, 0.008, 0.02), 0.002), 'steel')
    # castello e otturatore
    rec = lathe([(zr0, 0.02), (zr1, 0.02)], 'z', 18)
    rec = boolean_bm(rec, [box((0.018, 0.006, (zr0 + zr1) / 2), (0.016, 0.012, 0.06), 0.002)])
    B.add(translate(rec, (0, bore, 0)), 'blued')
    B.add(tube([(0.016, bore + 0.006, zr1 - 0.02), (0.04, bore - 0.006, zr1 - 0.014), (0.046, bore - 0.02, zr1 - 0.006)], 0.0036, segs=8), 'steel')
    B.add(cyl((0.048, bore - 0.024, zr1 - 0.004), 0.008, 0.01, 'y', 12), 'brass')
    # caricatore dritto sotto
    mz = zr0 + 0.07
    mg = box((0, bore - 0.07, mz), (0.026, 0.11, 0.05), 0.003)
    chew(mg, rng, amp=0.0006, dents=3, dent_r=(0.01, 0.02), dent_d=(0.001, 0.002), maxlen=0.02)
    B.add(mg, 'blued')
    B.add(box((0, bore - 0.128, mz), (0.03, 0.008, 0.054), 0.002), 'brass')
    # cassa intera
    zb = float(lay.hi[2])
    st_ = [(zm + 0.26, bore - 0.012), (zr0, bore - 0.014), (zr1 + 0.01, bore - 0.016), (gz + 0.05, bore - 0.035), (zb, bore - 0.03),
           (zb, bore - 0.16), (zb - 0.03, bore - 0.165), (gz + 0.07, bore - 0.085), (gz + 0.025, bore - 0.13), (gz - 0.02, bore - 0.125),
           (gz - 0.03, bore - 0.05), (zr0 + 0.02, bore - 0.045), (zm + 0.3, bore - 0.03)]
    plank(B, st_, -0.021, 0.021, rng, 'wood_dark', [(bore - 0.09, zb - 0.1), (bore - 0.03, zm + 0.4)], 0.0008)
    B.add(box((0, bore - 0.097, zb + 0.004), (0.044, 0.136, 0.008), 0.003), 'brass')          # calciolo
    for s in (1, -1):   # borchie d'ottone in file sul calcio e sull'astina
        for i in range(4):
            for k in range(3):
                B.add(cyl((s * 0.022, bore - 0.06 - k * 0.025, zb - 0.05 - i * 0.03), 0.0035, 0.003, 'x', 8), 'brass')
        for i in range(6):
            B.add(cyl((s * 0.022, bore - 0.03, zm + 0.32 + i * 0.05), 0.003, 0.003, 'x', 8), 'brass')
    for z in (zm + 0.29, zr0 - 0.14):
        B.add(translate(ring(z, 0.026, 0.0, 0.012, 18, 0.0, 1.5), (0, bore - 0.014, 0)), 'brass')
    for z in np.linspace(gz + 0.03, gz + 0.07, 2): wrap(B, (0, bore - 0.062, z), 0.03, 0.01, 4, 0.0013, 'z')   # polso legato
    B.add(box((0.022, bore - 0.06, zb - 0.12), (0.006, 0.06, 0.12), 0.003), 'leather')           # guanciale
    for k in range(5): B.add(tube([(0.026, bore - 0.03, zb - 0.17 + k * 0.025), (0.026, bore - 0.09, zb - 0.16 + k * 0.025)], 0.0012, segs=4), 'leather')
    rebar(B, [(0, bore - 0.045, gz - 0.08), (0, bore - 0.07, gz - 0.075), (0, bore - 0.074, gz - 0.045), (0, bore - 0.055, gz - 0.02)], 0.0026, 'brass', ribs=False)
    B.add(box((0, bore - 0.056, gz - 0.055), (0.005, 0.022, 0.007), 0.001), 'steel')
    # cannocchiale d'ottone a gradini
    sy = bore + 0.045
    sc = lathe([(zr0 - 0.2, 0.0), (zr0 - 0.2, 0.019), (zr0 - 0.14, 0.019), (zr0 - 0.13, 0.013), (zr1 - 0.02, 0.013), (zr1 - 0.01, 0.016), (zr1 + 0.05, 0.016), (zr1 + 0.05, 0.0)], 'z', 18, (0, sy, 0))
    chew(sc, rng, amp=0.0004, dents=3, dent_r=(0.01, 0.02), dent_d=(0.0006, 0.0012), maxlen=None)
    B.add(sc, 'brass')
    B.add(cyl((0, sy, zr0 - 0.2), 0.016, 0.002, 'z', 16), 'glass')
    for z in (zr0 - 0.06, zr1 - 0.04):
        B.add(translate(ring(z, 0.017, 0.013, 0.01, 16), (0, sy, 0)), 'blued')
        B.add(box((0, (sy + bore) / 2, z), (0.008, sy - bore - 0.02, 0.01), 0.001), 'blued')
    for (z, dz) in ((zr0 - 0.2, -1), (zr1 + 0.05, 1)):   # copri-lente appesi
        B.add(tube([(0.01, sy - 0.01, z), (0.016, sy - 0.04, z + dz * 0.01), (0.014, sy - 0.06, z + dz * 0.02)], 0.0012, segs=4), 'leather')
        B.add(cyl((0.014, sy - 0.066, z + dz * 0.02), 0.016, 0.006, 'z', 14), 'leather')
    # bipiede ripiegato lungo la canna
    for s in (1, -1):
        rebar(B, [(s * 0.012, bore - 0.018, zm + 0.24), (s * 0.014, bore - 0.02, zm + 0.06)], 0.0035, 'blued', ribs=False)
        B.add(box((s * 0.014, bore - 0.02, zm + 0.055), (0.008, 0.006, 0.014), 0.001), 'blued')
    B.add(translate(ring(zm + 0.25, 0.016, 0.011, 0.014, 14), (0, bore, 0)), 'blued')
    # anello davanti: cinghia e trofei
    rz = zm + 0.3
    B.add(transform(ring(0, 0.012, 0.008, 0.004, 12), Matrix.Translation((0, bore - 0.04, rz)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'brass')
    strap(B, [(0, bore - 0.05, rz), (0, bore - 0.13, rz + 0.25), (0, bore - 0.16, zb - 0.35), (0, bore - 0.17, zb - 0.06)], 0.024, 0.003)
    B.add(tube(smooth_path([(0.004, bore - 0.05, rz), (0.012, bore - 0.08, rz - 0.01), (0.01, bore - 0.11, rz + 0.01)], 5), 0.0012, segs=4), 'leather')
    for k, (dx, dy, ang) in enumerate(((-0.006, -0.112, 0.2), (0.008, -0.118, -0.3), (0.0, -0.13, 0.05))):
        c = (dx, bore + dy, rz + 0.01 + k * 0.006)
        ax = np.array([0.0, -1.0, 0.15 * ang]); tooth(B, c, 0.04 + 0.012 * k, tuple(ax / np.linalg.norm(ax)), 'bone')
    rag(B, (0.0, bore - 0.1, rz + 0.03), (0.012, 0.03, 0.012), rng, 'cloth')
    gl = lay.gL
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.04, float(gl[2])); B.muzzle = (0.0, bore, zm)


# ==================================================================================================== mitragliatore pesante
def heavy_mg(B, lay, st, rng):
    """Mitragliatore Pesante (Tusker). La canna passa dentro un estintore rosso svuotato che fa da camicia d'acqua
    (tappo di riempimento sopra, rubinetto di scarico sotto, il tubo che torna a una tanica); in punta il
    rompifiamma a imbuto. Davanti al castello lo scudo: un cartello di stop ottagonale imbullonato, con la
    feritoia per mirare. Castello lungo di piastre col coperchio d'alimentazione a cerniera, maniglia di trasporto;
    a sinistra la cassetta delle munizioni col coperchio aperto e il nastro di cartucce che entra nel castello
    (si svuota sparando). Calcio di piastra montato sulla molla di un ammortizzatore d'auto."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.83
    zj0, zj1 = -0.68, -0.26       # camicia
    zr0, zr1 = -0.24, gz + 0.02   # castello
    ytop, ybot = bore + 0.05, bore - 0.06
    R = 0.055
    # canna, rompifiamma
    pipe(B, zj0 - 0.02, zr0 + 0.01, 0.016, bore, 'steel', 0.005, rng, 2)
    fh = lathe([(zm, 0.03), (zm + 0.02, 0.028), (zj0 - 0.1, 0.016)], 'z', 18, (0, bore, 0))
    fh = boolean_bm(fh, [lathe([(zm - 0.01, 0.026), (zj0 - 0.1, 0.01)], 'z', 18, (0, bore, 0))])
    chew(fh, rng, amp=0.0008, dents=3, maxlen=None)
    B.add(fh, 'chewed')
    pipe(B, zj0 - 0.1, zj0 + 0.01, 0.018, bore, 'blued', 0.006, rng, 1)
    # estintore-camicia
    ex = lathe([(zj0, 0.02), (zj0 + 0.01, R * 0.8), (zj0 + 0.04, R), (zj1 - 0.03, R), (zj1, R * 0.7), (zj1 + 0.01, 0.024)], 'z', 26, (0, bore, 0))
    chew(ex, rng, amp=0.0014, dents=7, dent_r=(0.02, 0.04), dent_d=(0.002, 0.005), maxlen=None)
    B.add(ex, 'scrap_red')
    B.add(translate(ring((zj0 + zj1) / 2 + 0.06, R + 0.002, R - 0.004, 0.09, 26), (0, bore, 0)), 'hazard')      # etichetta
    B.add(cyl((0, bore + R + 0.012, zj1 - 0.08), 0.014, 0.022, 'y', 12), 'brass')                                  # tappo
    B.add(cyl((0, bore + R + 0.026, zj1 - 0.08), 0.018, 0.008, 'y', 6), 'brass')
    B.add(cyl((0, bore - R - 0.01, zj0 + 0.08), 0.007, 0.02, 'y', 8), 'brass')                                       # scarico
    B.add(cyl((0.012, bore - R - 0.02, zj0 + 0.08), 0.004, 0.024, 'x', 6), 'scrap_red')
    B.add(tube(smooth_path([(0.03, bore + R * 0.6, zj1 - 0.04), (0.08, bore + 0.03, zj1 + 0.02), (0.085, bore - 0.04, zr0 + 0.06), (0.07, ybot - 0.04, zr0 + 0.1)], 7), 0.0055, segs=8), 'rubber')
    for z in (zj0 + 0.05, zj1 - 0.03): hose_clamp(B, z, R, 1.0, bore)
    # scudo: cartello di stop ottagonale con la feritoia
    sz = zr0 + 0.0
    oc = [(0.2 * math.cos(math.pi / 8 + k * math.pi / 4), 0.2 * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]
    sh = profile(jag([(x, y + bore + 0.03) for x, y in oc], rng, 0.03, 0.003), -0.003, 0.003, 0.002, 1, 40)
    transform(sh, Matrix.Rotation(math.pi / 2, 4, 'Y')); translate(sh, (0, 0, sz - 0.01))
    sh = boolean_bm(sh, [box((0, bore + 0.075, sz), (0.09, 0.014, 0.05)), cyl((0, bore, sz), 0.03, 0.05, 'z', 18)])
    chew(sh, rng, amp=0.0025, dents=8, dent_r=(0.03, 0.06), dent_d=(0.003, 0.008), maxlen=0.035)
    B.add(sh, 'scrap_red')
    so = profile([(x * 0.9, y * 0.9 + bore + 0.03) for x, y in oc], -0.0005, 0.0005, 0.0, 1)
    transform(so, Matrix.Rotation(math.pi / 2, 4, 'Y')); translate(so, (0, 0, sz - 0.014))
    si = profile([(x * 0.84, y * 0.84 + bore + 0.03) for x, y in oc], -0.01, 0.01, 0.0, 1)
    transform(si, Matrix.Rotation(math.pi / 2, 4, 'Y')); translate(si, (0, 0, sz - 0.014))
    so = boolean_bm(so, [si])
    B.add(so, 'paint_w')                                                                                              # bordo bianco
    for (x, y) in ((0.12, bore + 0.13), (-0.12, bore + 0.13), (0.12, bore - 0.07), (-0.12, bore - 0.07)):
        bolt(B, (x, y, sz - 0.01), 0.007, 0.03, 'z')
    for s in (1, -1): rebar(B, [(s * 0.1, bore - 0.06, sz), (s * 0.03, bore - 0.02, zr0 + 0.05)], 0.006, 'steel', ribs=False)
    # castello, coperchio, maniglia
    receiver_box(B, zr0, zr1, ybot, ytop, 0.07, rng, 'scrap', 2)
    cv = jag_plate([(zr0 + 0.02, ytop + 0.004), (zr0 + 0.2, ytop + 0.004), (zr0 + 0.2, ytop + 0.016), (zr0 + 0.04, ytop + 0.02)], -0.038, 0.038, rng, 0.014, 0.0015)
    B.add(cv, 'chewed')
    bolt(B, (0, ytop + 0.01, zr0 + 0.21), 0.006, 0.08, 'x')
    rebar(B, [(0, ytop + 0.016, zr0 + 0.25), (0, ytop + 0.08, zr0 + 0.27), (0, ytop + 0.08, zr1 - 0.12), (0, ytop + 0.016, zr1 - 0.1)], 0.008, 'steel', ribs=False)
    rag(B, (0, ytop + 0.08, (zr0 + zr1) / 2 + 0.06), (0.026, 0.026, 0.08), rng)
    # cassetta delle munizioni a sinistra, coperchio aperto, nastro che entra (parte munizioni)
    ac = np.array([-0.105, bore - 0.04, zr0 + 0.13])
    W_, H_, D_ = 0.07, 0.12, 0.2
    can = box(tuple(ac), (W_, H_, D_), 0.004)
    can = boolean_bm(can, [box(tuple(ac + np.array([0, 0.01, 0])), (W_ - 0.006, H_, D_ - 0.006))])
    chew(can, rng, amp=0.001, dents=5, dent_r=(0.02, 0.04), dent_d=(0.002, 0.004), maxlen=0.03)
    B.add(can, 'scrap')
    lid = box((0, 0, 0), (W_ + 0.004, 0.006, D_ + 0.004), 0.002)
    B.add(transform(lid, Matrix.Translation(tuple(ac + np.array([-W_ / 2, H_ / 2, 0]))) @ Matrix.Rotation(-1.9, 4, 'Z') @ Matrix.Translation((W_ / 2, 0, 0))), 'scrap')
    rebar(B, [tuple(ac + np.array([0.03, -0.02, -0.06])), (-0.036, bore - 0.03, zr0 + 0.07)], 0.006, 'steel', ribs=False)
    rebar(B, [tuple(ac + np.array([0.03, -0.02, 0.06])), (-0.036, bore - 0.03, zr0 + 0.19)], 0.006, 'steel', ribs=False)
    B.ammo = True
    top = ac[1] + H_ / 2 - 0.012
    for i in range(3):          # file di cartucce nella cassetta
        for k in range(9):
            cartridge(B, (ac[0] - 0.02 + i * 0.02, top - 0.03, ac[2] - 0.08 + k * 0.02), (0, 1, 0), 0.05, 0.0055)
    belt = smooth_path([(ac[0] + 0.01, top + 0.02, ac[2]), (ac[0] + 0.02, top + 0.07, ac[2]), (-0.06, bore + 0.05, zr0 + 0.13), (-0.036, bore + 0.01, zr0 + 0.13)], 14)
    for p in belt[1:-1]:
        cartridge(B, (p[0], p[1], p[2] - 0.025), (0, 0, 1), 0.05, 0.0055)
        B.add(box((p[0], p[1], p[2]), (0.012, 0.008, 0.01), 0.001), 'steel')
    B.ammo = False
    B.ammo_hide_empty = True; B.ammo_travel = 0.0
    # presa anteriore, impugnatura, calcio sulla molla d'ammortizzatore
    gl = lay.gL
    fz = float(gl[2]) - 0.03
    B.add(translate(ring(fz, 0.024, 0.016, 0.04, 18), (0, bore, 0)), 'steel')
    plank(B, [(fz - 0.022, bore - 0.02), (fz + 0.022, bore - 0.02), (fz + 0.028, bore - 0.13), (fz - 0.018, bore - 0.135)], -0.018, 0.018, rng)
    scrap_grip(B, gz, ybot, 0.12, rng, 'wood_dark', 0.25, 0.042)
    trig_loop(B, gz, ybot)
    zb = float(lay.hi[2])
    B.add(cyl((0, bore - 0.01, (zr1 + zb) / 2), 0.012, zb - zr1 - 0.02, 'z', 12), 'steel')     # stelo
    B.add(helix((0, bore - 0.01, (zr1 + zb) / 2), 0.026, 0.018, zb - zr1 - 0.06, 0.0045, 'z'), 'scrap_red')
    for z in (zr1 + 0.01, zb - 0.03): B.add(cyl((0, bore - 0.01, z), 0.032, 0.008, 'z', 16), 'steel')
    bp = jag_plate([(zb - 0.025, bore + 0.05), (zb, bore + 0.045), (zb + 0.002, bore - 0.12), (zb - 0.022, bore - 0.115)], -0.03, 0.03, rng, 0.014, 0.002, 0.002)
    B.add(bp, 'scrap')
    rebar(B, [(0, bore - 0.04, zr1 + 0.01), (0, bore - 0.1, zb - 0.025)], 0.006, 'steel', ribs=False)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.09, fz); B.muzzle = (0.0, bore, zm)


REDO = {
    'raider_burst_rifle':     (heavy_burst, 'Fucile a Raffica Pesante'),
    'raider_discharge_rifle': (spark_rifle, 'Fucile a Scarica'),
    'zhelvar_rifle':          (elder_rifle, 'Fucile del Vecchio'),
    'tusker_heavy_crude_gun': (heavy_mg, 'Mitragliatore Pesante'),
}
