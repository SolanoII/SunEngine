# Equipaggiamenti nuovi (proposta): quattro per il Kingship, quattro per Vanguard / Ordo, quattro per i Vrepigh,
# quattro generici. Oggetti veri, con le misure vere, presi da cose che esistono (barattoli, turiboli, tagliole,
# binocoli) e piegati al mondo di TSDH. Spazio dell'oggetto come i modelli a blocchi: davanti verso -z, alto +y, metri.
import math
import numpy as np
from mathutils import Matrix, Vector
from kit import *
from arch3 import ring
from arch_vrep import chew, weld, nut, bolt, rebar, wrap, rag
from arch_vrep2 import chain
from arch_vrep3 import strap


def _turn_all(B, start, ang, axis='Y'):
    """ruota i pezzi aggiunti da 'start' in poi (oggetti piatti da mostrare di faccia)"""
    R = Matrix.Rotation(ang, 4, axis)
    for part in B.parts[start:]: transform(part[0], R)


def _rot(bm, ang, axis, c=(0, 0, 0)):
    return transform(bm, Matrix.Translation(Vector(c)) @ Matrix.Rotation(ang, 4, axis) @ Matrix.Translation(-Vector(c)))


# ====================================================================================================== KINGSHIP
def k_smoke(B, lay, st, rng):
    """Granata Fumogena: barattolo di latta verde-oliva con la fascia bianca, i fori del fumo sul coperchio,
    la leva a cucchiaio e l'anello della sicura."""
    body = lathe([(0.0, 0.0), (0.0, 0.031), (0.004, 0.032), (0.11, 0.032), (0.114, 0.03), (0.114, 0.0)], 'y', 28)
    chew(body, rng, amp=0.0004, dents=3, dent_r=(0.01, 0.02), dent_d=(0.0005, 0.0012), maxlen=None, sharp=False)
    B.add(body, 'paint_k')
    B.add(lathe([(0.05, 0.0325), (0.07, 0.0325)], 'y', 28, cap=False), 'paint_w')          # fascia bianca: fumo
    for k in range(6):                                                                    # fori del fumo
        a = 2 * math.pi * k / 6
        B.add(cyl((0.018 * math.cos(a), 0.1145, 0.018 * math.sin(a)), 0.004, 0.003, 'y', 8), 'rubber')
    B.add(cyl((0, 0.12, 0), 0.012, 0.014, 'y', 16, 0.002), 'parkerized')                  # spoletta
    lev = box((0, 0.0, 0), (0.014, 0.003, 0.09), 0.001)
    B.add(transform(lev, Matrix.Translation((0, 0.115, -0.01)) @ Matrix.Rotation(-1.32, 4, 'X') @ Matrix.Translation((0, 0, -0.045))), 'parkerized')
    B.add(transform(ring(0, 0.014, 0.011, 0.003, 18), Matrix.Translation((0.024, 0.127, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'bare')
    B.add(cyl((0.014, 0.125, 0), 0.0015, 0.014, 'x', 6), 'bare')
    B.grip_r = (0.0, 0.05, 0.0)


def k_sandbags(B, lay, st, rng):
    """Sacchi di Sabbia: tre sacchi di juta vuoti, piegati e legati con la cinghia, la pala pieghevole da trincea
    legata sopra (si riempiono sul posto)."""
    for i in range(3):
        sk = box((0, 0.025 + i * 0.045, 0), (0.34, 0.04, 0.22), 0.016, 3)
        for v in sk.verts:
            v.co.y += rng.uniform(-0.004, 0.004); v.co.x += rng.uniform(-0.006, 0.006)
        B.add(_rot(sk, rng.uniform(-0.08, 0.08), 'Y'), 'cloth')
    for x in (-0.1, 0.1):
        strap(B, [(x, -0.004, 0.12), (x, -0.004, -0.12), (x, 0.15, -0.12), (x, 0.15, 0.12), (x, -0.004, 0.12)], 0.026, 0.004, 'leather')
        B.add(box((x, 0.152, 0.0), (0.034, 0.006, 0.03), 0.001), 'brass')                  # fibbia
    # pala pieghevole: lama e manico piegato
    blade = box((0, 0, 0), (0.15, 0.004, 0.17), 0.002)
    for v in blade.verts:
        if v.co.z < 0: v.co.x *= 1.0 - 0.6 * min(1.0, -v.co.z / 0.085)
    B.add(transform(blade, Matrix.Translation((0.0, 0.165, -0.02))), 'parkerized')
    B.add(cyl((0, 0.17, 0.11), 0.013, 0.18, 'z', 12), 'wood')
    B.add(cyl((0, 0.17, 0.065), 0.016, 0.03, 'z', 12), 'parkerized')
    B.grip_r = (0.0, 0.08, 0.0)


def k_tourniquet(B, lay, st, rng):
    """Laccio e Bende: borsa di tela col coperchio, un rotolo di bende che sporge, il laccio emostatico di cuoio con
    la fibbia e la fiala di morfina nell'astuccio d'ottone."""
    B.add(box((0, 0.05, 0), (0.14, 0.1, 0.06), 0.012, 3), 'cloth')
    B.add(box((0, 0.098, 0.0), (0.145, 0.012, 0.066), 0.006), 'cloth')
    B.add(box((0, 0.075, -0.032), (0.03, 0.04, 0.004), 0.001), 'leather')
    B.add(cyl((0, 0.07, -0.033), 0.005, 0.004, 'z', 10), 'brass')
    roll = cyl((0.075, 0.08, 0.0), 0.028, 0.05, 'x', 20, 0.004)
    B.add(roll, 'paint_w')
    B.add(cyl((0.103, 0.08, 0.0), 0.012, 0.004, 'x', 12), 'cloth')
    B.add(tube([(-0.07, 0.01, -0.03), (-0.1, 0.012, -0.05), (-0.13, 0.014, -0.03), (-0.13, 0.016, 0.0), (-0.1, 0.018, 0.02)], 0.006, segs=8), 'leather')   # laccio arrotolato
    B.add(box((-0.1, 0.02, 0.025), (0.026, 0.006, 0.018), 0.001), 'brass')
    B.add(cyl((-0.05, 0.03, 0.04), 0.008, 0.07, 'x', 12, 0.002), 'brass')                 # astuccio della fiala
    B.add(cyl((-0.087, 0.03, 0.04), 0.0045, 0.008, 'x', 10), 'glass')
    B.grip_r = (0.0, 0.05, 0.0)


def k_flare(B, lay, st, rng):
    """Pistola da Segnalazione: canna corta da 26 mm che si apre a bascula, telaio d'ottone, guancette di legno,
    cane esterno; due cartucce da segnale nella fondina di cuoio a fianco (rossa e verde)."""
    B.add(lathe([(0.0, 0.017), (0.012, 0.018), (0.15, 0.018), (0.155, 0.016)], 'z', 22, (0, 0.06, -0.16)), 'parkerized')
    B.add(cyl((0, 0.06, -0.165), 0.0135, 0.02, 'z', 18), 'rubber')                        # bocca larga
    B.add(box((0, 0.055, 0.005), (0.032, 0.05, 0.05), 0.004), 'brass')                    # telaio
    B.add(cyl((0, 0.044, -0.01), 0.004, 0.034, 'x', 8), 'steel')                          # perno della bascula
    g = box((0, 0, 0), (0.03, 0.11, 0.036), 0.006)
    B.add(transform(g, Matrix.Translation((0, -0.01, 0.035)) @ Matrix.Rotation(-0.32, 4, 'X')), 'wood')
    B.add(box((0, 0.088, 0.035), (0.006, 0.02, 0.012), 0.002), 'steel')                   # cane
    B.add(transform(ring(0, 0.022, 0.018, 0.004, 18), Matrix.Translation((0, 0.024, -0.002)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'brass')
    B.add(box((0, 0.03, 0.0), (0.004, 0.012, 0.004), 0.001), 'steel')
    for i, mat in enumerate(('scrap_red', 'paint_k')):                                   # cartucce da segnale, in piedi
        B.add(cyl((0.06, -0.05, 0.05 + i * 0.034), 0.014, 0.06, 'y', 16, 0.002), mat)
        B.add(cyl((0.06, -0.083, 0.05 + i * 0.034), 0.0155, 0.006, 'y', 16), 'brass')
    B.grip_r = (0.0, 0.0, 0.035)


# ======================================================================================================= ORDO
def o_reliquary(B, lay, st, rng):
    """Reliquiario del Votum: teca d'ottone a tabernacolo con il tetto a spioventi e il pinnacolo, vetri sui
    quattro lati, dentro la scheggia di Vanguardio che pulsa viola su un cuscino rosso; catena per portarlo al collo
    o appeso alla cintura, sigilli di ceralacca."""
    B.add(box((0, 0.012, 0), (0.1, 0.024, 0.07), 0.003), 'brass')                        # basamento
    B.add(box((0, 0.03, 0), (0.07, 0.012, 0.05), 0.002), 'paint_v')                       # cuscino
    for x in (-0.042, 0.042):
        for z in (-0.028, 0.028):
            B.add(box((x, 0.075, z), (0.008, 0.11, 0.008), 0.001), 'brass')               # colonnine
    for x in (-0.042, 0.042): B.add(box((x, 0.128, 0), (0.008, 0.008, 0.064), 0.001), 'brass')   # architrave: teca aperta, la scheggia si vede
    for z in (-0.028, 0.028): B.add(box((0, 0.128, z), (0.092, 0.008, 0.008), 0.001), 'brass')
    roof = wedge((0, 0.135, 0), (0.1, 0.07), (0, 0.18, 0), (0, 1, 0))
    B.add(roof, 'brass')
    B.add(cyl((0, 0.2, 0), 0.004, 0.04, 'y', 8), 'brass')
    B.add(lathe([(0.0, 0.0), (0.006, 0.01), (0.012, 0.0)], 'y', 12, (0, 0.215, 0)), 'brass')
    shard = wedge((0, 0.036, 0), (0.026, 0.02), (0.006, 0.118, 0.004), (0, 1, 0))
    B.add(shard, 'glow'); B.glow_color = (0.62, 0.3, 1.0)
    for x in (-0.05, 0.05):                                                              # sigilli
        B.add(cyl((x, 0.012, -0.036), 0.009, 0.004, 'z', 14), 'scrap_red')
    chain(B, [(-0.045, 0.14, 0), (-0.07, 0.19, 0), (0.0, 0.23, 0), (0.07, 0.19, 0), (0.045, 0.14, 0)], 0.012, 0.0024, 'brass')
    B.grip_r = (0.0, 0.22, 0.0)


def o_censer(B, lay, st, rng):
    """Turibolo della Consecratio: sfera d'ottone traforata a croci, il coperchio a cupola che scorre sulle catene,
    le tre catene che salgono all'anello; dentro brace e incenso, il fumo bianco esce dai fori."""
    R = 0.06
    bowl = lathe([(0.0, 0.0), (0.004, 0.03), (0.02, R), (0.06, R * 0.98), (0.062, R * 0.9)], 'y', 28)
    holes = []
    for k in range(10):
        a = 2 * math.pi * k / 10
        for yy in (0.035, 0.05):
            c = (R * math.cos(a), yy, R * math.sin(a))
            holes.append(box(c, (0.008, 0.012, 0.008)))
    bowl = boolean_bm(bowl, holes)
    B.add(bowl, 'brass')
    B.add(lathe([(0.0, 0.03), (0.01, 0.036)], 'y', 20, (0, -0.008, 0)), 'brass')        # piede
    lid = lathe([(0.0, R * 0.92), (0.02, R * 0.8), (0.05, 0.03), (0.07, 0.012), (0.09, 0.0)], 'y', 28, (0, 0.066, 0))
    B.add(lid, 'brass')
    B.add(cyl((0, 0.075, 0), R * 0.7, 0.006, 'y', 20), 'glow'); B.glow_color = (1.0, 0.45, 0.12)   # brace dai fori
    for k in range(3):
        a = 2 * math.pi * k / 3
        chain(B, [(R * 0.95 * math.cos(a), 0.06, R * 0.95 * math.sin(a)), (0.008 * math.cos(a), 0.19, 0.008 * math.sin(a))], 0.012, 0.0024, 'brass')
    chain(B, [(0, 0.16, 0), (0, 0.19, 0)], 0.012, 0.0024, 'brass')                        # catena del coperchio
    B.add(transform(ring(0, 0.03, 0.024, 0.006, 22), Matrix.Translation((0, 0.215, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y")), "brass")
    B.grip_r = (0.0, 0.215, 0.0)


def o_purificatio(B, lay, st, rng):
    """Granata Purificatio: cilindro bianco sporco con le fasce rosso scuro, il sigillo d'ottone con l'iscrizione
    sul fondo, la spoletta a vite e la miccia rituale di cordone; dentro olio sacro che brucia a terra."""
    B.add(lathe([(0.0, 0.0), (0.0, 0.03), (0.006, 0.033), (0.12, 0.033), (0.128, 0.026), (0.13, 0.0)], 'y', 28), 'paint_w')
    for yy in (0.02, 0.1):
        B.add(lathe([(yy, 0.0335), (yy + 0.012, 0.0335)], 'y', 28, cap=False), 'paint_v')
    B.add(cyl((0, -0.002, 0), 0.026, 0.004, 'y', 24), 'brass')
    B.add(cyl((0, 0.135, 0), 0.013, 0.014, 'y', 16), 'brass')
    B.add(cyl((0, 0.146, 0), 0.008, 0.01, 'y', 12), 'steel')
    B.add(tube([(0, 0.15, 0), (0.01, 0.17, 0.005), (0.02, 0.165, 0.02), (0.03, 0.15, 0.025)], 0.0025, segs=6), 'cloth')
    for k in range(4):                                                                    # croci incise
        a = 2 * math.pi * k / 4 + 0.4
        c = (0.0334 * math.cos(a), 0.06, 0.0334 * math.sin(a))
        B.add(box(c, (0.004, 0.022, 0.004)), 'paint_v'); B.add(box((c[0], 0.064, c[2]), (0.012 * abs(math.sin(a)) + 0.004, 0.004, 0.012 * abs(math.cos(a)) + 0.004)), 'paint_v')
    B.grip_r = (0.0, 0.06, 0.0)


def o_pavise(B, lay, st, rng):
    """Pavese da Breccia: grande scudo da piantare in terra, piastra bianca curva con la nervatura centrale, la
    feritoia per l'arma con lo sportello, il puntale e il cavalletto ripiegabile dietro; borchie d'ottone."""
    H, W = 1.05, 0.62
    start = len(B.parts)
    pl = box((0, H / 2, 0), (W, H, 0.02), 0.01, 3)
    for v in pl.verts:
        v.co.z -= 0.08 * (1 - (v.co.x / (W / 2)) ** 2)                                     # curvatura
        if v.co.y > H * 0.88: v.co.x *= 1.0 - 0.35 * (v.co.y - H * 0.88) / (H * 0.12)
    pl = boolean_bm(pl, [box((0, H * 0.7, -0.08), (0.2, 0.055, 0.4), 0.004)])             # feritoia
    B.add(pl, 'paint_w')
    rib = box((0, H / 2, -0.09), (0.05, H * 0.9, 0.02), 0.008)
    B.add(rib, 'paint_w')
    B.add(box((0, H * 0.7 + 0.04, -0.095), (0.22, 0.03, 0.03), 0.004), 'steel')           # sportello alzato
    for x in (-W * 0.42, W * 0.42):
        for y in (0.12, H * 0.5, H * 0.85):
            B.add(cyl((x, y, -0.012 - 0.08 * (1 - (x / (W / 2)) ** 2)), 0.012, 0.012, 'z', 12, 0.003), 'brass')
    B.add(box((0, -0.04, -0.05), (0.04, 0.1, 0.02), 0.004), 'steel')                      # puntale
    for x in (-0.18, 0.18):                                                              # cavalletto dietro
        rebar(B, [(x, H * 0.55, 0.02), (x * 1.1, 0.02, 0.38)], 0.008, 'steel', ribs=False)
    B.add(cyl((0, H * 0.55, 0.02), 0.01, 0.4, 'x', 10), 'steel')
    B.add(box((0, H * 0.5, 0.015), (0.04, 0.12, 0.02), 0.004), 'leather')                # maniglia
    # (di faccia verso -z: la piastra guarda il nemico)
    B.grip_r = (0.0, H * 0.5, 0.02)


# ====================================================================================================== VREPIGH
def x_barrel(B, lay, st, rng):
    """Barile Rotolante: fustino d'olio piccolo, ammaccato e arrugginito, cerchiato col filo, chiodi e bulloni
    saldati tutto intorno; il tappo sostituito da una miccia infilata in un tubo di rame."""
    R, L = 0.11, 0.3
    dr = lathe([(0.0, R * 0.96), (0.01, R), (L * 0.33, R * 1.02), (L * 0.36, R * 0.98), (L * 0.64, R * 1.02), (L * 0.67, R * 0.98), (L - 0.01, R), (L, R * 0.96)], 'x', 28, (-L / 2, 0, 0))
    chew(dr, rng, amp=0.002, dents=10, dent_r=(0.02, 0.05), dent_d=(0.003, 0.01), maxlen=None)
    B.add(translate(dr, (0, R, 0)), 'scrap_red')
    for x in (-L / 2 - 0.002, L / 2 + 0.002):
        B.add(cyl((x, R, 0), R * 0.95, 0.006, 'x', 28), 'scrap')
    for k in range(26):
        a = rng.uniform(0, 2 * math.pi); x = rng.uniform(-L * 0.42, L * 0.42)
        n = Vector((0, math.cos(a), math.sin(a)))
        c = Vector((x, R, 0)) + n * R
        B.add(transform(cyl((0, 0, 0), 0.0035, 0.04, 'z', 6), Matrix.Translation(c + n * 0.015) @ Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()), 'chewed')
    wrap(B, (0, R, 0), R + 0.006, 0.02, 3, 0.002, 'x', 'steel')
    B.add(cyl((L * 0.3, R * 2 + 0.01, 0), 0.008, 0.04, 'y', 10), 'copper')
    B.add(tube([(L * 0.3, R * 2 + 0.03, 0), (L * 0.3 + 0.03, R * 2 + 0.08, 0.02), (L * 0.3 + 0.07, R * 2 + 0.07, 0.05)], 0.003, segs=6), 'cloth')
    B.add(cyl((L * 0.3 + 0.07, R * 2 + 0.07, 0.05), 0.005, 0.008, 'z', 8), 'glow'); B.glow_color = (1.0, 0.4, 0.1)
    B.grip_r = (0.0, R * 2, 0.0)


def x_grease(B, lay, st, rng):
    """Fiaschetta di Grasso: tanica di latta schiacciata, il tappo a vite legato con lo spago, un beccuccio di
    tubo di gomma; colature nere di grasso lungo i fianchi. Il Vrepigh se la spalma e corre come un dannato."""
    can = box((0, 0.11, 0), (0.12, 0.2, 0.06), 0.012, 3)
    chew(can, rng, amp=0.0015, dents=7, dent_r=(0.015, 0.03), dent_d=(0.002, 0.006), maxlen=None)
    B.add(can, 'scrap_red')
    B.add(box((-0.03, 0.225, 0), (0.025, 0.04, 0.012), 0.004), 'scrap')                   # maniglia
    B.add(cyl((0.035, 0.22, 0), 0.014, 0.02, 'y', 14), 'scrap')
    B.add(cyl((0.035, 0.235, 0), 0.016, 0.012, 'y', 14), 'steel')                         # tappo
    B.add(tube([(0.035, 0.24, 0.0), (0.05, 0.27, 0.01), (0.085, 0.26, 0.02)], 0.005, segs=8), 'rubber')
    for k in range(5):                                                                    # colature
        x = rng.uniform(-0.05, 0.05); y0 = rng.uniform(0.12, 0.2)
        B.add(box((x, y0 - 0.03, -0.031), (0.008, rng.uniform(0.04, 0.09), 0.003), 0.003), 'rubber')
    wrap(B, (0.035, 0.225, 0), 0.016, 0.01, 3, 0.0012, 'y', 'cloth')
    B.grip_r = (-0.03, 0.225, 0.0)


def x_beartrap(B, lay, st, rng):
    """Tagliola: due ganasce dentate aperte sul telaio, le due molle a balestra di lamiera, il piattello al
    centro, la catena col picchetto per piantarla; denti limati a mano, ruggine."""
    R = 0.16
    B.add(box((0, 0.008, 0), (0.42, 0.012, 0.03), 0.003), 'scrap')                       # telaio
    B.add(cyl((0, 0.014, 0), 0.045, 0.006, 'y', 18), 'scrap')                             # piattello
    for s in (1, -1):
        arc = []
        for k in range(17):
            a = math.pi * k / 16
            arc.append((R * math.cos(a), 0.012, s * R * math.sin(a)))
        B.add(tube(arc, 0.008, segs=8), 'chewed')
        for k in range(1, 16):
            a = math.pi * k / 16
            c = Vector((R * math.cos(a), 0.012, s * R * math.sin(a)))
            B.add(wedge(tuple(c), (0.016, 0.008), tuple(c + Vector((0, 0.03, 0)) - Vector((c.x, 0, c.z)).normalized() * 0.008), (0, 1, 0)), 'chewed')
    for s in (1, -1):                                                                     # molle a balestra
        sp = box((s * 0.28, 0.02, 0), (0.18, 0.008, 0.035), 0.003)
        for v in sp.verts: v.co.y += 0.05 * (1 - abs(v.co.x - s * 0.28) / 0.09)
        B.add(sp, 'steel')
        B.add(transform(ring(0, 0.022, 0.016, 0.03, 16), Matrix.Translation((s * 0.2, 0.012, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'steel')
    chain(B, [(0.37, 0.01, 0), (0.48, 0.01, 0.06), (0.56, 0.01, 0.02)], 0.022, 0.004, 'steel')
    B.add(cyl((0.58, 0.06, 0.02), 0.008, 0.16, 'y', 8), 'scrap')
    B.add(cyl((0.58, 0.14, 0.02), 0.016, 0.012, 'y', 10), 'scrap')
    B.grip_r = (0.0, 0.03, 0.0)


def x_horn(B, lay, st, rng):
    """Corno da Guerra: una zanna enorme svuotata, il bocchino fatto con un tubo di rame e del nastro, cerchi di
    lamiera rivettati, la tracolla di corda e un dente appeso; suona come un camion che muore."""
    pts = []
    for k in range(12):
        t = k / 11
        pts.append((0.0, 0.07 * math.sin(t * math.pi * 0.9), -0.42 * t))
    B.add(tube(pts, 0.012, 0.055, segs=18), 'bone')
    B.add(cyl((0, 0.0, -0.43), 0.05, 0.01, 'z', 18), 'rubber')                            # campana scura
    for t in (0.25, 0.55, 0.8):
        r = 0.012 + (0.055 - 0.012) * t
        y = 0.07 * math.sin(t * math.pi * 0.9)
        B.add(translate(ring(-0.42 * t, r + 0.004, r - 0.001, 0.016, 20), (0, y, 0)), 'scrap')
        for a in (0.0, math.pi):
            B.add(cyl(((r + 0.005) * math.cos(a), y, -0.42 * t), 0.003, 0.004, 'x', 6), 'steel')
    B.add(cyl((0, 0.0, 0.03), 0.008, 0.06, 'z', 12), 'copper')                           # bocchino
    B.add(lathe([(0.0, 0.008), (0.012, 0.014), (0.016, 0.006)], 'z', 14, (0, 0, 0.055)), 'copper')
    wrap(B, (0, 0.0, 0.0), 0.014, 0.02, 4, 0.002, 'z', 'rubber')
    B.add(tube([(0, -0.012, -0.12), (0, -0.04, -0.125), (0, -0.07, -0.13)], 0.002, segs=6), 'cloth')   # dente appeso
    B.add(wedge((0, -0.07, -0.13), (0.014, 0.01), (0, -0.115, -0.132), (0, -1, 0)), 'bone')
    B.grip_r = (0.0, 0.0, -0.05)


# ====================================================================================================== GENERICI
def g_repair(B, lay, st, rng):
    """Cassetta del Genio: cassetta di lamiera grigia a due ripiani col manico, il coperchio aperto, dentro chiavi,
    martello e il cannello del saldatore con la bomboletta; strisce di pericolo sul bordo."""
    W, D, H = 0.42, 0.18, 0.16
    box_ = boolean_bm(box((0, H / 2, 0), (W, H, D), 0.006), [box((0, H / 2 + 0.01, 0), (W - 0.012, H, D - 0.012))])
    B.add(box_, 'gunmetal')
    B.add(box((0, H - 0.006, D / 2 - 0.004), (W, 0.012, 0.006), 0.001), 'hazard')
    lid = box((0, 0, 0), (W, 0.008, D), 0.003)
    B.add(transform(lid, Matrix.Translation((0, H + 0.08, D / 2 + 0.01)) @ Matrix.Rotation(-1.25, 4, 'X') @ Matrix.Translation((0, 0, D / 2))), 'gunmetal')
    for x in (-0.12, 0.12): rebar(B, [(x, H, 0), (x, H + 0.07, 0)], 0.005, 'steel', ribs=False)
    B.add(cyl((0, H + 0.07, 0), 0.012, 0.26, 'x', 12), 'rubber')                          # manico
    # dentro: chiavi, martello, saldatore
    for i, x in enumerate((-0.15, -0.11, -0.07)):
        B.add(box((x, H + 0.02, 0.03), (0.012, 0.004, 0.16), 0.001), 'bare')
        B.add(transform(ring(0, 0.014, 0.008, 0.004, 14), Matrix.Translation((x, H + 0.02, -0.06)) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'bare')
    B.add(cyl((0.04, H + 0.03, 0.0), 0.009, 0.2, 'z', 10), 'wood')
    B.add(box((0.04, H + 0.03, -0.1), (0.07, 0.025, 0.025), 0.004), 'steel')
    B.add(cyl((0.15, H - 0.02, 0.0), 0.03, 0.16, 'y', 18, 0.006), 'scrap_red')            # bomboletta
    B.add(tube([(0.15, H + 0.06, 0.0), (0.12, H + 0.1, 0.05), (0.1, H + 0.05, 0.09)], 0.004, segs=6), 'rubber')
    B.add(cyl((0.1, H + 0.05, 0.11), 0.006, 0.05, 'z', 10), 'brass')
    B.grip_r = (0.0, H + 0.07, 0.0)


def g_ration(B, lay, st, rng):
    """Razione da Campo: gavetta ovale di latta col coperchio e il manico a staffa, la borraccia rivestita di
    feltro col tappo a catenella, il pane nero avvolto nella tela; tutto legato con una cinghia."""
    gv = lathe([(0.0, 0.0), (0.0, 0.07), (0.01, 0.075), (0.09, 0.075), (0.09, 0.0)], 'y', 28)
    transform(gv, Matrix.Scale(0.62, 4, (1, 0, 0)))
    chew(gv, rng, amp=0.0006, dents=4, dent_r=(0.01, 0.02), dent_d=(0.001, 0.002), maxlen=None, sharp=False)
    B.add(gv, 'parkerized')
    B.add(transform(lathe([(0.088, 0.077), (0.1, 0.077)], 'y', 28, cap=False), Matrix.Scale(0.62, 4, (1, 0, 0))), 'bare')
    B.add(tube([(-0.045, 0.06, 0), (-0.06, 0.13, 0), (0.06, 0.13, 0), (0.045, 0.06, 0)], 0.0025, segs=6), 'bare')
    fl = lathe([(0.0, 0.0), (0.0, 0.05), (0.14, 0.052), (0.16, 0.03), (0.18, 0.014), (0.19, 0.0)], 'y', 24, (0.1, 0, 0))
    transform(fl, Matrix.Translation((0.1, 0, 0)) @ Matrix.Scale(0.65, 4, (0, 0, 1)) @ Matrix.Translation((-0.1, 0, 0)))
    B.add(fl, 'cloth')
    B.add(cyl((0.1, 0.2, 0), 0.016, 0.02, 'y', 14), 'steel')
    chain(B, [(0.115, 0.2, 0), (0.13, 0.17, 0.01)], 0.008, 0.0015, 'steel')
    rag(B, (-0.0, 0.025, 0.1), (0.12, 0.05, 0.07), rng, 'cloth')
    strap(B, [(-0.02, -0.003, 0.14), (-0.02, -0.003, -0.05), (-0.02, 0.1, -0.05)], 0.02, 0.004, 'leather')
    B.grip_r = (0.1, 0.1, 0.0)


def g_barbed(B, lay, st, rng):
    """Rotolo di Filo Spinato: la matassa a spirale di filo zincato con le spine ogni palmo, avvolta su due paletti
    a cavatappi da piantare; i guanti di cuoio infilati nel rotolo."""
    R, L = 0.17, 0.42
    B.add(helix((0, R + 0.02, 0), R, 0.035, L, 0.0022, 'z'), 'bare')
    for k in range(48):
        t = k / 48 * (L / 0.035) * 2 * math.pi
        z = -L / 2 + L * k / 48
        c = (R * math.sin(t), R + 0.02 + R * math.cos(t), z)
        B.add(_rot(box(c, (0.003, 0.022, 0.003)), 0.8, 'Z', c), 'bare')
        B.add(_rot(box(c, (0.003, 0.022, 0.003)), -0.8, 'X', c), 'bare')
    for s in (1, -1):                                                                     # paletti a cavatappi
        rebar(B, [(0.0, 0.0, s * (L / 2 + 0.04)), (0.0, 0.62, s * (L / 2 + 0.04))], 0.008, 'parkerized', ribs=False)   # paletti a cavatappi
        B.add(helix((0.0, 0.07, s * (L / 2 + 0.04)), 0.025, 0.03, 0.12, 0.004, 'y'), 'parkerized')
        for y in (0.3, 0.45, 0.6): B.add(transform(ring(0, 0.018, 0.012, 0.006, 12), Matrix.Translation((0.0, y, s * (L / 2 + 0.04))) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'parkerized')
    rag(B, (0.0, R * 2 + 0.03, 0.03), (0.1, 0.04, 0.12), rng, 'leather')
    B.grip_r = (0.0, R + 0.02, 0.0)


def g_binoculars(B, lay, st, rng):
    """Binocolo da Campo: due tubi di ottica con il ponte a cerniera e la rotella della messa a fuoco, oculari di
    gomma, obiettivi coi paraluce, rivestimento di cuoio zigrinato, tracolla."""
    for s in (1, -1):
        x = s * 0.034
        B.add(lathe([(0.0, 0.019), (0.03, 0.02), (0.075, 0.024), (0.13, 0.026), (0.15, 0.027)], 'z', 22, (x, 0, -0.15)), 'gunmetal')
        B.add(lathe([(0.02, 0.0205), (0.11, 0.0255)], 'z', 22, (x, 0, -0.15)), 'leather')
        B.add(cyl((x, 0, -0.158), 0.026, 0.02, 'z', 22), 'gunmetal')
        B.add(cyl((x, 0, -0.166), 0.022, 0.002, 'z', 22), 'glass')
        B.add(lathe([(0.0, 0.016), (0.02, 0.018)], 'z', 18, (x, 0, 0.0)), 'rubber')
        B.add(cyl((x, 0, 0.021), 0.009, 0.002, 'z', 16), 'glass')
    B.add(box((0, 0.004, -0.05), (0.036, 0.016, 0.03), 0.004), 'gunmetal')                # ponte
    B.add(box((0, 0.004, -0.11), (0.036, 0.014, 0.024), 0.004), 'gunmetal')
    B.add(cyl((0, 0.012, -0.08), 0.009, 0.03, 'x', 16, 0.001), 'steel')                   # messa a fuoco
    for s in (1, -1):
        B.add(transform(ring(0, 0.008, 0.005, 0.004, 10), Matrix.Translation((s * 0.058, 0.0, -0.02)) @ Matrix.Rotation(math.pi / 2, 4, 'Y')), 'steel')
    B.grip_r = (0.0, 0.0, -0.07)


NEW = {
    'kingship_smoke_grenade':  (k_smoke,       'Granata Fumogena',            'Kingship'),
    'kingship_sandbags':       (k_sandbags,    'Sacchi di Sabbia',            'Kingship'),
    'kingship_tourniquet':     (k_tourniquet,  'Laccio e Bende',              'Kingship'),
    'kingship_flare_pistol':   (k_flare,       'Pistola da Segnalazione',     'Kingship'),
    'ordo_reliquary':          (o_reliquary,   'Reliquiario del Votum',       'Vanguard / Ordo'),
    'ordo_censer':             (o_censer,      'Turibolo della Consecratio',  'Vanguard / Ordo'),
    'ordo_purificatio':        (o_purificatio, 'Granata Purificatio',         'Vanguard / Ordo'),
    'vanguard_pavise':         (o_pavise,      'Pavese da Breccia',           'Vanguard / Ordo'),
    'vrepigh_barrel_bomb':     (x_barrel,      'Barile Rotolante',            'Vrepigh'),
    'vrepigh_grease_flask':    (x_grease,      'Fiaschetta di Grasso',        'Vrepigh'),
    'vrepigh_bear_trap':       (x_beartrap,    'Tagliola',                    'Vrepigh'),
    'vrepigh_war_horn':        (x_horn,        'Corno da Guerra',             'Vrepigh'),
    'field_repair_kit':        (g_repair,      'Cassetta del Genio',          'Generici'),
    'field_ration':            (g_ration,      'Razione da Campo',            'Generici'),
    'barbed_wire_roll':        (g_barbed,      'Rotolo di Filo Spinato',      'Generici'),
    'field_binoculars':        (g_binoculars,  'Binocolo da Campo',           'Generici'),
}
