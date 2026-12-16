# Armi dell'Ordo Domus Humilitatis: le caste del grado III (Schildknappe, Novize, Akoleth) e i Fratelli Serventi
# (Halbbruder, Büchsenmeister). Ferro nero e bianco sporco dell'Ordine, ottone, cuoio; il grigio per i Serventi.
# Spazio dell'arma come i modelli a blocchi: punta/canna verso -z, alto +y, metri. Le prese e la bocca stanno nei
# modelli a blocchi (BLOCKS qui sotto): i costruttori le leggono da 'lay' per restare d'accordo col gioco.
import math
import numpy as np
from mathutils import Matrix, Vector
from kit import *
from arch import wire_wrap, rivets_line
from arch3 import ring
from arch_vrep2 import chain


def _grip(B, z0, z1, r, y=0.0, mat='leather', wrap=True):
    B.add(lathe([(z0, r * 0.95), (z0 + 0.006, r), (z1 - 0.006, r), (z1, r * 0.95)], 'z', 14, (0, y, 0)), mat)
    if wrap: wire_wrap(B, (0, y, (z0 + z1) / 2), r, abs(z1 - z0) * 0.9, 9, 0.0016, 'z', 'steel')


def _cross(B, c, size, depth, mat='paint_w', facing='x'):
    """croce patente in rilievo (piatta, con la faccia verso +x o +y)"""
    s = size
    for k in range(2):
        if facing == 'x':
            B.add(box(c, (depth, s if k == 0 else s * 0.32, s * 0.32 if k == 0 else s), 0.0008), mat)
        else:
            B.add(box(c, (s if k == 0 else s * 0.32, depth, s * 0.32 if k == 0 else s), 0.0008), mat)


# ---------------------------------------------------------------------------------------------- Schildknappe
def squire_sword(B, lay, st, rng):
    """Spada dello Scudiero: spada a una mano e mezza dell'Ordine, lama dritta a doppio filo con lo sguscio,
    elsa a croce di ferro annerito coi bracci che scendono verso la lama, impugnatura di cuoio, pomo a disco con la
    croce bianca. Non ha denti meccanici: l'Ordine la vuole semplice come il voto."""
    gz = lay.gR[2]; tip = lay.M[2]; y = lay.gR[1]
    zg = gz - 0.11                                            # guardia
    _grip(B, zg + 0.012, gz + 0.1, 0.016, y)
    blade = profile([(zg, y - 0.026), (tip + 0.16, y - 0.021), (tip, y), (tip + 0.16, y + 0.021), (zg, y + 0.026)], -0.0045, 0.0045, 0.0006, 1, 30)
    for v in blade.verts:
        k = min(1.0, abs(v.co.y - y) / 0.024); v.co.x *= 1.0 - 0.7 * k
    B.add(blade, 'bare')
    for s in (1, -1):                                         # bracci della croce, un po' spioventi verso la lama
        B.add(tube([(0, y, zg + 0.004), (0, y + s * 0.07, zg - 0.004), (0, y + s * 0.11, zg - 0.024)], 0.008, 0.006, 10), 'blued')
    B.add(box((0, y, zg), (0.03, 0.036, 0.022), 0.003), 'blued')
    pc = gz + 0.115
    B.add(cyl((0, y, pc), 0.034, 0.018, 'x', 24, 0.003), 'blued')
    for s in (1, -1): _cross(B, (s * 0.0095, y, pc), 0.04, 0.002, 'paint_w')
    B.grip_r = (0.0, y, gz)


