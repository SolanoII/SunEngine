# Armi dei Vrepigh, seconda infornata: idee nuove, stesso ferro rimasticato di arch_vrep.
# Non ancora associate a unita': si forgiano in anteprima con preview_vrep2.py.
#
# Spazio dell'arma come i modelli a blocchi: canna verso -z, alto +y, metri.
import math
import numpy as np
import bmesh
from mathutils import Matrix, Vector
from kit import *
from arch3 import ring, hose_clamp, smooth_path
from arch_vrep import (chew, jag, jag_plate, bites, weld, nut, bolt, pipe, rebar, wrap, rag, tape, plank, tooth,
                       receiver_box, pipe_barrel, scrap_grip, scrap_mag, bent_stock, _handle, _common_gun, crude_rifle)


# ==================================================================================================== pezzi nuovi
def chain(B, pts, link=0.016, wire=0.0035, mat='steel'):
    """catena: maglie ovali alternate di 90 gradi lungo una polilinea"""
    P_ = [np.array(p, float) for p in (smooth_path(pts, 6) if len(pts) > 2 else pts)]
    lens = [np.linalg.norm(b - a) for a, b in zip(P_[:-1], P_[1:])]
    tot = sum(lens); step = link * 1.25
    k = max(1, int(tot / step)); acc = 0.0; seg = 0
    for j in range(k):
        s = (j + 0.5) * tot / k
        while seg < len(lens) - 1 and s > acc + lens[seg]: acc += lens[seg]; seg += 1
        u = (s - acc) / max(lens[seg], 1e-9)
        p = P_[seg] + (P_[seg + 1] - P_[seg]) * u
        d = P_[seg + 1] - P_[seg]; d /= np.linalg.norm(d) + 1e-9
        a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
        n = np.cross(d, a); n /= np.linalg.norm(n)
        if j % 2: n = np.cross(d, n)
        X = np.cross(d, n)
        M = Matrix(((X[0], d[0], n[0], p[0]), (X[1], d[1], n[1], p[1]), (X[2], d[2], n[2], p[2]), (0, 0, 0, 1)))
        lk = ring(0, link * 0.5, link * 0.5 - wire, wire, 10, 0.0, 1.7)
        B.add(transform(lk, M), mat)


def gear(c, r, th, teeth, axis='x', rng=None, hole=0.0):
    """ingranaggio a denti dritti (asse x di default)"""
    g = cyl((0, 0, 0), r * 0.86, th, 'z', max(teeth * 2, 16), 0.001)
    T = [transform(box((0, 0, 0), (r * 0.16, r * 0.22, th)), Matrix.Rotation(2 * math.pi * i / teeth, 4, 'Z') @ Matrix.Translation((0, r * 0.9, 0)))
         for i in range(teeth)]
    g = merge([g] + T)
    if hole: g = boolean_bm(g, [cyl((0, 0, 0), hole, th * 3, 'z', 14)])
    M = {'z': Matrix.Identity(4), 'x': Matrix.Rotation(math.pi / 2, 4, 'Y'), 'y': Matrix.Rotation(math.pi / 2, 4, 'X')}[axis]
    g = transform(g, Matrix.Translation(Vector(c)) @ M)
    if rng is not None: chew(g, rng, amp=0.0005, dents=2, dent_r=(r * 0.2, r * 0.4), dent_d=(0.001, 0.002), maxlen=None)
    return g


def trig_loop(B, gz, ybot):
    """ponticello di tondino e grilletto di lamiera"""
    rebar(B, [(0, ybot - 0.001, gz - 0.08), (0, ybot - 0.032, gz - 0.076), (0, ybot - 0.038, gz - 0.045), (0, ybot - 0.001, gz - 0.02)], 0.003, 'scrap', ribs=False)
    B.add(box((0, ybot - 0.012, gz - 0.05), (0.005, 0.022, 0.007), 0.001), 'bare')


def tank(B, c, r, L, rng, axis='z', mat='scrap_red', gauge=True):
    """bombola: cilindro a calotte, ammaccato, con manometro e rubinetto"""
    ax = {'x': 0, 'y': 1, 'z': 2}[axis]
    prof = [(-L / 2, 0.0), (-L / 2 + r * 0.15, r * 0.7), (-L / 2 + r * 0.5, r), (L / 2 - r * 0.5, r), (L / 2 - r * 0.15, r * 0.7), (L / 2, 0.0)]
    t = lathe(prof, axis, 20, c)
    chew(t, rng, amp=0.0008, dents=4, dent_r=(r * 0.5, r * 1.1), dent_d=(r * 0.04, r * 0.09), maxlen=None)
    B.add(t, mat)
    if gauge:
        e = np.zeros(3); e[ax] = L / 2 + 0.006
        cc = np.array(c, float) + e
        B.add(cyl(tuple(cc), r * 0.25, 0.014, axis, 10), 'brass')
        B.add(cyl(tuple(cc + np.array([0, r * 0.45, 0])), r * 0.35, 0.01, 'z', 16), 'steel')
        B.add(cyl(tuple(cc + np.array([0, r * 0.45, -0.006])), r * 0.28, 0.003, 'z', 16), 'ceramic')


# ==================================================================================================== a distanza
def nail(B, c, yaw, rng, L=0.05):
    """chiodo da carpentiere coricato: gambo e capocchia"""
    c = np.array(c, float); d = np.array([math.sin(yaw), rng.uniform(-0.15, 0.15), math.cos(yaw)]); d /= np.linalg.norm(d)
    a, b = c - d * L / 2, c + d * L / 2
    B.add(tube([tuple(a), tuple(b + d * 0.004)], 0.0017, 0.0006, segs=5), 'bare')
    hd = cyl((0, 0, 0), 0.0042, 0.0016, 'z', 8)
    M = Matrix.Translation(Vector(a)) @ Vector((0, 0, 1)).rotation_difference(Vector(d)).to_matrix().to_4x4()
    B.add(transform(hd, M), 'bare')