def poleaxe(B, lay, st, rng):
    """Ascia d'Arme: asta di frassino coi cerchi di ferro, testa con la lama d'ascia curva da un lato, il martello a
    quattro punte dall'altro, la picca in cima, le bandelle lunghe sull'asta; puntale in fondo."""
    y = 0.0; zt = lay.M[2]; zb = lay.hi[2]; r = 0.017
    zh = zt + 0.26                                            # base della testa
    B.add(lathe([(zh - 0.02, r * 0.95), (zb - 0.05, r), (zb - 0.04, r * 0.9)], 'z', 14), 'wood_dark')
    for zc in (lay.gR[2], lay.gL[2]): wire_wrap(B, (0, y, zc), r * 1.05, 0.15, 12, 0.0022, 'z', 'leather')
    for z in np.linspace(zh + 0.3, zb - 0.25, 4): B.add(lathe([(z - 0.01, r * 1.12), (z + 0.01, r * 1.12)], 'z', 14), 'blued')
    for s in (1, -1): B.add(box((s * (r + 0.003), 0, zh + 0.16), (0.005, 0.02, 0.36), 0.001), 'blued')   # bandelle
    B.add(lathe([(zh - 0.02, r * 1.3), (zh + 0.06, r * 1.3)], 'z', 16), 'blued')
    zc = zh - 0.06
    blade = profile([(zc + 0.06, 0.02), (zc + 0.1, 0.11), (zc + 0.06, 0.16), (zc - 0.03, 0.18), (zc - 0.13, 0.15), (zc - 0.12, 0.11), (zc - 0.05, 0.02)], -0.004, 0.004, 0.0006, 1)
    for v in blade.verts:
        k = min(1.0, max(0.0, (v.co.y - 0.1) / 0.08)); v.co.x *= 1.0 - 0.8 * k
    B.add(blade, 'bare')
    B.add(box((0, -0.035, zc - 0.03), (0.04, 0.05, 0.05), 0.004), 'blued')                  # martello
    for a in range(4):
        ox = 0.012 * (1 if a % 2 else -1); oz = 0.012 * (1 if a < 2 else -1)
        B.add(wedge((ox, -0.06, zc - 0.03 + oz), (0.014, 0.014), (ox * 1.3, -0.08, zc - 0.03 + oz * 1.3), (0, -1, 0)), 'blued')
    B.add(box((0, 0, zc - 0.02), (0.03, 0.06, 0.1), 0.004), 'blued')
    B.add(lathe([(zc - 0.06, 0.014), (zt + 0.04, 0.012), (zt, 0.0)], 'z', 12), 'bare')       # picca in cima
    _cross(B, (0.016, -0.0, zc - 0.02), 0.03, 0.002, 'paint_w')
    B.add(lathe([(zb - 0.05, r), (zb, r * 0.6), (zb + 0.03, 0.0)], 'z', 12), 'blued')


# ---------------------------------------------------------------------------------------------- Novize
def purifier_flamer(B, lay, st, rng):
    """Lanciafiamme Purificatore: corpo bianco dell'Ordo con le fasce nere, serbatoio d'olio consacrato a botte sopra
    con la croce, ugello a lanterna d'ottone con le alette, la fiamma pilota, impugnatura a pistola e calcio corto"""
    gR, gL, M = lay.gR, lay.gL, lay.M
    yb = 0.0; zf = M[2]; zr = lay.hi[2]
    B.add(box((0, yb - 0.005, (zf + 0.12 + zr) / 2), (0.05, 0.07, zr - zf - 0.12), 0.008), 'paint_w')
    for z in (zf + 0.2, zf + 0.45): B.add(box((0, yb - 0.005, z), (0.052, 0.072, 0.02), 0.002), 'blued')
    B.add(lathe([(zf + 0.12, 0.022), (zf + 0.08, 0.026), (zf + 0.03, 0.032), (zf, 0.034), (zf - 0.004, 0.03)], 'z', 18, (0, M[1], 0)), 'brass')
    for k in range(6):
        a = 2 * math.pi * k / 6
        B.add(box((0.03 * math.cos(a), M[1] + 0.03 * math.sin(a), zf + 0.05), (0.004 + 0.008 * abs(math.cos(a)), 0.004 + 0.008 * abs(math.sin(a)), 0.07), 0.001), 'brass')
    B.add(cyl((0, M[1] - 0.04, zf + 0.04), 0.006, 0.05, 'z', 10), 'steel')
    B.add(cyl((0, M[1] - 0.04, zf + 0.012), 0.005, 0.01, 'z', 10), 'glow'); B.glow_color = (1.0, 0.5, 0.15)
    tc = (0, yb + 0.095, (zf + zr) / 2 + 0.05)
    B.add(cyl(tc, 0.05, 0.3, 'z', 24, 0.01), 'brass')
    for dz in (-0.1, 0.0, 0.1): B.add(ring(tc[2] + dz, 0.053, 0.0, 0.012, 24, y=tc[1]), 'blued')
    _cross(B, (0.052, tc[1], tc[2]), 0.05, 0.003, 'paint_w')
    B.add(tube([(0, tc[1] - 0.03, tc[2] - 0.15), (0, tc[1] - 0.04, zf + 0.16), (0, yb + 0.03, zf + 0.13)], 0.008, segs=8), 'rubber')
    B.add(profile([(gR[2] - 0.03, yb - 0.04), (gR[2] - 0.05, gR[1] - 0.05), (gR[2] + 0.0, gR[1] - 0.06), (gR[2] + 0.02, yb - 0.04)], -0.014, 0.014, 0.004, 2), 'wood_dark')
    B.add(profile([(gL[2] - 0.025, yb - 0.04), (gL[2] - 0.03, gL[1] - 0.04), (gL[2] + 0.02, gL[1] - 0.04), (gL[2] + 0.025, yb - 0.04)], -0.013, 0.013, 0.004, 2), 'blued')
    B.add(profile([(zr - 0.12, yb - 0.02), (zr, yb - 0.05), (zr, yb + 0.02), (zr - 0.12, yb + 0.025)], -0.018, 0.018, 0.004, 2), 'wood_dark')


def consecrated_mace(B, lay, st, rng):
    """Mazza Consacrata: manico di ferro annerito con la presa di cuoio, testa a sei alette di ferro con la sfera
    d'ottone in cima incisa a croci; un nastro bianco di preghiera legato sotto la testa."""
    gz = lay.gR[2]; y = lay.gR[1]; zt = lay.M[2] + 0.05
    _grip(B, gz - 0.07, gz + 0.09, 0.016, y)
    B.add(lathe([(gz + 0.09, 0.02), (gz + 0.105, 0.022), (gz + 0.12, 0.0)], 'z', 14, (0, y, 0)), 'blued')
    B.add(lathe([(gz - 0.07, 0.013), (zt + 0.14, 0.012)], 'z', 12, (0, y, 0)), 'blued')
    hc = zt + 0.07
    for k in range(6):
        a = 2 * math.pi * k / 6
        fl = profile([(hc + 0.07, 0.0), (hc + 0.03, 0.045), (hc - 0.04, 0.045), (hc - 0.07, 0.0)], -0.004, 0.004, 0.0008, 1)
        transform(fl, Matrix.Rotation(a, 4, 'Z'))
        B.add(translate(fl, (0, y, 0)), 'blued')
    B.add(lathe([(hc - 0.08, 0.0), (hc - 0.075, 0.02), (hc - 0.06, 0.026), (hc - 0.045, 0.02), (hc - 0.04, 0.0)], 'z', 16, (0, y, 0)), 'brass')
    B.add(lathe([(hc + 0.075, 0.018), (hc + 0.09, 0.016)], 'z', 14, (0, y, 0)), 'brass')
    for k, dx in enumerate((0.006, -0.008)):   # due nastri di preghiera che pendono sotto la testa
        B.add(box((dx, y - 0.05 - 0.01 * k, hc + 0.1 + 0.004 * k), (0.002, 0.09, 0.018), 0.0005), 'paint_w')
    B.grip_r = (0.0, y, gz)


def penitent_flail(B, lay, st, rng):
    """Flagello del Penitente: manico lungo a due mani rivestito di cuoio, anello girevole d'ottone, catena pesante
    e la palla di ferro con le punte; sulla palla la croce dell'Ordine incisa."""
    y = 0.0; gR, gL = lay.gR, lay.gL; zt = lay.M[2]
    zh0, zh1 = gL[2] - 0.12, gR[2] + 0.1
    B.add(lathe([(zh0, 0.018), (zh1, 0.02)], 'z', 14), 'wood_dark')
    for zc in (gR[2], gL[2]): wire_wrap(B, (0, y, zc), 0.02, 0.13, 10, 0.0022, 'z', 'leather')
    B.add(lathe([(zh1, 0.022), (zh1 + 0.03, 0.026), (zh1 + 0.04, 0.0)], 'z', 14), 'blued')
    B.add(lathe([(zh0 - 0.03, 0.024), (zh0 + 0.01, 0.024)], 'z', 14), 'brass')
    bc = np.array([0.0, -0.08, zt + 0.07])
    chain(B, [(0, 0, zh0 - 0.03), (0, -0.03, (zh0 + bc[2]) / 2), tuple(bc + [0, 0.0, 0.065])], 0.028, 0.0045, 'blued')
    B.add(lathe([(-0.06, 0.0), (-0.045, 0.04), (0.0, 0.06), (0.045, 0.04), (0.06, 0.0)], 'z', 20, tuple(bc)), 'blued')
    for k in range(14):
        th = math.acos(1 - 2 * (k + 0.5) / 14); ph = math.pi * (1 + 5 ** 0.5) * k
        d = np.array([math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)])
        B.add(wedge(tuple(bc + d * 0.055), (0.018, 0.018), tuple(bc + d * 0.095), tuple(d)), 'bare')
    _cross(B, tuple(bc + [0.059, 0, 0]), 0.04, 0.002, 'paint_w')