def nail_gun(B, lay, st, rng):
    """Chiodatrice a Bombola (Pighcib): castello corto, bocca quadra di tubo rettangolare schiacciato, scatola di
    latta coi chiodi alla rinfusa saldata a sinistra (si svuota sparando) con lo scivolo che li porta dentro,
    bombola rossa sotto la canna col manometro e la presa davanti, ansa di tondino da appoggiare al braccio."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.42
    zr0, zr1 = -0.08, gz + 0.01
    ytop, ybot = bore + 0.03, bore - 0.045
    receiver_box(B, zr0, zr1, ybot, ytop, 0.05, rng, 'scrap', 1)
    # bocca quadra (piu' larga di un centimetro): tubo rettangolare schiacciato a martellate
    nz = box((0, bore, (zm + zr0) / 2), (0.044, 0.036, zr0 - zm), 0.002)
    nz = boolean_bm(nz, [box((0, bore, zm), (0.034, 0.022, 0.05))])
    chew(nz, rng, amp=0.0008, dents=5, dent_r=(0.008, 0.016), dent_d=(0.0015, 0.003), maxlen=0.02)
    B.add(nz, 'chewed')
    nose = box((0, bore, zm + 0.008), (0.056, 0.048, 0.016), 0.002)
    B.add(boolean_bm(nose, [box((0, bore, zm), (0.034, 0.022, 0.05))]), 'steel')    # naso di battuta
    for s in (1, -1): weld(B, [(s * 0.025, bore + 0.018, zm + 0.016), (s * 0.025, bore - 0.018, zm + 0.016)], 0.0026, rng)
    # scatola dei chiodi: latta aperta saldata sul fianco sinistro
    bx, by, bz = -0.058, bore + 0.005, zr0 + 0.075
    W, H, D = 0.056, 0.075, 0.11
    tin = box((bx, by, bz), (W, H, D), 0.003)
    tin = boolean_bm(tin, [box((bx, by + 0.008, bz), (W - 0.006, H, D - 0.006))])
    chew(tin, rng, amp=0.001, dents=6, dent_r=(0.012, 0.022), dent_d=(0.0015, 0.004), maxlen=0.02)
    B.add(tin, 'scrap_red')
    for z in (bz - D / 2 + 0.012, bz + D / 2 - 0.012):
        weld(B, [(-0.027, by - 0.02, z), (-0.027, by + 0.02, z)], 0.003, rng)
    B.add(box((bx, by - H / 2 - 0.004, bz), (W + 0.006, 0.006, D + 0.006), 0.002), 'steel')     # fondo rinforzato
    # scivolo: lamiera piegata dalla scatola al castello
    ch = jag_plate([(bz - 0.03, by - 0.006), (bz + 0.03, by - 0.006), (bz + 0.03, by - 0.03), (bz - 0.03, by - 0.03)], -0.03, -0.024, rng, 0.012, 0.0015)
    B.add(ch, 'scrap')
    # chiodi alla rinfusa (parte munizioni: scende nella scatola e sparisce quando e' vuota)
    B.ammo = True
    top = by + H / 2 - 0.012
    for k in range(26):
        layer = k // 9
        c = (bx + rng.uniform(-W / 2 + 0.012, W / 2 - 0.012), top - layer * 0.006 + rng.uniform(-0.002, 0.002), bz + rng.uniform(-D / 2 + 0.03, D / 2 - 0.03))
        nail(B, c, rng.uniform(0, math.pi), rng)
    B.ammo = False
    B.ammo_travel = H - 0.03; B.ammo_axis = (0.0, -1.0, 0.0); B.ammo_hide_empty = True
    # bombola sotto la canna, legata col filo, e la presa davanti
    tank(B, (0, bore - 0.06, zm + 0.17), 0.03, 0.22, rng, 'z', 'scrap_red')
    for z in (zm + 0.1, zm + 0.24): wrap(B, (0, bore - 0.045, z), 0.045, 0.01, 4, 0.0016, 'z')
    B.add(tube(smooth_path([(0.012, bore - 0.06, zm + 0.29), (0.04, bore - 0.07, zr0 + 0.04), (0.03, ybot - 0.01, gz - 0.06), (0.026, bore - 0.01, zr0 + 0.06)], 6), 0.005, segs=8), 'rubber')
    fz = zm + 0.2
    plank(B, [(fz - 0.02, bore - 0.088), (fz + 0.022, bore - 0.088), (fz + 0.03, bore - 0.18), (fz - 0.014, bore - 0.185)], -0.016, 0.016, rng)
    B.add(box((0, bore - 0.09, fz), (0.04, 0.012, 0.06), 0.002), 'scrap')
    scrap_grip(B, gz, ybot, 0.1, rng, 'wood_dark', 0.25, 0.034)
    trig_loop(B, gz, ybot)
    rebar(B, [(0, ytop - 0.01, zr1), (0, ytop + 0.0, zr1 + 0.12), (0, ybot - 0.02, zr1 + 0.15), (0, ybot - 0.01, zr1 + 0.03)], 0.006)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.13, fz + 0.005); B.muzzle = (0.0, bore, zm)


def scrap_hopper(B, lay, st, rng):
    """Spara-rottami (Gunner): canna larga di tubo, tramoggia di latta sopra il castello piena di bulloni e vetri
    (scende sparando), manovella di tondino a SINISTRA con la maniglia orizzontale: la mano sinistra la tiene,
    calcio piegato."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.6
    zr0, zr1 = -0.14, gz - 0.01
    ytop, ybot = bore + 0.04, bore - 0.05
    receiver_box(B, zr0, zr1, ybot, ytop, 0.062, rng, 'scrap', 2)
    pipe(B, zm, zr0 + 0.01, 0.024, bore, 'scrap', 0.005, rng, 4)
    for z in (zm + 0.04, zm + 0.2, zr0 - 0.06): hose_clamp(B, z, 0.024, 1.2)
    lip = lathe([(zm - 0.004, 0.03), (zm + 0.02, 0.028)], 'z', 18, (0, bore, 0))
    B.add(boolean_bm(lip, [cyl((0, bore, zm), 0.02, 0.06, 'z', 18)]), 'steel')
    # tramoggia: imbuto di latta, bordo morsicato
    zc = (zr0 + zr1) / 2 - 0.02
    fun = lathe([(ytop - 0.002, 0.018), (ytop + 0.04, 0.03), (ytop + 0.1, 0.06), (ytop + 0.11, 0.062)], 'y', 18, (0, 0, zc))
    fun = boolean_bm(fun, [lathe([(ytop + 0.006, 0.012), (ytop + 0.04, 0.026), (ytop + 0.1, 0.056), (ytop + 0.13, 0.058)], 'y', 18, (0, 0, zc))])
    chew(fun, rng, amp=0.0015, dents=6, dent_r=(0.015, 0.03), dent_d=(0.002, 0.005), maxlen=0.02)
    B.add(fun, 'chewed')
    weld(B, [(0.02 * math.cos(a), ytop + 0.002, zc + 0.02 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)
    # carico (parte munizioni): dadi, bulloni, cocci; scende nell'imbuto e sparisce a vuoto
    B.ammo = True
    for k in range(14):
        a = rng.uniform(0, 2 * math.pi); rr = rng.uniform(0, 0.03)
        p = (rr * math.cos(a), ytop + 0.088 + rng.uniform(-0.006, 0.012), zc + rr * math.sin(a))
        if k % 3 == 0: B.add(nut(p, rng.uniform(0.008, 0.011), 0.008, ('x', 'y', 'z')[k % 3]), 'steel')
        elif k % 3 == 1: bolt(B, p, rng.uniform(0.005, 0.006), rng.uniform(0.018, 0.028), ('x', 'z')[k % 2], 'steel')
        else: B.add(transform(box((0, 0, 0), (rng.uniform(0.01, 0.018), 0.003, rng.uniform(0.012, 0.02))), Matrix.Translation(p) @ Matrix.Rotation(rng.uniform(-1, 1), 4, 'X')), 'glass')
    B.ammo = False
    B.ammo_travel = 0.03; B.ammo_axis = (0.0, -1.0, 0.0); B.ammo_hide_empty = True
    # manovella a sinistra: perno, braccio, maniglia orizzontale per la mano sinistra
    cz = zr0 + 0.07
    B.add(cyl((-0.04, bore, cz), 0.016, 0.014, 'x', 14), 'steel')
    B.add(gear((-0.034, bore, cz), 0.022, 0.006, 12, 'x', rng), 'chewed')
    rebar(B, [(-0.048, bore, cz), (-0.05, bore - 0.05, cz + 0.02), (-0.06, bore - 0.055, cz + 0.02)], 0.0045, 'scrap', ribs=False)
    hx = -0.098
    B.add(cyl((hx, bore - 0.055, cz + 0.02), 0.012, 0.075, 'x', 12), 'wood_dark')
    B.add(nut((hx - 0.04, bore - 0.055, cz + 0.02), 0.012, 0.008, 'x'), 'steel')
    scrap_grip(B, gz, ybot, 0.11, rng, 'wood_dark', 0.26, 0.036)
    trig_loop(B, gz, ybot)
    bent_stock(B, zr1 - 0.01, float(lay.hi[2]), bore + 0.03, bore - 0.12, rng)
    B.grip_r = (0.0, gy, gz); B.grip_l = (hx, bore - 0.055, cz + 0.02); B.muzzle = (0.0, bore, zm)


def harpoon_gun(B, lay, st, rng):
    """Arpione (Raider): cannoncino da baleniera di tubo grosso, l'arpione vero in canna (asta di ferro da
    due centimetri, punta larga a due alette, uncini a scatto, occhiello con la cima) che sporge davanti;
    la cima scende al tamburo sotto la canna, avvolto a mano, con la manovella per riavvolgere; bombola
    dell'aria sul fianco, calcio di piastra, presa anteriore d'asse."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.52
    zr0, zr1 = -0.12, gz + 0.01
    ytop, ybot = bore + 0.05, bore - 0.055
    R = 0.032
    receiver_box(B, zr0, zr1, ybot, ytop, 0.07, rng, 'scrap', 1)
    # canna grossa: tubo d'acciaio con due fasce e il manicotto in bocca
    pipe(B, zm, zr0 + 0.01, R, bore, 'steel', 0.01, rng, 4)
    for z in (zm + 0.1, zr0 - 0.08): B.add(translate(ring(z, R + 0.006, R, 0.022, 22), (0, bore, 0)), 'scrap')
    B.add(translate(ring(zm + 0.012, R + 0.01, R - 0.006, 0.026, 22), (0, bore, 0)), 'chewed')
    for t in np.linspace(0, 2 * math.pi, 6, endpoint=False):
        B.add(rivet((( R + 0.006) * math.cos(t), bore + (R + 0.006) * math.sin(t), zm + 0.1), 0.0032, (math.cos(t), math.sin(t), 0)), 'steel')
    # bombola dell'aria sul fianco destro, tubo alla culatta
    tank(B, (0.058, bore - 0.01, zr0 - 0.12), 0.026, 0.26, rng, 'z', 'scrap_red')
    for z in (zr0 - 0.2, zr0 - 0.05): B.add(box((0.038, bore - 0.01, z), (0.02, 0.016, 0.014), 0.002), 'steel')
    B.add(tube(smooth_path([(0.058, bore - 0.01, zr0 + 0.016), (0.06, bore, zr0 + 0.05), (0.036, bore + 0.01, zr0 + 0.07)], 5), 0.005, segs=8), 'rubber')
    # tamburo della cima sotto la canna, con la manovella a destra
    dz = zr0 - 0.12; dy = bore - R - 0.06
    for s in (1, -1): B.add(cyl((s * 0.042, dy, dz), 0.05, 0.006, 'x', 22, 0.001), 'scrap')
    B.add(cyl((0, dy, dz), 0.022, 0.08, 'x', 16), 'steel')
    for k in range(5):   # cima avvolta: spire che si accavallano
        B.add(helix((0, dy, dz), 0.026 + k * 0.0045, 0.0085, 0.076, 0.0042, 'x'), 'cloth')
    for s in (1, -1): rebar(B, [(s * 0.042, dy + 0.04, dz), (s * 0.03, bore - R, dz + 0.03)], 0.005, 'scrap', ribs=False)
    rebar(B, [(0.045, dy, dz), (0.06, dy - 0.04, dz + 0.01), (0.08, dy - 0.045, dz + 0.01)], 0.0045, 'scrap', ribs=False)
    B.add(cyl((0.094, dy - 0.045, dz + 0.01), 0.009, 0.03, 'x', 10), 'wood_dark')
    # l'arpione (parte munizioni: sparisce quando e' sparato, torna con la ricarica)
    B.ammo = True
    tip = zm - 0.42
    rebar(B, [(0, bore, zr0 - 0.02), (0, bore, tip + 0.1)], 0.011, 'chewed', ribs=False)
    hd = jag_plate([(tip + 0.12, bore + 0.012), (tip + 0.16, bore + 0.05), (tip + 0.14, bore + 0.052), (tip, bore), (tip + 0.14, bore - 0.052),
                    (tip + 0.16, bore - 0.05), (tip + 0.12, bore - 0.012)], -0.006, 0.006, rng, 0.012, 0.0012, 0.0008)
    for v in hd.verts:   # filo affilato: sottile ai bordi
        e = min(1.0, abs(v.co.y - bore) / 0.05)
        v.co.x *= 1.0 - 0.8 * e
    chew(hd, rng, amp=0.0006, dents=3, dent_r=(0.008, 0.014), dent_d=(0.0008, 0.0016), maxlen=0.014)
    B.add(hd, 'steel')
    B.add(cyl((0, bore, tip + 0.13), 0.016, 0.03, 'z', 12), 'steel')                # gola della punta
    for a in (0.0, math.pi):   # uncini a scatto ripiegati lungo l'asta
        d = np.array([math.cos(a + math.pi / 2), math.sin(a + math.pi / 2), 0])
        b0 = np.array([0, bore, tip + 0.2]) + d * 0.012
        B.add(wedge(tuple(b0), (0.008, 0.016), tuple(b0 + d * 0.026 + np.array([0, 0, 0.09])), tuple(d)), 'chewed')
        bolt(B, tuple(b0), 0.004, 0.03, 'x' if abs(d[0]) < 0.5 else 'y')
    eye_z = zm - 0.05
    B.add(transform(ring(0, 0.017, 0.01, 0.006, 14), Matrix.Translation((0, bore - 0.018, eye_z)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'steel')
    weld(B, [(0.006, bore - 0.01, eye_z - 0.01), (0.006, bore - 0.01, eye_z + 0.01)], 0.003, rng)
    B.add(tube(smooth_path([(0, bore - 0.034, eye_z), (0.01, bore - R - 0.03, zm + 0.12), (0.012, dy + 0.045, dz - 0.04), (0.0, dy + 0.04, dz - 0.01)], 7), 0.004, segs=6), 'cloth')
    B.ammo = False
    B.ammo_travel = 0.0; B.ammo_hide_empty = True
    # presa anteriore d'asse, impugnatura, ponticello, calcio
    gl = lay.gL
    fz = float(gl[2]) - 0.02
    plank(B, [(fz - 0.024, bore - R + 0.004), (fz + 0.024, bore - R + 0.004), (fz + 0.03, bore - R - 0.1), (fz - 0.018, bore - R - 0.105)], -0.017, 0.017, rng)
    B.add(translate(ring(fz, R + 0.007, R, 0.05, 22), (0, bore, 0)), 'scrap')
    scrap_grip(B, gz, ybot, 0.115, rng, 'wood_dark', 0.25, 0.038)
    trig_loop(B, gz, ybot)
    bent_stock(B, zr1 - 0.01, float(lay.hi[2]), bore + 0.03, bore - 0.13, rng)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - R - 0.06, fz + 0.004); B.muzzle = (0.0, bore, zm)


def grater_barrel(B, zm, z1, y, rng, Ri=0.016, Ro=0.027, mat='scrap'):
    """canna da grattugia: anima di tubo e camicia di latta bucherellata a file, ogni buco col dentino rialzato"""
    pipe(B, zm, z1, Ri, y, 'steel', 0.005, rng, 2)
    z0s, z1s = zm + 0.03, z1 - 0.02
    sh = lathe([(z0s, Ro), (z1s, Ro)], 'z', 24)
    sh = boolean_bm(sh, [cyl((0, 0, (z0s + z1s) / 2), Ro - 0.0025, z1s - z0s + 0.02, 'z', 24)])
    holes, teeth = [], []
    rows = int((z1s - z0s - 0.04) / 0.026)
    for i in range(rows):
        z = z0s + 0.02 + i * 0.026
        off = 0.5 if i % 2 else 0.0
        for k in range(8):
            a = 2 * math.pi * (k + off) / 8
            h = transform(cyl((0, 0, 0), 0.0042, 0.02, 'x', 8), Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((Ro, 0, 0)))
            holes.append(translate(h, (0, 0, z)))
            t = transform(box((0, 0, 0), (0.0016, 0.0085, 0.006)), Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((Ro + 0.0012, 0, 0)) @ Matrix.Rotation(-0.6, 4, 'Y'))
            teeth.append(translate(t, (0, 0, z - 0.0045)))
    sh = boolean_bm(sh, holes)
    chew(sh, rng, amp=0.0006, dents=4, dent_r=(0.01, 0.02), dent_d=(0.001, 0.0025), maxlen=None)
    B.add(translate(sh, (0, y, 0)), mat)
    B.add(translate(merge(teeth), (0, y, 0)), mat)
    for z in (z0s + 0.006, z1s - 0.006): B.add(translate(ring(z, Ro + 0.003, Ri, 0.012, 20), (0, y, 0)), 'steel')
    B.add(nut((0, y, zm - 0.006), Ro * 1.1, 0.016, 'z'), 'steel')


def twin_muzzle(B, lay, st, rng):
    """Due Musi (Tusker): due canne uguali e grosse una sopra l'altra, ognuna nella sua camicia da grattugia,
    saldate fra loro; culatta a bascula col bullone di cerniera, due cani, calcio di piastra."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.6
    zr0, zr1 = -0.1, gz + 0.0
    up = 0.058                               # canna di sopra
    ytop, ybot = bore + up + 0.034, bore - 0.045
    receiver_box(B, zr0, zr1, ybot, ytop, 0.064, rng, 'scrap', 1)
    for y in (bore, bore + up): grater_barrel(B, zm, zr0 + 0.01, y, rng)
    for z in np.linspace(zm + 0.08, zr0 - 0.04, 6):          # saldature fra le due camicie
        for s_ in (1, -1):
            weld(B, [(s_ * 0.012, bore + up / 2, z - 0.01), (s_ * 0.012, bore + up / 2, z + 0.01)], 0.006, rng)
    for z in (zm + 0.06, zr0 - 0.05):                         # fascia che le stringe insieme
        fb = cyl((0, bore + up / 2, z), 1.0, 0.016, 'z', 4)
        fb = box((0, bore + up / 2, z), (0.064, up + 0.064, 0.016), 0.006)
        fb = boolean_bm(fb, [cyl((0, bore, z), 0.027, 0.03, 'z', 20), cyl((0, bore + up, z), 0.027, 0.03, 'z', 20)])
        B.add(fb, 'chewed')
    bolt(B, (0, ybot + 0.012, zr0 + 0.008), 0.011, 0.075, 'x')                      # cerniera
    for s in (1, -1):   # due cani di lamiera
        B.add(tube([(s * 0.014, ytop, zr1 - 0.03), (s * 0.016, ytop + 0.026, zr1 - 0.01), (s * 0.014, ytop + 0.022, zr1 + 0.012)], 0.0045, segs=8), 'bare')
    scrap_grip(B, gz, ybot, 0.11, rng, 'wood_dark', 0.25, 0.038)
    trig_loop(B, gz, ybot)
    B.add(box((0, ybot - 0.012, gz - 0.034), (0.005, 0.022, 0.007), 0.001), 'bare')
    bent_stock(B, zr1 - 0.01, float(lay.hi[2]), bore + 0.03, bore - 0.12, rng)
    gl = lay.gL
    fz = float(gl[2])
    plank(B, [(fz - 0.08, bore - 0.026), (fz + 0.08, bore - 0.026), (fz + 0.07, bore - 0.058), (fz - 0.07, bore - 0.06)], -0.028, 0.028, rng, 'wood_dark', [(bore - 0.042, fz)])
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.05, fz); B.muzzle = (0.0, bore, zm - 0.014)


def hand_mortar(B, lay, st, rng):
    """Mortaio a Mano (Zhelvar): lanciagranate a pietra focaia rifatto coi rottami. Cassa d'asse intera col
    calcio curvo, canna corta di tubo, bicchiere largo di un barattolo martellato e cerchiato in punta (la
    granata-barattolo con la miccia ci sta dentro), piastra dell'acciarino a destra col cane a collo d'oca,
    martellina e pietra, anello sotto, calciolo di lamiera."""
    bore, gz, gy = _common_gun(B, lay)
    zc0, zc1 = -0.5, -0.36                  # bicchiere
    zb0 = -0.06                             # culatta
    R = 0.056
    # canna e bicchiere
    pipe(B, zc1 - 0.01, zb0, 0.02, bore, 'scrap', 0.005, rng, 3)
    cup = lathe([(zc0, R + 0.006), (zc0 + 0.012, R + 0.006), (zc0 + 0.014, R), (zc1 - 0.03, R - 0.004), (zc1 - 0.01, R * 0.62), (zc1 + 0.01, 0.024)], 'z', 26)
    cup = boolean_bm(cup, [lathe([(zc0 - 0.01, R - 0.004), (zc1 - 0.035, R - 0.008), (zc1 - 0.018, R * 0.5)], 'z', 26)])
    chew(cup, rng, amp=0.0012, dents=7, dent_r=(0.015, 0.03), dent_d=(0.002, 0.005), maxlen=None)
    B.add(translate(cup, (0, bore, 0)), 'chewed')
    for z in (zc0 + 0.03, zc0 + 0.075, zc1 - 0.012):
        B.add(translate(ring(z, R + 0.004 - (0.0 if z < zc1 - 0.02 else 0.016), R - 0.006, 0.012, 26), (0, bore, 0)), 'steel')
    weld(B, [(0.022 * math.cos(a), bore + 0.022 * math.sin(a), zc1 + 0.008) for a in np.linspace(0, 2 * math.pi, 12)], 0.0032, rng)
    # granata-barattolo nel bicchiere (parte munizioni: sparisce sparata)
    B.ammo = True
    B.add(cyl((0, bore, zc0 + 0.03), R - 0.01, 0.075, 'z', 20, 0.003), 'scrap_red')
    B.add(cyl((0, bore, zc0 - 0.008), R - 0.014, 0.006, 'z', 20), 'steel')
    B.add(tube(smooth_path([(0, bore + 0.01, zc0 - 0.01), (0.012, bore + 0.03, zc0 - 0.04), (0.03, bore + 0.026, zc0 - 0.06)], 5), 0.0024, segs=5), 'cloth')
    B.ammo = False
    B.ammo_travel = 0.0; B.ammo_hide_empty = True
    # cassa d'asse intera: sotto la canna fino al bicchiere, impugnatura, calcio curvo
    zb = float(lay.hi[2])
    stock = [(zc1 + 0.02, bore - 0.014), (zb0 + 0.02, bore - 0.018), (gz - 0.02, bore - 0.016), (gz + 0.06, bore - 0.04), (zb - 0.02, bore - 0.03),
             (zb, bore - 0.035), (zb + 0.005, bore - 0.15), (zb - 0.03, bore - 0.155), (gz + 0.08, bore - 0.08), (gz + 0.03, bore - 0.105),
             (gz - 0.02, bore - 0.1), (gz - 0.035, bore - 0.05), (zc1 + 0.03, bore - 0.04)]
    plank(B, stock, -0.021, 0.021, rng, 'wood', [(bore - 0.03, zc1 + 0.06), (bore - 0.03, zb0 - 0.04), (bore - 0.1, zb - 0.06)], 0.001)
    for z in (zc1 + 0.07, zb0 - 0.1): B.add(translate(ring(z, 0.026, 0.0, 0.014, 18, 0.0, 1.5), (0, bore - 0.012, 0)), 'steel')   # fascette
    bp = jag_plate([(zb - 0.012, bore - 0.028), (zb + 0.01, bore - 0.03), (zb + 0.012, bore - 0.155), (zb - 0.01, bore - 0.16)], -0.024, 0.024, rng, 0.014, 0.002, 0.002)
    B.add(bp, 'scrap')
    # culatta: tappo a vite e codetta
    B.add(cyl((0, bore, zb0 + 0.012), 0.024, 0.024, 'z', 6, 0.002), 'steel')
    B.add(box((0, bore + 0.006, zb0 + 0.06), (0.012, 0.008, 0.08), 0.002), 'steel')
    # acciarino a destra: piastra, cane a collo d'oca con la pietra, martellina e molla
    lx = 0.023
    lp = jag_plate([(zb0 - 0.02, bore + 0.012), (gz - 0.03, bore + 0.006), (gz - 0.02, bore - 0.02), (zb0 - 0.01, bore - 0.026)], lx - 0.002, lx + 0.002, rng, 0.01, 0.001, 0.001)
    B.add(lp, 'steel')
    for z in (zb0 + 0.01, gz - 0.05): B.add(cyl((lx + 0.003, bore - 0.01, z), 0.004, 0.003, 'x', 8), 'bare')
    neck = [(lx + 0.006, bore - 0.004, gz - 0.06), (lx + 0.006, bore + 0.03, gz - 0.07), (lx + 0.006, bore + 0.048, gz - 0.09), (lx + 0.006, bore + 0.04, gz - 0.105)]
    B.add(tube(smooth_path(neck, 5), 0.0045, segs=8), 'steel')
    B.add(box((lx + 0.006, bore + 0.036, gz - 0.11), (0.012, 0.012, 0.014), 0.001), 'steel')              # morse
    B.add(box((lx + 0.006, bore + 0.028, gz - 0.118), (0.01, 0.01, 0.01), 0.001), 'ceramic')            # pietra
    B.add(box((lx + 0.006, bore + 0.02, zb0 + 0.0), (0.012, 0.034, 0.004), 0.001), 'steel')             # martellina
    B.add(box((lx + 0.006, bore + 0.004, zb0 + 0.012), (0.014, 0.006, 0.022), 0.001), 'scrap')          # scodellino
    B.add(tube(smooth_path([(lx + 0.004, bore - 0.02, zb0 - 0.04), (lx + 0.004, bore - 0.012, zb0 + 0.0), (lx + 0.004, bore - 0.018, zb0 + 0.02)], 4), 0.002, segs=5), 'steel')
    # ponticello, grilletto, anello sotto
    rebar(B, [(0, bore - 0.05, gz - 0.1), (0, bore - 0.072, gz - 0.09), (0, bore - 0.078, gz - 0.055), (0, bore - 0.062, gz - 0.03)], 0.0028, 'scrap', ribs=False)
    B.add(box((0, bore - 0.06, gz - 0.07), (0.005, 0.022, 0.007), 0.001), 'bare')
    B.add(transform(ring(0, 0.016, 0.011, 0.005, 14), Matrix.Translation((0, bore - 0.06, zc1 + 0.06)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'steel')
    gl = lay.gL
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.03, float(gl[2])); B.muzzle = (0.0, bore, zc0)


def shovel_rifle(B, lay, st, rng):
    """Fucile-Vanga (Raider): fucile a otturatore da trincea fatto bene, per quanto puo' un Vrepigh. Canna tonda
    d'acciaio con il mirino e due fascette, castello tondo con la leva dell'otturatore, cassa d'asse intera
    col calciolo di ferro. Sotto la bocca, su un manicotto, la lama di una vanga da trincea affilata sui
    bordi e a punta: baionetta e badile insieme. La bocca resta sopra la lama, libera."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.66
    zr0, zr1 = -0.12, gz - 0.02
    Rb = 0.0135
    # canna e mirino
    bm = lathe([(zm, Rb * 0.95), (zm + 0.2, Rb), (zr0 + 0.01, Rb * 1.18)], 'z', 18)
    chew(bm, rng, amp=0.0003, dents=3, dent_r=(0.01, 0.02), dent_d=(0.0006, 0.0012), maxlen=None)
    bm = boolean_bm(bm, [cyl((0, 0, zm), 0.0055, 0.05, 'z', 10)])
    B.add(translate(bm, (0, bore, 0)), 'steel')
    B.add(box((0, bore + Rb + 0.01, zm + 0.03), (0.004, 0.02, 0.01), 0.001), 'steel')
    B.add(box((0, bore + Rb + 0.003, zm + 0.03), (0.016, 0.008, 0.022), 0.002), 'steel')
    # castello tondo, finestra, otturatore a leva
    rec = lathe([(z, 0.022) for z in np.linspace(zr0, zr1, 6)], 'z', 20)
    chew(rec, rng, amp=0.0004, dents=3, dent_r=(0.008, 0.016), dent_d=(0.001, 0.002), maxlen=None)
    rec = boolean_bm(rec, [box((0.018, 0.008, (zr0 + zr1) / 2 + 0.01), (0.02, 0.016, 0.07), 0.002)])
    B.add(translate(rec, (0, bore, 0)), 'scrap')
    B.add(cyl((0, bore, zr1 + 0.01), 0.012, 0.03, 'z', 14), 'steel')
    B.add(tube([(0.016, bore + 0.006, zr1 - 0.01), (0.042, bore - 0.004, zr1 - 0.004), (0.05, bore - 0.016, zr1 + 0.004)], 0.004, segs=8), 'steel')
    B.add(cyl((0.052, bore - 0.02, zr1 + 0.006), 0.009, 0.012, 'y', 12), 'steel')
    # cassa d'asse intera
    zb = float(lay.hi[2])
    st_ = [(zm + 0.2, bore - 0.01), (zr0, bore - 0.012), (zr1 + 0.01, bore - 0.014), (gz + 0.04, bore - 0.03), (zb, bore - 0.02),
           (zb, bore - 0.14), (zb - 0.03, bore - 0.145), (gz + 0.06, bore - 0.075), (gz + 0.02, bore - 0.12), (gz - 0.025, bore - 0.115),
           (gz - 0.03, bore - 0.045), (zr0 + 0.02, bore - 0.042), (zm + 0.22, bore - 0.03)]
    plank(B, st_, -0.02, 0.02, rng, 'wood', [], 0.0006)
    B.add(box((0, bore - 0.08, zb + 0.004), (0.042, 0.124, 0.008), 0.003), 'steel')            # calciolo
    for z in (zm + 0.24, zr0 - 0.12):
        B.add(translate(ring(z, 0.026, 0.0, 0.014, 18, 0.0, 1.45), (0, bore - 0.014, 0)), 'steel')
    rebar(B, [(0, bore - 0.04, gz - 0.085), (0, bore - 0.065, gz - 0.08), (0, bore - 0.07, gz - 0.05), (0, bore - 0.05, gz - 0.025)], 0.0026, 'steel', ribs=False)
    B.add(box((0, bore - 0.052, gz - 0.058), (0.005, 0.022, 0.007), 0.001), 'bare')
    # baionetta-vanga: manicotto sulla canna, staffa, lama a punta in piedi sotto la bocca
    sz = zm + 0.05
    B.add(translate(ring(sz, Rb + 0.007, Rb, 0.04, 18), (0, bore, 0)), 'steel')
    br = jag_plate([(sz - 0.02, bore - Rb), (sz + 0.02, bore - Rb), (sz + 0.03, bore - 0.05), (sz - 0.03, bore - 0.05)], -0.005, 0.005, rng, 0.01, 0.0006, 0.001)
    B.add(br, 'steel')
    yt = bore - 0.03; H = 0.13; tipz = zm - 0.2
    yc = yt - H / 2
    blade = [(sz + 0.03, yt), (zm - 0.06, yt), (tipz, yc + 0.004), (zm - 0.06, yt - H), (sz + 0.03, yt - H + 0.012), (sz + 0.05, yc)]
    bl = jag_plate(blade, -0.0035, 0.0035, rng, 0.016, 0.0006, 0.0008)
    for v in bl.verts:
        u = max(0.0, (sz - v.co.z) / (sz - tipz))                         # verso la punta
        e = min(1.0, abs(v.co.y - yc) / (H / 2))                          # verso i bordi
        v.co.x = v.co.x * (1.0 - 0.75 * max(e, u) ** 2) + 1.6 * (v.co.y - yc) ** 2   # filo e conca
    chew(bl, rng, amp=0.0005, dents=4, dent_r=(0.014, 0.024), dent_d=(0.0008, 0.0016), maxlen=0.018)
    B.add(bl, 'chewed')
    B.add(box((0.004, yc, (sz + zm - 0.06) / 2), (0.006, 0.01, sz - zm + 0.06), 0.002), 'steel')   # costola
    for p_ in ((yc + 0.03, sz + 0.01), (yc - 0.03, sz + 0.01)): bolt(B, (0.0, p_[0], p_[1]), 0.005, 0.02, 'x')
    gl = lay.gL
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, bore - 0.035, float(gl[2])); B.muzzle = (0.0, bore, zm - 0.004)


def rivet_cannon(B, lay, st, rng):
    """Cannone a Rivetti (Tusker pesante): corpo di rivettatrice pneumatica grosso come una gamba, ugello di
    battuta, tamburo di rivetti a lato, bombola dell'aria sotto, maniglia di tubo sopra, calcio di piastra."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.78
    zr0, zr1 = -0.2, gz + 0.01
    ytop, ybot = bore + 0.05, bore - 0.06
    body = lathe([(zr0 - 0.32, 0.03), (zr0 - 0.3, 0.05), (zr0 - 0.05, 0.055), (zr0 + 0.02, 0.06), (zr1, 0.06), (zr1 + 0.02, 0.04)], 'z', 22, (0, bore, 0))
    chew(body, rng, amp=0.0012, dents=7, dent_r=(0.02, 0.04), dent_d=(0.002, 0.005), maxlen=None)
    B.add(body, 'scrap')
    for z in np.linspace(zr0 - 0.26, zr0 - 0.08, 5):
        B.add(translate(ring(z, 0.062, 0.05, 0.01, 22), (0, bore, 0)), 'chewed')        # alette
    B.add(translate(ring(zr0 + 0.02, 0.066, 0.058, 0.03, 22), (0, bore, 0)), 'scrap_red')
    for t in np.linspace(0, 2 * math.pi, 8, endpoint=False):
        bolt(B, (0.066 * math.cos(t), bore + 0.066 * math.sin(t), zr0 + 0.02), 0.006, 0.036, 'z')
    # ugello: canna corta grossa con la bussola di battuta
    pipe(B, zm, zr0 - 0.3, 0.026, bore, 'steel', 0.008, rng, 2)
    B.add(lathe([(zm - 0.02, 0.022), (zm, 0.036), (zm + 0.05, 0.036), (zm + 0.06, 0.028)], 'z', 18, (0, bore, 0)), 'chewed')
    B.add(cyl((0, bore, zm - 0.03), 0.009, 0.03, 'z', 12), 'brass')                  # rivetto in canna
    B.add(lathe([(zm - 0.045, 0.0), (zm - 0.044, 0.01), (zm - 0.036, 0.016), (zm - 0.03, 0.016)], 'z', 14, (0, bore, 0)), 'brass')
    # tamburo di rivetti a destra
    dc = (0.1, bore, zr0 - 0.1)
    dr = cyl(dc, 0.07, 0.07, 'x', 24, 0.004)
    chew(dr, rng, amp=0.001, dents=5, dent_r=(0.02, 0.03), dent_d=(0.002, 0.004), maxlen=None)
    B.add(dr, 'scrap_red')
    for k in range(12):
        a = 2 * math.pi * k / 12
        p = (0.14, bore + 0.05 * math.sin(a), zr0 - 0.1 + 0.05 * math.cos(a))
        B.add(cyl(p, 0.007, 0.012, 'x', 10), 'brass')
        B.add(cyl((0.147, p[1], p[2]), 0.011, 0.004, 'x', 12), 'brass')
    B.add(box((0.05, bore, zr0 - 0.1), (0.05, 0.03, 0.06), 0.003), 'scrap')
    weld(B, [(0.064, bore + 0.016, zr0 - 0.13), (0.064, bore + 0.016, zr0 - 0.07)], 0.0034, rng)
    # bombola dell'aria sotto, tubi
    tank(B, (0, ybot - 0.06, zr0 - 0.05), 0.045, 0.34, rng, 'z', 'hazard')
    for z in (zr0 - 0.18, zr0 + 0.08):
        B.add(box((0, ybot - 0.012, z), (0.024, 0.04, 0.02), 0.002), 'scrap')
    B.add(tube(smooth_path([(0.02, ybot - 0.06, zr0 + 0.13), (0.05, ybot - 0.03, zr0 + 0.16), (0.05, bore, zr0 + 0.1), (0.055, bore, zr0 + 0.05)], 6), 0.007, segs=8), 'rubber')
    # maniglia di tubo sopra
    rebar(B, [(0, bore + 0.06, zr0 - 0.2), (0, bore + 0.13, zr0 - 0.16), (0, bore + 0.13, zr0 - 0.0), (0, bore + 0.06, zr0 + 0.04)], 0.009, 'steel', ribs=False)
    rag(B, (0, bore + 0.13, zr0 - 0.08), (0.03, 0.03, 0.09), rng)
    scrap_grip(B, gz, ybot + 0.0, 0.12, rng, 'wood_dark', 0.25, 0.04)
    trig_loop(B, gz, ybot)
    bent_stock(B, zr1 - 0.01, float(lay.hi[2]), bore + 0.03, bore - 0.13, rng)
    gl = lay.gL
    pipe(B, 0, 0.1, 0.014, 0, 'scrap', 0.002, None, 0)
    B.parts[-1] = (transform(B.parts[-1][0], Matrix.Translation((0, float(gl[1]) + 0.02, float(gl[2]))) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'scrap', False)
    rag(B, (0, float(gl[1]) - 0.02, float(gl[2])), (0.034, 0.06, 0.034), rng)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(gl[1]), float(gl[2])); B.muzzle = (0.0, bore, zm - 0.045)


def grease_flamer(B, lay, st, rng):
    """Lanciagrasso (Pighcib): bidoncino d'olio esausto sotto, pompa da bicicletta sopra col manico a T,
    tubo di gomma, lancia di tubo con l'ugello schiacciato e lo stoppino acceso in punta."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.52
    zr0 = -0.06
    ybot = bore - 0.03
    pipe(B, zm + 0.04, zr0, 0.011, bore, 'scrap', 0.003, rng, 2)
    noz = lathe([(zm, 0.024), (zm + 0.02, 0.02), (zm + 0.06, 0.013)], 'z', 16, (0, bore, 0))
    transform(noz, Matrix.Translation((0, bore, 0)) @ Matrix.Scale(0.6, 4, (0, 1, 0)) @ Matrix.Translation((0, -bore, 0)))
    noz = boolean_bm(noz, [cyl((0, bore, zm), 0.012, 0.03, 'z', 12)])
    chew(noz, rng, amp=0.0008, dents=3, dent_r=(0.006, 0.012), dent_d=(0.001, 0.002), maxlen=0.02)
    B.add(noz, 'chewed')
    # stoppino acceso sotto la bocca, su un braccio di filo
    rebar(B, [(0, bore - 0.01, zm + 0.08), (0, bore - 0.04, zm + 0.04), (0, bore - 0.03, zm + 0.0)], 0.0028, 'steel', ribs=False)
    rag(B, (0, bore - 0.03, zm - 0.004), (0.02, 0.02, 0.026), rng, 'cloth')
    B.add(cyl((0, bore - 0.03, zm - 0.004), 0.009, 0.014, 'z', 10), 'glow')
    B.glow_color = (1.0, 0.5, 0.12)
    for z in np.linspace(zm + 0.1, zr0 - 0.04, 3): tape(B, z, bore, 0.011, 0.014, 'rubber')
    # corpo: lamiera piegata, valvola di rubinetto
    receiver_box(B, zr0, gz + 0.02, ybot, bore + 0.03, 0.048, rng, 'scrap', 1)
    B.add(cyl((0, bore + 0.045, zr0 + 0.04), 0.008, 0.03, 'y', 10), 'brass')
    B.add(cyl((0, bore + 0.062, zr0 + 0.04), 0.02, 0.006, 'y', 6), 'scrap_red')
    # bidoncino sotto, cerchiato
    dc = (0, ybot - 0.075, zr0 + 0.08)
    dr = cyl(dc, 0.065, 0.2, 'z', 22, 0.004)
    chew(dr, rng, amp=0.0012, dents=6, dent_r=(0.02, 0.04), dent_d=(0.002, 0.006), maxlen=None)
    B.add(dr, 'hazard')
    for z in (dc[2] - 0.06, dc[2] + 0.06): B.add(translate(ring(z, 0.068, 0.06, 0.008, 22), (0, dc[1], 0)), 'steel')
    B.add(cyl((0.0, dc[1] + 0.05, dc[2] - 0.1), 0.012, 0.014, 'z', 10), 'brass')
    for s in (1, -1): B.add(box((s * 0.02, ybot - 0.006, dc[2]), (0.008, 0.02, 0.12), 0.002), 'scrap')
    # pompa da bicicletta sopra
    pc_z = zr0 + 0.12
    B.add(cyl((0.0, bore + 0.06, pc_z), 0.014, 0.22, 'z', 14), 'steel')
    B.add(cyl((0.0, bore + 0.06, pc_z + 0.13), 0.005, 0.06, 'z', 8), 'bare')
    B.add(cyl((0.0, bore + 0.06, pc_z + 0.16), 0.008, 0.07, 'x', 10), 'rubber')
    for z in (pc_z - 0.08, pc_z + 0.06): wrap(B, (0, bore + 0.045, z), 0.03, 0.01, 4, 0.0016, 'z')
    B.add(tube(smooth_path([(0, bore + 0.06, pc_z - 0.11), (0.03, bore + 0.03, pc_z - 0.15), (0.05, ybot - 0.05, dc[2] - 0.08), (0.02, dc[1] + 0.05, dc[2] - 0.1)], 6), 0.0045, segs=8), 'rubber')
    scrap_grip(B, gz, ybot, 0.1, rng, 'wood_dark', 0.25, 0.034)
    trig_loop(B, gz, ybot)
    gl = lay.gL
    rebar(B, [(0, bore - 0.01, float(gl[2]) - 0.03), (0, float(gl[1]) - 0.04, float(gl[2]) - 0.02), (0, float(gl[1]) - 0.05, float(gl[2]) + 0.02)], 0.006)
    rag(B, (0, float(gl[1]) - 0.02, float(gl[2])), (0.03, 0.05, 0.03), rng)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(gl[1]), float(gl[2])); B.muzzle = (0.0, bore, zm)


# ==================================================================================================== mischia
def engine_flail(B, lay, st, rng):
    """Catena di Motore Zavorrata (Kragh, due mani): manico di tubo lungo fasciato, catena di distribuzione che
    pende dalla cima, volano dentato in fondo con i bulloni rotti sporgenti."""
    gR, gL = lay.gR, lay.gL
    yh = float(gR[1])
    z0, z1 = float(gL[2]) - 0.18, float(lay.hi[2]) - 0.04
    pipe(B, z0, z1, 0.02, yh, 'scrap', 0.003, rng, 3)
    for zc in (float(gR[2]), float(gL[2])):
        for k in range(4):
            B.add(box((0, yh, zc - 0.045 + k * 0.03), (0.048, 0.048, 0.026), 0.008), 'cloth' if k % 2 else 'leather')
    B.add(nut((0, yh, z1 + 0.01), 0.032, 0.024, 'z'), 'steel')
    # cima: forcella saldata con l'occhio
    B.add(box((0, yh, z0 - 0.01), (0.05, 0.04, 0.03), 0.003), 'scrap')
    weld(B, [(0.022 * math.cos(a), yh + 0.022 * math.sin(a), z0 + 0.006) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)
    B.add(transform(ring(0, 0.018, 0.009, 0.012, 14), Matrix.Translation((0, yh, z0 - 0.035)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'steel')
    # catena che pende
    zt = float(lay.M[2]) + 0.12
    chain(B, [(0, yh, z0 - 0.045), (0, yh - 0.06, z0 - 0.15), (0, yh - 0.08, zt + 0.12), (0, yh - 0.04, zt + 0.06)], 0.022, 0.0045)
    # volano
    fc = (0, yh - 0.02, zt)
    fw = gear(fc, 0.085, 0.03, 24, 'x', rng, hole=0.016)
    B.add(fw, 'chewed')
    B.add(cyl(fc, 0.04, 0.045, 'x', 18, 0.003), 'scrap')
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        p = (0, fc[1] + 0.06 * math.sin(a), fc[2] + 0.06 * math.cos(a))
        bolt(B, p, 0.007, 0.05, 'x')
    for k in range(3):   # spuntoni: bulloni rotti saldati sul bordo
        a = rng.uniform(0, 2 * math.pi)
        d = np.array([0, math.sin(a), math.cos(a)])
        c = np.array(fc) + d * 0.085
        B.add(wedge(tuple(c), (0.014, 0.014), tuple(c + d * 0.035), tuple(d)), 'steel')
    B.add(transform(ring(0, 0.016, 0.008, 0.01, 14), Matrix.Translation((0, fc[1] + 0.045, fc[2] + 0.03)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'steel')


def crank_saw(B, lay, st, rng):
    """Sega a Manovella (Gunner): disco da sega circolare in fondo a un braccio di piatto, catena di bicicletta
    che lo lega all'ingranaggio della manovella vicino al manico, carter di latta morsicata sopra."""
    gR, tip = lay.gR, lay.M
    yh = float(gR[1]); zg = float(gR[2]); zt = float(tip[2])
    zb = zg - 0.085
    R = 0.11
    dc = np.array([0, yh + 0.03, zt + R])
    # braccio
    arm = jag_plate([(zb + 0.01, yh + 0.02), (dc[2] - 0.01, dc[1] + 0.012), (dc[2] - 0.01, dc[1] - 0.016), (zb + 0.01, yh - 0.016)], -0.004, 0.004, rng, 0.014, 0.0015, 0.001)
    chew(arm, rng, amp=0.0008, dents=4, dent_r=(0.008, 0.016), dent_d=(0.001, 0.003))
    B.add(translate(arm, (-0.01, 0, 0)), 'scrap')
    # disco: denti e buchi d'alleggerimento
    d = cyl((0, 0, 0), R, 0.003, 'z', 48)
    d = boolean_bm(d, [cyl((0.06 * math.cos(a), 0.06 * math.sin(a), 0), 0.014, 0.02, 'z', 12) for a in np.linspace(0, 2 * math.pi, 5, endpoint=False)])
    T = [transform(wedge((0, 0, 0), (0.014, 0.003), (0.006, 0.014, 0), (0, 1, 0)), Matrix.Rotation(2 * math.pi * i / 30, 4, 'Z') @ Matrix.Translation((0, R - 0.002, 0))) for i in range(30)]
    d = merge([d] + T)
    d = transform(d, Matrix.Translation(Vector(dc)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
    chew(d, rng, amp=0.0004, dents=3, dent_r=(0.01, 0.02), dent_d=(0.0006, 0.0012), maxlen=None)
    B.add(d, 'chewed')
    B.add(cyl(tuple(dc), 0.022, 0.016, 'x', 16), 'steel')
    B.add(nut(tuple(dc + np.array([0.012, 0, 0])), 0.014, 0.008, 'x'), 'steel')
    # carter di latta sopra il disco
    cv = lathe([(-0.016, R + 0.02), (0.016, R + 0.02)], 'x', 30)
    cv = boolean_bm(cv, [cyl((0, 0, 0), R + 0.014, 0.05, 'x', 30), box((0, -0.06, 0), (0.06, 0.16, 0.4))])
    cv = transform(cv, Matrix.Translation(Vector(dc)) @ Matrix.Rotation(-0.5, 4, 'X'))
    chew(cv, rng, amp=0.0012, dents=5, dent_r=(0.012, 0.024), dent_d=(0.002, 0.004), maxlen=0.02)
    B.add(cv, 'scrap_red')
    # ingranaggio della manovella e catena di bicicletta
    gc = np.array([-0.014, yh + 0.035, zb + 0.02])
    B.add(gear(tuple(gc), 0.034, 0.006, 18, 'x', rng, hole=0.006), 'steel')
    sp = np.array([-0.014, dc[1], dc[2]])
    for s in (1, -1):
        chain(B, [tuple(gc + np.array([0, s * 0.032, 0])), tuple(sp + np.array([0, s * 0.02, 0]))], 0.012, 0.0022, 'blued')
    rebar(B, [tuple(gc + np.array([-0.006, 0, 0])), tuple(gc + np.array([-0.012, 0.05, 0.02])), tuple(gc + np.array([-0.03, 0.05, 0.02]))], 0.004, 'scrap', ribs=False)
    B.add(cyl(tuple(gc + np.array([-0.04, 0.05, 0.02])), 0.008, 0.026, 'x', 10), 'wood_dark')
    _handle(B, zb, float(lay.hi[2]) - 0.02, yh, 0.016, rng, 'scrap', 'cloth')
    weld(B, [(0.008, yh + 0.02, zb), (0.008, yh - 0.02, zb)], 0.003, rng)


def propeller_blade(B, lay, st, rng):
    """Pala d'Elica (Zhelvar, due mani): una pala d'elica storta e affilata, mozzo coi bulloni, su un tubo lungo
    fasciato; contrappeso di un pistone in fondo."""
    gR, gL, tip = lay.gR, lay.gL, lay.M
    yh = float(gR[1]); zt = float(tip[2]); zb = float(gL[2]) - 0.14
    L = zb - zt
    pts = []
    for u in np.linspace(0, 1, 9):
        z = zb - L * u
        w = 0.05 + 0.045 * math.sin(math.pi * min(u * 1.3, 1.0)) - 0.03 * u * u
        pts.append((z, yh + w * 0.45))
    lower = [(zb - L * u, yh - (0.05 + 0.05 * math.sin(math.pi * min(u * 1.3, 1.0)) - 0.035 * u * u) * 0.75) for u in np.linspace(0, 1, 9)]
    bl = jag_plate(pts + [(zt - 0.01, yh)] + lower[::-1], -0.005, 0.005, rng, 0.018, 0.0012, 0.0008)
    densify_len = 0.02
    chew(bl, rng, amp=0.0008, dents=6, dent_r=(0.012, 0.024), dent_d=(0.0012, 0.0028), maxlen=densify_len)
    edge = [(zb - L * u, yh - 0.05, 0.0, -1.0) for u in np.linspace(0.2, 0.8, 6)]
    cut = bites(bl.copy(), rng, edge, 2, 0.06, (0.01, 0.016), 0)
    if len(cut.verts) > len(bl.verts) * 0.5: bl = cut          # se il taglio esatto fallisce, la pala resta intera
    for v in bl.verts:   # svergolata (dopo i tagli: il taglio esatto sulla pala storta falliva) come una pala vera, e filo battuto sotto
        u = (zb - v.co.z) / L
        a = 0.9 * u - 0.2
        y = v.co.y - yh; x = v.co.x
        if y < 0: x *= max(0.25, 1.0 + y / 0.08)
        v.co.x = x * math.cos(a) - y * math.sin(a)
        v.co.y = yh + x * math.sin(a) + y * math.cos(a)
    B.add(bl, 'chewed')
    # mozzo
    B.add(cyl((0, yh, zb + 0.01), 0.05, 0.05, 'z', 20, 0.004), 'scrap')
    for a in np.linspace(0, 2 * math.pi, 6, endpoint=False):
        bolt(B, (0.036 * math.cos(a), yh + 0.036 * math.sin(a), zb + 0.01), 0.006, 0.06, 'z')
    weld(B, [(0.05 * math.cos(a), yh + 0.05 * math.sin(a), zb + 0.036) for a in np.linspace(0, 2 * math.pi, 16)], 0.0032, rng)
    zh1 = float(lay.hi[2]) - 0.06
    pipe(B, zb + 0.03, zh1, 0.02, yh, 'scrap', 0.003, rng, 3)
    for zc in (float(gR[2]), float(gL[2])):
        for k in range(4):
            B.add(box((0, yh, zc - 0.045 + k * 0.03), (0.048, 0.048, 0.026), 0.008), 'cloth' if k % 2 else 'leather')
    pis = lathe([(zh1, 0.03), (zh1 + 0.01, 0.042), (zh1 + 0.07, 0.042), (zh1 + 0.08, 0.04)], 'z', 20, (0, yh, 0))
    B.add(pis, 'steel')
    for z in (zh1 + 0.02, zh1 + 0.03, zh1 + 0.04): B.add(translate(ring(z, 0.0435, 0.04, 0.004, 20), (0, yh, 0)), 'blued')


def piston_hammer(B, lay, st, rng):
    """Martello a Pistone (Tusker, due mani): testa di un pistone di camion messo di traverso su una biella,
    cartuccia d'ottone infilata nel cielo del pistone (il colpo pesante scoppia), manico di tubo lungo."""
    gR, gL, tip = lay.gR, lay.gL, lay.M
    yh = float(gR[1]); zt = float(tip[2])
    hc = np.array([0, yh + 0.02, zt + 0.08])
    # pistone: asse y, fasce elastiche, spinotto
    P_ = lathe([(-0.07, 0.0), (-0.068, 0.06), (0.06, 0.062), (0.07, 0.056)], 'y', 26, tuple(hc))
    chew(P_, rng, amp=0.0015, dents=6, dent_r=(0.02, 0.035), dent_d=(0.002, 0.005), maxlen=None)
    B.add(P_, 'steel')
    for dy in (-0.05, -0.04, -0.03): B.add(transform(ring(0, 0.0635, 0.058, 0.004, 26), Matrix.Translation(Vector(hc + np.array([0, dy, 0]))) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'blued')
    B.add(cyl(tuple(hc + np.array([0, 0.02, 0])), 0.016, 0.14, 'x', 14), 'bare')         # spinotto
    # cielo bruciato col bossolo infilato
    B.add(cyl(tuple(hc + np.array([0, -0.072, 0])), 0.058, 0.006, 'y', 26), 'chewed')
    B.add(cyl(tuple(hc + np.array([0, -0.085, 0])), 0.013, 0.04, 'y', 14), 'brass')
    B.add(cyl(tuple(hc + np.array([0, -0.106, 0])), 0.016, 0.004, 'y', 14), 'brass')
    B.add(cyl(tuple(hc + np.array([0, -0.109, 0])), 0.004, 0.003, 'y', 8), 'copper')
    weld(B, [(0.018 * math.cos(a), hc[1] - 0.075, hc[2] + 0.018 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)
    # biella: dal pistone al manico, piatta, col cappello imbullonato
    zb = float(gL[2]) - 0.12
    br = jag_plate([(hc[2] + 0.03, hc[1] + 0.04), (zb, yh + 0.022), (zb, yh - 0.022), (hc[2] + 0.03, hc[1] + 0.0)], -0.012, 0.012, rng, 0.016, 0.0015, 0.002)
    chew(br, rng, amp=0.0008, dents=4, dent_r=(0.01, 0.02), dent_d=(0.0015, 0.003))
    B.add(br, 'scrap')
    B.add(box((0, yh, zb + 0.01), (0.05, 0.06, 0.03), 0.004), 'scrap_red')
    for s in (1, -1): bolt(B, (s * 0.018, yh, zb + 0.01), 0.007, 0.07, 'y')
    zh1 = float(lay.hi[2]) - 0.05
    pipe(B, zb + 0.02, zh1, 0.021, yh, 'scrap', 0.003, rng, 3)
    for zc in (float(gR[2]), float(gL[2])):
        for k in range(4):
            B.add(box((0, yh, zc - 0.045 + k * 0.03), (0.05, 0.05, 0.026), 0.008), 'cloth' if k % 2 else 'rubber')
    B.add(nut((0, yh, zh1 + 0.012), 0.034, 0.026, 'z'), 'steel')
    for k in range(3):    # cartucce di ricambio infilate in una fascia sul manico
        B.add(cyl((0.024, yh + 0.012 - k * 0.012, zb + 0.12), 0.0055, 0.04, 'z', 10), 'brass')
    B.add(box((0.02, yh, zb + 0.12), (0.014, 0.05, 0.022), 0.003), 'leather')


def gear_knuckles(B, lay, st, rng):
    """Tirapugni a Ingranaggio (Pighcib): mezzo ingranaggio tagliato a fiamma, quattro buchi per le dita
    allargati a martellate, presa di tondino fasciata di nastro."""
    gR = lay.gR
    yh = float(gR[1]); zc = float(gR[2]) - 0.06
    R = 0.07
    holes = [cyl((x, 0.026, 0), 0.0095, 0.05, 'z', 16) for x in (-0.033, -0.011, 0.011, 0.033)]
    g = cyl((0, 0, 0), R * 0.86, 0.016, 'z', 40, 0.001)
    g = boolean_bm(g, [box((0, -R, 0), (R * 3, R * 2, 0.05))])
    for h in holes: g = boolean_bm(g, [h])          # un buco per volta: il taglio esatto non ne perde nessuno
    T = [transform(box((0, 0, 0), (R * 0.16, R * 0.26, 0.016)), Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0, R * 0.86, 0)))
         for a in np.linspace(-math.pi / 2 + 0.25, math.pi / 2 - 0.25, 8)]
    g = merge([g] + T)
    g = transform(g, Matrix.Translation((0, yh + 0.006, zc)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
    chew(g, rng, amp=0.0006, dents=4, dent_r=(0.006, 0.012), dent_d=(0.001, 0.002), maxlen=0.014)
    B.add(g, 'chewed')
    rebar(B, [(0, yh + 0.004, zc - R * 0.84), (0, yh - 0.022, zc - R * 0.7), (0, yh - 0.028, zc + R * 0.7), (0, yh + 0.004, zc + R * 0.84)], 0.0065, 'scrap', ribs=False)
    for z in np.linspace(zc - 0.03, zc + 0.03, 3):
        B.add(box((0, yh - 0.029, z), (0.018, 0.018, 0.02), 0.005), 'rubber' if z != zc else 'cloth')
    for s in (1, -1): weld(B, [(0.009, yh + 0.004, zc + s * R * 0.84), (0.009, yh + 0.012, zc + s * R * 0.8)], 0.0026, rng)


# ==================================================================================================== ibride
def door_shield(B, lay, st, rng):
    """Portiera-Scudo (Gunner pesante): portiera d'auto ammaccata, il finestrino chiuso da lamiere saldate con una
    feritoia, la pistola che spunta dalla feritoia, maniglia, specchietto rotto; presa di tubo dietro."""
    bore, gz, gy = _common_gun(B, lay)
    zd = -0.2
    W, H = 0.5, 0.75
    y0 = bore - 0.48
    door = [(-W / 2, y0), (W / 2, y0), (W / 2 + 0.01, y0 + H * 0.55), (W / 2 - 0.06, y0 + H), (-W / 2 + 0.02, y0 + H), (-W / 2, y0 + H * 0.6)]
    pl = profile(jag(door, rng, 0.03, 0.004), -0.02, 0.02, 0.004, 1, 40)
    transform(pl, Matrix.Rotation(math.pi / 2, 4, 'Y'))
    translate(pl, (0, 0, zd))
    win = [(-W / 2 + 0.06, y0 + H * 0.6), (W / 2 - 0.04, y0 + H * 0.6), (W / 2 - 0.1, y0 + H - 0.05), (-W / 2 + 0.06, y0 + H - 0.05)]
    wcut = profile(win, -0.05, 0.05, 0.0, 1)
    transform(wcut, Matrix.Rotation(math.pi / 2, 4, 'Y')); translate(wcut, (0, 0, zd))
    pl = boolean_bm(pl, [wcut])
    chew(pl, rng, amp=0.003, dents=10, dent_r=(0.03, 0.06), dent_d=(0.004, 0.01), maxlen=0.04)
    B.add(pl, 'scrap_red')
    # finestrino chiuso da lamiere sovrapposte, feritoia in mezzo
    ys = y0 + H * 0.6; ye = y0 + H - 0.05
    slit = bore
    for (a, b, m) in ((ys, slit - 0.022, 'scrap'), (slit + 0.022, ye, 'scrap_red')):
        sp = jag_plate([(-W / 2 + 0.04, a), (W / 2 - 0.03, a), (W / 2 - 0.06, b), (-W / 2 + 0.05, b)], -0.003, 0.003, rng, 0.016, 0.003)
        sp = transform(sp, Matrix.Translation((0, 0, zd - 0.024)) @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
        chew(sp, rng, amp=0.001, dents=3, maxlen=0.03)
        B.add(sp, m)
        for x in np.linspace(-W / 2 + 0.07, W / 2 - 0.07, 4):
            weld(B, [(x - 0.012, (a + b) / 2, zd - 0.028), (x + 0.012, (a + b) / 2, zd - 0.028)], 0.003, rng)
    # pistola: tubo che spunta dalla feritoia
    zm = zd - 0.17
    pipe(B, zm, gz - 0.04, 0.014, bore, 'scrap', 0.004, rng, 2)
    B.add(nut((0, bore, zm - 0.004), 0.02, 0.014, 'z'), 'steel')
    receiver_box(B, zd + 0.03, gz + 0.02, bore - 0.04, bore + 0.03, 0.04, rng, 'scrap', 0)
    scrap_grip(B, gz, bore - 0.04, 0.1, rng, 'wood_dark', 0.22, 0.034)
    trig_loop(B, gz, bore - 0.04)
    # maniglia e specchietto
    B.add(box((-W / 2 + 0.06, y0 + H * 0.5, zd - 0.03), (0.1, 0.02, 0.02), 0.006), 'gunmetal')
    mr = box((0, 0, 0), (0.1, 0.06, 0.03), 0.01)
    B.add(transform(mr, Matrix.Translation((W / 2 + 0.04, y0 + H * 0.62, zd - 0.04)) @ Matrix.Rotation(0.4, 4, 'Y')), 'rubber')
    B.add(transform(box((0, 0, 0), (0.08, 0.045, 0.003)), Matrix.Translation((W / 2 + 0.035, y0 + H * 0.62, zd - 0.057)) @ Matrix.Rotation(0.4, 4, 'Y')), 'glass')
    # presa della portiera dietro: tubo saldato e cinghie
    gl = lay.gL if lay.gL is not None else np.array([0, bore - 0.2, zd + 0.08])
    gly = y0 + H * 0.35
    rebar(B, [(-0.12, gly + 0.08, zd + 0.022), (-0.12, gly + 0.08, zd + 0.09), (-0.12, gly - 0.08, zd + 0.09), (-0.12, gly - 0.08, zd + 0.022)], 0.012, 'steel', ribs=False)
    for dy in (-0.08, 0.08): weld(B, [(-0.135, gly + dy, zd + 0.022), (-0.105, gly + dy, zd + 0.022)], 0.004, rng)
    rag(B, (-0.12, gly, zd + 0.09), (0.04, 0.08, 0.04), rng)
    for dx in (-0.1, 0.12): B.add(box((dx, y0 + 0.05, zd - 0.025), (0.06, 0.04, 0.012), 0.003), 'scrap')
    B.grip_r = (0.0, gy, gz); B.grip_l = (-0.12, gly, zd + 0.09); B.muzzle = (0.0, bore, zm - 0.012)


def drill_bayonet(B, lay, st, rng):
    """Fucile con Trivella-Baionetta: il fucile rozzo dei Gunner con una punta da trapano da cantiere saldata
    sotto la canna, fascette e un collare d'ingranaggio."""
    crude_rifle(B, lay, st, rng)
    bore = B.bore
    zm = B.muzzle[2]
    yd = bore - 0.04
    z0, z1 = zm - 0.2, zm + 0.16
    # gambo e collare
    B.add(cyl((0, yd, zm + 0.12), 0.011, 0.1, 'z', 12), 'steel')
    B.add(gear((0, yd, zm + 0.07), 0.024, 0.014, 12, 'z', rng, hole=0.0), 'chewed')
    for z in (zm + 0.1, zm + 0.15):
        B.add(box((0, (bore + yd) / 2, z), (0.03, 0.05, 0.012), 0.002), 'scrap')
        weld(B, [(0.016, bore - 0.01, z), (0.016, yd + 0.01, z)], 0.0026, rng)
    # punta elicoidale che si stringe in avanti
    core = lathe([(z0, 0.0), (z0 + 0.03, 0.006), (zm + 0.06, 0.01)], 'z', 14, (0, yd, 0))
    B.add(core, 'steel')
    for ph in (0.0, math.pi):
        pts = []
        for u in np.linspace(0, 1, 60):
            z = zm + 0.06 - (zm + 0.06 - z0 - 0.01) * u
            r = 0.016 * (1 - u) ** 0.6 + 0.002
            a = ph + u * 6 * math.pi
            pts.append((r * math.cos(a), yd + r * math.sin(a), z))
        B.add(tube(pts, 0.0032, 0.0012, segs=6), 'chewed')


# id dell'arma -> (funzione, modello a blocchi da cui prendere misure e prese, nome). Le armi sono nel gioco ma non
# assegnate a nessuna unita' ("unassigned" nei dati): si provano con le riprese (primary0=, melee0=).
NEW = {
    'vrepigh_nail_gun':      (nail_gun, 'gunner_crude_rifle', 'Chiodatrice a Bombola'),
    'vrepigh_scrap_hopper':  (scrap_hopper, 'gunner_crude_rifle', 'Spara-rottami'),
    'vrepigh_harpoon':       (harpoon_gun, 'gunner_crude_rifle', 'Arpione'),
    'vrepigh_twin_muzzle':   (twin_muzzle, 'gunner_crude_rifle', 'Due Musi'),
    'vrepigh_hand_mortar':   (hand_mortar, 'gunner_crude_rifle', 'Mortaio a Mano'),
    'vrepigh_rivet_cannon':  (rivet_cannon, 'gunner_heavy_crude_gun', 'Cannone a Rivetti'),
    'vrepigh_grease_flamer': (grease_flamer, 'footman_flamer', 'Lanciagrasso'),
    'vrepigh_engine_flail':  (engine_flail, 'tusker_heavy_cleaver', 'Catena di Motore Zavorrata'),
    'vrepigh_crank_saw':     (crank_saw, 'tusker_cleaver', 'Sega a Manovella'),
    'vrepigh_propeller':     (propeller_blade, 'tusker_heavy_cleaver', "Pala d'Elica"),
    'vrepigh_piston_hammer': (piston_hammer, 'tusker_heavy_cleaver', 'Martello a Pistone'),
    'vrepigh_gear_knuckles': (gear_knuckles, 'pighcib_knife_small', 'Tirapugni a Ingranaggio'),
    'vrepigh_door_shield':   (door_shield, 'tusker_crude_pistol', 'Portiera-Scudo'),
    'vrepigh_drill_bayonet': (drill_bayonet, 'gunner_crude_rifle', 'Fucile con Trivella'),
    'vrepigh_shovel_rifle':  (shovel_rifle, 'gunner_crude_rifle', 'Fucile-Vanga'),
}