# ---------------------------------------------------------------------------------------------- Akoleth
def syringe_pistol(B, lay, st, rng):
    """Pistola-Siringa: pistola ad aria compressa dei Sacerdoti; canna lunga e sottile con l'ago, fiala di vetro
    sopra il castello con il siero viola che si vede, bombolina d'ottone sotto la canna, impugnatura bianca."""
    gR, M = lay.gR, lay.M
    yb = M[1]
    B.add(box((0, yb - 0.01, 0.0), (0.028, 0.05, 0.2), 0.005), 'paint_w')
    B.add(cyl((0, yb, M[2] + 0.12), 0.007, 0.24, 'z', 12), 'blued')
    B.add(cyl((0, yb, M[2] + 0.002), 0.0015, 0.03, 'z', 6), 'bare')                      # ago
    B.add(cyl((0, yb - 0.028, M[2] + 0.16), 0.012, 0.16, 'z', 16, 0.003), 'brass')       # bombolina
    vc = (0, yb + 0.032, -0.02)
    B.add(cyl(vc, 0.016, 0.12, 'z', 18), 'glass')
    B.add(cyl(vc, 0.012, 0.1, 'z', 16), 'glow'); B.glow_color = (0.62, 0.35, 1.0)
    for dz in (-0.062, 0.062): B.add(cyl((vc[0], vc[1], vc[2] + dz), 0.018, 0.01, 'z', 18), 'brass')
    B.add(box((0, yb + 0.012, -0.02), (0.008, 0.012, 0.1), 0.001), 'blued')
    B.add(profile([(gR[2] - 0.03, yb - 0.03), (gR[2] - 0.01, gR[1] - 0.05), (gR[2] + 0.03, gR[1] - 0.05), (gR[2] + 0.03, yb - 0.03)], -0.014, 0.014, 0.004, 2), 'paint_w')
    B.add(box((0, yb - 0.04, gR[2] - 0.055), (0.006, 0.03, 0.004), 0.001), 'blued')
    _cross(B, (0.015, yb - 0.005, 0.02), 0.022, 0.0015, 'paint_v')


# ---------------------------------------------------------------------------------------------- Halbbruder
def servant_carbine(B, lay, st, rng):
    """Carabina del Servente: carabina corta a otturatore girevole, cassa di legno grigio-verniciata coi rinforzi
    d'acciaio, la croce a tau incisa sul calcio, cinghia di tela, mirino a tunnel."""
    gR, gL, M = lay.gR, lay.gL, lay.M
    yb = M[1]; zr = lay.hi[2]
    B.add(cyl((0, yb, (M[2] + 0.0) / 2), 0.0095, abs(M[2]), 'z', 14), 'blued')
    B.add(lathe([(M[2] - 0.004, 0.012), (M[2] + 0.04, 0.012)], 'z', 14, (0, yb, 0)), 'steel')
    B.add(box((0, yb + 0.02, M[2] + 0.03), (0.016, 0.022, 0.02), 0.002), 'steel')         # tunnel del mirino
    B.add(box((0, yb - 0.01, 0.02), (0.03, 0.04, 0.2), 0.003), 'steel')                   # castello
    B.add(cyl((0.022, yb + 0.005, 0.07), 0.005, 0.04, 'x', 10), 'steel')                   # leva dell'otturatore
    B.add(lathe([(0, 0.008), (0.008, 0.01)], 'x', 10, (0.042, yb + 0.005, 0.07)), 'steel')
    B.add(box((0, yb - 0.03, (gL[2] + 0.0) / 2 - 0.05), (0.034, 0.03, 0.36), 0.006), 'wood_dark')
    B.add(profile([(0.1, yb - 0.045), (gR[2] + 0.02, gR[1] - 0.03), (zr, yb - 0.09), (zr, yb + 0.0), (0.1, yb + 0.0)], -0.02, 0.02, 0.006, 2), 'wood_dark')
    B.add(box((0, yb - 0.045, zr - 0.005), (0.044, 0.1, 0.012), 0.002), 'rubber')
    B.add(box((0, yb - 0.04, 0.03), (0.01, 0.06, 0.02), 0.002), 'steel')                  # caricatore
    for z in (M[2] + 0.15, 0.1): B.add(ring(z, 0.02, 0.0, 0.012, 16, y=yb - 0.015), 'steel')
    B.add(box((0.021, yb - 0.04, zr - 0.12), (0.002, 0.028, 0.006), 0.0), 'paint_k')      # tau sul calcio
    B.add(box((0.021, yb - 0.05, zr - 0.12), (0.002, 0.006, 0.03), 0.0), 'paint_k')
    B.add(tube([(0, yb - 0.04, M[2] + 0.2), (0, yb - 0.11, (M[2] + zr) / 2), (0, yb - 0.08, zr - 0.08)], 0.004, segs=6), 'cloth')


def site_wrench(B, lay, st, rng):
    """Chiave da Cantiere: chiave a tubo da reattore, lunga quanto un avambraccio, ganascia regolabile con la vite
    zigrinata, manico a I d'acciaio grigio con la presa di gomma isolante; si porta anche come mazza."""
    gz = lay.gR[2]; y = lay.gR[1]; zt = lay.M[2]
    B.add(box((0, y, (gz + 0.1 + zt + 0.12) / 2), (0.022, 0.034, gz + 0.1 - zt - 0.12), 0.003), 'parkerized')
    B.add(box((0, y, (gz + 0.1 + zt + 0.12) / 2), (0.03, 0.008, gz + 0.1 - zt - 0.12), 0.001), 'parkerized')
    B.add(lathe([(gz - 0.08, 0.019), (gz + 0.1, 0.02)], 'z', 12, (0, y, 0)), 'rubber')
    B.add(box((0, y + 0.02, zt + 0.07), (0.03, 0.09, 0.05), 0.004), 'steel')               # ganascia fissa
    B.add(profile([(zt + 0.1, y + 0.06), (zt, y + 0.07), (zt - 0.005, y + 0.035), (zt + 0.04, y + 0.03)], -0.014, 0.014, 0.002, 1), 'steel')
    B.add(profile([(zt + 0.1, y - 0.02), (zt + 0.005, y - 0.03), (zt - 0.005, y + 0.0), (zt + 0.05, y + 0.005)], -0.013, 0.013, 0.002, 1), 'bare')
    B.add(cyl((0, y + 0.02, zt + 0.12), 0.013, 0.03, 'y', 16), 'brass')                   # vite zigrinata
    for k in range(10):
        a = 2 * math.pi * k / 10
        B.add(box((0.013 * math.cos(a), y + 0.02, zt + 0.12 + 0.013 * math.sin(a)), (0.003, 0.03, 0.003)), 'brass')
    B.add(box((0.012, y, gz - 0.11), (0.002, 0.018, 0.004)), 'paint_k')                     # tau del cantiere
    B.add(box((0.012, y, gz - 0.105), (0.002, 0.004, 0.016)), 'paint_k')
    B.grip_r = (0.0, y, gz)


# ---------------------------------------------------------------------------------------------- Büchsenmeister
def buechsen_cannon(B, lay, st, rng):
    """Cannoncino del Büchsenmeister: pezzo corto a retrocarica da portare a braccia, canna grossa coi cerchioni di
    rinforzo, culatta a cuneo con la leva, maniglia di trasporto sopra, impugnatura e manico anteriore, scudetto col
    tau; spara un proietto alla volta, che esplode dove cade."""
    gR, gL, M = lay.gR, lay.gL, lay.M
    yb = M[1]; zr = lay.hi[2]
    B.add(lathe([(M[2], 0.05), (M[2] + 0.06, 0.048), (zr - 0.2, 0.052), (zr - 0.16, 0.06)], 'z', 24, (0, yb, 0)), 'gunmetal')
    B.add(cyl((0, yb, M[2] + 0.02), 0.036, 0.05, 'z', 20), 'blued')                       # bocca (scura dentro)
    for z in (M[2] + 0.03, M[2] + 0.25, M[2] + 0.5): B.add(ring(z, 0.058, 0.0, 0.03, 24, y=yb), 'brass')
    B.add(box((0, yb, zr - 0.1), (0.13, 0.13, 0.16), 0.01), 'parkerized')                 # culatta
    B.add(box((0.072, yb, zr - 0.1), (0.016, 0.1, 0.06), 0.003), 'steel')                 # cuneo
    B.add(tube([(0.08, yb + 0.03, zr - 0.1), (0.12, yb + 0.07, zr - 0.06)], 0.007, segs=8), 'steel')
    B.add(cyl((0.12, yb + 0.07, zr - 0.06), 0.012, 0.03, 'y', 12), 'wood_dark')
    hz0, hz1 = M[2] + 0.3, zr - 0.2
    for z in (hz0, hz1): B.add(box((0, yb + 0.075, z), (0.02, 0.05, 0.02), 0.003), 'steel')
    B.add(cyl((0, yb + 0.1, (hz0 + hz1) / 2), 0.012, hz1 - hz0 + 0.02, 'z', 12), 'leather')
    B.add(profile([(gR[2] - 0.035, yb - 0.05), (gR[2] - 0.045, gR[1] - 0.06), (gR[2] + 0.015, gR[1] - 0.06), (gR[2] + 0.025, yb - 0.05)], -0.017, 0.017, 0.004, 2), 'wood_dark')
    B.add(cyl((0, (yb + gL[1]) / 2 - 0.02, gL[2]), 0.016, 0.1, 'y', 12), 'wood_dark')
    B.add(box((0, yb - 0.055, gL[2]), (0.03, 0.02, 0.05), 0.003), 'steel')
    sh = box((0, yb, M[2] + 0.34), (0.15, 0.16, 0.012), 0.004)
    B.add(sh, 'paint_k')
    B.add(box((0, yb + 0.05, M[2] + 0.332), (0.08, 0.016, 0.006)), 'blued')               # tau sullo scudetto
    B.add(box((0, yb + 0.005, M[2] + 0.332), (0.016, 0.08, 0.006)), 'blued')
    B.add(lathe([(zr - 0.02, 0.05), (zr + 0.0, 0.03)], 'z', 18, (0, yb, 0)), 'rubber')


def rammer(B, lay, st, rng):
    """Calcatoio: asta lunga del servente al pezzo, testa cilindrica di ferro per calcare la carica e lo scovolo di
    setole dall'altra parte; in mischia e' una mazza lunga. Fasce d'ottone, presa di cuoio."""
    y = 0.0; zt = lay.M[2]; zb = lay.hi[2]; r = 0.016
    B.add(lathe([(zt + 0.16, r), (zb - 0.18, r)], 'z', 14), 'wood')
    for zc in (lay.gR[2], lay.gL[2]): wire_wrap(B, (0, y, zc), r * 1.05, 0.15, 12, 0.0022, 'z', 'leather')
    B.add(lathe([(zt, 0.0), (zt + 0.004, 0.045), (zt + 0.12, 0.047), (zt + 0.13, 0.03), (zt + 0.17, r * 1.2)], 'z', 22), 'blued')
    B.add(ring(zt + 0.06, 0.05, 0.0, 0.015, 22), 'brass')
    B.add(lathe([(zb - 0.2, r * 1.2), (zb - 0.18, 0.03), (zb - 0.02, 0.035), (zb, 0.0)], 'z', 18), 'rubber')
    for k in range(16):                                                       # setole dello scovolo
        a = 2 * math.pi * k / 16
        B.add(box((0.038 * math.cos(a), 0.038 * math.sin(a), zb - 0.1), (0.008, 0.008, 0.15)), 'cloth')
    for z in np.linspace(zt + 0.3, zb - 0.35, 3): B.add(ring(z, r * 1.25, 0.0, 0.012, 14), 'brass')


# ---------------------------------------------------------------------------------------------- Knecht
def knecht_maul(B, lay, st, rng):
    """Mazzapicchio del Knecht: mazza da lavoro a due mani, testa di ferro squadrata e consumata, manico di frassino
    con le schegge, una fascia di cuoio dove si tiene; per piantare pali, spaccare pietre, e chi capita."""
    y = 0.0; zt = lay.M[2]; zb = lay.hi[2]; r = 0.017
    hz = zt + 0.07
    B.add(lathe([(hz + 0.05, r * 1.05), (zb - 0.02, r), (zb, r * 0.85)], 'z', 12), 'wood')
    for zc in (lay.gR[2], lay.gL[2]): wire_wrap(B, (0, y, zc), r * 1.05, 0.12, 9, 0.0024, 'z', 'leather')
    head = box((0, y, hz), (0.075, 0.24, 0.085), 0.008, 2)
    for v in head.verts:
        if abs(v.co.y - y) > 0.1: v.co.x *= 0.92; v.co.z = hz + (v.co.z - hz) * 0.92
    B.add(head, 'parkerized')
    B.add(box((0, y, hz + 0.05), (0.03, 0.05, 0.02), 0.003), 'steel')            # cuneo nel manico
    B.add(box((0.0385, y + 0.04, hz), (0.002, 0.008, 0.03), 0.0), 'paint_k')     # tau inciso
    B.add(box((0.0385, y + 0.04, hz + 0.012), (0.002, 0.03, 0.007), 0.0), 'paint_k')


# ---------------------------------------------------------------------------------------------- Konrad, Knecht
def konrad_longsword(B, lay, st, rng):
    """Spada di Konrad von Eber: lama lunga e sottile, brunita quasi nera e opaca, con il filo chiaro; croce
    dritta di ferro coi terminali a croce patente, impugnatura lunga da una mano e mezza fasciata di cuoio nero,
    pomo a ruota con la croce bianca dell'Ordine."""
    gz = lay.gR[2]; tip = lay.M[2]; y = lay.gR[1]
    zg = gz - 0.14
    _grip(B, zg + 0.012, gz + 0.13, 0.015, y)
    blade = profile([(zg, y - 0.024), (tip + 0.25, y - 0.019), (tip, y), (tip + 0.25, y + 0.019), (zg, y + 0.024)], -0.004, 0.004, 0.0006, 1, 40)
    for v in blade.verts:
        k = min(1.0, abs(v.co.y - y) / 0.022); v.co.x *= 1.0 - 0.75 * k
    B.add(blade, 'blued')
    for sgn in (1, -1):   # filo chiaro sui due lati
        edge = profile([(zg - 0.01, y + sgn * 0.0225), (tip + 0.25, y + sgn * 0.0178), (tip + 0.02, y + sgn * 0.002)], -0.0012, 0.0012, 0.0, 1)
        B.add(edge, 'bare')
    B.add(box((0, y, zg), (0.026, 0.22, 0.02), 0.003), 'blued')
    for sgn in (1, -1):
        B.add(box((0, y + sgn * 0.112, zg), (0.03, 0.012, 0.034), 0.002), 'blued')
    _cross(B, (0.014, y, zg - 0.03), 0.03, 0.002, 'paint_w')
    pc = gz + 0.15
    B.add(cyl((0, y, pc), 0.036, 0.02, 'x', 28, 0.004), 'blued')
    for sgn in (1, -1): _cross(B, (sgn * 0.0105, y, pc), 0.042, 0.002, 'paint_w')
    B.grip_r = (0.0, y, gz)


def trench_shovel(B, lay, st, rng):
    """Badile da Trincea: manico corto di frassino con l'impugnatura a D, collo d'acciaio rivettato, pala a punta
    con il bordo affilato (si usa anche per menare); il tau dei Serventi bruciato sul manico."""
    gz = lay.gR[2]; tip = lay.M[2]; y = lay.gR[1]
    zb = tip + 0.27                                                         # attacco della pala
    B.add(lathe([(zb + 0.08, 0.015), (gz + 0.08, 0.016)], 'z', 12, (0, y, 0)), 'wood')
    for sgn in (1, -1): B.add(tube([(0, y + sgn * 0.016, gz + 0.08), (0, y + sgn * 0.05, gz + 0.14), (0, y + sgn * 0.03, gz + 0.2)], 0.008, segs=8), 'wood')
    B.add(cyl((0, y, gz + 0.2), 0.009, 0.064, 'y', 10), 'wood')            # traversa della D
    B.add(lathe([(zb - 0.01, 0.02), (zb + 0.1, 0.017)], 'z', 12, (0, y, 0)), 'parkerized')
    rivets_line(B, [(0.018, y, zb + 0.02), (0.018, y, zb + 0.08)], 0.003)
    pala = profile([(zb, y - 0.09), (tip + 0.1, y - 0.095), (tip + 0.03, y - 0.04), (tip, y), (tip + 0.03, y + 0.04), (tip + 0.1, y + 0.095), (zb, y + 0.09)], -0.0025, 0.0025, 0.0006, 1)
    for v in pala.verts:   # leggermente concava
        v.co.x += 0.012 * (1.0 - ((v.co.y - y) / 0.095) ** 2) - 0.012
    B.add(pala, 'parkerized')
    B.add(box((0.016, y, gz - 0.05), (0.002, 0.018, 0.004)), 'paint_k')
    B.add(box((0.016, y, gz - 0.045), (0.002, 0.004, 0.016)), 'paint_k')
    B.grip_r = (0.0, y, gz)


# id -> (costruttore, nome, scheda, modello a blocchi: prese e bocca)
NEW = {
    'ordo_squire_sword':      (squire_sword,      'Spada dello Scudiero',          'Schildknappe',
                               dict(grip_right=[0, 0, 0.33], muzzle=[0, 0, -0.62], size=[0.08, 0.24, 1.08])),
    'ordo_poleaxe':           (poleaxe,           "Ascia d'Arme",                  'Schildknappe',
                               dict(grip_right=[0, 0, 0.42], grip_left=[0, 0, -0.08], muzzle=[0, 0, -0.95], size=[0.06, 0.4, 1.75])),
    'ordo_purifier_flamer':   (purifier_flamer,   'Lanciafiamme Purificatore',     'Novize',
                               dict(grip_right=[0, -0.08, 0.12], grip_left=[0, -0.08, -0.15], muzzle=[0, 0.03, -0.55], size=[0.12, 0.26, 0.95])),
    'ordo_consecrated_mace':  (consecrated_mace,  'Mazza Consacrata',              'Novize',
                               dict(grip_right=[0, 0, 0.2], muzzle=[0, 0, -0.38], size=[0.12, 0.12, 0.62])),
    'ordo_penitent_flail':    (penitent_flail,    'Flagello del Penitente',        'Novize',
                               dict(grip_right=[0, 0, 0.38], grip_left=[0, 0, 0.08], muzzle=[0, 0, -0.58], size=[0.2, 0.26, 1.1])),
    'ordo_syringe_pistol':    (syringe_pistol,    'Pistola-Siringa',               'Akoleth',
                               dict(grip_right=[0, -0.0575, 0.084], muzzle=[0, 0.0275, -0.3], size=[0.04, 0.16, 0.42])),
    'ordo_servant_carbine':   (servant_carbine,   'Carabina del Servente',         'Halbbruder',
                               dict(grip_right=[0, -0.085, 0.105], grip_left=[0, -0.045, -0.23], muzzle=[0, 0.012, -0.5], size=[0.05, 0.2, 0.9])),
    'ordo_site_wrench':       (site_wrench,       'Chiave da Cantiere',            'Halbbruder',
                               dict(grip_right=[0, 0, 0.18], muzzle=[0, 0, -0.32], size=[0.04, 0.14, 0.6])),
    'ordo_knecht_maul':       (knecht_maul,       'Mazzapicchio',                  'Knecht',
                               dict(grip_right=[0, 0, 0.42], grip_left=[0, 0, 0.1], muzzle=[0, 0, -0.5], size=[0.1, 0.26, 1.0])),
    'konrad_longsword':       (konrad_longsword,  'Spada di Konrad von Eber',      'Konrad',
                               dict(grip_right=[0, 0, 0.36], muzzle=[0, 0, -0.84], size=[0.08, 0.24, 1.3])),
    'entrenching_shovel_1h':  (trench_shovel,     'Badile da Trincea',             'Knecht',
                               dict(grip_right=[0, 0, 0.2], muzzle=[0, 0, -0.45], size=[0.1, 0.2, 0.9])),
    'ordo_buechsen_cannon':   (buechsen_cannon,   'Cannoncino del Büchsenmeister', 'Büchsenmeister',
                               dict(grip_right=[0, -0.07, 0.2], grip_left=[0, -0.1, -0.12], muzzle=[0, 0.03, -0.6], size=[0.18, 0.3, 1.1])),
    'ordo_rammer':            (rammer,            'Calcatoio',                     'Büchsenmeister',
                               dict(grip_right=[0, 0, 0.45], grip_left=[0, 0, -0.1], muzzle=[0, 0, -0.85], size=[0.1, 0.1, 1.75])),
}
