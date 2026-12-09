# Terza forgia: armi "vere". Ogni arma e' costruita come un'arma da fuoco reale, pezzo per pezzo, con le misure delle
# armi storiche a cui somiglia per ruolo (lunghezza totale, distanza impugnatura-calciolo, diametro della canna):
#
#   ruolo                      riferimento reale (lunghezza)                  qui
#   fucile automatico          M1918 BAR 1.19 m, Thompson M1928 0.85 m        1.00 m
#   fucile pesante             FG42 0.98 m, M1 Garand 1.10 m                  1.12 m
#   fucile a otturatore        SMLE 1.13 m, Mauser 98k 1.11 m                 1.15 m (precisione), 1.25 m (cecchino)
#   fucile a pompa da trincea  Winchester 1897 trench gun 1.00 m              1.00 m
#   mitragliatrice             MG 42 1.22 m (canna 0.53 m), Lewis 1.28 m      1.22 m
#   pistola automatica         M1911 0.216 m, Luger P08 0.22 m                0.23 m
#   revolver pesante           Webley Mk VI 0.286 m                           0.29 m
#   distanza impugnatura-calciolo (length of pull) ~0.33-0.36 m dal grilletto -> 0.30 m dal centro dell'impugnatura
#
# Le armi della Vanguardia sono per giganti corazzati: lunghe 1.15 volte e grosse 1.3 volte (calibri enormi).
# I Vrepigh usano armi di tubi e lamiere saldate. Le armi a energia sono macchine: celle, bobine, alette, cavi, quadranti.
# Dalle opere di riferimento (40k, Fallout, Judge Dredd, Doom, Trench Crusade) si prendono solo proprieta' generali
# (massa, funzione leggibile, usura, materiali veri), mai disegni riconoscibili.
#
# Spazio dell'arma come i modelli a blocchi: canna verso -z, alto +y, metri. Restano fissi gli appoggi delle mani;
# la bocca della canna si sposta dove la vuole la lunghezza vera (B.muzzle: la forgia la riscrive nel JSON).
import math
import numpy as np
import bmesh
from mathutils import Matrix, Vector
from kit import *
from arch import sling_swivel

SC = {'k': 1.0, 'v': 1.3, 'x': 1.15}            # grossezza delle sezioni
OALX = {'k': 1.0, 'v': 1.15, 'x': 1.02}         # lunghezza
MET = {'k': 'parkerized', 'v': 'gunmetal', 'x': 'scrap'}
BAR = {'k': 'blued', 'v': 'blued', 'x': 'steel'}
WOOD = {'k': 'wood', 'v': None, 'x': 'wood_dark'}
PAINT = {'k': 'paint_k', 'v': 'paint_v', 'x': 'scrap_red'}


# ==================================================================================================== utensili
def P(pts, w, bev=0.002, segs=2, x=0.0, angle=25.0):
    return profile(pts, x - w / 2, x + w / 2, bev, segs, angle)


def at_bore(bm, B):
    return translate(bm, (0, B.bore, 0))


def ring(z, r_out, r_in, length, segs=24, y=0.0, sy=1.0):
    """anello (fascetta) attorno all'asse z; sy schiaccia in altezza"""
    bm = lathe([(z - length / 2, r_out), (z + length / 2, r_out)], 'z', segs)
    if r_in > 0: bm = boolean_bm(bm, [cyl((0, 0, z), r_in, length * 2, 'z', segs)])
    transform(bm, Matrix.Diagonal((1, sy, 1, 1)))
    return translate(bm, (0, y, 0))


def strap(B, pts, w, t, mat):
    """cinghia piatta (larga w lungo x, spessa t) lungo una polilinea nel piano yz"""
    P_ = [np.array(p, float) for p in pts]
    n = len(P_)
    verts, faces = [], []
    for i in range(n):
        d = P_[min(i + 1, n - 1)] - P_[max(i - 1, 0)]; d /= np.linalg.norm(d) + 1e-9
        nn = np.array([0.0, -d[2], d[1]])         # normale nel piano yz
        for sx, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            verts.append(tuple(P_[i] + np.array([sx * w / 2, 0, 0]) + nn * sn * t / 2))
    for i in range(n - 1):
        for k in range(4):
            a, b = i * 4 + k, i * 4 + (k + 1) % 4
            faces.append([a, b, b + 4, a + 4])
    faces.append([3, 2, 1, 0]); faces.append([(n - 1) * 4 + k for k in range(4)])
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    for f in faces:
        try: bm.faces.new([vs[i] for i in f])
        except ValueError: pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    B.add(bm, mat)


def sag(p0, p1, depth, n=14):
    """punti di una cinghia che pende fra p0 e p1"""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    return [tuple(p0 + (p1 - p0) * t - np.array([0, depth * math.sin(math.pi * t), 0])) for t in np.linspace(0, 1, n)]


def screw(B, c, r, side=1, mat='blued'):
    """vite a testa tonda con il taglio"""
    B.add(rivet(c, r, (side, 0, 0)), mat)
    B.add(box((c[0] + side * r * 0.45, c[1], c[2]), (r * 0.5, r * 0.32, r * 1.9)), 'blued')


def screws(B, pts, r, side=1, mat='blued'):
    for p in pts: screw(B, p, r, side, mat)


def band(B, z, y, rx, ry, length, mat, bolt=True):
    """fascetta d'acciaio che stringe guardamano e canna"""
    bm = lathe([(z - length / 2, 1.0), (z + length / 2, 1.0)], 'z', 28)
    transform(bm, Matrix.Diagonal((rx, ry, 1, 1)))
    bm = boolean_bm(bm, [transform(lathe([(z - length, 1.0), (z + length, 1.0)], 'z', 28), Matrix.Diagonal((rx - 0.0025, ry - 0.0025, 1, 1)))])
    B.add(translate(bm, (0, y, 0)), mat)
    if bolt: B.add(cyl((0, y - ry - 0.003, z), 0.0032, length * 0.9, 'z', 8), mat)


def trigger_guard(B, zt, top, S, mat, trig='bare'):
    """ponticello e grilletto; zt = grilletto, top = fondo del castello"""
    h, L = 0.026 * S, 0.06 * S
    o = [(zt + L * 0.45, top), (zt + L * 0.5, top - h * 0.4), (zt + L * 0.3, top - h), (zt - L * 0.45, top - h), (zt - L * 0.6, top - h * 0.6), (zt - L * 0.55, top)]
    i_ = [(zt + L * 0.3, top - 0.0001), (zt + L * 0.36, top - h * 0.4), (zt + L * 0.22, top - h + 0.004), (zt - L * 0.38, top - h + 0.004), (zt - L * 0.46, top - h * 0.6), (zt - L * 0.42, top - 0.0001)]
    g = P(o, 0.008 * S, 0.0012)
    g = boolean_bm(g, [P(i_, 0.03, 0.0)])
    B.add(g, mat)
    B.add(P([(zt + 0.004 * S, top), (zt - 0.004 * S, top), (zt - 0.008 * S, top - h * 0.5), (zt - 0.002 * S, top - h * 0.75), (zt + 0.001 * S, top - h * 0.45)], 0.005 * S, 0.0008), trig)


def grip(B, zg, yg, top, S, mat, rake=0.3, panels=None, grooves=True):
    """impugnatura a pistola inclinata; panels = materiale delle guancette (sui fianchi), grooves = scanalature davanti"""
    hgt = top - (yg - 0.055 * S)
    dz = rake * hgt
    wt, wb = 0.036 * S, 0.034 * S
    pts = [(zg - 0.018 * S - dz * 0.35, top), (zg + 0.024 * S - dz * 0.35, top), (zg + 0.03 * S + dz * 0.25, top - hgt * 0.55),
           (zg + 0.028 * S + dz * 0.65, top - hgt + 0.004), (zg + 0.018 * S + dz * 0.65, top - hgt), (zg - 0.02 * S + dz * 0.65, top - hgt),
           (zg - 0.026 * S + dz * 0.6, top - hgt + 0.006), (zg - 0.022 * S + dz * 0.1, top - hgt * 0.5), (zg - 0.022 * S - dz * 0.3, top - 0.01)]
    g = P(pts, 0.028 * S, 0.008 * S, 3)
    cuts = []
    if grooves:
        for k in range(4):
            t = 0.25 + k * 0.17
            zc = zg - 0.024 * S + dz * (t - 0.3); yc = top - hgt * t
            cuts.append(transform(box((0, 0, 0), (0.05, 0.004 * S, 0.008 * S)), Matrix.Translation((0, yc, zc)) @ Matrix.Rotation(-0.3, 4, 'X')))
    B.add(boolean_bm(g, cuts) if cuts else g, mat)
    if panels:
        inner = [(z * 0.8 + (zg + dz * 0.2) * 0.2, y * 0.82 + (top - hgt * 0.5) * 0.18) for z, y in pts]
        for s in (1, -1):
            pnl = P(inner, 0.004, 0.0015, 2, s * 0.0155 * S)
            B.add(pnl, panels)
            screw(B, (s * (0.0175 * S + 0.002), top - hgt * 0.45, zg + dz * 0.15), 0.0028 * S, s)


# ==================================================================================================== pezzi di canna
def barrel(B, z0, z1, rb, mat, taper=True):
    p = [(z0, rb * 0.96), (z0 + 0.003, rb)]
    if taper: p += [(z1 - (z1 - z0) * 0.35, rb * 1.1), (z1 - 0.05, rb * 1.25), (z1 - 0.045, rb * 1.42), (z1, rb * 1.42)]
    else: p += [(z1, rb)]
    bm = lathe(p, 'z', 24)
    bm = boolean_bm(bm, [cyl((0, 0, z0), rb * 0.45, 0.06, 'z', 16)])      # anima
    B.add(at_bore(bm, B), mat)


def front_sight(B, z, h, S, mat, hood=True):
    """mirino a lama con la sua base a fascetta e il tunnel di protezione"""
    B.add(at_bore(ring(z, 0.014 * S, 0.0, 0.018 * S, 20), B), mat)
    B.add(box((0, B.bore + 0.012 * S + h / 2, z), (0.0035 * S, h, 0.008 * S), 0.0006), mat)
    if hood:
        hd = lathe([(z - 0.011 * S, 0.012 * S), (z + 0.011 * S, 0.012 * S)], 'z', 20)
        hd = boolean_bm(hd, [cyl((0, 0, z), 0.0105 * S, 0.05, 'z', 20), box((0, -0.012 * S, z), (0.04, 0.02 * S, 0.05))])
        B.add(translate(hd, (0, B.bore + 0.012 * S + h * 0.45, 0)), mat)


def ladder_sight(B, z, top, S, mat):
    """alzo a ritto graduato (fucili del Regno)"""
    B.add(box((0, top + 0.003 * S, z), (0.022 * S, 0.006 * S, 0.04 * S), 0.0015), mat)
    for s in (1, -1): B.add(box((s * 0.009 * S, top + 0.009 * S, z + 0.012 * S), (0.003 * S, 0.008 * S, 0.012 * S), 0.0008), mat)
    leaf = box((0, 0, 0), (0.016 * S, 0.003 * S, 0.045 * S), 0.0006)
    leaf = boolean_bm(leaf, [box((0, 0, -0.008 * S), (0.008 * S, 0.01, 0.022 * S))])
    transform(leaf, Matrix.Translation((0, top + 0.012 * S, z + 0.012 * S)) @ Matrix.Rotation(0.35, 4, 'X') @ Matrix.Translation((0, 0, -0.022 * S)))
    B.add(leaf, mat)
    B.add(box((0, top + 0.014 * S, z - 0.002 * S), (0.02 * S, 0.006 * S, 0.006 * S), 0.0008), 'bare')


def rail(B, z0, z1, y, S, mat, w=0.021):
    """slitta a denti per ottiche"""
    w *= S
    B.add(box((0, y + 0.003 * S, (z0 + z1) / 2), (w, 0.006 * S, z1 - z0), 0.0008), mat)
    n = int((z1 - z0) / (0.01 * S))
    for i in range(n):
        B.add(box((0, y + 0.0075 * S, z0 + (i + 0.5) * (z1 - z0) / n), (w, 0.003 * S, (z1 - z0) / n * 0.55), 0.0005), mat)


def scope(B, z0, z1, y, S, mat, big=False):
    """cannocchiale: campane, tubo, torrette, anelli e lenti"""
    r = (0.0125 if not big else 0.016) * S
    ro, re = r * (1.75 if big else 1.55), r * 1.4
    p = [(z0, ro * 0.92), (z0 + 0.004, ro), (z0 + 0.05 * S, ro), (z0 + 0.08 * S, r), (z1 - 0.09 * S, r), (z1 - 0.06 * S, re), (z1 - 0.004, re), (z1, re * 0.9)]
    t = lathe(p, 'z', 32)
    t = boolean_bm(t, [cyl((0, 0, z0), ro * 0.82, 0.02, 'z', 28), cyl((0, 0, z1), re * 0.8, 0.02, 'z', 28)])
    B.add(translate(t, (0, y, 0)), mat)
    for z, rr in ((z0 + 0.004, ro * 0.82), (z1 - 0.004, re * 0.8)):
        B.add(cyl((0, y, z), rr, 0.002, 'z', 28), 'glass')
    zm = (z0 + z1) / 2 + 0.01 * S
    B.add(cyl((0, y + r + 0.008 * S, zm), r * 0.62, 0.016 * S, 'y', 18, 0.001), mat)          # torretta d'elevazione
    B.add(cyl((r + 0.008 * S, y, zm), r * 0.62, 0.016 * S, 'x', 18, 0.001), mat)              # deriva
    for k in range(10):
        a = k / 10 * 2 * math.pi
        B.add(box((math.cos(a) * r * 0.62, y + r + 0.009 * S, zm + math.sin(a) * r * 0.62), (0.0016, 0.012 * S, 0.0016)), mat)
    B.add(box((0, y, zm), (r * 2.25, r * 2.25, 0.022 * S), 0.002), mat)                       # sella
    for z in (z0 + 0.075 * S, z1 - 0.085 * S):                                                  # anelli
        B.add(translate(ring(z, r * 1.22, r, 0.012 * S, 24), (0, y, 0)), mat)
        B.add(box((0, (y + B.top) / 2, z), (r * 1.6, y - B.top, 0.012 * S), 0.0012), mat)
        for s in (1, -1): screw(B, (s * r * 0.95, y - r * 0.4, z), 0.0022 * S, s)


def red_dot(B, z, top, S, mat):
    """mirino olografico squadrato con vetro"""
    w, h, L = 0.036 * S, 0.032 * S, 0.05 * S
    hood = box((0, top + 0.004 * S + h / 2, z), (w, h, L), 0.003)
    hood = boolean_bm(hood, [box((0, top + 0.008 * S + h * 0.55, z), (w - 0.008 * S, h - 0.012 * S, L + 0.02))])
    B.add(hood, mat)
    B.add(box((0, top + 0.008 * S + h * 0.55, z - L * 0.2), (w - 0.008 * S, h - 0.012 * S, 0.002)), 'glass')
    B.add(box((w / 2 + 0.003, top + h * 0.6, z + L * 0.15), (0.006, 0.01 * S, 0.012 * S), 0.0012), mat)


def bipod(B, z, S, mat):
    """bipiede ripiegato sotto la canna, gambe verso la bocca"""
    y = B.bore - 0.018 * S
    B.add(box((0, y, z), (0.03 * S, 0.012 * S, 0.02 * S), 0.002), mat)
    for s in (1, -1):
        a = (s * 0.012 * S, y - 0.004, z - 0.004)
        b = (s * 0.016 * S, y - 0.014 * S, z - 0.24 * S)
        B.add(tube([a, b], 0.0045 * S, segs=10), mat)
        B.add(tube([(b[0], b[1], b[2] + 0.06 * S), (b[0], b[1], b[2] + 0.002)], 0.0058 * S, segs=10), 'bare')
        B.add(wedge((b[0], b[1] - 0.002, b[2] - 0.004), (0.012 * S, 0.006 * S), (b[0], b[1] - 0.004, b[2] - 0.022 * S), (0, 0, -1)), mat)


def bayonet(B, z_lug, S, mat):
    """baionetta da trincea sotto la canna, lama oltre la bocca"""
    y = B.bore - 0.018 * S
    L = 0.24 * S
    B.add(box((0, y, z_lug), (0.016 * S, 0.02 * S, 0.03 * S), 0.002), mat)                 # elsa
    B.add(ring(z_lug - 0.012 * S, 0.0105 * S, 0.0085 * S, 0.008 * S, 18, B.bore), mat)    # anello sulla canna
    bl = [(z_lug - 0.015 * S, y + 0.007 * S), (z_lug - 0.015 * S - L * 0.85, y + 0.006 * S), (z_lug - 0.015 * S - L, y - 0.002 * S),
          (z_lug - 0.015 * S - L * 0.8, y - 0.011 * S), (z_lug - 0.015 * S, y - 0.011 * S)]
    B.add(P(bl, 0.006 * S, 0.0012, 1), 'bare')
    B.add(P([(z_lug - 0.015 * S - L * 0.1, y + 0.0035 * S), (z_lug - 0.015 * S - L * 0.7, y + 0.003 * S), (z_lug - 0.015 * S - L * 0.7, y + 0.001 * S), (z_lug - 0.015 * S - L * 0.1, y + 0.001 * S)], 0.0075 * S, 0.0003, 1), 'steel')   # sguscio


# ==================================================================================================== bocche
def muzzle_k(B, zm, rb, S, mat):
    """compensatore a feritoie superiori (le vampe vanno in alto e tengono giu' la canna)"""
    L = 0.055 * S
    r = rb * 1.75
    bm = lathe([(zm, r * 0.9), (zm + 0.004, r), (zm + L, r), (zm + L + 0.01, rb * 1.1)], 'z', 24)
    cuts = [cyl((0, 0, zm), rb * 0.75, L * 2.2, 'z', 18)]
    for i in range(4):
        zc = zm + 0.01 * S + i * 0.011 * S
        cuts.append(box((0, r, zc), (r * 1.2, r * 1.1, 0.0045 * S)))
    B.add(at_bore(boolean_bm(bm, cuts), B), mat)
    return L


def muzzle_v(B, zm, rb, S, mat):
    """freno di bocca squadrato a camere (calibri enormi)"""
    L = 0.085 * S
    w, h = rb * 3.4, rb * 2.8
    bm = zbox_chamfer(w, h, zm, zm + L, rb * 0.5, B.bore)
    cuts = [cyl((0, B.bore, zm + L / 2), rb * 0.8, L * 2, 'z', 18)]
    for i in range(3):
        zc = zm + 0.014 * S + i * 0.024 * S
        cuts.append(box((0, B.bore, zc), (w * 1.5, h * 0.62, 0.011 * S)))
    for i in range(3):
        cuts.append(cyl((0, B.bore + h / 2, zm + 0.015 * S + i * 0.024 * S), rb * 0.28, 0.03, 'y', 10))
    B.add(boolean_bm(bm, cuts), mat)
    for s in (1, -1): screw(B, (s * w / 2, B.bore - h * 0.3, zm + L - 0.008 * S), 0.0025 * S, s, mat)
    return L


def muzzle_x(B, zm, rb, S, mat, rng):
    """bocca di tubo allargata, fascetta stringitubo"""
    L = 0.035 * S
    B.add(at_bore(lathe([(zm, rb * 1.55), (zm + 0.006, rb * 1.5), (zm + L, rb * 1.12)], 'z', 18), B), mat)
    hose_clamp(B, zm + L + 0.02, rb * 1.12, S)
    return L


def hose_clamp(B, z, r, S, y=None):
    y = B.bore if y is None else y
    B.add(translate(ring(z, r + 0.0018, r - 0.0005, 0.009 * S, 22), (0, y, 0)), 'steel')
    B.add(box((0, y + r + 0.004, z), (0.008, 0.008, 0.011 * S), 0.001), 'steel')
    B.add(cyl((0.006, y + r + 0.004, z), 0.0025, 0.012, 'x', 8), 'bare')


def zbox_chamfer(w, h, z0, z1, ch, y):
    """scatola lungo z con gli spigoli lunghi smussati"""
    hw, hh = w / 2, h / 2
    sec = [(-hw, -hh + ch), (-hw + ch, -hh), (hw - ch, -hh), (hw, -hh + ch), (hw, hh - ch), (hw - ch, hh), (-hw + ch, hh), (-hw, hh - ch)]
    bm = profile([(xx, yy) for xx, yy in sec], z0, z1, 0.0012, 1)
    # profile estrude lungo x: ruota perche' l'estrusione vada lungo z
    transform(bm, Matrix.Rotation(math.radians(-90), 4, 'Y'))
    # dopo la rotazione: (x, y, z) <- (-z, y, x): rimette la sezione al suo posto
    return translate(bm, (0, y, 0))


# ==================================================================================================== caricatori
def box_mag(B, z, top, S, mat, length, curve=0.12, thick=0.024, width=0.022):
    L, t = length * S, thick * S
    n = 6
    front, back = [], []
    for i in range(n + 1):
        u = i / n
        dz = curve * L * u * u
        y = top - L * u
        front.append((z - t / 2 - dz, y)); back.append((z + t / 2 - dz, y))
    pts = front + back[::-1]
    B.add(P(pts, width * S, 0.0025, 2), mat)
    for i in range(1, n):                                                  # costole di rinforzo
        u = i / n * 0.9
        dz = curve * L * u * u
        B.add(box((0, top - L * u, z - dz), (width * S + 0.002, 0.003 * S, t * 0.92), 0.0008), mat)
    dz = curve * L
    B.add(box((0, top - L - 0.004 * S, z - dz), (width * S + 0.004, 0.008 * S, t + 0.008 * S), 0.0018), mat)   # fondello
    return top - L


def drum_mag(B, z, top, S, mat, r=0.06):
    r *= S
    c = (0, top - r - 0.012 * S, z)
    d = cyl(c, r, 0.05 * S, 'x', 40, 0.004)
    d = boolean_bm(d, [cyl((0.025 * S, c[1], z), r * 0.75, 0.004, 'x', 40)])
    B.add(d, mat)
    B.add(cyl((0.026 * S, c[1], z), r * 0.18, 0.01 * S, 'x', 20, 0.001), 'bare')                # chiave di carica
    B.add(box((0.03 * S, c[1], z), (0.01 * S, 0.008 * S, r * 0.32), 0.001), 'bare')
    for k in range(12):
        a = k / 12 * 2 * math.pi
        B.add(box((0.0255 * S, c[1] + math.sin(a) * r * 0.86, z + math.cos(a) * r * 0.86), (0.003, 0.006 * S, 0.006 * S), 0.0008), mat)
    B.add(box((0, top - 0.008 * S, z), (0.026 * S, 0.02 * S, 0.03 * S), 0.002), mat)            # collo


def belt(B, start, end, S, n=10):
    """nastro di cartucce che pende dalla mitragliatrice nella cassetta"""
    pts = sag(start, end, 0.05 * S, n)
    for p in pts[:-1]:
        x, y, z = p
        B.add(cyl((x, y, z), 0.0052 * S, 0.06 * S, 'x', 10), 'brass')
        B.add(lathe([(x + 0.03 * S, 0.0052 * S), (x + 0.042 * S, 0.0035 * S), (x + 0.046 * S, 0.0)], 'x', 10, (0, y, z)), 'copper')
        B.add(box((x - 0.012 * S, y, z), (0.008 * S, 0.012 * S, 0.012 * S), 0.0008), 'steel')


# ==================================================================================================== fucili
SPEC = {   # lunghezza totale, castello, raggio canna, caricatore
    'auto':    (1.00, 0.20, 0.0105),
    'heavy':   (1.12, 0.22, 0.011),
    'bolt':    (1.15, 0.21, 0.0098),
    'sniper':  (1.25, 0.22, 0.0105),
    'shotgun': (1.00, 0.20, 0.0105),
    'mg':      (1.22, 0.30, 0.011),
    'crude':   (1.02, 0.20, 0.0115),
}


def rifle3(B, lay, st, rng, kind='auto', drum=False):
    S = SC[st]
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.05, -0.3])
    gz, gy = float(gR[2]), float(gR[1])
    oal, Lrec, rb = SPEC[kind]
    oal *= OALX[st]; Lrec *= S; rb *= S
    zb = gz + 0.30 * min(S, 1.15)                 # calciolo
    zm = zb - oal                                 # bocca
    B.muzzle = (0.0, bore, zm)
    met, bar, wood, paint = MET[st], BAR[st], WOOD[st], PAINT[st]
    rtop, rbot = bore + 0.022 * S, bore - 0.03 * S
    if kind == 'mg': rtop += 0.008 * S
    rw = (0.032 if st == 'k' else 0.036) * S
    zr0 = gz + 0.055 * S
    zr1 = min(zr0 - Lrec, float(gL[2]) + 0.06)
    B.top = rtop

    # ------------------------------------------------------------------ castello
    ch = 0.006 * S
    if st == 'x':
        pts = [(zr1, rbot + 0.002), (zr1 - 0.004, rtop - 0.004), (zr1 + 0.01, rtop + 0.002), (zr0 - 0.008, rtop), (zr0 + 0.004, rtop - 0.012), (zr0, rbot + 0.006), (zr1 + 0.02, rbot - 0.002)]
        rec = P(pts, rw, 0.0015, 1)
    else:
        pts = [(zr1, rbot + ch), (zr1, rtop - ch), (zr1 + ch, rtop), (zr0 - 0.012 * S, rtop), (zr0, rtop - 0.01 * S), (zr0, rbot), (zr1 + ch, rbot)]
        rec = P(pts, rw, 0.0035 * S, 2)
    zp = zr1 + Lrec * 0.52                        # finestra d'espulsione
    cuts = [box((rw / 2, bore + 0.006 * S, zp), (0.014 * S, 0.014 * S, 0.06 * S), 0.0015),
            box((rw / 2, bore - 0.008 * S, zr1 + Lrec * 0.45), (0.008 * S, 0.0045 * S, Lrec * 0.5))]      # feritoia della leva
    if st == 'v':
        for s in (1, -1):
            for i in range(3):
                cuts.append(box((s * rw / 2, rbot + 0.01 * S, zr1 + 0.03 * S + i * 0.035 * S), (0.006 * S, 0.008 * S, 0.026 * S), 0.0015))
    B.add(boolean_bm(rec, cuts), met)
    # otturatore che si vede dalla finestra
    B.add(box((rw / 2 - 0.004 * S, bore + 0.006 * S, zp), (0.006 * S, 0.012 * S, 0.056 * S), 0.0012), 'bare')
    B.add(box((rw / 2 - 0.001 * S, bore + 0.009 * S, zp + 0.012 * S), (0.003, 0.003 * S, 0.02 * S), 0.0005), 'bare')
    # deflettore dei bossoli dietro la finestra
    B.add(P([(zp + 0.03 * S, bore + 0.013 * S), (zp + 0.042 * S, bore + 0.013 * S), (zp + 0.042 * S, bore - 0.001 * S)], 0.006 * S, 0.0008, 1, rw / 2 + 0.003 * S), met)
    # leva d'armamento
    if kind in ('bolt', 'sniper'):
        zh = zr0 - 0.035 * S
        B.add(lathe([(zh - 0.035 * S, 0.0075 * S), (zh + 0.03 * S, 0.0075 * S)], 'z', 18, (0, bore + 0.004 * S, 0)), 'bare')   # corpo dell'otturatore
        B.add(tube([(rw / 2 - 0.002, bore + 0.004 * S, zh), (rw / 2 + 0.018 * S, bore - 0.006 * S, zh + 0.006 * S), (rw / 2 + 0.03 * S, bore - 0.02 * S, zh + 0.01 * S)], 0.0032 * S, segs=10), 'bare')
        B.add(lathe([(-0.009 * S, 0.0), (-0.007 * S, 0.006 * S), (0.0, 0.0085 * S), (0.007 * S, 0.006 * S), (0.009 * S, 0.0)], 'y', 16, (rw / 2 + 0.031 * S, bore - 0.026 * S, zh + 0.01 * S)), 'bare')
    elif kind != 'shotgun':
        zh = zr1 + Lrec * 0.66
        B.add(box((rw / 2 + 0.004 * S, bore - 0.008 * S, zh), (0.008 * S, 0.006 * S, 0.012 * S), 0.0012), 'bare')
        B.add(cyl((rw / 2 + 0.012 * S, bore - 0.008 * S, zh), 0.0065 * S, 0.014 * S, 'x', 16, 0.0015), 'bare')
    # viti e perni sui fianchi
    for s in (1, -1):
        screws(B, [(s * rw / 2, rbot + 0.008 * S, zr1 + Lrec * t) for t in (0.15, 0.85)], 0.0026 * S, s)
        B.add(cyl((s * rw / 2, rbot + 0.016 * S, zr0 - 0.02 * S), 0.0028 * S, 0.003, 'x', 12), 'bare')
    if st == 'v':   # targhetta del numero di serie e strisce di fazione
        B.add(box((-rw / 2 - 0.001, rtop - 0.014 * S, zr1 + Lrec * 0.5), (0.002, 0.01 * S, 0.05 * S), 0.0006), 'brass')
        for s in (1, -1):
            B.add(box((s * (rw / 2 + 0.0012), rbot + 0.006 * S, zr1 + Lrec * 0.3), (0.0024, 0.006 * S, Lrec * 0.45), 0.0005), paint)
    if st == 'x':   # lamiere saldate e chiodi
        for s in (1, -1):
            pl = box((s * (rw / 2 + 0.002), bore + rng.uniform(-0.006, 0.004), zr1 + Lrec * rng.uniform(0.35, 0.65)), (0.003, 0.03 * S, Lrec * rng.uniform(0.35, 0.55)), 0.0008, 1)
            B.add(pl, 'scrap_red' if s > 0 else 'scrap')
            for k in range(5):
                B.add(rivet((s * (rw / 2 + 0.0045), bore + rng.uniform(-0.012, 0.012) * S, zr1 + Lrec * rng.uniform(0.2, 0.8)), 0.0032 * S, (s, 0, 0)), 'scrap')

    # ------------------------------------------------------------------ canna, bocca, mirini
    if st == 'k': md = muzzle_k(B, zm, rb, S, met) if kind not in ('shotgun', 'bolt') else 0.0
    elif st == 'v': md = muzzle_v(B, zm, rb, S, met) if kind != 'shotgun' else 0.0
    else: md = muzzle_x(B, zm, rb, S, 'scrap', rng)
    if kind == 'bolt' and st == 'k':
        md = 0.0
        B.add(at_bore(lathe([(zm, rb * 0.95), (zm + 0.002, rb * 1.05), (zm + 0.02, rb * 1.05)], 'z', 22), B), bar)
    barrel(B, zm + md, zr1, rb, bar if st != 'x' else 'steel', taper=(st != 'x'))
    if st == 'x':
        for z in np.linspace(zm + md + 0.06, zr1 - 0.05, 3): hose_clamp(B, z, rb, S)

    zhg0 = max(float(gL[2]) - 0.22, zm + md + 0.16 * S)    # davanti del guardamano
    if st == 'v' and kind != 'mg': zhg0 = zm + md + 0.035 * S   # Vanguardia: la camicia copre la canna fino al freno

    # ------------------------------------------------------------------ guardamano / camicia
    if kind == 'mg':
        jr = rb * 2.4
        jk = lathe([(zhg0 - 0.04, jr * 0.85), (zhg0 - 0.03, jr), (zr1, jr)], 'z', 28)
        cuts = [cyl((0, 0, (zhg0 + zr1) / 2), jr - 0.0025, abs(zr1 - zhg0) + 0.2, 'z', 28)]
        n = int((zr1 - zhg0 + 0.02) / (0.026 * S))
        for i in range(n):
            zc = zhg0 - 0.015 + (i + 0.5) * (zr1 - zhg0 + 0.01) / n
            cuts.append(cyl((0, 0, zc), jr * 0.32, jr * 3, 'x', 12))
            cuts.append(cyl((0, 0, zc + 0.013 * S), jr * 0.32, jr * 3, 'y', 12))
        B.add(at_bore(boolean_bm(jk, cuts), B), met)
        # maniglia di trasporto sulla camicia
        hz = (zhg0 + zr1) / 2 + 0.03
        B.add(box((0, bore + jr + 0.004, hz), (0.014 * S, 0.008 * S, 0.02 * S), 0.0015), met)
        B.add(tube([(0, bore + jr + 0.006, hz - 0.004), (0.03 * S, bore + jr + 0.04 * S, hz - 0.02 * S), (0.03 * S, bore + jr + 0.045 * S, hz + 0.06 * S), (0.0, bore + jr + 0.008, hz + 0.06 * S)], 0.005 * S, segs=12), met)
        B.add(tube([(0.03 * S, bore + jr + 0.042 * S, hz - 0.01 * S), (0.03 * S, bore + jr + 0.046 * S, hz + 0.05 * S)], 0.009 * S, segs=14), wood or 'rubber')
        bipod(B, zhg0 - 0.02, S, met)
    elif st == 'v':
        hw, hh = 0.046 * S, 0.044 * S
        sh = zbox_chamfer(hw, hh, zhg0, zr1 + 0.004, 0.012 * S, bore - 0.004 * S)
        cuts = []
        n = int((zr1 - zhg0) / (0.03 * S))
        for i in range(n):
            zc = zhg0 + 0.02 * S + i * (zr1 - zhg0 - 0.03 * S) / max(n, 1)
            cuts.append(box((0, bore + 0.004 * S, zc), (hw * 1.5, 0.012 * S, 0.012 * S), 0.002))
        cuts.append(cyl((0, bore, (zhg0 + zr1) / 2), rb * 1.5, zr1 - zhg0 + 0.1, 'z', 20))
        B.add(boolean_bm(sh, cuts), met)
        # impugnatura anteriore verticale
        fz, fy = float(gL[2]), bore - 0.004 * S - hh / 2
        B.add(P([(fz - 0.018 * S, fy), (fz + 0.018 * S, fy), (fz + 0.022 * S, fy - 0.09 * S), (fz - 0.014 * S, fy - 0.09 * S)], 0.03 * S, 0.006 * S, 2), 'rubber')
        for k in range(4): B.add(box((0, fy - 0.025 * S - k * 0.018 * S, fz + 0.002 * S), (0.032 * S, 0.004 * S, 0.034 * S), 0.0012), met)
        if kind in ('heavy', 'sniper'): bipod(B, zhg0 + 0.03, S, met)
    elif st == 'k':
        if kind == 'shotgun':
            # scudo termico forato sopra la canna, serbatoio tubolare, pompa
            hs = lathe([(zhg0 - 0.02, rb * 2.0), (zr1, rb * 2.0)], 'z', 28)
            cuts = [cyl((0, 0, 0), rb * 1.85, 2, 'z', 28), box((0, -rb * 2.2, 0), (0.1, rb * 3, 2))]
            for i in range(int((zr1 - zhg0) / 0.022)):
                for a in (-0.7, 0.0, 0.7):
                    c = cyl((0, 0, 0), 0.0042, 0.06, 'y', 10)
                    transform(c, Matrix.Translation((0, 0, zhg0 + 0.004 + i * 0.022)) @ Matrix.Rotation(a, 4, 'Z'))
                    cuts.append(c)
            B.add(at_bore(boolean_bm(hs, cuts), B), met)
            ty = bore - rb - 0.011 * S
            B.add(lathe([(zm + 0.03, 0.009 * S), (zm + 0.034, 0.0105 * S), (zr1, 0.0105 * S)], 'z', 20, (0, ty, 0)), bar)
            pz = float(gL[2])
            pump = lathe([(pz - 0.08, 0.016 * S), (pz - 0.072, 0.02 * S), (pz + 0.072, 0.02 * S), (pz + 0.08, 0.016 * S)], 'z', 28)
            pump = boolean_bm(pump, [ring(pz - 0.06 + i * 0.012, 0.03, 0.0195 * S, 0.0045, 28) for i in range(11)])
            B.add(translate(pump, (0, ty, 0)), wood)
            bayonet(B, zm + 0.04, S, met)
        else:
            # guardamano di legno inferiore e superiore, con le fascette
            hb, ht = bore - 0.026 * S, bore + 0.006 * S
            lo = P([(zhg0, hb + 0.012), (zhg0 + 0.012, hb), (zr1 + 0.002, hb), (zr1 + 0.002, ht), (zhg0, ht)], 0.038 * S, 0.008 * S, 3)
            lo = boolean_bm(lo, [cyl((0, bore, (zhg0 + zr1) / 2), rb * 1.4, abs(zr1 - zhg0) + 0.1, 'z', 20)])
            B.add(lo, wood)
            up = P([(zhg0 + 0.05, bore + 0.004), (zhg0 + 0.06, bore + rb * 1.9), (zr1 - 0.004, bore + rb * 1.9), (zr1 - 0.004, bore + 0.004)], 0.03 * S, 0.006 * S, 3)
            up = boolean_bm(up, [cyl((0, bore, (zhg0 + zr1) / 2), rb * 1.25, abs(zr1 - zhg0) + 0.1, 'z', 20)] +
                            [box((0, bore + rb * 1.9, zhg0 + 0.08 + i * 0.03), (0.04, 0.008, 0.012), 0.002) for i in range(int((zr1 - zhg0 - 0.1) / 0.03))])
            B.add(up, wood)
            band(B, zhg0 + 0.016, bore - 0.01 * S, 0.021 * S, 0.02 * S, 0.012 * S, met)
            band(B, (zhg0 + zr1) / 2 + 0.03, bore - 0.01 * S, 0.021 * S, 0.02 * S, 0.01 * S, met)
            if kind == 'auto':     # impugnatura anteriore di legno, verticale
                fz, fy = float(gL[2]), hb
                B.add(P([(fz - 0.02, fy + 0.004), (fz + 0.02, fy + 0.004), (fz + 0.024, fy - 0.035), (fz + 0.018, fy - 0.085), (fz - 0.016, fy - 0.085), (fz - 0.02, fy - 0.04)], 0.032, 0.009, 3), wood)
                B.add(ring(fz + 0.004, 0.0175, 0.0, 0.008, 20, fy - 0.08), met)
                for k in range(5):
                    B.add(box((0, fy - 0.02 - k * 0.012, fz - 0.019), (0.034, 0.003, 0.004), 0.0006), 'wood_dark')
            if kind in ('auto', 'heavy'):
                bayonet(B, zm + md + 0.03, S, met)
            # cinghia di cuoio dalla fascetta al calcio
            sw0 = (0.0, bore - 0.034 * S, zhg0 + 0.02)
            sw1 = (0.0, rbot - 0.105, zb - 0.09)
            sling_swivel(B, sw0[2], sw0[1] + 0.006, met)
            strap(B, sag(sw0, sw1, 0.028, 16), 0.024, 0.0035, 'leather')
    else:   # rottami: tubo con straccio avvolto e filo
        B.add(at_bore(lathe([(zhg0, rb * 2.1), (zr1, rb * 2.1)], 'z', 14), B), 'scrap')
        B.add(at_bore(helix((0, 0, (zhg0 + zr1) / 2), rb * 2.25, 0.012, (zr1 - zhg0) * 0.7, 0.004, 'z', 8), B), 'cloth')
        for z in (zhg0 + 0.01, zr1 - 0.01): B.add(at_bore(helix((0, 0, z), rb * 2.4, 0.003, 0.012, 0.0012), B), 'steel')
        fz, fy = float(gL[2]), bore - rb * 2.1
        B.add(P([(fz - 0.018, fy + 0.004), (fz + 0.018, fy + 0.004), (fz + 0.02, fy - 0.08), (fz - 0.016, fy - 0.08)], 0.03, 0.002, 1), 'wood_dark')
        for k in range(3): B.add(rivet((0.016, fy - 0.02 - k * 0.022, fz), 0.003, (1, 0, 0)), 'scrap')

    # gas
    if kind in ('auto', 'heavy', 'mg') and st != 'x':
        gzz = zhg0 + 0.01 if kind != 'mg' else zm + md + 0.05
        B.add(at_bore(box((0, rb * 1.9, gzz), (rb * 2.4, rb * 2.2, 0.026 * S), 0.0025), B), met)
        B.add(at_bore(lathe([(gzz, 0.005 * S), (zr1, 0.005 * S)], 'z', 14, (0, rb * 2.2, 0)), B), met)
    # mirini
    if kind in ('sniper',) or (kind == 'bolt' and st != 'x'):
        if kind == 'bolt' and st == 'k': front_sight(B, zm + 0.02, 0.012, S, met)
        scope(B, zr1 + 0.02, zr0 + 0.02, rtop + 0.03 * S, S, met if st != 'k' else 'blued', big=(st == 'v'))
    elif st == 'v':
        rail(B, zr1 + 0.01, zr0 - 0.02, rtop, S, met)
        red_dot(B, (zr1 + zr0) / 2, rtop + 0.009 * S, S, met)
    elif st == 'k':
        if kind == 'mg':
            ladder_sight(B, zr1 + 0.03, rtop, S, met)
            front_sight(B, zhg0 - 0.03, 0.016, S, met)
        else:
            ladder_sight(B, zr0 - 0.05 * S, rtop, S, met)
            front_sight(B, zm + md + 0.018, 0.012 if kind != 'shotgun' else 0.004, S, met, hood=(kind != 'shotgun'))
    else:
        B.add(tube([(0, rtop, zr0 - 0.04), (0, rtop + 0.014, zr0 - 0.045), (0.004, rtop + 0.02, zr0 - 0.04)], 0.0018, segs=6), 'steel')   # chiodo piegato
        B.add(box((0, bore + rb + 0.006, zm + md + 0.02), (0.004, 0.012, 0.006), 0.0005), 'scrap')

    # ------------------------------------------------------------------ alimentazione
    zmag = zr1 + Lrec * 0.3
    if kind == 'mg':
        # coperchio d'alimentazione incernierato, nastro che entra da sinistra, cassetta appesa
        B.add(box((0, rtop + 0.006 * S, zr1 + Lrec * 0.42), (rw + 0.004, 0.012 * S, Lrec * 0.55), 0.003), met)
        B.add(cyl((0, rtop + 0.006 * S, zr1 + Lrec * 0.7), 0.0045 * S, rw + 0.01, 'x', 12), 'bare')
        B.add(box((-rw / 2 - 0.012 * S, bore + 0.002, zr1 + Lrec * 0.42), (0.024 * S, 0.016 * S, 0.06 * S), 0.002), met)   # finestra del nastro
        bx, by = -rw / 2 - 0.07 * S, rbot - 0.09 * S
        cb = box((bx, by, zr1 + Lrec * 0.4), (0.1 * S, 0.12 * S, 0.17 * S), 0.004)
        B.add(cb, met if st != 'k' else 'paint_k')
        B.add(box((bx, by + 0.062 * S, zr1 + Lrec * 0.4), (0.104 * S, 0.008 * S, 0.174 * S), 0.002), met)
        B.add(tube([(bx, by + 0.066 * S, zr1 + Lrec * 0.4 - 0.05 * S), (bx, by + 0.085 * S, zr1 + Lrec * 0.4 - 0.03 * S), (bx, by + 0.085 * S, zr1 + Lrec * 0.4 + 0.03 * S), (bx, by + 0.066 * S, zr1 + Lrec * 0.4 + 0.05 * S)], 0.004 * S, segs=8), met)
        B.add(box((bx + 0.051 * S, by + 0.03 * S, zr1 + Lrec * 0.4), (0.004, 0.024 * S, 0.03 * S), 0.001), 'bare')   # chiusura
        belt(B, (-rw / 2 - 0.02 * S, bore - 0.002, zr1 + Lrec * 0.42), (bx + 0.02 * S, by + 0.06 * S, zr1 + Lrec * 0.42), S, 9)
    elif kind == 'shotgun':
        if st == 'v': box_mag(B, zmag, rbot, S, met, 0.12, 0.0, 0.044, 0.04)
        else:   # finestra di caricamento e cane esterno
            B.add(box((0, rbot - 0.002, zr1 + Lrec * 0.4), (rw * 0.7, 0.006, Lrec * 0.4), 0.002), 'bare')
            B.add(P([(zr0 - 0.01, rtop - 0.008), (zr0 + 0.004, rtop + 0.006), (zr0 + 0.012, rtop + 0.008), (zr0 + 0.008, rtop - 0.004), (zr0 + 0.002, rtop - 0.014)], 0.007, 0.001, 1), 'bare')
    elif kind in ('bolt', 'sniper'):
        B.add(box((0, rbot - 0.006 * S, zmag), (rw * 0.9, 0.014 * S, 0.075 * S), 0.003), met)      # serbatoio interno
        if st == 'v': box_mag(B, zmag, rbot, S, met, 0.075, 0.0, 0.03, 0.026)
    elif drum:
        drum_mag(B, zmag, rbot, S, met)
    elif st == 'v':
        box_mag(B, zmag, rbot, S, met, 0.13, 0.04, 0.036, 0.03)
    elif st == 'k':
        box_mag(B, zmag, rbot, S, met, 0.13, 0.14, 0.036, 0.025)
    else:
        B.add(cyl((-rw / 2 - 0.045 * S, bore, zmag), 0.04 * S, 0.06 * S, 'y', 20, 0.003), 'scrap_red')      # barattolo laterale
        B.add(box((-rw / 2 - 0.01 * S, bore, zmag), (0.03 * S, 0.02 * S, 0.03 * S), 0.0015), 'scrap')
    if kind not in ('mg', 'shotgun', 'bolt', 'sniper') and not drum:
        B.add(box((rw / 2 + 0.002, rbot - 0.004, zmag + 0.03 * S), (0.004, 0.008 * S, 0.01 * S), 0.0008), 'bare')   # sgancio

    # ------------------------------------------------------------------ grilletto, impugnatura, calcio
    zt = gz - 0.045 * S
    trigger_guard(B, zt, rbot, S, met)
    gmat = {'k': wood, 'v': 'rubber', 'x': 'wood_dark'}[st]
    grip(B, gz, gy, rbot + 0.002, S, gmat, 0.28, panels=None, grooves=(st != 'x'))
    stock(B, st, kind, zr0, zb, rtop, rbot, gz, S, wood, met, rng)
    return B


def stock(B, st, kind, zr0, zb, rtop, rbot, gz, S, wood, met, rng):
    th = 0.14 * min(S, 1.15)          # altezza del calciolo
    if st == 'k':
        top0 = rtop - 0.004
        pts = [(zr0 - 0.004, top0), (zb - 0.02, top0 - 0.016), (zb, top0 - 0.02), (zb, top0 - 0.02 - th), (zb - 0.03, top0 - 0.02 - th + 0.006),
               (gz + 0.07, rbot - 0.03), (zr0 - 0.004, rbot)]
        s = P(pts, 0.044, 0.016, 4)
        B.add(s, wood)
        bp = P([(zb, top0 - 0.019), (zb + 0.008, top0 - 0.021), (zb + 0.008, top0 - 0.02 - th + 0.002), (zb, top0 - 0.02 - th + 0.002)], 0.042, 0.003, 2)
        B.add(bp, met)                                                                                          # calciolo d'acciaio
        for y in (top0 - 0.03, top0 - th + 0.006): B.add(rivet((0, y, zb + 0.008), 0.003, (0, 0, 1)), 'bare')
        sling_swivel(B, zb - 0.09, rbot - 0.098, met)
        # disco del reparto incassato nel calcio
        B.add(cyl((0.0215, top0 - 0.06, zb - 0.12), 0.012, 0.002, 'x', 24), 'brass')
    elif st == 'v':
        top0 = rtop - 0.004 * S
        pts = [(zr0 - 0.004, top0), (zb - 0.03 * S, top0 - 0.006 * S), (zb - 0.03 * S, top0 - th * 1.05), (gz + 0.08 * S, rbot - 0.025 * S), (zr0 - 0.004, rbot)]
        s = P(pts, 0.04 * S, 0.006 * S, 2)
        s = boolean_bm(s, [P([(zr0 + 0.05 * S, top0 - 0.022 * S), (zb - 0.06 * S, top0 - 0.026 * S), (zb - 0.06 * S, top0 - th * 0.72), (zr0 + 0.08 * S, top0 - th * 0.42)], 0.1, 0.0, 1)])
        B.add(s, met)
        B.add(P([(zb - 0.03 * S, top0 - 0.004 * S), (zb, top0 - 0.004 * S), (zb + 0.004, top0 - th * 0.5), (zb, top0 - th * 1.07), (zb - 0.03 * S, top0 - th * 1.07)], 0.042 * S, 0.008 * S, 3), 'rubber')
        B.add(box((0, top0 + 0.008 * S, zb - 0.1 * S), (0.034 * S, 0.016 * S, 0.11 * S), 0.004), 'rubber')         # appoggio per la guancia
        for s_ in (1, -1): screws(B, [(s_ * 0.0205 * S, top0 - 0.01 * S, zb - z) for z in (0.06 * S, 0.14 * S)], 0.0028 * S, s_)
    else:   # asse di legno inchiodata a un tubo
        B.add(lathe([(zr0 - 0.01, 0.009 * S), (zb - 0.02, 0.009 * S)], 'z', 12, (0, rtop - 0.02 * S, 0)), 'scrap')
        y0 = rtop - 0.02 * S
        pl = P([(zr0 + 0.03, y0 + 0.012), (zb - 0.02, y0 + 0.004), (zb - 0.02, y0 - 0.04), (zr0 + 0.03, y0 - 0.02)], 0.03 * S, 0.0015, 1)
        transform(pl, Matrix.Rotation(rng.uniform(-0.02, 0.02), 4, 'X'))
        B.add(pl, 'wood_dark')                                                                    # asse
        B.add(P([(zb - 0.024, y0 + 0.012), (zb + 0.004, y0 + 0.01), (zb + 0.006, y0 - th), (zb - 0.022, y0 - th + 0.004)], 0.04 * S, 0.0015, 1), 'wood_dark')   # calciolo
        B.add(tube([(0, y0 - th + 0.01, zb - 0.02), (0, rbot - 0.04, gz + 0.05)], 0.007 * S, segs=10), 'scrap')    # puntone
        for p_ in ((0, y0 - th + 0.01, zb - 0.02), (0, rbot - 0.04, gz + 0.05)): B.add(rivet((0.016 * S, p_[1], p_[2]), 0.004, (1, 0, 0)), 'scrap')
        for z in np.linspace(zr0 + 0.1, zb - 0.03, 4):
            for s_ in (1, -1): B.add(rivet((s_ * 0.0165 * S, rtop - 0.02 * S, z), 0.0035, (s_, 0, 0)), 'scrap')
        B.add(helix((0, rtop - 0.02 * S, zr0 + 0.04), 0.012 * S, 0.0035, 0.03, 0.0014), 'steel')


# ==================================================================================================== pistole
def pistol3(B, lay, st, rng, kind='auto'):
    """'auto' pistola semiautomatica a carrello, 'heavy' revolver pesante, 'energy' pistola a impulso, 'crude' tubo"""
    S = SC[st] * (1.1 if kind == 'heavy' and st == 'v' else 1.0)
    B.bore = bore = lay.bore
    gz, gy = float(lay.gR[2]), float(lay.gR[1])
    oal = {'auto': 0.23, 'heavy': 0.29, 'energy': 0.27, 'crude': 0.3}[kind] * OALX[st]
    zr = gz + 0.04 * S
    zm = zr - oal
    B.muzzle = (0.0, bore, zm)
    met = MET[st] if st != 'k' else 'blued'
    wood = WOOD[st] or 'rubber'
    B.top = bore + 0.016 * S
    if kind == 'auto':
        ys1, ys0, w = bore + 0.015 * S, bore - 0.011 * S, 0.023 * S
        sl = P([(zm, ys0), (zm, ys1 - 0.004 * S), (zm + 0.008 * S, ys1), (zr - 0.004, ys1), (zr, ys1 - 0.004 * S), (zr, ys0)], w, 0.0025 * S, 2)
        cuts = [box((w / 2, bore + 0.006 * S, zr - oal * 0.42), (0.012 * S, 0.012 * S, 0.034 * S), 0.001)]
        for s in (1, -1):
            for i in range(8): cuts.append(box((s * w / 2, bore + 0.002 * S, zr - 0.008 * S - i * 0.0045 * S), (0.003, 0.02 * S, 0.0018 * S)))
        cuts.append(cyl((0, bore, zm), 0.0065 * S, 0.01, 'z', 16))
        B.add(boolean_bm(sl, cuts), met)
        B.add(at_bore(lathe([(zm + 0.001, 0.0062 * S), (zm + 0.012, 0.0062 * S)], 'z', 18), B), 'bare')     # canna che si vede in bocca
        B.add(box((w / 2 - 0.003, bore + 0.006 * S, zr - oal * 0.42), (0.004, 0.01 * S, 0.032 * S), 0.0008), 'bare')
        fb = bore - 0.026 * S
        B.add(P([(zm + 0.012 * S, ys0), (zm + 0.012 * S, fb + 0.004), (zm + 0.02 * S, fb), (zr - 0.01, fb), (zr + 0.012 * S, ys0 - 0.002)], w * 0.92, 0.002 * S, 2), met)   # fusto
        B.add(P([(zr - 0.006, ys0 + 0.004), (zr + 0.006 * S, ys0 + 0.012 * S), (zr + 0.014 * S, ys0 + 0.01 * S), (zr + 0.01 * S, ys0 - 0.004)], 0.008 * S, 0.001, 1), 'bare')   # cane
        B.add(box((0, ys1 + 0.003 * S, zm + 0.008 * S), (0.003 * S, 0.006 * S, 0.006 * S), 0.0005), met)
        B.add(P([(zr - 0.012 * S, ys1), (zr - 0.002, ys1), (zr - 0.002, ys1 + 0.007 * S), (zr - 0.012 * S, ys1 + 0.006 * S)], 0.016 * S, 0.0008, 1), met)
        for s in (-1,):
            B.add(box((s * (w * 0.46 + 0.0015), fb + 0.006 * S, zr - oal * 0.45), (0.003, 0.005 * S, 0.03 * S), 0.0008), met)   # leva d'arresto
            B.add(box((s * (w * 0.46 + 0.0015), ys0 - 0.004 * S, zr - 0.01 * S), (0.003, 0.006 * S, 0.014 * S), 0.0008), met)   # sicura
        trigger_guard(B, gz - 0.04 * S, fb, S * 0.9, met)
        grip(B, gz, gy, fb + 0.002, S * 0.86, met, 0.2, panels=wood if st == 'k' else 'rubber', grooves=False)
        by = gy - 0.055 * S * 0.86
        B.add(box((0, by - 0.004, gz + 0.012 * S), (0.026 * S, 0.008 * S, 0.034 * S), 0.0015), met)     # fondello del caricatore
        if st == 'k': B.add(translate(transform(ring(0, 0.006, 0.0042, 0.003, 14), Matrix.Rotation(math.pi / 2, 4, 'X')), (0, by - 0.012, gz + 0.026)), 'steel')
        if st == 'v':
            B.add(box((0, ys0 - 0.008 * S, zm + 0.03 * S), (w * 0.9, 0.006 * S, 0.04 * S), 0.001), met)
            B.add(box((w / 2 + 0.001, ys1 - 0.006 * S, zm + 0.05 * S), (0.002, 0.004 * S, 0.05 * S), 0.0004), PAINT[st])
    elif kind == 'heavy':
        rc, Lc = 0.021 * S, 0.044 * S
        cz = gz - 0.035 * S                       # centro del tamburo
        cy = bore - rc * 0.62
        fb = cy - rc - 0.006 * S
        fr = P([(cz - Lc / 2 - 0.012 * S, bore + 0.008 * S), (cz - Lc / 2 - 0.012 * S, fb + 0.01 * S), (cz - Lc / 2 + 0.004, fb), (zr - 0.004, fb), (zr + 0.012 * S, cy), (zr + 0.004, bore + 0.014 * S), (zr - 0.02 * S, bore + 0.018 * S), (cz - Lc / 2, bore + 0.018 * S)], 0.026 * S, 0.003 * S, 2)
        fr = boolean_bm(fr, [box((0, cy, cz), (0.06, rc * 2.15, Lc + 0.002))])
        B.add(fr, met)
        cyl_ = lathe([(cz - Lc / 2, rc * 0.92), (cz - Lc / 2 + 0.004, rc), (cz + Lc / 2 - 0.003, rc), (cz + Lc / 2, rc * 0.94)], 'z', 36)
        cuts = []
        for k in range(6):
            a = k / 6 * 2 * math.pi + math.pi / 6
            cuts.append(cyl((math.cos(a) * rc * 1.12, math.sin(a) * rc * 1.12, cz + 0.006 * S), rc * 0.3, Lc * 0.62, 'z', 14))
            b = k / 6 * 2 * math.pi + math.pi / 2
            cuts.append(cyl((math.cos(b) * rc * 0.58, math.sin(b) * rc * 0.58, cz - Lc / 2), rc * 0.24, 0.016 * S, 'z', 14))
        B.add(translate(boolean_bm(cyl_, cuts), (0, cy, 0)), 'bare' if st == 'k' else met)
        for k in range(6):
            b = k / 6 * 2 * math.pi + math.pi / 2
            B.add(cyl((math.cos(b) * rc * 0.58, cy + math.sin(b) * rc * 0.58, cz - Lc / 2 + 0.006 * S), rc * 0.2, 0.004, 'z', 12), 'brass')   # fondelli dei colpi
        zb1 = cz - Lc / 2 - 0.012 * S
        B.add(at_bore(lathe([(zm, 0.0095 * S), (zm + 0.004, 0.0105 * S), (zb1, 0.0105 * S)], 'z', 24), B), met)
        B.add(at_bore(cyl((0, 0, zm), 0.0045 * S, 0.004, 'z', 14), B), 'blued')                                  # anima
        B.add(box((0, bore + 0.012 * S, (zm + zb1) / 2), (0.009 * S, 0.006 * S, zb1 - zm), 0.0015), met)            # bindella
        B.add(box((0, bore - 0.013 * S, (zm + zb1) / 2 + 0.01 * S), (0.016 * S, 0.012 * S, zb1 - zm - 0.02 * S), 0.003), met)   # copri-estrattore
        B.add(cyl((0, bore - 0.013 * S, zm + 0.005 * S), 0.003 * S, 0.012 * S, 'z', 10), 'bare')
        B.add(P([(zm + 0.004 * S, bore + 0.015 * S), (zm + 0.016 * S, bore + 0.015 * S), (zm + 0.012 * S, bore + 0.026 * S), (zm + 0.006 * S, bore + 0.026 * S)], 0.004 * S, 0.0006, 1), met)
        B.add(P([(zr - 0.006, bore + 0.01 * S), (zr + 0.008 * S, bore + 0.024 * S), (zr + 0.018 * S, bore + 0.024 * S), (zr + 0.012 * S, bore + 0.008 * S), (zr + 0.002, bore)], 0.008 * S, 0.001, 1), 'bare')   # cane
        B.add(box((-0.0135 * S, bore + 0.002, cz + Lc / 2 + 0.008 * S), (0.003, 0.008 * S, 0.012 * S), 0.0008), 'bare')   # leva del tamburo
        screws(B, [(0.013 * S, fb + 0.012 * S, cz + Lc / 2 + 0.014 * S), (0.013 * S, bore + 0.004, zr - 0.006 * S)], 0.0024 * S, 1)
        trigger_guard(B, gz - 0.04 * S, fb, S * 0.9, met)
        grip(B, gz + 0.006 * S, gy, fb + 0.002, S * 0.92, met, 0.36, panels=wood if st != 'v' else 'rubber', grooves=False)
        by = gy - 0.055 * S * 0.92
        B.add(translate(transform(ring(0, 0.0065, 0.0045, 0.003, 14), Matrix.Rotation(math.pi / 2, 4, 'X')), (0, by - 0.006, gz + 0.05 * S)), 'steel')
    elif kind == 'energy':
        e_pistol(B, lay, st, rng, S, zm, zr, gz, gy, met, wood)
    else:
        rb = 0.011 * S
        B.add(at_bore(lathe([(zm, rb * 1.3), (zm + 0.008, rb * 1.25), (zm + 0.012, rb), (zr - 0.02, rb), (zr - 0.02, rb * 1.4), (zr, rb * 1.4)], 'z', 16), B), 'scrap')
        B.add(at_bore(cyl((0, 0, zm), rb * 0.7, 0.01, 'z', 12), B), 'blued')
        hose_clamp(B, zm + 0.05, rb, S); hose_clamp(B, zr - 0.06, rb, S)
        blk = P([(zr - 0.09, bore - rb), (zr + 0.01, bore - rb), (zr + 0.02, bore - rb - 0.03), (zr - 0.08, bore - rb - 0.03)], 0.03 * S, 0.002, 1)
        B.add(blk, 'wood_dark')
        g = P([(gz - 0.02, bore - rb - 0.028), (gz + 0.024, bore - rb - 0.028), (gz + 0.04, gy - 0.05), (gz + 0.002, gy - 0.052)], 0.032 * S, 0.004, 1)
        B.add(g, 'wood_dark')
        B.add(tube([(0, bore - rb - 0.03, gz - 0.034), (0, bore - rb - 0.048, gz - 0.038), (0, bore - rb - 0.052, gz - 0.032)], 0.0025, segs=6), 'steel')   # grilletto di chiodo
        for k in range(4): B.add(rivet((0.017 * S, bore - rb - 0.015, zr - 0.08 + k * 0.025), 0.003, (1, 0, 0)), 'scrap')
        B.add(lathe([(-0.025, 0.02 * S), (0.025, 0.02 * S)], 'y', 12, (0, gy - 0.01, gz + 0.02)), 'cloth')
        B.top = bore + rb


def cage(B, c, z0, z1, r, S, n=6):
    """gabbia di barrette e anelli d'ottone attorno a un nucleo acceso"""
    for k in range(n):
        a = (k + 0.5) / n * 2 * math.pi
        B.add(cyl((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r, (z0 + z1) / 2), 0.0012 * S, z1 - z0, 'z', 6), 'brass')
    for z in np.linspace(z0, z1, 3)[1:-1]:
        B.add(translate(ring(z, r + 0.0015, r - 0.0008, 0.003 * S, 24), (c[0], c[1], 0)), 'brass')


def e_pistol(B, lay, st, rng, S, zm, zr, gz, gy, met, wood):
    bore = B.bore
    r = 0.016 * S
    body = lathe([(zm + 0.03, r * 0.8), (zm + 0.05, r), (zr - 0.05, r * 1.3), (zr - 0.02, r * 1.45), (zr, r * 1.2), (zr + 0.008, r * 0.5)], 'z', 32)
    B.add(at_bore(body, B), met)
    for k in range(6):   # alette
        z = zm + 0.055 + k * 0.011 * S
        B.add(at_bore(ring(z, r * 1.55, r * 0.9, 0.0025 * S, 32), B), met)
    B.add(at_bore(ring(zm + 0.03, r * 1.2, r * 0.7, 0.008 * S, 32), B), 'copper')
    em = lathe([(zm, r * 1.25), (zm + 0.006, r * 1.3), (zm + 0.03, r * 0.75)], 'z', 32)
    em = boolean_bm(em, [cyl((0, 0, zm), r * 0.95, 0.012, 'z', 28)])
    B.add(at_bore(em, B), 'copper')
    B.add(at_bore(cyl((0, 0, zm + 0.006), r * 0.9, 0.002, 'z', 28), B), 'glow')
    # cella sopra, nel vetro
    cz0, cz1 = zr - 0.075 * S, zr - 0.015 * S
    cy = bore + r * 1.35 + 0.008 * S
    B.add(cyl((0, cy, (cz0 + cz1) / 2), 0.0075 * S, cz1 - cz0, 'z', 16), 'glow')
    cage(B, (0, cy, 0), cz0, cz1, 0.0085 * S, S)
    for z in (cz0, cz1): B.add(cyl((0, cy, z), 0.0105 * S, 0.006 * S, 'z', 24, 0.001), 'brass')
    B.add(box((0, (cy + bore + r) / 2, (cz0 + cz1) / 2), (0.008 * S, cy - bore - r + 0.004, 0.012 * S), 0.0015), met)
    # quadrante
    B.add(cyl((r * 1.2 + 0.002, bore, zr - 0.04 * S), 0.009 * S, 0.006 * S, 'x', 24, 0.001), 'brass')
    B.add(cyl((r * 1.2 + 0.0055, bore, zr - 0.04 * S), 0.0075 * S, 0.001, 'x', 24), 'glass')
    B.add(tube([(0, bore - r * 1.1, zr - 0.07 * S), (0.014 * S, bore - r * 1.5, zr - 0.1 * S), (0.0, bore - r * 1.05, zm + 0.06)], 0.0025 * S, segs=8), 'rubber')
    fb = bore - r * 1.3
    trigger_guard(B, gz - 0.04 * S, fb, S * 0.9, met)
    grip(B, gz, gy, fb + 0.002, S * 0.86, met, 0.24, panels=wood if wood != 'rubber' else 'rubber', grooves=False)


# ==================================================================================================== energia
def energy3(B, lay, st, rng, kind='impulse'):
    """fucili a energia: corpo con la cella, emettitore con alette e bobine, cavi, quadranti, capacitore di vetro"""
    S = SC[st]
    big = kind == 'cannon'
    if big: S *= 1.45
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.05, -0.3])
    gz, gy = float(gR[2]), float(gR[1])
    oal = {'impulse': 0.98, 'discharge': 1.02, 'fusion': 0.98, 'beam': 1.1, 'cannon': 1.55}[kind] * OALX[st]
    zb = gz + 0.30 * min(S, 1.15)
    if big: zb = gz + 0.12
    zm = zb - oal
    B.muzzle = (0.0, bore, zm)
    met, wood = MET[st], WOOD[st]
    rtop, rbot = bore + 0.03 * S, bore - 0.034 * S
    rw = 0.046 * S
    zr0 = gz + 0.055 * S
    zr1 = zr0 - 0.26 * S
    B.top = rtop
    col = lay.emissive_color()
    if col: B.glow_color = tuple(min(1.0, c * 1.4) for c in col)
    else: B.glow_color = {'impulse': (0.3, 0.7, 1.0), 'discharge': (0.6, 0.8, 1.0), 'fusion': (1.0, 0.45, 0.1), 'beam': (0.4, 1.0, 0.3), 'cannon': (0.3, 0.7, 1.0)}[kind]

    # ------------------------------------------------------------------ corpo con la cella
    body = zbox_chamfer(rw, rtop - rbot, zr1, zr0, 0.014 * S, (rtop + rbot) / 2)
    cuts = [box((rw / 2, bore + 0.002, (zr1 + zr0) / 2 - 0.02 * S), (0.01 * S, 0.026 * S, 0.11 * S), 0.004)]     # finestra della cella
    for i in range(7): cuts.append(box((0, rtop, zr1 + 0.03 * S + i * 0.012 * S), (rw * 0.6, 0.008 * S, 0.005 * S)))   # sfoghi
    B.add(boolean_bm(body, cuts), met)
    cz = (zr1 + zr0) / 2 - 0.02 * S
    B.add(cyl((rw / 2 - 0.012 * S, bore + 0.002, cz), 0.011 * S, 0.1 * S, 'z', 24), 'glow')
    for z in (cz - 0.04 * S, cz, cz + 0.04 * S): B.add(box((rw / 2 - 0.001, bore + 0.002, z), (0.004, 0.028 * S, 0.004 * S), 0.0006), met)
    for s in (1, -1):
        screws(B, [(s * rw / 2, y, z) for y in (rbot + 0.008 * S, rtop - 0.008 * S) for z in (zr1 + 0.01 * S, zr0 - 0.012 * S)], 0.0026 * S, s)
    # quadrante a lancetta sul fianco sinistro
    dz, dy = zr0 - 0.05 * S, rtop - 0.024 * S
    B.add(cyl((-rw / 2 - 0.003 * S, dy, dz), 0.014 * S, 0.008 * S, 'x', 28, 0.0015), 'brass')
    B.add(cyl((-rw / 2 - 0.0074 * S, dy, dz), 0.0115 * S, 0.0012, 'x', 28), 'glass')
    B.add(box((-rw / 2 - 0.0068 * S, dy + 0.004 * S, dz - 0.002 * S), (0.0008, 0.009 * S, 0.0012), 0.0), 'paint_v')
    # capacitore di vetro sul dorso
    kz0, kz1 = zr1 - 0.02 * S, zr0 - 0.08 * S
    ky = rtop + 0.016 * S
    B.add(cyl((0, ky, (kz0 + kz1) / 2), 0.009 * S, kz1 - kz0, 'z', 20), 'glow')
    cage(B, (0, ky, 0), kz0, kz1, 0.0105 * S, S)
    for z in (kz0, kz1):
        B.add(cyl((0, ky, z), 0.0135 * S, 0.01 * S, 'z', 28, 0.0015), 'brass')
        B.add(box((0, (ky + rtop) / 2, z), (0.012 * S, ky - rtop, 0.012 * S), 0.0015), met)
    # ------------------------------------------------------------------ emettitore
    re = 0.013 * S
    ze1 = zr1
    if kind in ('impulse', 'cannon'):
        B.add(at_bore(lathe([(zm + 0.03, re), (ze1, re)], 'z', 24), B), 'blued')
        n = int((ze1 - zm - 0.12 * S) / (0.011 * S))
        for i in range(n):
            B.add(at_bore(ring(zm + 0.09 * S + i * 0.011 * S, re * 2.1, re * 0.95, 0.003 * S, 32), B), met)     # alette
        for i in range(3):
            B.add(at_bore(ring(zm + 0.05 * S + i * 0.012 * S, re * 1.6, re * 0.95, 0.007 * S, 32), B), 'copper')
        em = lathe([(zm, re * 1.9), (zm + 0.004, re * 2.0), (zm + 0.03 * S, re * 1.3)], 'z', 32)
        B.add(at_bore(boolean_bm(em, [cyl((0, 0, zm), re * 1.5, 0.02, 'z', 28)]), B), met)
        B.add(at_bore(cyl((0, 0, zm + 0.008), re * 1.45, 0.002, 'z', 28), B), 'glow')
    elif kind == 'discharge':
        B.add(at_bore(lathe([(zm + 0.06, re * 0.9), (ze1, re * 0.9)], 'z', 20), B), 'blued')
        B.add(at_bore(helix((0, 0, (zm + 0.09 * S + ze1 - 0.06 * S) / 2), re * 1.35, 0.0055 * S, ze1 - zm - 0.17 * S, 0.0022 * S), B), 'copper')
        for z in (zm + 0.07 * S, ze1 - 0.04 * S):   # isolatori di ceramica a dischi
            prof = []
            for k in range(6): prof += [(z + k * 0.006 * S, re * 1.2), (z + k * 0.006 * S + 0.003 * S, re * 1.9)]
            B.add(at_bore(lathe(prof, 'z', 28), B), 'ceramic')
        for s in (1, -1):   # forcella
            B.add(tube([(s * re * 1.2, bore, zm + 0.07 * S), (s * re * 1.6, bore + 0.004, zm + 0.03 * S), (s * re * 1.3, bore + 0.002, zm)], 0.0035 * S, segs=10), 'copper')
            B.add(cyl((s * re * 1.3, bore + 0.002, zm), 0.0045 * S, 0.006 * S, 'z', 12), 'glow')
        B.add(tube([(-re * 1.25, bore + 0.002, zm + 0.002), (0, bore + 0.006, zm - 0.004), (re * 1.25, bore + 0.002, zm + 0.002)], 0.0012, segs=6), 'glow')
    elif kind == 'fusion':
        for s in (1, -1):   # camere gemelle di vetro con il nucleo acceso
            c = (s * re * 1.1, bore, (zm + ze1) / 2 + 0.02 * S)
            L = ze1 - zm - 0.08 * S
            B.add(cyl(c, re * 0.8, L, 'z', 20), 'glow')
            cage(B, (c[0], c[1], 0), c[2] - L / 2, c[2] + L / 2, re * 0.92, S, 4)
        for z in np.linspace(zm + 0.05 * S, ze1, 5):
            B.add(at_bore(transform(ring(z, 1.0, 0.0, 0.01 * S, 32), Matrix.Diagonal((re * 2.6, re * 1.55, 1, 1))), B), met)
        for a in (0.6, 2.5, 3.8, 5.7):
            B.add(at_bore(lathe([(zm + 0.05 * S, 0.0028 * S), (ze1, 0.0028 * S)], 'z', 10, (math.cos(a) * re * 2.4, math.sin(a) * re * 1.4, 0)), B), 'bare')
        em = zbox_chamfer(re * 4.6, re * 2.6, zm, zm + 0.045 * S, re * 0.6, bore)
        em = boolean_bm(em, [cyl((s * re * 1.1, bore, zm), re * 0.85, 0.06, 'z', 20) for s in (1, -1)])
        B.add(em, met)
        for s in (1, -1): B.add(cyl((s * re * 1.1, bore, zm + 0.01), re * 0.8, 0.002, 'z', 20), 'glow')
    else:   # raggio dei Vrepigh: tubo di rottami con barattoli di vetro accesi e bobine di filo
        B.add(at_bore(lathe([(zm, re * 1.6), (zm + 0.02, re * 1.4), (ze1, re * 1.4)], 'z', 14), B), 'scrap')
        for i, z in enumerate(np.linspace(zm + 0.1 * S, ze1 - 0.08 * S, 3)):
            jy = bore + re * 1.4 + 0.022 * S
            B.add(cyl((0, jy, z), 0.017 * S, 0.048 * S, 'y', 16), 'glow')
            for a in np.linspace(0, 2 * math.pi, 5, endpoint=False):
                B.add(cyl((math.cos(a) * 0.019 * S, jy, z + math.sin(a) * 0.019 * S), 0.0016, 0.05 * S, 'y', 6), 'scrap')
            B.add(cyl((0, jy + 0.027 * S, z), 0.022 * S, 0.006 * S, 'y', 18), 'scrap')
            B.add(at_bore(helix((0, 0, z + 0.04 * S), re * 1.55, 0.004, 0.03 * S, 0.0016), B), 'copper')
        for z in np.linspace(zm + 0.03, ze1 - 0.02, 4): hose_clamp(B, z, re * 1.4, S)
    # cavi dal corpo all'emettitore
    for s in (1, -1):
        a = (s * rw * 0.42, rbot + 0.01 * S, zr1 + 0.01)
        b = (s * re * 1.7, bore - re * 1.2, zm + 0.12 * S)
        pts = sag(a, b, 0.018 * S, 10)
        B.add(tube(pts, 0.0034 * S, segs=10), 'rubber')
        for p in (pts[0], pts[-1]): B.add(cyl(p, 0.0052 * S, 0.012 * S, 'z', 12), 'brass')
    # ------------------------------------------------------------------ guardamano, impugnature, calcio
    zhg0 = max(float(gL[2]) - 0.1, zm + 0.18 * S)
    if st == 'v' or big:
        sh = zbox_chamfer(0.05 * S, 0.03 * S, zhg0, zr1 + 0.002, 0.008 * S, bore - re - 0.016 * S)
        B.add(sh, met)
        fz, fy = float(gL[2]), bore - re - 0.031 * S
        B.add(P([(fz - 0.018 * S, fy), (fz + 0.018 * S, fy), (fz + 0.022 * S, fy - 0.085 * S), (fz - 0.014 * S, fy - 0.085 * S)], 0.03 * S, 0.006 * S, 2), 'rubber')
    elif st == 'k':
        hb = bore - re - 0.03 * S
        lo = P([(zhg0, hb + 0.01), (zhg0 + 0.012, hb), (zr1 + 0.002, hb), (zr1 + 0.002, bore - re * 0.6), (zhg0, bore - re * 0.6)], 0.042 * S, 0.008 * S, 3)
        B.add(lo, wood)
        band(B, zhg0 + 0.02, (hb + bore - re * 0.6) / 2, 0.023 * S, (bore - re * 0.6 - hb) / 2 + 0.002, 0.01 * S, met, bolt=False)
    else:
        fz, fy = float(gL[2]), bore - re * 1.4
        B.add(P([(fz - 0.018, fy + 0.004), (fz + 0.018, fy + 0.004), (fz + 0.02, fy - 0.08), (fz - 0.016, fy - 0.08)], 0.03, 0.002, 1), 'wood_dark')
    zt = gz - 0.045 * S
    trigger_guard(B, zt, rbot, S, met)
    grip(B, gz, gy, rbot + 0.002, S, {'k': wood, 'v': 'rubber', 'x': 'wood_dark'}[st], 0.28)
    # cella di ricambio sotto, come un caricatore
    zc = zr1 + 0.06 * S
    B.add(box((0, rbot - 0.03 * S, zc), (0.03 * S, 0.06 * S, 0.05 * S), 0.004), met)
    B.add(box((0.016 * S, rbot - 0.03 * S, zc), (0.002, 0.04 * S, 0.008 * S)), 'glow')
    B.add(box((0, rbot - 0.062 * S, zc), (0.034 * S, 0.006 * S, 0.054 * S), 0.0015), 'brass')
    if big:   # cannone: niente calcio, maniglie e piastra di culatta
        B.add(box((0, (rtop + rbot) / 2, zr0 + 0.015), (rw * 1.1, rtop - rbot, 0.03), 0.004), met)
        for s in (1, -1):
            B.add(tube([(s * rw * 0.5, rtop - 0.01, zr0 + 0.03), (s * rw * 0.9, rtop + 0.03, zr0 + 0.06), (s * rw * 0.9, rtop + 0.03, zr0 - 0.06), (s * rw * 0.5, rtop - 0.01, zr0 - 0.08)], 0.008, segs=12), met)
        return B
    stock(B, st, 'auto', zr0, zb, rtop, rbot, gz, S, wood, met, rng)
    return B


# ==================================================================================================== fucile ad impulsi standard del Regno
def smooth_path(pts, n=6):
    """curva morbida (Catmull-Rom) attraverso i punti dati"""
    P_ = [np.array(p, float) for p in pts]
    P_ = [P_[0]] + P_ + [P_[-1]]
    out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for k in range(n):
            u = k / n
            out.append(tuple(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)))
    out.append(tuple(P_[-2]))
    return out


def impulse_standard(B, lay, st, rng, hotshot=False, precision=False):
    """Fucile ad Impulsi Standard (Reclute e Fanti del Regno). Disegno proprio da due idee generali: un corpo lungo a
    blocco con le fiancate dritte, il dorso a gradino e la bocca smussata in diagonale col tubetto sotto; e un'ossatura
    a vista: calcio scheletrato con tre fori tondi, lamiera del collo imbullonata in diagonale, cavo scoperto sul dorso,
    asta di focalizzazione sotto la canna retta da una staffa davanti, radiatore a lamelle che fa da guardamano.
    Vernice verde-oliva del Regno sulle piastre, acciaio fosfatato sotto, cella d'energia a scatola davanti all'impugnatura.
    hotshot=True (Fucile a Impulsi ad Alta Potenza): niente cella sotto il corpo; tre celle cilindriche nei fori del calcio
    e tre tubi d'alimentazione che scendono sotto l'impugnatura e risalgono in un collettore al posto della cella.
    precision=True (Fucile ad Impulsi di Precisione): prolunga di canna a focalizzatori davanti alla bocca (piu' portata)
    e cannocchiale sul dorso, montato sopra il cavo di rame."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gz, gy = float(gR[2]), float(gR[1])
    zm = float(lay.front); zb = float(lay.rear)
    if precision: zm = gz - 0.68               # corpo dello Standard; la bocca vera e' in fondo alla prolunga
    B.muzzle = (0.0, bore, zm)
    col = lay.emissive_color()
    B.glow_color = tuple(min(1.0, c * 1.4) for c in col) if col else (0.3, 0.7, 1.0)
    met, paint = 'parkerized', 'paint_k'
    W = 0.056                                     # larghezza del corpo
    top, bot = bore + 0.04, bore - 0.047          # dorso e fondo del corpo
    zf = zm + 0.125                               # davanti del corpo (dietro la bocca)
    zr = gz - 0.035                               # dietro del corpo
    # ------------------------------------------------------------------ corpo lungo a blocco, dorso a gradino
    side = [(zf, bot + 0.012), (zf + 0.012, bot), (zr - 0.02, bot), (zr, bot + 0.02), (zr, top + 0.016), (zr - 0.12, top + 0.016),
            (zr - 0.135, top), (zf + 0.03, top), (zf, top - 0.014)]
    body = P(side, W, 0.004, 2)
    cuts = []
    for s in (1, -1):   # pannelli incassati sui fianchi
        cuts.append(box((s * W / 2, (top + bot) / 2 + 0.004, (zf + zr - 0.14) / 2 - 0.02), (0.006, (top - bot) * 0.55, (zr - zf) * 0.45), 0.002))
        cuts.append(box((s * W / 2, top - 0.006, zr - 0.06), (0.006, 0.014, 0.07), 0.002))
    for i in range(6): cuts.append(box((0, top + 0.016, zr - 0.105 + i * 0.016), (W * 0.55, 0.008, 0.006)))   # sfoghi sul gradino
    B.add(boolean_bm(body, cuts), paint)
    zp = (zf + zr - 0.14) / 2 - 0.02
    for s in (1, -1):
        B.add(box((s * (W / 2 - 0.0025), (top + bot) / 2 + 0.004, zp), (0.004, (top - bot) * 0.5, (zr - zf) * 0.42), 0.0012), met)
        screws(B, [(s * W / 2, y, z) for y in (bot + 0.01, top - 0.008) for z in (zf + 0.02, zr - 0.15, zr - 0.012)], 0.003, s)
    # finestra della camera d'impulso (vetro acceso) sul fianco sinistro
    B.add(box((-W / 2 - 0.001, bore + 0.006, zp + 0.02), (0.004, 0.012, 0.09), 0.001), 'glow')
    for z in np.linspace(zp - 0.02, zp + 0.06, 5):
        B.add(box((-W / 2 - 0.003, bore + 0.006, z), (0.003, 0.016, 0.004), 0.0005), met)
    # targhetta d'ottone sul fianco destro (niente stemmi: solo la matricola punzonata)
    B.add(box((W / 2 + 0.0015, top - 0.014, zr - 0.07), (0.002, 0.014, 0.045), 0.0006), 'brass')
    # ------------------------------------------------------------------ bocca smussata in diagonale e tubetto sotto
    mz0, mz1 = zm, zf + 0.004
    mh, mw = 0.05, 0.044
    mside = [(mz0 + 0.02, bore + mh / 2), (mz1, bore + mh / 2), (mz1, bore - mh / 2), (mz0 + 0.06, bore - mh / 2), (mz0, bore - 0.004)]
    mz = P(mside, mw, 0.003, 2)
    mz = boolean_bm(mz, [cyl((0, bore, zm), 0.014, 0.05, 'z', 24)])
    B.add(mz, met)
    B.add(cyl((0, bore, zm + 0.012), 0.0125, 0.004, 'z', 24), 'glow')                        # lente dell'emettitore
    B.add(lathe([(zm + 0.03, 0.009), (zm + 0.034, 0.0105), (zf + 0.04, 0.0105)], 'z', 16, (0, bore - mh / 2 - 0.011, 0)), met)
    B.add(cyl((0, bore - mh / 2 - 0.011, zm + 0.03), 0.006, 0.004, 'z', 14), 'blued')
    for z in (mz0 + 0.07, mz1 - 0.015):
        band(B, z, bore, mw / 2 + 0.003, mh / 2 + 0.003, 0.008, met, bolt=False)
    # ------------------------------------------------------------------ tubo sul dorso e cavo scoperto
    ty = top + 0.009
    B.add(lathe([(zf + 0.03, 0.0075), (zr - 0.15, 0.0075)], 'z', 16, (0, ty, 0)), 'bare')
    for z in (zf + 0.04, zr - 0.16):
        B.add(box((0, ty - 0.005, z), (0.014, 0.012, 0.012), 0.002), met)
    cab = []
    for t in np.linspace(0, 1, 16):
        z = (zr - 0.02) * (1 - t) + (zf + 0.012) * t
        y = top + 0.026 + 0.012 * math.sin(math.pi * t) - 0.004 * t
        cab.append((0.012, y, z))
    B.add(tube(cab, 0.0042, segs=8), 'copper')
    B.add(box((0.012, top + 0.022, zr - 0.02), (0.016, 0.014, 0.014), 0.002), met)     # attacco del cavo dietro
    B.add(box((0.012, top + 0.006, zf + 0.012), (0.016, 0.026, 0.012), 0.002), met)    # e davanti
    # tacca di mira sul gradino e mirino sulla bocca
    B.add(box((0, top + 0.03, zr - 0.03), (0.026, 0.012, 0.012), 0.002), met)
    B.add(box((0, top + 0.038, zr - 0.03), (0.016, 0.006, 0.008), 0.0), met)
    B.add(box((0, bore + mh / 2 + 0.008, mz0 + 0.035), (0.004, 0.016, 0.008), 0.0008), met)
    # ------------------------------------------------------------------ staffa davanti e asta di focalizzazione sotto
    yr = bot - 0.034                              # quota dell'asta
    zst = zf - 0.004
    B.add(P([(zst - 0.008, bot + 0.01), (zst + 0.014, bot + 0.01), (zst + 0.014, yr - 0.008), (zst - 0.008, yr - 0.008)], 0.018, 0.002), met)
    zrr = zf + 0.33                               # l'asta torna verso il corpo sotto il radiatore
    B.add(lathe([(zst, 0.0062), (zrr - 0.03, 0.0062)], 'z', 14, (0, yr, 0)), 'bare')
    for z in (zst + 0.05, zrr - 0.09):
        B.add(lathe([(z - 0.008, 0.009), (z + 0.008, 0.009)], 'z', 14, (0, yr, 0)), met)
    B.add(P([(zrr - 0.04, yr + 0.006), (zrr - 0.025, yr - 0.006), (zrr + 0.02, bot + 0.004), (zrr + 0.0, bot + 0.004)], 0.014, 0.002), met)   # puntone
    B.add(lathe([(zst - 0.012, 0.004), (zst - 0.004, 0.008)], 'z', 14, (0, yr, 0)), 'brass')
    # radiatore a lamelle sotto il corpo (la mano sinistra lo impugna)
    hz0, hz1 = zf + 0.07, zrr - 0.045
    B.add(box((0, bot - 0.012, (hz0 + hz1) / 2), (W * 0.82, 0.024, hz1 - hz0), 0.003), met)
    n = int((hz1 - hz0) / 0.012)
    for i in range(n):
        B.add(box((0, bot - 0.026, hz0 + 0.006 + i * 0.012), (W * 0.86, 0.012, 0.004), 0.001), 'blued')
    # ------------------------------------------------------------------ cella d'energia a scatola davanti all'impugnatura
    cz = gz - 0.125
    ch, cw, cl = 0.1, 0.05, 0.07
    ports = []
    if not hotshot:
        cell = transform(box((0, 0, 0), (cw, ch, cl), 0.004), Matrix.Translation(Vector((0, bot - ch / 2 + 0.01, cz))) @ Matrix.Rotation(math.radians(-8), 4, 'X'))
        B.add(cell, met)
        B.add(transform(box((0, 0, 0), (cw + 0.002, 0.012, cl * 1.15), 0.001), Matrix.Translation(Vector((0, bot - ch * 0.55, cz + 0.006))) @ Matrix.Rotation(math.radians(-38), 4, 'X')), 'hazard')
        B.add(transform(box((0, 0, 0), (0.004, 0.05, 0.008), 0.0006), Matrix.Translation(Vector((-cw / 2 - 0.001, bot - ch * 0.45, cz - 0.02))) @ Matrix.Rotation(math.radians(-8), 4, 'X')), 'glow')
        B.add(box((0, bot - 0.002, cz - cl / 2 - 0.006), (0.03, 0.012, 0.01), 0.002), 'bare')   # sgancio
    else:
        # collettore d'alimentazione al posto della cella: blocco basso con tre attacchi sul fianco sinistro
        my = bot - 0.02
        B.add(P([(cz - 0.04, bot + 0.004), (cz + 0.045, bot + 0.004), (cz + 0.045, my - 0.012), (cz - 0.025, my - 0.016), (cz - 0.04, my - 0.004)], 0.044, 0.003, 2), met)
        B.add(box((0, my - 0.016, cz + 0.008), (0.03, 0.006, 0.05), 0.0012), 'blued')
        for k in range(3):
            pz = cz - 0.022 + k * 0.024
            B.add(cyl((-0.026, my - 0.004, pz), 0.0085, 0.012, 'x', 16, 0.0012), 'bare')
            B.add(cyl((-0.033, my - 0.004, pz), 0.0065, 0.006, 'x', 16), 'brass')
            ports.append((-0.036, my - 0.004, pz))
        B.add(box((0.023, my - 0.002, cz), (0.004, 0.006, 0.05), 0.0), 'glow')                 # spia di carica a destra
    # ------------------------------------------------------------------ impugnatura e ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    # ------------------------------------------------------------------ calcio scheletrato con i tre fori tondi
    s0 = zr - 0.01
    yt0, yt1 = top + 0.006, top - 0.004            # filo di sopra: continua il dorso
    yb0, yb1 = bot + 0.004, bot - 0.03             # filo di sotto: scende appena verso il calciolo
    stk = [(s0, yt0), (zb - 0.02, yt1), (zb, yt1 - 0.004), (zb, yb1 + 0.004), (zb - 0.02, yb1),
           (s0 + 0.075, yb0 - 0.03), (s0 + 0.04, yb0 - 0.012), (s0, yb0)]
    sb = P(stk, 0.022, 0.005, 3)
    holes = []
    for k in range(3):
        t = (k + 0.62) / 3.3
        zc = s0 + (zb - s0) * t
        yc = (yt0 * (1 - t) + yt1 * t + yb0 * (1 - t) + yb1 * t) / 2 + 0.002
        r_ = min(0.03, (yt0 * (1 - t) + yt1 * t - (yb0 * (1 - t) + yb1 * t)) * 0.37)
        holes.append(cyl((0, yc, zc), r_, 0.06, 'x', 28))
    B.add(boolean_bm(sb, holes), met)
    if hotshot:
        # tre celle d'energia nei fori del calcio, ognuna col suo tubo d'alimentazione verso il collettore
        cells = []
        for k in range(3):
            t_ = (k + 0.62) / 3.3
            zc = s0 + (zb - s0) * t_
            yc = (yt0 * (1 - t_) + yt1 * t_ + yb0 * (1 - t_) + yb1 * t_) / 2 + 0.002
            r_ = min(0.03, (yt0 * (1 - t_) + yt1 * t_ - (yb0 * (1 - t_) + yb1 * t_)) * 0.37)
            cells.append((zc, yc, r_))
            rc = r_ * 0.9
            B.add(lathe([(-0.019, rc * 0.82), (-0.017, rc), (0.017, rc), (0.019, rc * 0.82)], 'x', 28, (0, yc, zc)), met)   # corpo della cella
            B.add(lathe([(-0.006, rc + 0.0008), (0.006, rc + 0.0008)], 'x', 28, (0, yc, zc)), 'glow')                       # fascia accesa
            for sx in (1, -1):
                B.add(cyl((sx * 0.02, yc, zc), rc * 0.55, 0.004, 'x', 18, 0.0008), 'blued')                                # tappi
            B.add(cyl((-0.024, yc, zc), 0.0055, 0.01, 'x', 12), 'bare')                                                    # morsetto
            B.add(box((0.0205, yc + rc * 0.45, zc), (0.002, 0.004, rc * 0.7), 0.0), 'hazard')
        # tubi: escono a sinistra, scendono sotto il calcio, passano sotto l'impugnatura e risalgono al collettore
        gyb = gy - 0.075
        for k, (zc, yc, r_) in enumerate(cells):
            if not ports: break
            px, py, pz = ports[k]
            x = -0.03 - 0.009 * k
            lo = gyb - 0.012 * k
            pts = [(-0.028, yc, zc), (x - 0.004, yc - 0.01, zc - 0.004), (x, yb1 - 0.03 - 0.008 * k, zc - 0.03),
                   (x, lo, gz + 0.03), (x, lo + 0.004, gz - 0.04), (x + 0.002, py - 0.03, pz + 0.01), (px - 0.004, py - 0.004, pz), (px, py, pz)]
            B.add(tube(smooth_path(pts, 6), 0.0058, segs=12), 'rubber')
            for q in (pts[2], pts[4]):
                B.add(cyl(q, 0.0075, 0.007, 'z', 12), 'bare')                                                          # fascette sui tubi
    B.add(box((0, (yt1 + yb1) / 2, zb + 0.006), (0.03, yt1 - yb1 + 0.01, 0.012), 0.004), 'rubber')          # calciolo
    # lamiera del collo in diagonale, imbullonata: lega il fondo del corpo al calcio sopra l'impugnatura
    wp = [(s0 - 0.03, bot + 0.012), (s0 - 0.01, bot + 0.022), (s0 + 0.06, yb0 - 0.012), (s0 + 0.045, yb0 - 0.026)]
    for sx in (1, -1):
        B.add(P(wp, 0.004, 0.0015, 2, sx * 0.0145), met)
        screws(B, [(sx * 0.017, bot + 0.012 - 0.013 * k, s0 - 0.018 + 0.026 * k) for k in range(3)], 0.0032, sx)
    # campanelle della cinghia
    B.add(tube([(0, bot - 0.002, zf + 0.06), (0, bot - 0.012, zf + 0.064), (0, bot - 0.012, zf + 0.076), (0, bot - 0.002, zf + 0.08)], 0.0018, segs=6), 'bare')
    B.add(tube([(0, yb1 + 0.004, zb - 0.04), (0, yb1 - 0.006, zb - 0.036), (0, yb1 - 0.006, zb - 0.024), (0, yb1 + 0.004, zb - 0.02)], 0.0018, segs=6), 'bare')
    if precision:
        # ------------------------------------------------------------------ prolunga lunga da tiratore: camicia forata, anelli, testa
        L = 0.5
        ze = zm - L
        tr = 0.016
        B.add(lathe([(ze + 0.004, tr * 0.9), (zm + 0.014, tr)], 'z', 24, (0, bore, 0)), 'blued')                  # tubo, appena rastremato
        B.add(lathe([(zm - 0.004, 0.019), (zm + 0.024, 0.019)], 'z', 24, (0, bore, 0)), 'parkerized')            # manicotto d'attacco
        band(B, zm + 0.01, bore, 0.022, 0.022, 0.012, 'parkerized')
        # camicia forata vicino al corpo (prima meta'), con le feritoie lunghe
        jz0, jz1 = zm - 0.2, zm - 0.006
        jr = 0.023
        jk = lathe([(jz0 - 0.008, jr * 0.8), (jz0, jr), (jz1, jr)], 'z', 28)
        cc = [cyl((0, 0, (jz0 + jz1) / 2), jr - 0.003, 1.0, 'z', 28)]
        for k in range(3):
            zc = jz0 + 0.035 + k * 0.06
            for a in (math.pi / 2, math.pi / 2 + 1.2, math.pi / 2 - 1.2, -math.pi / 2 + 0.6, -math.pi / 2 - 0.6):
                c = transform(cyl((0, 0, 0), 0.0045, 0.03, 'x', 12), Matrix.Diagonal((1, 1, 4.6, 1)))
                transform(c, Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((jr, 0, zc)))
                cc.append(c)
        B.add(translate(boolean_bm(jk, cc), (0, bore, 0)), 'parkerized')
        B.add(lathe([(jz0 + 0.01, tr + 0.002), (jz1, tr + 0.002)], 'z', 24, (0, bore, 0)), 'glow')               # bobina accesa sotto la camicia
        for z in (jz0 + 0.004, jz1 - 0.01):
            band(B, z, bore, jr + 0.003, jr + 0.003, 0.01, 'parkerized')
        # fila di anelli dissipatori (seconda meta')
        n = 8
        for k in range(n):
            z = jz0 - 0.03 - k * (jz0 - 0.06 - (ze + 0.05)) / (n - 1)
            r = 0.022 - k * 0.0006
            B.add(lathe([(z - 0.006, r * 0.8), (z - 0.004, r), (z + 0.004, r), (z + 0.006, r * 0.8)], 'z', 28, (0, bore, 0)), 'parkerized')
        for s_ in (1, -1):   # tiranti fra la camicia e la testa
            B.add(box((s_ * (tr + 0.003), bore, (ze + jz0) / 2), (0.003, 0.005, jz0 - ze - 0.03), 0.0008), 'parkerized')
        B.add(box((0, bore + tr + 0.003, (ze + jz0) / 2), (0.005, 0.003, jz0 - ze - 0.03), 0.0008), 'parkerized')
        # testa: spegnifiamma a tronco di cono con le feritoie e la lente
        hd = lathe([(ze - 0.012, 0.012), (ze - 0.004, 0.02), (ze + 0.04, 0.02), (ze + 0.048, 0.015)], 'z', 28)
        hc = [cyl((0, 0, ze), 0.009, 0.2, 'z', 18)]
        for a in range(6):
            c = transform(cyl((0, 0, 0), 0.003, 0.03, 'x', 10), Matrix.Diagonal((1, 1, 3.5, 1)))
            transform(c, Matrix.Rotation(a * math.pi / 3, 4, 'Z') @ Matrix.Translation((0.02, 0, ze + 0.018)))
            hc.append(c)
        B.add(translate(boolean_bm(hd, hc), (0, bore, 0)), 'parkerized')
        B.add(lathe([(ze - 0.004, 0.012), (ze + 0.04, 0.012)], 'z', 20, (0, bore, 0)), 'glow')
        B.add(box((0, bore + 0.026, ze + 0.03), (0.004, 0.016, 0.006), 0.0006), 'parkerized')                 # mirino in punta
        B.muzzle = (0.0, bore, ze - 0.012)
        # ------------------------------------------------------------------ cannocchiale sopra il cavo
        sy = top + 0.062
        B.top = top + 0.018
        z0, z1 = zf + 0.14, zr + 0.02
        for z in (z0 + 0.075, z1 - 0.085):   # montanti alti dal dorso sopra il cavo
            B.add(box((0, (top + 0.016 + sy) / 2 - 0.006, z), (0.016, sy - top - 0.03, 0.014), 0.002), 'parkerized')
            B.add(box((0, top + 0.008, z), (0.03, 0.01, 0.024), 0.002), 'parkerized')
        B.top = sy - 0.026
        scope(B, z0, z1, sy, 1.05, 'blued')
        B.add(lathe([(z0 - 0.05, 0.022), (z0 + 0.002, 0.022)], 'z', 28, (0, sy, 0)), 'parkerized')               # paraluce


def infantry_shotgun(B, lay, st, rng):
    """Fucile a Pompa da Fanteria (Fanti del Regno). Disegno proprio da idee generali del fucile a pompa militare:
    canna lunga con bindella ventilata, scudo termico con finestre ovali sopra la camera, tubo sotto la canna legato
    alla bocca da un blocco col mirino a palo, pompa di legno a scanalature, serbatoio tubolare sotto la canna con la finestra di caricamento,
    castello d'acciaio con la piastra imbullonata e la guida dentellata sul dorso, calcio verde oliva col calciolo di gomma."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.04, -0.32])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zb = gz + 0.31                                  # calciolo
    zm = zb - 1.08                                  # bocca
    B.muzzle = (0.0, bore, zm)
    met, bar, wood = 'parkerized', 'blued', 'paint_k'   # verde oliva del Regno al posto del legno, come le altre armi
    rb = 0.0118                                     # raggio della canna
    rw = 0.038                                      # larghezza del castello
    rtop, rbot = bore + 0.026, bore - 0.04
    zr0 = gz + 0.05                                 # dietro del castello
    zr1 = gz - 0.19                                 # davanti del castello
    B.top = rtop
    # ------------------------------------------------------------------ castello
    pts = [(zr1, rbot + 0.006), (zr1, rtop - 0.008), (zr1 + 0.008, rtop), (zr0 - 0.03, rtop), (zr0, rtop - 0.016),
           (zr0, rbot + 0.004), (zr1 + 0.006, rbot)]
    rec = P(pts, rw, 0.0035, 2)
    zp = zr1 + 0.1                                  # finestra d'espulsione (destra)
    cuts = [box((rw / 2, bore + 0.006, zp), (0.014, 0.016, 0.07), 0.0015)]
    B.add(boolean_bm(rec, cuts), met)
    B.add(box((rw / 2 - 0.004, bore + 0.006, zp + 0.004), (0.006, 0.013, 0.062), 0.0012), 'bare')          # otturatore lucido
    B.add(box((rw / 2 - 0.001, bore + 0.009, zp - 0.022), (0.003, 0.004, 0.012), 0.0005), 'bare')
    # piastra di rinforzo imbullonata sul fianco sinistro, con la feritoia della leva
    pl = P([(zr1 + 0.012, rbot + 0.008), (zr1 + 0.012, rtop - 0.008), (zr0 - 0.05, rtop - 0.008), (zr0 - 0.035, rbot + 0.02), (zr0 - 0.05, rbot + 0.008)],
           0.004, 0.0012, 1, -rw / 2 - 0.0015)
    pl = boolean_bm(pl, [box((-rw / 2, bore + 0.004, zr1 + 0.08), (0.012, 0.006, 0.08), 0.001)])
    B.add(pl, met)
    B.add(cyl((-rw / 2 - 0.006, bore + 0.004, zr1 + 0.06), 0.007, 0.008, 'x', 18, 0.0015), 'bare')          # pomello della sicura
    for s in (1, -1):
        screws(B, [(s * (rw / 2 + (0.0035 if s < 0 else 0)), y, z) for y in (rbot + 0.012, rtop - 0.012)
                   for z in (zr1 + 0.022, zr0 - 0.06)], 0.0032, s)
        B.add(cyl((s * rw / 2, rbot + 0.014, zr0 - 0.022), 0.003, 0.003, 'x', 12), 'bare')
    # guida dentellata sul dorso, con la tacca di mira in coda
    gz0, gz1 = zr1 + 0.07, zr0 - 0.03
    B.add(box((0, rtop + 0.004, (gz0 + gz1) / 2), (0.02, 0.008, gz1 - gz0), 0.0015), met)
    for z in np.arange(gz0 + 0.006, gz1 - 0.004, 0.009):
        B.add(box((0, rtop + 0.0085, z), (0.022, 0.004, 0.004), 0.0006), met)
    B.add(box((0, rtop + 0.016, gz1 - 0.01), (0.02, 0.016, 0.01), 0.002), met)
    B.add(box((0, rtop + 0.026, gz1 - 0.01), (0.004, 0.006, 0.006), 0.0), 'bare')
    # ------------------------------------------------------------------ canna e bindella ventilata
    B.add(lathe([(zm, rb * 1.05), (zm + 0.006, rb), (zr1 - 0.04, rb), (zr1, rb * 1.25), (zr1 + 0.004, rb * 1.25)], 'z', 24, (0, bore, 0)), bar)
    ry = bore + rb + 0.006
    B.add(box((0, ry + 0.002, (zm + 0.03 + zr1) / 2), (0.009, 0.003, zr1 - zm - 0.03), 0.0006), bar)
    for z in np.arange(zm + 0.05, zr1 - 0.25, 0.05):
        B.add(box((0, ry - 0.003, z), (0.006, 0.008, 0.01), 0.0006), bar)                                   # piedini della bindella
    B.add(cyl((0, ry + 0.0055, zm + 0.04), 0.0022, 0.004, 'y', 10), 'brass')                                 # perlina
    # scudo termico con finestre ovali sopra la parte dietro della canna
    hz0, hz1 = zr1 - 0.26, zr1 + 0.002
    hs = lathe([(hz0, rb * 1.95), (hz1, rb * 1.95)], 'z', 28)
    cuts = [cyl((0, 0, (hz0 + hz1) / 2), rb * 1.75, 1.0, 'z', 28), box((0, -rb * 2.4, (hz0 + hz1) / 2), (0.1, rb * 3.2, 1.0))]
    for k in range(3):
        zc = hz0 + (k + 0.5) * (hz1 - hz0) / 3
        o = transform(cyl((0, 0, 0), 0.0068, 0.08, 'x', 20), Matrix.Diagonal((1, 1, 3.4, 1)))
        transform(o, Matrix.Translation((0, rb * 0.95, zc)))
        cuts.append(o)
    B.add(translate(boolean_bm(hs, cuts), (0, bore, 0)), met)
    for z in (hz0 + 0.006, hz1 - 0.012):
        band(B, z, bore, rb * 2.05, rb * 2.05, 0.008, met, bolt=False)
    # ------------------------------------------------------------------ tubo sotto la canna e blocco di bocca col mirino
    ty = bore - rb - 0.013
    tr = 0.0105
    B.add(lathe([(zm + 0.035, tr), (zr1, tr)], 'z', 22, (0, ty, 0)), bar)
    bz0, bz1 = zm + 0.012, zm + 0.05
    blk = P([(bz0, bore + rb + 0.008), (bz1, bore + rb + 0.008), (bz1, ty - tr - 0.006), (bz0 + 0.008, ty - tr - 0.006), (bz0, ty - tr + 0.002)], 0.034, 0.003, 2)
    blk = boolean_bm(blk, [cyl((0, bore, bz0), rb * 0.95, 0.2, 'z', 22), cyl((0, ty, bz0), tr * 0.95, 0.2, 'z', 22)])
    B.add(blk, met)
    B.add(lathe([(zm - 0.004, tr * 0.8), (zm + 0.002, tr * 1.08), (zm + 0.035, tr * 1.08)], 'z', 22, (0, ty, 0)), 'bare')   # tappo del tubo
    for k in range(10):
        a = k * math.pi / 5
        B.add(box((math.cos(a) * tr * 1.1, ty + math.sin(a) * tr * 1.1, zm + 0.01), (0.002, 0.002, 0.022), 0.0), 'bare')
    screws(B, [(0.017, (bore + ty) / 2, (bz0 + bz1) / 2), (-0.017, (bore + ty) / 2, (bz0 + bz1) / 2)], 0.0035, 1)
    # mirino a palo con le orecchie di protezione
    sy = bore + rb + 0.008
    for s in (1, -1):
        B.add(P([(bz0 + 0.008, sy), (bz1 - 0.004, sy), (bz1 - 0.012, sy + 0.03), (bz0 + 0.012, sy + 0.03)], 0.0035, 0.0008, 1, s * 0.011), met)
    B.add(box((0, sy + 0.012, (bz0 + bz1) / 2), (0.004, 0.024, 0.005), 0.0006), 'bare')
    # ------------------------------------------------------------------ pompa scanalata (la mano sinistra): parte mobile
    B.action = True
    B.action_travel = 0.08
    pz0, pz1 = zl - 0.11, zl + 0.1
    pw, py0, py1 = 0.044, ty - tr - 0.012, bore - 0.002
    pmp = P([(pz0, py0 + 0.008), (pz0 + 0.008, py1), (pz1 - 0.008, py1), (pz1, py0 + 0.008), (pz1 - 0.01, py0), (pz0 + 0.01, py0)], pw, 0.006, 3)
    pc = [cyl((0, ty, (pz0 + pz1) / 2), tr * 1.02, 0.4, 'z', 20)]
    n = int((pz1 - pz0 - 0.03) / 0.0125)
    for i in range(n):
        z = pz0 + 0.02 + i * (pz1 - pz0 - 0.04) / (n - 1)
        for s in (1, -1):
            pc.append(box((s * pw / 2, (py0 + py1) / 2 - 0.002, z), (0.006, (py1 - py0) * 0.78, 0.0045), 0.001))
    B.add(boolean_bm(pmp, pc), wood)
    for z in (pz0 + 0.004, pz1 - 0.004):
        B.add(box((0, (py0 + py1) / 2, z), (pw + 0.003, py1 - py0 + 0.002, 0.006), 0.0015), met)            # ghiere d'acciaio
    for s in (1, -1):                                                                                          # barre d'azione
        B.add(box((s * 0.012, ty + tr * 0.3, (pz1 + zr1) / 2), (0.003, 0.005, zr1 - pz1 + 0.02), 0.0006), 'bare')
    B.action = False
    # ------------------------------------------------------------------ finestra di caricamento sotto il castello (serbatoio tubolare)
    lz0, lz1 = zr1 + 0.03, gz - 0.06
    B.add(box((0, rbot - 0.002, (lz0 + lz1) / 2), (rw - 0.012, 0.006, lz1 - lz0), 0.0015), 'blued')            # bocca scura
    B.add(box((0, rbot - 0.0035, (lz0 + lz1) / 2 + 0.004), (rw - 0.02, 0.004, lz1 - lz0 - 0.02), 0.001), 'bare')   # elevatore
    B.add(lathe([(lz0 + 0.006, 0.009), (lz0 + 0.02, 0.009)], 'z', 16, (0, rbot - 0.006, 0)), 'brass')             # fondello della cartuccia pronta
    for s_ in (1, -1):
        B.add(box((s_ * (rw / 2 - 0.004), rbot - 0.004, (lz0 + lz1) / 2), (0.004, 0.006, lz1 - lz0 + 0.008), 0.001), met)
    # ------------------------------------------------------------------ impugnatura, ponticello, calcio
    grip(B, gz, gy, rbot, 1.0, wood, 0.32, 'rubber', False)
    trigger_guard(B, gz - 0.04, rbot, 1.0, met)
    top0 = rtop - 0.006
    th = 0.12
    hy = top0 - 0.05                               # tallone: il dorso del calcio scende verso il calciolo
    stk = [(zr0 - 0.004, top0), (zr0 + 0.05, top0 - 0.004), (zb - 0.02, hy + 0.002), (zb, hy), (zb, hy - th), (zb - 0.03, hy - th + 0.006),
           (gz + 0.17, rbot - 0.042), (gz + 0.115, rbot - 0.008), (gz + 0.075, rbot + 0.002), (zr0 - 0.004, rbot)]
    B.add(P(stk, 0.042, 0.014, 4), wood)
    B.add(P([(zb, hy + 0.002), (zb + 0.02, hy), (zb + 0.02, hy - th - 0.002), (zb, hy - th)], 0.045, 0.005, 3), 'rubber')   # calciolo di gomma
    for s in (1, -1):   # zigrinatura sul collo, sopra l'impugnatura
        B.add(P([(gz + 0.06, rbot + 0.008), (gz + 0.11, rbot + 0.012), (gz + 0.125, rbot - 0.006), (gz + 0.08, rbot + 0.0)], 0.002, 0.0005, 1, s * 0.0205), 'rubber')
    yb = hy - th + 0.012                            # fondo del calcio vicino al calciolo
    B.add(tube([(0, yb + 0.01, zb - 0.075), (0, yb - 0.004, zb - 0.071), (0, yb - 0.004, zb - 0.057), (0, yb + 0.012, zb - 0.053)], 0.0018, segs=6), 'bare')
    B.add(tube([(0, ty - tr + 0.002, zm + 0.07), (0, ty - tr - 0.01, zm + 0.074), (0, ty - tr - 0.01, zm + 0.086), (0, ty - tr + 0.002, zm + 0.09)], 0.0018, segs=6), 'bare')


def _ribbed_hose(B, pts, r, mat, step=0.009):
    """tubo corrugato: anima liscia e anelli fitti orientati lungo il percorso"""
    B.add(tube(pts, r * 0.82, segs=10), mat)
    P_ = [Vector(p) for p in pts]
    L = [0.0]
    for a, b in zip(P_, P_[1:]): L.append(L[-1] + (b - a).length)
    d = step * 0.5
    i = 0
    while d < L[-1]:
        while L[i + 1] < d: i += 1
        t = (d - L[i]) / max(1e-6, L[i + 1] - L[i])
        p = P_[i].lerp(P_[i + 1], t)
        tan = (P_[i + 1] - P_[i]).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(tan).to_matrix().to_4x4()
        B.add(transform(cyl((0, 0, 0), r, step * 0.55, 'z', 12, 0.0008), Matrix.Translation(p) @ rot), mat)
        d += step


def fusion_infantry(B, lay, st, rng):
    """Fucile a Fusione da Fanteria (Fanti del Regno). Arma futura ma d'officina umana, disegno proprio da idee generali:
    corpo basso a blocco con la guida a costole sotto (dove sta la mano sinistra), guscio superiore a piastre sfaccettate
    aperto sui fianchi che lascia vedere il nucleo incandescente, grande serbatoio cilindrico di combustibile sul dorso
    stretto da fascette, due bombole davanti al ponticello da cui parte il tubo corrugato che torna alla canna,
    manicotto di bocca forato e annerito dal calore, calcio scheletrato a C."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.01, -0.27])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.215                                 # calciolo
    B.muzzle = (0.0, bore, zm)
    col = lay.emissive_color()
    B.glow_color = (1.0, 0.5, 0.12)
    met, paint = 'parkerized', 'paint_k'
    W = 0.054
    top, bot = bore + 0.028, bore - 0.058
    zs = zm + 0.135                                 # dietro del manicotto di bocca
    zr = gz + 0.055                                 # dietro del corpo
    # ------------------------------------------------------------------ corpo basso a blocco
    side = [(zs, bot + 0.02), (zs + 0.02, bot), (zr - 0.01, bot), (zr, bot + 0.012), (zr, top), (zs + 0.01, top), (zs, top - 0.012)]
    body = P(side, W, 0.003, 2)
    cuts = []
    # feritoia passante sui due fianchi: lascia vedere il nucleo
    cuts.append(P([(zs + 0.07, bore - 0.016), (zr - 0.16, bore - 0.016), (zr - 0.18, bore + 0.018), (zs + 0.09, bore + 0.018)], W + 0.02, 0.0, 1))
    B.add(boolean_bm(body, cuts), met)
    # nucleo incandescente dentro la feritoia, con l'asta di guida e i collari
    B.add(lathe([(zs + 0.06, 0.015), (zr - 0.15, 0.015)], 'z', 20, (0, bore + 0.001, 0)), 'glow')
    for z in np.linspace(zs + 0.085, zr - 0.19, 4):
        B.add(lathe([(z - 0.006, 0.0195), (z + 0.006, 0.0195)], 'z', 20, (0, bore + 0.001, 0)), 'blued')
    B.add(lathe([(zs + 0.1, 0.0045), (zr - 0.12, 0.0045)], 'z', 12, (0.0, bore + 0.02, 0)), 'bare')
    # strisce accese sui fianchi bassi
    for s in (1, -1):
        for z0, z1 in ((zs + 0.03, zs + 0.11), (zs + 0.13, zr - 0.2)):
            B.add(box((s * (W / 2 + 0.0005), bot + 0.016, (z0 + z1) / 2), (0.002, 0.005, z1 - z0), 0.0), 'glow')
        screws(B, [(s * W / 2, bot + 0.008, z) for z in (zs + 0.02, zr - 0.14, zr - 0.02)], 0.003, s)
    # ------------------------------------------------------------------ guscio superiore a piastre sfaccettate
    sw = W + 0.008
    for s in (1, -1):
        pl = P([(zs + 0.005, top - 0.004), (zs + 0.03, top + 0.022), (zr - 0.2, top + 0.022), (zr - 0.17, top - 0.004)], 0.006, 0.0015, 1, s * (sw / 2 - 0.003))
        B.add(transform(pl, Matrix.Translation((0, 0, 0))), paint)
        B.add(P([(zs + 0.03, bore + 0.018), (zs + 0.06, top - 0.004), (zs + 0.1, top - 0.004), (zs + 0.075, bore + 0.018)], 0.005, 0.001, 1, s * (sw / 2 - 0.001)), paint)
    B.add(P([(zs + 0.03, top + 0.022), (zr - 0.2, top + 0.022), (zr - 0.2, top + 0.028), (zs + 0.035, top + 0.028)], sw - 0.012, 0.002, 2), paint)
    # telaio aperto sul dorso davanti (maniglia e mirino)
    hz0, hz1 = zs + 0.02, zs + 0.13
    hf = P([(hz0, top + 0.028), (hz0 + 0.012, top + 0.058), (hz1 - 0.01, top + 0.058), (hz1, top + 0.028)], 0.016, 0.002, 2)
    hf = boolean_bm(hf, [P([(hz0 + 0.022, top + 0.034), (hz0 + 0.028, top + 0.05), (hz1 - 0.02, top + 0.05), (hz1 - 0.014, top + 0.034)], 0.05, 0.0, 1)])
    B.add(hf, met)
    B.add(box((0, top + 0.064, hz0 + 0.02), (0.004, 0.012, 0.006), 0.0006), 'bare')
    # ------------------------------------------------------------------ serbatoio di combustibile sul dorso, dietro
    tr = 0.033
    ty = top + 0.02
    tz0, tz1 = zr - 0.19, zr + 0.01
    B.add(lathe([(tz0 - 0.008, tr * 0.6), (tz0, tr * 0.92), (tz0 + 0.006, tr), (tz1 - 0.006, tr), (tz1, tr * 0.92), (tz1 + 0.01, tr * 0.55)], 'z', 32, (0, ty, 0)), 'blued')
    for z in (tz0 + 0.03, (tz0 + tz1) / 2, tz1 - 0.03):
        band(B, z, ty, tr + 0.003, tr + 0.003, 0.012, met)
    B.add(lathe([(tz1 + 0.01, 0.012), (tz1 + 0.022, 0.012)], 'z', 16, (0, ty, 0)), 'bare')                     # valvola dietro
    B.add(cyl((0, ty, tz1 + 0.024), 0.016, 0.004, 'z', 6, 0.0), met)
    B.add(box((-tr - 0.002, ty, (tz0 + tz1) / 2 + 0.03), (0.004, 0.016, 0.05), 0.0006), 'brass')               # targhetta
    B.add(box((tr * 0.6, ty + tr * 0.7, (tz0 + tz1) / 2 - 0.035), (0.008, 0.01, 0.03), 0.0015), 'glow')         # spia del livello
    # ------------------------------------------------------------------ manicotto di bocca forato e annerito dal calore
    mr = 0.036
    sh = lathe([(zm, mr * 0.9), (zm + 0.006, mr), (zs - 0.004, mr), (zs, mr * 0.85)], 'z', 32)
    cuts = [cyl((0, 0, (zm + zs) / 2), mr - 0.004, 0.4, 'z', 32)]
    for k in range(3):
        zc = zm + 0.03 + k * 0.035
        for a in range(6):
            ang = a * math.pi / 3 + (k % 2) * math.pi / 6
            c = transform(cyl((0, 0, 0), 0.0042, 0.03, 'x', 12), Matrix.Diagonal((1, 1, 3.6, 1)))
            transform(c, Matrix.Rotation(ang, 4, 'Z') @ Matrix.Translation((mr, 0, zc)))
            cuts.append(c)
    B.add(translate(boolean_bm(sh, cuts), (0, bore, 0)), 'steel')
    B.add(lathe([(zm + 0.004, 0.022), (zs, 0.022)], 'z', 24, (0, bore, 0)), 'glow')                             # bobina accesa dentro
    for z in np.linspace(zm + 0.012, zs - 0.01, 7):
        B.add(lathe([(z - 0.003, 0.0265), (z + 0.003, 0.0265)], 'z', 24, (0, bore, 0)), 'blued')
    B.add(lathe([(zm - 0.003, 0.03), (zm + 0.004, 0.034), (zm + 0.004, 0.012), (zm - 0.002, 0.01)], 'z', 32, (0, bore, 0)), 'blued')   # anello di bocca
    B.add(cyl((0, bore, zm + 0.002), 0.011, 0.004, 'z', 20), 'glow')
    band(B, zs - 0.006, bore, mr + 0.003, mr + 0.003, 0.012, met, bolt=False)
    # ------------------------------------------------------------------ guida a costole sotto (mano sinistra)
    rz0, rz1 = zl - 0.13, zl + 0.08
    ry = bot - 0.014
    B.add(box((0, ry, (rz0 + rz1) / 2), (W * 0.8, 0.028, rz1 - rz0), 0.003), met)
    for z in np.arange(rz0 + 0.008, rz1 - 0.004, 0.011):
        B.add(box((0, ry - 0.016, z), (W * 0.84, 0.01, 0.005), 0.0012), 'rubber')
    B.add(P([(rz0 - 0.06, bot + 0.006), (rz0, bot + 0.006), (rz0, bot - 0.01), (rz0 - 0.055, bot - 0.002)], 0.03, 0.002, 2), met)   # becco della guida
    # ------------------------------------------------------------------ due bombole davanti al ponticello e tubo corrugato
    cy = bot - 0.028
    for z in (gz - 0.075, gz - 0.115):
        B.add(lathe([(-0.034, 0.0), (-0.03, 0.017), (0.024, 0.017), (0.03, 0.012), (0.034, 0.0)], 'y', 24, (0, cy, z)), 'blued')
        B.add(lathe([(-0.004, 0.0185), (0.004, 0.0185)], 'y', 24, (0, cy + 0.012, z)), met)
    B.add(box((0, bot - 0.004, gz - 0.095), (0.03, 0.01, 0.07), 0.002), met)
    hp = []
    for t in np.linspace(0, 1, 18):
        a = math.pi * t
        z = (gz - 0.095) + (rz0 - 0.03 - (gz - 0.095)) * t
        y = cy - 0.035 - 0.085 * math.sin(a) + 0.03 * t
        hp.append((0.0, y, z))
    hp = [(0, cy - 0.034, gz - 0.095)] + hp + [(0, bot - 0.012, rz0 - 0.03)]
    _ribbed_hose(B, hp, 0.012, 'rubber', step=0.012)
    B.add(lathe([(-0.008, 0.0), (-0.006, 0.013), (0.006, 0.013), (0.008, 0.0)], 'y', 16, (0, bot - 0.016, rz0 - 0.03)), 'bare')   # raccordo
    # ------------------------------------------------------------------ impugnatura, ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.38, None, True)
    trigger_guard(B, gz - 0.04, bot, 1.0, met)
    for k in range(2):
        B.add(cyl((W / 2, bot + 0.008, gz - 0.03 - k * 0.018), 0.005, 0.006, 'x', 14), 'bare')                    # selettori
    # ------------------------------------------------------------------ calcio scheletrato a C
    y0, y1 = top + 0.004, bot - 0.075
    outer = P([(zr - 0.01, y0), (zb - 0.012, y0 - 0.008), (zb, y0 - 0.02), (zb, y1 + 0.012), (zb - 0.015, y1), (zb - 0.08, y1), (gz + 0.075, bot - 0.012), (zr - 0.01, bot)], 0.03, 0.005, 2)
    inner = P([(zr + 0.01, y0 - 0.02), (zb - 0.035, y0 - 0.026), (zb - 0.03, y1 + 0.022), (zb - 0.085, y1 + 0.018), (gz + 0.1, bot - 0.02)], 0.06, 0.0, 1)
    B.add(boolean_bm(outer, [inner]), paint)
    B.add(box((0, (y0 + y1) / 2 - 0.006, zb + 0.008), (0.034, y0 - y1 - 0.01, 0.016), 0.004), 'rubber')               # calciolo
    for s in (1, -1):
        screws(B, [(s * 0.015, y0 - 0.01, zr + 0.03), (s * 0.015, y0 - 0.014, zb - 0.03), (s * 0.015, y1 + 0.01, zb - 0.04)], 0.0028, s)
    B.add(tube([(0, y1 + 0.003, zb - 0.07), (0, y1 - 0.008, zb - 0.066), (0, y1 - 0.008, zb - 0.052), (0, y1 + 0.003, zb - 0.048)], 0.0018, segs=6), 'bare')


def _hexbox(c, r, length, axis_len=0.0):
    """prisma esagonale lungo z, centro c, raggio r"""
    pts = [(math.cos(a) * r, math.sin(a) * r) for a in np.linspace(0, 2 * math.pi, 7)[:-1] + math.pi / 6]
    prof = [(c[2] - length / 2, 0), (c[2] + length / 2, 0)]
    bm = lathe([(c[2] - length / 2, r), (c[2] + length / 2, r)], 'z', 6)
    transform(bm, Matrix.Rotation(math.pi / 6, 4, 'Z'))
    return translate(bm, (c[0], c[1], 0))


def plasma_infantry(B, lay, st, rng):
    """Fucile al Plasma da Fanteria (Fanti del Regno). Disegno proprio da idee generali delle armi al plasma:
    corpo lungo smussato con la camera a bobina azzurra a vista nella feritoia del dorso, piastra di raffreddamento a
    feritoie sul fianco, bocca a tronco di cono con anelli e lente d'emissione dentro un collare forato, prese sul dorso
    con tubi corrugati che portano alla bombola esagonale del plasma incassata nel calcio a telaio, cella a scatola
    zigrinata davanti al ponticello, impugnatura anteriore angolare forata, mirino a telaio esagonale."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.02, -0.3])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.26
    B.muzzle = (0.0, bore, zm)
    B.glow_color = (0.25, 0.75, 1.0)
    met, paint = 'parkerized', 'paint_k'
    W = 0.058
    top, bot = bore + 0.032, bore - 0.05
    zc = zm + 0.15                                  # davanti del corpo (dietro la bocca)
    zr = gz + 0.06                                  # dietro del corpo
    # ------------------------------------------------------------------ corpo lungo smussato con la feritoia sul dorso
    body = profile([(zc, bot + 0.012), (zc + 0.012, bot), (zr - 0.012, bot), (zr, bot + 0.012), (zr, top - 0.012), (zr - 0.012, top),
                    (zc + 0.02, top), (zc, top - 0.016)], -W / 2, W / 2, 0.008, 2, 25.0)
    sz0, sz1 = zc + 0.03, zr - 0.13
    cy = top - 0.017
    cuts = [box((0, top, (sz0 + sz1) / 2), (0.034, 0.03, sz1 - sz0), 0.003),
            box((0, cy, (sz0 + sz1) / 2 + 0.01), (W + 0.02, 0.024, sz1 - sz0 - 0.04), 0.003)]   # finestra passante sui fianchi
    for s in (1, -1):   # finestrelle sul fianco basso (luce della camera)
        cuts.append(box((s * W / 2, bot + 0.022, zc + 0.05), (0.012, 0.012, 0.05), 0.002))
    B.add(boolean_bm(body, cuts), paint)
    # bobina azzurra nella feritoia: cilindro acceso e anelli di rame
    B.add(lathe([(sz0 - 0.004, 0.013), (sz1 + 0.004, 0.013)], 'z', 22, (0, cy, 0)), 'glow')
    for z in np.arange(sz0 + 0.006, sz1 - 0.004, 0.012):
        B.add(lathe([(z - 0.0025, 0.0158), (z + 0.0025, 0.0158)], 'z', 22, (0, cy, 0)), 'copper')
    for s in (1, -1):
        B.add(box((s * W / 2, bot + 0.022, zc + 0.05), (0.004, 0.01, 0.046), 0.0), 'glow')
        screws(B, [(s * W / 2, y, z) for y in (bot + 0.008, top - 0.01) for z in (zc + 0.012, zr - 0.012)], 0.0032, s)
    # ------------------------------------------------------------------ piastra di raffreddamento a feritoie (fianco destro)
    pz0, pz1 = zc + 0.11, zr - 0.15
    pl = box((W / 2 + 0.004, bore - 0.012, (pz0 + pz1) / 2), (0.008, 0.04, pz1 - pz0), 0.002)
    pc = []
    n = 6
    for i in range(n):
        z = pz0 + 0.015 + i * (pz1 - pz0 - 0.03) / (n - 1)
        pc.append(box((W / 2 + 0.008, bore - 0.012, z), (0.012, 0.026, 0.006), 0.002))
    B.add(boolean_bm(pl, pc), met)
    B.add(box((W / 2 + 0.0005, bore - 0.012, (pz0 + pz1) / 2), (0.002, 0.03, pz1 - pz0 - 0.01), 0.0), 'glow')
    B.add(cyl((W / 2 + 0.01, bore - 0.012, pz1 + 0.02), 0.009, 0.006, 'x', 20, 0.0015), 'bare')                  # valvola
    # stessa piastra, cieca, a sinistra con la targhetta
    B.add(box((-W / 2 - 0.003, bore - 0.012, (pz0 + pz1) / 2), (0.006, 0.04, pz1 - pz0), 0.002), met)
    B.add(box((-W / 2 - 0.0065, bore - 0.008, (pz0 + pz1) / 2), (0.002, 0.014, 0.05), 0.0006), 'brass')
    # ------------------------------------------------------------------ bocca: collare forato, tronco di cono, anelli, lente
    cr = 0.036
    col = lathe([(zm + 0.06, cr * 0.88), (zm + 0.066, cr), (zc + 0.002, cr), (zc + 0.002, cr * 0.9)], 'z', 32)
    cc = [cyl((0, 0, 0), cr - 0.004, 1.0, 'z', 32)]
    for a in range(8):
        c = transform(cyl((0, 0, 0), 0.0045, 0.03, 'x', 12), Matrix.Diagonal((1, 1, 4.0, 1)))
        transform(c, Matrix.Rotation(a * math.pi / 4, 4, 'Z') @ Matrix.Translation((cr, 0, (zm + 0.066 + zc) / 2)))
        cc.append(c)
    B.add(translate(boolean_bm(col, cc), (0, bore, 0)), met)
    B.add(lathe([(zm + 0.064, 0.024), (zc, 0.024)], 'z', 24, (0, bore, 0)), 'glow')
    B.add(lathe([(zm, 0.012), (zm + 0.004, 0.0135), (zm + 0.03, 0.019), (zm + 0.064, 0.026), (zm + 0.07, 0.026)], 'z', 28, (0, bore, 0)), 'bare')
    for z in (zm + 0.016, zm + 0.042):
        B.add(lathe([(z - 0.003, 0.0185 + (z - zm) * 0.2), (z + 0.003, 0.0185 + (z - zm) * 0.2)], 'z', 28, (0, bore, 0)), 'brass')
    B.add(lathe([(zm - 0.002, 0.0), (zm - 0.002, 0.0095), (zm + 0.004, 0.0095)], 'z', 20, (0, bore, 0)), 'glow')
    # ------------------------------------------------------------------ mirino a telaio esagonale e guida sul dorso
    hz = zr - 0.075
    hx = _hexbox((0, top + 0.034, hz), 0.03, 0.012)
    hx = boolean_bm(hx, [_hexbox((0, top + 0.034, hz), 0.023, 0.05)])
    B.add(hx, met)
    B.add(box((0, top + 0.004, hz), (0.02, 0.012, 0.03), 0.002), met)
    for z in np.arange(sz1 + 0.01, zr - 0.012, 0.009):
        B.add(box((0, top + 0.002, z), (0.024, 0.005, 0.004), 0.0006), met)
    B.add(box((0, top + 0.016, zc + 0.02), (0.004, 0.024, 0.008), 0.0008), met)                                 # mirino
    # ------------------------------------------------------------------ prese sul dorso e tubi verso la bombola del calcio
    ports = []
    for k, z in enumerate((sz1 + 0.02, sz1 + 0.05)):
        x = -0.018 + k * 0.004
        B.add(cyl((x, top + 0.006, z), 0.009, 0.016, 'y', 18, 0.0015), 'blued')
        B.add(cyl((x, top + 0.016, z), 0.007, 0.006, 'y', 18), 'bare')
        ports.append((x, top + 0.02, z))
    # ------------------------------------------------------------------ calcio a telaio con la bombola esagonale del plasma
    y0, y1 = top - 0.004, bot - 0.07
    fr = boolean_bm(profile([(zr - 0.006, y0), (zb, y0 - 0.01), (zb, y1), (zb - 0.03, y1), (gz + 0.08, bot - 0.012), (zr - 0.006, bot)], -0.014, 0.014, 0.004, 2),
                    [profile([(zr + 0.016, y0 - 0.014), (zb - 0.014, y0 - 0.022), (zb - 0.014, y1 + 0.014), (zb - 0.034, y1 + 0.014), (gz + 0.1, bot - 0.02)], -0.05, 0.05, 0.0, 1)])
    B.add(fr, met)
    B.add(box((0, (y0 + y1) / 2 - 0.004, zb + 0.008), (0.036, y0 - y1 + 0.004, 0.016), 0.004), 'rubber')              # calciolo
    B.add(P([(zb - 0.1, y0 + 0.002), (zb - 0.01, y0 - 0.008), (zb - 0.01, y0 + 0.008), (zb - 0.09, y0 + 0.014)], 0.034, 0.005, 2), 'rubber')   # appoggio guancia
    # bombola esagonale nel telaio: guscio con finestre e plasma acceso dentro
    bz = (zr + zb) / 2 + 0.005
    by = (y0 + bot) / 2 - 0.012
    bl = 0.12
    B.add(_hexbox((0, by, bz), 0.02, bl - 0.01), 'glow')
    shell = _hexbox((0, by, bz), 0.025, bl)
    win = []
    for a in range(6):
        w_ = box((0, 0, 0), (0.016, 0.03, bl - 0.03), 0.002)
        transform(w_, Matrix.Translation((0, by, bz)) @ Matrix.Rotation(a * math.pi / 3, 4, 'Z') @ Matrix.Translation((0.025, 0, 0)))
        win.append(w_)
    B.add(boolean_bm(shell, win), met)
    for z in (bz - bl / 2, bz + bl / 2):
        B.add(_hexbox((0, by, z), 0.028, 0.012), 'blued')
    for p_, zt in zip(ports, (bz - bl / 2 - 0.004, bz - bl / 2 + 0.02)):
        q = (-0.026, by + 0.012, zt)
        xs = -W / 2 - 0.009 - 0.009 * (p_[0] > -0.016)
        pts = [p_, (p_[0] - 0.006, top + 0.014, p_[2] + 0.008), (xs, top - 0.006, p_[2] + 0.03), (xs, top - 0.01, zr - 0.01),
               (xs + 0.002, by + 0.02, zt - 0.025), q]
        _ribbed_hose(B, smooth_path(pts, 5), 0.0055, 'rubber', step=0.007)
        B.add(cyl(q, 0.0075, 0.01, 'x', 14), 'bare')
    # ------------------------------------------------------------------ cella a scatola zigrinata davanti al ponticello
    mz = gz - 0.09
    mh, mw, ml = 0.09, 0.032, 0.05
    mg = transform(box((0, 0, 0), (mw, mh, ml), 0.003), Matrix.Translation(Vector((0, bot - mh / 2 + 0.008, mz))) @ Matrix.Rotation(math.radians(-10), 4, 'X'))
    B.add(mg, met)
    for i in range(6):
        y = bot - 0.012 - i * 0.012
        B.add(transform(box((0, 0, 0), (mw + 0.004, 0.005, ml + 0.004), 0.001), Matrix.Translation(Vector((0, y, mz - (bot - y) * 0.17)))), 'rubber')
    B.add(box((-mw / 2 - 0.001, bot - 0.03, mz - 0.004), (0.003, 0.03, 0.008), 0.0), 'glow')
    # ------------------------------------------------------------------ impugnatura anteriore angolare forata (mano sinistra)
    fy = bot
    fg = P([(zl - 0.04, fy), (zl + 0.045, fy), (zl + 0.03, fy - 0.05), (zl + 0.0, fy - 0.075), (zl - 0.035, fy - 0.07), (zl - 0.05, fy - 0.03)], 0.03, 0.004, 2)
    fg = boolean_bm(fg, [cyl((0, fy - 0.03, zl - 0.018), 0.011, 0.1, 'x', 18)])
    B.add(fg, met)
    for k in range(4):
        B.add(box((0, fy - 0.018 - k * 0.012, zl + 0.034 - k * 0.006), (0.032, 0.004, 0.01), 0.001), 'rubber')
    B.add(box((0, bot - 0.004, (zc + zl - 0.05) / 2 + 0.03), (0.032, 0.008, zl - 0.05 - zc - 0.02), 0.002), met)      # guida sotto
    # ------------------------------------------------------------------ impugnatura, ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)


def heavy_mg(B, lay, st, rng):
    """Heavy MG-84 (Fanti del Regno). Mitragliatrice a proiettili, disegno proprio da idee generali delle mitragliatrici
    d'appoggio: castello squadrato col coperchio d'alimentazione a costole sul dorso, camicia della canna con le
    feritoie lunghe arrotondate, spegnifiamma a tronco di cono e mirino a palo, maniglia di trasporto sopra la camicia,
    bipiede ripiegato, tamburo sotto il castello con la finestrella dei colpi, leva d'armamento ad arco, calcio
    sagomato a costole col calciolo di gomma. Piastre verde-oliva del Regno sull'acciaio fosfatato."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.04, -0.33])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.3
    B.muzzle = (0.0, bore, zm)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    W = 0.05
    top, bot = bore + 0.03, bore - 0.042
    zr1, zr0 = gz - 0.24, gz + 0.06                  # davanti / dietro del castello
    B.top = top
    # ------------------------------------------------------------------ castello
    rec = P([(zr1, bot + 0.006), (zr1, top - 0.006), (zr1 + 0.006, top), (zr0 - 0.01, top), (zr0, top - 0.012), (zr0, bot), (zr1 + 0.008, bot)], W, 0.003, 2)
    cuts = [box((-W / 2, bore + 0.004, zr1 + 0.13), (0.012, 0.016, 0.06), 0.0015),                # finestra d'espulsione (a sinistra)
            box((-W / 2, bore - 0.012, zr1 + 0.07), (0.008, 0.006, 0.12), 0.001)]                 # feritoia della leva
    B.add(boolean_bm(rec, cuts), met)
    B.add(box((-W / 2 + 0.004, bore + 0.004, zr1 + 0.13), (0.006, 0.013, 0.056), 0.001), 'bare')
    for s in (1, -1):   # piastre verdi sui fianchi
        B.add(box((s * (W / 2 + 0.0015), bot + 0.016, zr1 + 0.2), (0.003, 0.022, 0.13), 0.001), paint)
        screws(B, [(s * (W / 2 + 0.003), bot + 0.016, z) for z in (zr1 + 0.145, zr1 + 0.255)], 0.0028, s)
        screws(B, [(s * W / 2, top - 0.01, z) for z in (zr1 + 0.015, zr0 - 0.02)], 0.003, s)
    # coperchio d'alimentazione a costole sul dorso, con la cerniera dietro e il fermo davanti
    cz0, cz1 = zr1 + 0.02, zr1 + 0.2
    B.add(P([(cz0, top), (cz0 + 0.012, top + 0.016), (cz1 - 0.01, top + 0.016), (cz1, top + 0.008), (cz1, top)], W - 0.004, 0.002, 2), met)
    for z in np.arange(cz0 + 0.02, cz1 - 0.012, 0.016):
        B.add(box((0, top + 0.018, z), (W * 0.7, 0.004, 0.005), 0.0008), met)
    B.add(lathe([(-W / 2, 0.006), (W / 2, 0.006)], 'x', 14, (0, top + 0.006, cz1 + 0.004)), 'bare')              # cerniera
    B.add(box((0, top + 0.012, cz0 - 0.002), (0.016, 0.012, 0.008), 0.0015), 'bare')                             # fermo
    # tacca di mira a ritto sul dorso dietro il coperchio
    B.add(box((0, top + 0.006, zr0 - 0.03), (0.022, 0.012, 0.02), 0.002), met)
    B.add(P([(zr0 - 0.036, top + 0.012), (zr0 - 0.03, top + 0.04), (zr0 - 0.024, top + 0.04), (zr0 - 0.022, top + 0.012)], 0.012, 0.001, 1), met)
    # leva d'armamento ad arco sul fianco sinistro
    arc = []
    for t in np.linspace(0, 1, 12):
        a = math.pi * (0.15 + 0.6 * t)
        arc.append((-W / 2 - 0.008, bore - 0.012 + 0.045 * math.sin(a) - 0.01, zr1 + 0.07 + 0.045 * math.cos(a)))
    B.add(tube(arc, 0.004, segs=8), met)
    B.add(lathe([(-0.008, 0.0), (-0.006, 0.007), (0.006, 0.007), (0.008, 0.0)], 'x', 14, (-W / 2 - 0.016, arc[-1][1], arc[-1][2])), 'rubber')
    # ------------------------------------------------------------------ camicia della canna con le feritoie lunghe
    jr = 0.022
    jz0, jz1 = zm + 0.06, zr1 + 0.004
    jk = lathe([(jz0 - 0.01, jr * 0.8), (jz0, jr), (jz1, jr)], 'z', 28)
    cc = [cyl((0, 0, (jz0 + jz1) / 2), jr - 0.003, 2.0, 'z', 28)]
    n = int((jz1 - jz0 - 0.04) / 0.07)
    for i in range(n):
        zc = jz0 + 0.04 + i * (jz1 - jz0 - 0.08) / max(1, n - 1)
        for a in (math.pi / 2 - 0.75, math.pi / 2 + 0.75, -math.pi / 2):
            c = transform(cyl((0, 0, 0), 0.0055, 0.04, 'x', 14), Matrix.Diagonal((1, 1, 4.5, 1)))
            transform(c, Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((jr, 0, zc)))
            cc.append(c)
    B.add(translate(boolean_bm(jk, cc), (0, bore, 0)), met)
    B.add(lathe([(zm + 0.02, 0.0095), (zr1, 0.0095)], 'z', 18, (0, bore, 0)), bar)                                # canna dentro
    for z in (jz0 + 0.004, jz1 - 0.012):
        band(B, z, bore, jr + 0.003, jr + 0.003, 0.012, met, bolt=False)
    # spegnifiamma a tronco di cono, anello e mirino a palo
    B.add(lathe([(zm, 0.017), (zm + 0.006, 0.017), (zm + 0.03, 0.012), (zm + 0.055, 0.0105), (zm + 0.065, 0.0105)], 'z', 24, (0, bore, 0)), bar)
    B.add(lathe([(zm - 0.001, 0.0), (zm - 0.001, 0.008), (zm + 0.02, 0.008)], 'z', 16, (0, bore, 0)), 'blued')
    for k in range(6):
        a = k * math.pi / 3
        B.add(box((math.cos(a) * 0.0165, bore + math.sin(a) * 0.0165, zm + 0.008), (0.003, 0.003, 0.01), 0.0), 'blued')
    sy = bore + jr
    B.add(box((0, sy + 0.004, jz0 + 0.02), (0.014, 0.01, 0.02), 0.002), met)
    for s in (1, -1):
        B.add(P([(jz0 + 0.012, sy + 0.008), (jz0 + 0.028, sy + 0.008), (jz0 + 0.026, sy + 0.038), (jz0 + 0.016, sy + 0.038)], 0.003, 0.0006, 1, s * 0.009), met)
    B.add(box((0, sy + 0.022, jz0 + 0.02), (0.004, 0.03, 0.005), 0.0006), 'bare')
    # ------------------------------------------------------------------ maniglia di trasporto sopra la camicia
    hz = jz1 - 0.07
    B.add(lathe([(hz - 0.012, jr + 0.004), (hz + 0.012, jr + 0.004)], 'z', 24, (0, bore, 0)), met)
    B.add(tube([(0.0, bore + jr + 0.002, hz), (0.0, bore + jr + 0.045, hz - 0.004), (0.0, bore + jr + 0.05, hz - 0.012)], 0.005, segs=10), met)
    B.add(lathe([(hz - 0.075, 0.0095), (hz - 0.012, 0.0095)], 'z', 16, (0, bore + jr + 0.05, 0)), 'rubber')
    for z in np.arange(hz - 0.07, hz - 0.016, 0.008):
        B.add(lathe([(z - 0.0015, 0.0105), (z + 0.0015, 0.0105)], 'z', 16, (0, bore + jr + 0.05, 0)), 'rubber')
    # ------------------------------------------------------------------ bipiede ripiegato sotto la camicia, verso la bocca
    bz = jz0 + 0.03
    by = bore - jr - 0.004
    B.add(box((0, by, bz), (0.034, 0.012, 0.022), 0.002), met)
    for s in (1, -1):
        a = (s * 0.013, by - 0.004, bz + 0.004)
        b = (s * 0.017, by - 0.012, bz + 0.22)
        B.add(tube([a, b], 0.0045, segs=10), met)
        B.add(tube([(b[0], b[1], b[2] - 0.07), (b[0], b[1], b[2] + 0.002)], 0.0058, segs=10), 'bare')
        B.add(box((b[0], b[1] - 0.004, b[2] + 0.004), (0.012, 0.006, 0.016), 0.0015), met)
    # ------------------------------------------------------------------ guardamano a costole sotto la camicia (mano sinistra)
    hg0, hg1 = zl - 0.09, min(zl + 0.07, zr1 - 0.004)
    B.add(box((0, bore - jr - 0.004, (hg0 + hg1) / 2), (0.04, 0.026, hg1 - hg0), 0.004), paint)
    for z in np.arange(hg0 + 0.008, hg1 - 0.004, 0.012):
        B.add(box((0, bore - jr - 0.018, z), (0.042, 0.006, 0.005), 0.0012), 'rubber')
    # ------------------------------------------------------------------ cassetta rettangolare sotto il castello e nastro dei colpi
    dz = gz - 0.135
    bw, bh, bl = 0.058, 0.1, 0.11
    bx = 0.008
    by = bot - bh / 2 - 0.004
    B.add(box((0, bot - 0.004, dz), (0.036, 0.012, 0.06), 0.002), met)                                              # attacco
    bxm = box((bx, by, dz), (bw, bh, bl), 0.004)
    bxm = boolean_bm(bxm, [box((bx + bw / 2 - 0.012, by + bh / 2, dz), (0.016, 0.03, bl - 0.03), 0.002)])         # bocca del nastro in alto a destra
    B.add(bxm, met)
    for s in (1, -1):   # costole sui fianchi e piastra verde
        for k in range(3):
            B.add(box((bx + s * (bw / 2 + 0.001), by - bh / 2 + 0.02 + k * 0.03, dz), (0.003, 0.006, bl - 0.016), 0.001), bar)
    B.add(box((bx - bw / 2 - 0.0025, by + 0.012, dz), (0.002, 0.03, bl * 0.6), 0.0008), paint)
    B.add(box((bx, by - bh / 2 - 0.003, dz), (bw + 0.004, 0.006, bl + 0.004), 0.002), bar)                          # fondello
    B.add(box((bx + bw / 2 + 0.002, by - 0.02, dz + bl / 2 - 0.02), (0.003, 0.02, 0.012), 0.0006), 'bare')          # fermo
    B.add(tube([(bx - 0.01, by + bh / 2, dz + bl / 2 - 0.015), (bx - 0.01, by + bh / 2 + 0.014, dz + bl / 2 - 0.02), (bx + 0.014, by + bh / 2 + 0.014, dz + bl / 2 - 0.02), (bx + 0.014, by + bh / 2, dz + bl / 2 - 0.015)], 0.0022, segs=6), 'bare')   # maniglia
    # finestra d'alimentazione sul fianco destro del castello
    B.add(box((W / 2 + 0.006, bore - 0.002, dz), (0.012, 0.022, 0.06), 0.002), met)
    # nastro: dalla bocca della cassetta sale lungo il fianco destro ed entra nel castello
    p0 = Vector((bx + bw / 2 - 0.012, by + bh / 2 - 0.012, dz))
    p1 = Vector((W / 2 + 0.026, bot - 0.004, dz))
    p2 = Vector((W / 2 + 0.012, bore - 0.002, dz))
    def bez(t):
        return p0 * (1 - t) ** 2 + p1 * 2 * t * (1 - t) + p2 * t * t
    L = sum((bez((k + 1) / 40) - bez(k / 40)).length for k in range(40))
    nr = int(L / 0.0115) + 1
    for k in range(nr):
        q = bez(k / max(1, nr - 1))
        x, y, z = q
        B.add(lathe([(z + 0.028, 0.0058), (z - 0.006, 0.0058), (z - 0.01, 0.0048)], 'z', 12, (x, y, 0)), 'brass')    # bossolo
        B.add(lathe([(z - 0.01, 0.0048), (z - 0.022, 0.0036), (z - 0.03, 0.0)], 'z', 12, (x, y, 0)), 'copper')       # palla verso la bocca
        B.add(box((x, y, z + 0.012), (0.004, 0.009, 0.012), 0.0006), 'steel')                                          # maglia
        B.add(box((x, y, z - 0.004), (0.004, 0.009, 0.008), 0.0006), 'steel')
    # ------------------------------------------------------------------ impugnatura e ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.28, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    # ------------------------------------------------------------------ calcio sagomato a costole col calciolo di gomma
    t0 = top - 0.004
    stk = [(zr0 - 0.004, t0), (zb - 0.03, t0 - 0.006), (zb, t0 - 0.012), (zb, bot - 0.085), (zb - 0.03, bot - 0.09),
           (zb - 0.07, bot - 0.06), (gz + 0.11, bot - 0.035), (gz + 0.07, bot - 0.012), (zr0 - 0.004, bot)]
    sb = P(stk, 0.042, 0.008, 3)
    sb = boolean_bm(sb, [P([(gz + 0.1, t0 - 0.03), (zb - 0.06, t0 - 0.034), (zb - 0.075, bot - 0.045), (gz + 0.13, bot - 0.02)], 0.06, 0.0, 1)])   # incavo per la mano
    B.add(sb, paint)
    B.add(box((0, (t0 + bot - 0.09) / 2 - 0.004, zb + 0.008), (0.046, t0 - bot + 0.084, 0.016), 0.005), 'rubber')
    for y in np.arange(bot - 0.08, t0 - 0.012, 0.012):
        B.add(box((0, y, zb + 0.017), (0.044, 0.004, 0.004), 0.001), 'rubber')                                       # costole del calciolo
    for s in (1, -1):
        screws(B, [(s * 0.021, t0 - 0.016, zr0 + 0.03), (s * 0.021, bot - 0.06, zb - 0.04)], 0.003, s)
    B.add(tube([(0, bot - 0.087, zb - 0.06), (0, bot - 0.099, zb - 0.056), (0, bot - 0.099, zb - 0.042), (0, bot - 0.087, zb - 0.038)], 0.0018, segs=6), 'bare')


def vanguard_shotgun(B, lay, st, rng):
    """Fucile a pompa Vanguard (Esploratori Vanguard). Disegno proprio da idee generali: blocco-canna massiccio a lastra con
    la bocca tonda grande sul davanti e la fila di finestre sul dorso, pannello incassato sul fianco, serbatoio tubolare
    sotto la canna, pompa pesante (parte mobile: arretra e torna avanti a ogni colpo) con l'anima di gomma e le guance
    di bronzo scanalate, castello squadrato con la leva d'espulsione, impugnatura fasciata di cuoio, calcio angolare
    a telaio. Acciaio canna di fucile e vernice della Vanguardia."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.03, -0.32])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.25
    B.muzzle = (0.0, bore, zm)
    met, paint = 'gunmetal', 'paint_v'
    W = 0.064
    top, bot = bore + 0.036, bore - 0.034
    zr = gz + 0.05                                    # dietro del castello
    zc = gz - 0.16                                    # davanti del castello (dietro: castello, davanti: blocco-canna)
    # ------------------------------------------------------------------ blocco-canna a lastra con la bocca tonda
    slab = P([(zm, bot + 0.004), (zm, top - 0.01), (zm + 0.01, top), (zc, top), (zc, bot), (zm + 0.006, bot)], W, 0.005, 3)
    cuts = [cyl((0, bore, zm), 0.0175, 0.1, 'z', 28)]
    nwin = 5
    for i in range(nwin):   # finestre sul dorso
        z = zm + 0.06 + i * (zc - zm - 0.1) / (nwin - 1)
        cuts.append(box((0, top, z), (W + 0.02, 0.022, 0.034), 0.003))
    for s in (1, -1):       # pannello incassato sul fianco
        cuts.append(box((s * W / 2, bore - 0.006, (zm + zc) / 2 + 0.02), (0.008, 0.04, zc - zm - 0.1), 0.002))
    B.add(boolean_bm(slab, cuts), met)
    B.add(lathe([(zm + 0.004, 0.015), (zc, 0.015)], 'z', 24, (0, bore, 0)), 'blued')                                  # canna vera dentro
    B.add(lathe([(zm - 0.004, 0.0185), (zm + 0.006, 0.0215), (zm + 0.012, 0.0215)], 'z', 32, (0, bore, 0)), 'bare')   # anello di bocca
    for s in (1, -1):
        B.add(box((s * (W / 2 - 0.0025), bore - 0.006, (zm + zc) / 2 + 0.02), (0.004, 0.034, zc - zm - 0.11), 0.001), paint)
        screws(B, [(s * W / 2, y, z) for y in (top - 0.008, bot + 0.008) for z in (zm + 0.02, zc - 0.012)], 0.0032, s)
    B.add(box((W / 2 + 0.001, top - 0.012, zc - 0.07), (0.002, 0.01, 0.05), 0.0006), 'brass')                          # targhetta
    B.add(box((0, top + 0.006, zm + 0.02), (0.006, 0.012, 0.012), 0.001), met)                                        # mirino
    # ------------------------------------------------------------------ serbatoio tubolare sotto la canna
    ty = bot - 0.02
    tr = 0.017
    B.add(lathe([(zm + 0.07, tr * 0.8), (zm + 0.075, tr), (zc + 0.01, tr)], 'z', 24, (0, ty, 0)), 'blued')
    B.add(lathe([(zm + 0.05, tr * 0.6), (zm + 0.055, tr * 1.06), (zm + 0.075, tr * 1.06)], 'z', 24, (0, ty, 0)), met)   # tappo
    B.add(P([(zm + 0.02, bot + 0.002), (zm + 0.06, bot + 0.002), (zm + 0.06, ty - 0.004), (zm + 0.03, ty)], 0.03, 0.003, 2), met)   # staffa
    # ------------------------------------------------------------------ pompa pesante: parte mobile
    B.action = True
    B.action_travel = 0.085
    pz0, pz1 = zl - 0.1, zl + 0.1
    pr = 0.04
    pmp = P([(pz0, ty + 0.012), (pz0 + 0.012, ty + pr * 0.9), (pz1 - 0.012, ty + pr * 0.9), (pz1, ty + 0.012), (pz1 - 0.01, ty - pr), (pz0 + 0.01, ty - pr)], 0.058, 0.008, 3)
    pc = [cyl((0, ty, zl), tr * 1.04, 0.4, 'z', 22)]
    for k in range(4):
        pc.append(box((0, ty - pr - 0.002, pz0 + 0.04 + k * 0.04), (0.07, 0.014, 0.014), 0.002))
    B.add(boolean_bm(pmp, pc), 'rubber')
    for s in (1, -1):   # guance di bronzo scanalate
        g = box((s * 0.031, ty - 0.004, zl), (0.006, 0.054, pz1 - pz0 - 0.03), 0.002)
        gc = [box((s * 0.034, ty - 0.014, pz0 + 0.04 + k * 0.03), (0.008, 0.036, 0.011), 0.002) for k in range(5)]
        B.add(boolean_bm(g, gc), 'brass')
        screws(B, [(s * 0.034, ty + 0.018, z) for z in (pz0 + 0.024, pz1 - 0.024)], 0.003, s)
    for s in (1, -1):   # barre d'azione verso il castello
        B.add(box((s * 0.014, ty + tr * 0.4, (pz1 + zc + 0.04) / 2), (0.003, 0.006, zc + 0.04 - pz1), 0.0006), 'bare')
    B.action = False
    # ------------------------------------------------------------------ castello squadrato e leva d'espulsione
    rb = bot - 0.012
    rec = P([(zc - 0.004, rb), (zc - 0.004, top - 0.004), (zc + 0.02, top + 0.006), (zr - 0.03, top + 0.006), (zr, top - 0.012), (zr, rb + 0.01), (zr - 0.02, rb)], W - 0.004, 0.005, 3)
    rec = boolean_bm(rec, [box((W / 2, bore + 0.008, zc + 0.08), (0.014, 0.02, 0.06), 0.002)])
    B.add(rec, paint)
    B.add(box((W / 2 - 0.004, bore + 0.008, zc + 0.08), (0.006, 0.017, 0.056), 0.001), 'bare')
    B.add(box((W / 2 + 0.004, bore - 0.004, zc + 0.115), (0.008, 0.006, 0.014), 0.001), 'bare')                       # leva
    B.add(cyl((0, bore - 0.012, zr - 0.04), 0.006, W + 0.008, 'x', 16, 0.001), 'bare')                                 # perno passante
    B.add(box((0, top + 0.012, zr - 0.06), (0.03, 0.012, 0.05), 0.003), met)                                          # alzo
    B.add(box((0, top + 0.022, zr - 0.04), (0.02, 0.012, 0.006), 0.001), met)
    for s in (1, -1):
        screws(B, [(s * (W / 2 - 0.002), y, z) for y in (top - 0.006, rb + 0.008) for z in (zc + 0.012, zr - 0.016)], 0.0032, s)
    # ------------------------------------------------------------------ impugnatura fasciata di cuoio, ponticello
    grip(B, gz, gy, rb, 1.15, met, 0.3, None, False)
    hgt = rb - (gy - 0.055 * 1.15)
    for k in range(5):
        y = rb - 0.012 - k * hgt / 5.5
        z = gz + 0.3 * (rb - y) * 0.98
        B.add(transform(box((0, 0, 0), (0.036, 0.008, 0.042), 0.003), Matrix.Translation((0, y, z + 0.004)) @ Matrix.Rotation(-0.29, 4, 'X')), 'leather')
    trigger_guard(B, gz - 0.045, rb, 1.15, met)
    # ------------------------------------------------------------------ calcio angolare a telaio
    y0, y1 = top - 0.004, rb - 0.085
    fr = boolean_bm(P([(zr - 0.004, y0), (zb - 0.02, y0 - 0.008), (zb, y0 - 0.016), (zb, y1), (zb - 0.03, y1 - 0.004), (gz + 0.075, rb - 0.016), (zr - 0.004, rb)], 0.036, 0.006, 2),
                    [P([(zr + 0.02, y0 - 0.016), (zb - 0.032, y0 - 0.022), (zb - 0.032, y1 + 0.02), (gz + 0.1, rb - 0.022)], 0.06, 0.0, 1)])
    B.add(fr, paint)
    B.add(box((0, (y0 - 0.016 + y1) / 2, zb + 0.008), (0.042, y0 - y1 - 0.01, 0.016), 0.005), 'rubber')
    for s in (1, -1):
        screws(B, [(s * 0.018, y0 - 0.012, zr + 0.03), (s * 0.018, y1 + 0.01, zb - 0.04)], 0.003, s)


def auto_standard(B, lay, st, rng):
    """Fucile Automatico Standard (Reclute, Fanti, League Security). Disegno proprio da idee generali dei fucili d'assalto:
    castello squadrato con la guida sul dorso e la finestra d'espulsione, carenatura superiore angolare che copre la canna
    con le feritoie sul fianco, guardamano verde con le scanalature per le dita e le guide a costole sui fianchi, canna
    e tubo del gas che escono davanti uniti dal blocco del mirino triangolare, spegnifiamma a feritoie, caricatore curvo
    a costole, impugnatura zigrinata, calcio su tubo con le scanalature e l'appoggio guancia, diottra a tamburo."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.06, -0.28])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.29
    B.muzzle = (0.0, bore, zm)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    W = 0.044
    top, bot = bore + 0.026, bore - 0.04
    zr1, zr0 = gz - 0.21, gz + 0.055                 # davanti / dietro del castello
    B.top = top + 0.008
    # ------------------------------------------------------------------ castello
    rec = P([(zr1, bot + 0.004), (zr1, top), (zr0 - 0.01, top), (zr0, top - 0.01), (zr0, bot + 0.012), (zr0 - 0.02, bot), (zr1 + 0.01, bot)], W, 0.003, 2)
    cuts = [box((W / 2, bore + 0.006, gz - 0.07), (0.012, 0.014, 0.05), 0.0015)]                 # finestra d'espulsione
    for z in (gz - 0.16, gz - 0.14):                                                            # tacche sul fianco
        cuts.append(box((W / 2, bot + 0.012, z), (0.006, 0.014, 0.006), 0.001))
    B.add(boolean_bm(rec, cuts), met)
    B.add(box((W / 2 - 0.004, bore + 0.006, gz - 0.07), (0.006, 0.011, 0.046), 0.001), 'bare')
    B.add(box((W / 2 + 0.004, bore + 0.006, gz - 0.035), (0.008, 0.006, 0.012), 0.001), 'bare')                  # leva d'armamento
    for s in (1, -1):
        B.add(box((s * (W / 2 + 0.0012), bore - 0.006, gz - 0.115), (0.0025, 0.01, 0.05), 0.0008), met)          # costola di rinforzo
        screws(B, [(s * W / 2, y, z) for y in (top - 0.008, bot + 0.008) for z in (zr1 + 0.012, zr0 - 0.016)], 0.0028, s)
        B.add(cyl((s * W / 2, bot + 0.012, gz - 0.02), 0.0045, 0.004, 'x', 14, 0.0008), 'bare')                  # selettore
    # guida a costole sul dorso e diottra a tamburo
    B.add(box((0, top + 0.004, (zr1 + zr0) / 2), (0.022, 0.008, zr0 - zr1 - 0.01), 0.0015), met)
    for z in np.arange(zr1 + 0.008, zr0 - 0.008, 0.0095):
        B.add(box((0, top + 0.0085, z), (0.024, 0.004, 0.0045), 0.0006), met)
    rz = zr0 - 0.03
    B.add(box((0, top + 0.016, rz), (0.022, 0.016, 0.024), 0.002), met)
    B.add(cyl((0, top + 0.03, rz), 0.009, 0.014, 'x', 18, 0.0015), met)
    B.add(cyl((0, top + 0.03, rz), 0.0035, 0.016, 'z', 10), 'blued')
    # ------------------------------------------------------------------ carenatura superiore angolare sopra la canna
    zs1 = zm + 0.11                                   # davanti della carenatura
    sh = P([(zs1, bore - 0.004), (zs1 + 0.01, top + 0.002), (zs1 + 0.06, top + 0.012), (zr1 + 0.004, top + 0.012), (zr1 + 0.004, bore - 0.004)], W + 0.004, 0.004, 3)
    sc = [cyl((0, bore, zs1), 0.012, 0.2, 'z', 18)]
    for s in (1, -1):   # feritoie lunghe sul fianco
        for z0, z1 in ((zs1 + 0.04, zs1 + 0.15), (zs1 + 0.17, zr1 - 0.02)):
            sc.append(box((s * (W / 2 + 0.002), top - 0.006, (z0 + z1) / 2), (0.006, 0.006, z1 - z0), 0.002))
    B.add(boolean_bm(sh, sc), paint)
    B.add(box((0, top + 0.016, (zs1 + 0.06 + zr1) / 2), (0.014, 0.006, zr1 - zs1 - 0.07), 0.0015), met)           # dorso piatto
    # ------------------------------------------------------------------ guardamano verde con le scanalature e le guide laterali
    hz0, hz1 = zs1 + 0.03, zr1 + 0.002
    hy0 = bot - 0.008
    hg = P([(hz0, bore - 0.004), (hz1, bore - 0.004), (hz1, hy0), (hz0 + 0.04, hy0), (hz0, hy0 + 0.014)], W + 0.002, 0.005, 3)
    gc = []
    for k in range(5):   # scanalature per le dita sotto
        z = zl - 0.09 + k * 0.036
        gc.append(cyl((0, hy0 - 0.002, z), 0.011, W + 0.02, 'x', 18))
    B.add(boolean_bm(hg, gc), paint)
    for s in (1, -1):   # guide laterali a costole
        rz0, rz1 = zl - 0.08, min(zl + 0.09, hz1 - 0.01)
        B.add(box((s * (W / 2 + 0.004), bore - 0.02, (rz0 + rz1) / 2), (0.006, 0.014, rz1 - rz0), 0.001), met)
        for z in np.arange(rz0 + 0.005, rz1 - 0.003, 0.009):
            B.add(box((s * (W / 2 + 0.0075), bore - 0.02, z), (0.004, 0.016, 0.0045), 0.0006), 'rubber')
    # torcia sotto la punta del guardamano
    B.add(lathe([(hz0 - 0.03, 0.009), (hz0 - 0.026, 0.0115), (hz0 + 0.03, 0.0115)], 'z', 18, (0, hy0 + 0.004, 0)), met)
    B.add(cyl((0, hy0 + 0.004, hz0 - 0.031), 0.0085, 0.002, 'z', 18), 'glass')
    # ------------------------------------------------------------------ canna, tubo del gas, blocco del mirino, spegnifiamma
    B.add(lathe([(zm + 0.03, 0.0085), (zs1 + 0.01, 0.0085)], 'z', 20, (0, bore, 0)), bar)
    gy_ = bore + 0.017
    B.add(lathe([(zm + 0.08, 0.0045), (zs1 + 0.01, 0.0045)], 'z', 14, (0, gy_, 0)), bar)
    fz = zm + 0.075
    B.add(box((0, (bore + gy_) / 2, fz), (0.022, gy_ - bore + 0.022, 0.022), 0.002), met)
    B.add(P([(fz - 0.012, gy_ + 0.006), (fz + 0.012, gy_ + 0.006), (fz + 0.004, gy_ + 0.05), (fz - 0.004, gy_ + 0.05)], 0.008, 0.001, 1, 0.0), met)   # mirino triangolare
    fsa = P([(fz - 0.01, gy_ + 0.006), (fz + 0.01, gy_ + 0.006), (fz + 0.004, gy_ + 0.045), (fz - 0.004, gy_ + 0.045)], 0.022, 0.0015, 1)
    fsa = boolean_bm(fsa, [box((0, gy_ + 0.03, fz), (0.012, 0.022, 0.05), 0.0)])
    B.add(fsa, met)                                                                                                  # orecchie del mirino
    B.add(tube([(0, bore - 0.012, fz - 0.006), (0, bore - 0.026, fz - 0.004), (0, bore - 0.026, fz + 0.01), (0, bore - 0.012, fz + 0.012)], 0.0018, segs=6), 'bare')   # anello della cinghia
    fh = lathe([(zm, 0.0105), (zm + 0.004, 0.0115), (zm + 0.04, 0.0115), (zm + 0.044, 0.0095)], 'z', 24)
    fc = [cyl((0, 0, zm), 0.006, 0.2, 'z', 14)]
    for a in range(5):
        c = transform(box((0, 0, 0), (0.004, 0.03, 0.022)), Matrix.Rotation(a * 2 * math.pi / 5, 4, 'Z') @ Matrix.Translation((0, 0.012, zm + 0.016)))
        fc.append(c)
    B.add(translate(boolean_bm(fh, fc), (0, bore, 0)), bar)
    # ------------------------------------------------------------------ caricatore curvo a costole
    mz = gz - 0.105
    mw, ml = 0.026, 0.05
    B.add(box((0, bot - 0.006, mz), (W - 0.004, 0.014, ml + 0.016), 0.002), met)                                     # pozzetto
    n = 7
    for k in range(n):
        t = k / (n - 1)
        a = math.radians(4 + 22 * t)
        y = bot - 0.016 - k * 0.0185
        z = mz - 0.0 - (k * 0.0185) * math.tan(math.radians(4 + 11 * t))
        seg = transform(box((0, 0, 0), (mw, 0.0195, ml), 0.0015), Matrix.Translation((0, y, z)) @ Matrix.Rotation(a, 4, 'X'))
        B.add(seg, met)
        for s in (1, -1):
            B.add(transform(box((0, 0, 0), (0.0025, 0.015, ml * 0.7), 0.0005), Matrix.Translation((s * (mw / 2 + 0.001), y, z)) @ Matrix.Rotation(a, 4, 'X')), bar)
    yl = bot - 0.016 - (n - 1) * 0.0185 - 0.01
    zlast = mz - (n - 1) * 0.0185 * math.tan(math.radians(15))
    B.add(transform(box((0, 0, 0), (mw + 0.006, 0.008, ml + 0.006), 0.002), Matrix.Translation((0, yl, zlast)) @ Matrix.Rotation(math.radians(26), 4, 'X')), bar)   # fondello
    B.add(box((W / 2 + 0.001, bot - 0.004, mz + ml / 2 + 0.004), (0.004, 0.008, 0.01), 0.0008), 'bare')              # sgancio
    # ------------------------------------------------------------------ impugnatura e ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    # ------------------------------------------------------------------ calcio su tubo con le scanalature e l'appoggio guancia
    ty = bore - 0.004
    B.add(lathe([(zr0 - 0.004, 0.014), (zb - 0.06, 0.014)], 'z', 22, (0, ty, 0)), met)                              # tubo
    for z in np.arange(zr0 + 0.02, zb - 0.1, 0.014):
        B.add(lathe([(z - 0.0015, 0.0148), (z + 0.0015, 0.0148)], 'z', 22, (0, ty, 0)), met)
    B.add(lathe([(zr0 - 0.004, 0.018), (zr0 + 0.012, 0.018)], 'z', 22, (0, ty, 0)), met)                             # ghiera
    s0 = zb - 0.12
    st_ = P([(s0, top - 0.002), (zb - 0.012, top - 0.004), (zb, top - 0.012), (zb, bot - 0.06), (zb - 0.02, bot - 0.066), (s0 + 0.035, bot - 0.022),
             (s0, bot - 0.004), (s0 - 0.01, ty - 0.012), (s0 - 0.01, top - 0.01)], 0.04, 0.006, 3)
    stc = [box((s * 0.02, (top + bot - 0.06) / 2 - 0.004, zb - 0.045 + k * 0.0), (0.004, 0.005, 0.05), 0.001) for s in (1, -1) for k in (0,)]
    for s in (1, -1):
        for k in range(4):
            stc.append(box((s * 0.02, bot - 0.012 - k * 0.011, zb - 0.04), (0.006, 0.005, 0.05), 0.001))
    B.add(boolean_bm(st_, stc), paint)
    B.add(box((0, (top + bot - 0.066) / 2 - 0.006, zb + 0.006), (0.042, top - bot + 0.05, 0.012), 0.004), 'rubber')   # calciolo
    for y in np.arange(bot - 0.056, top - 0.016, 0.01):
        B.add(box((0, y, zb + 0.0125), (0.04, 0.0035, 0.003), 0.0008), 'rubber')
    B.add(P([(s0 + 0.01, top + 0.002), (zb - 0.02, top + 0.0), (zb - 0.02, top + 0.012), (s0 + 0.02, top + 0.012)], 0.03, 0.004, 2), 'rubber')   # appoggio guancia
    B.add(box((0, ty - 0.022, s0 - 0.004), (0.014, 0.012, 0.016), 0.002), met)                                         # leva di regolazione
    B.add(tube([(0, bot - 0.06, zb - 0.075), (0, bot - 0.072, zb - 0.07), (0, bot - 0.072, zb - 0.056), (0, bot - 0.058, zb - 0.052)], 0.0018, segs=6), 'bare')


def _flamer_nozzle(B, zm, bore, zs, met, bar):
    """ugello del lanciafiamme con la fiamma pilota sotto: tubo, collare, testa a corona"""
    B.add(lathe([(zm + 0.004, 0.0095), (zs, 0.0095)], 'z', 20, (0, bore, 0)), bar)
    B.add(lathe([(zm - 0.004, 0.012), (zm + 0.004, 0.015), (zm + 0.032, 0.015), (zm + 0.036, 0.012)], 'z', 24, (0, bore, 0)), 'bare')
    B.add(cyl((0, bore, zm - 0.004), 0.0065, 0.004, 'z', 16), 'blued')
    for k in range(6):   # denti della corona
        a = k * math.pi / 3
        B.add(box((math.cos(a) * 0.0135, bore + math.sin(a) * 0.0135, zm - 0.004), (0.004, 0.004, 0.008), 0.0006), 'bare')
    py = bore - 0.022
    B.add(lathe([(zm + 0.012, 0.0055), (zm + 0.09, 0.0055)], 'z', 14, (0, py, 0)), 'brass')             # fiamma pilota
    B.add(cyl((0, py, zm + 0.011), 0.004, 0.003, 'z', 12), 'glow')
    B.add(box((0, (bore + py) / 2, zm + 0.05), (0.008, bore - py, 0.012), 0.001), met)


def flamer_light(B, lay, st, rng):
    """Lanciafiamme Standard Leggero (Zeughaus). Disegno proprio da idee generali dei lanciafiamme portatili: corpo
    lungo e stretto con le feritoie di raffreddamento sul dorso, bombola sopra il corpo con il raccordo d'ottone e il
    tubo che scende dietro, guardamano a costole, ugello con la fiamma pilota, impugnatura anteriore inclinata,
    calcio a telaio piegato."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.0, -0.27])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.27
    B.muzzle = (0.0, bore, zm)
    B.glow_color = (1.0, 0.55, 0.15)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    W = 0.044
    top, bot = bore + 0.026, bore - 0.034
    zc, zr = zm + 0.16, gz + 0.06
    # corpo lungo con le feritoie sul dorso
    body = P([(zc, bot + 0.01), (zc, top - 0.012), (zc + 0.014, top), (zr - 0.01, top), (zr, top - 0.01), (zr, bot + 0.01), (zr - 0.012, bot), (zc + 0.012, bot)], W, 0.003, 2)
    cuts = [box((0, top, zc + 0.03 + k * 0.016), (W + 0.01, 0.01, 0.007), 0.001) for k in range(6)]
    B.add(boolean_bm(body, cuts), paint)
    for s in (1, -1):
        B.add(box((s * (W / 2 + 0.001), bot + 0.01, (zc + zr) / 2), (0.003, 0.008, zr - zc - 0.04), 0.0008), met)
        screws(B, [(s * W / 2, y, z) for y in (top - 0.008, bot + 0.008) for z in (zc + 0.012, zr - 0.014)], 0.0028, s)
        B.add(box((s * (W / 2 + 0.001), bore + 0.004, gz - 0.05), (0.003, 0.008, 0.016), 0.0006), 'hazard')   # sicura
    # guardamano a costole sotto, impugnatura anteriore inclinata
    hz0, hz1 = zc + 0.01, zl + 0.06
    B.add(box((0, bot - 0.008, (hz0 + hz1) / 2), (W - 0.006, 0.016, hz1 - hz0), 0.003), met)
    for z in np.arange(hz0 + 0.008, hz1 - 0.004, 0.012):
        B.add(box((0, bot - 0.017, z), (W - 0.004, 0.004, 0.006), 0.0008), 'rubber')
    fg = transform(box((0, 0, 0), (0.026, 0.075, 0.03), 0.004), Matrix.Translation((0, bot - 0.05, zl)) @ Matrix.Rotation(math.radians(-18), 4, 'X'))
    B.add(fg, 'rubber')
    # bombola sopra il corpo, fascette, raccordo d'ottone e tubo che torna dietro
    tr = 0.03
    ty = top + 0.008 + tr
    tz0, tz1 = zc + 0.11, zr - 0.07
    B.add(lathe([(tz0 - 0.012, 0.0), (tz0 - 0.01, tr * 0.7), (tz0, tr), (tz1, tr), (tz1 + 0.01, tr * 0.7), (tz1 + 0.012, 0.0)], 'z', 32, (0, ty, 0)), 'paint_k')
    for z in (tz0 + 0.02, tz1 - 0.02):
        band(B, z, ty, tr + 0.003, tr + 0.003, 0.012, met)
        B.add(box((0, top + 0.006, z), (0.014, 0.012, 0.012), 0.002), met)
    B.add(box((0, ty, (tz0 + tz1) / 2), (tr * 2.06, 0.01, 0.06), 0.001), 'hazard')
    B.add(lathe([(tz1 + 0.012, 0.009), (tz1 + 0.03, 0.009), (tz1 + 0.034, 0.012), (tz1 + 0.04, 0.012)], 'z', 18, (0, ty, 0)), 'brass')
    hose = [(0, ty, tz1 + 0.04), (0, ty + 0.012, tz1 + 0.07), (0, ty - 0.01, tz1 + 0.11), (0.0, top - 0.004, zr + 0.03)]
    _ribbed_hose(B, smooth_path(hose, 6), 0.0065, 'rubber', step=0.008)
    # ugello e fiamma pilota
    _flamer_nozzle(B, zm, bore, zc, met, bar)
    # impugnatura, ponticello, calcio a telaio piegato
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    y0, y1 = top - 0.004, bot - 0.07
    fr = boolean_bm(P([(zr - 0.004, y0), (zb - 0.03, y0 - 0.004), (zb, y0 - 0.02), (zb, y1), (zb - 0.02, y1), (gz + 0.08, bot - 0.012), (zr - 0.004, bot)], 0.028, 0.004, 2),
                    [P([(zr + 0.014, y0 - 0.014), (zb - 0.03, y0 - 0.016), (zb - 0.018, y0 - 0.03), (zb - 0.018, y1 + 0.014), (gz + 0.1, bot - 0.02)], 0.06, 0.0, 1)])
    B.add(fr, met)
    B.add(box((0, (y0 - 0.02 + y1) / 2, zb + 0.006), (0.034, y0 - y1 - 0.016, 0.012), 0.004), 'rubber')


def flamer_heavy(B, lay, st, rng):
    """Lanciafiamme Standard Pesante (Zeughaus). Disegno proprio da idee generali dei lanciafiamme a zaino: camicia
    lunga forata sopra il tubo del combustibile, maniglia di trasporto, impugnatura anteriore a pistola, corpo con le
    valvole e il manometro, tubo corrugato che esce in basso dietro verso lo zaino di carica, calcio corto."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.0, -0.27])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = gz - 0.68                            # fisso: la forgia riscrive la bocca nel modello a blocchi
    zb = gz + 0.2
    B.muzzle = (0.0, bore, zm)
    B.glow_color = (1.0, 0.55, 0.15)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    W = 0.05
    top, bot = bore + 0.03, bore - 0.04
    zc, zr = gz - 0.17, gz + 0.06
    # corpo con le valvole
    body = P([(zc, bot + 0.008), (zc, top - 0.01), (zc + 0.012, top), (zr - 0.012, top), (zr, top - 0.012), (zr, bot + 0.012), (zr - 0.014, bot), (zc + 0.01, bot)], W, 0.004, 2)
    B.add(body, paint)
    for s in (1, -1):
        screws(B, [(s * W / 2, y, z) for y in (top - 0.008, bot + 0.008) for z in (zc + 0.012, zr - 0.016)], 0.003, s)
        B.add(box((s * (W / 2 + 0.001), bore + 0.004, gz - 0.05), (0.003, 0.008, 0.016), 0.0006), 'hazard')
    for k, z in enumerate((zc + 0.04, zc + 0.09)):   # valvole sul dorso
        B.add(cyl((0, top + 0.01, z), 0.008, 0.02, 'y', 16, 0.001), 'brass')
        B.add(cyl((0, top + 0.022, z), 0.013, 0.004, 'y', 6, 0.0), met)
    B.add(cyl((-W / 2 - 0.006, bore + 0.006, zc + 0.15), 0.016, 0.012, 'x', 24, 0.002), met)       # manometro a sinistra
    B.add(cyl((-W / 2 - 0.0125, bore + 0.006, zc + 0.15), 0.013, 0.001, 'x', 24), 'glass')
    # camicia lunga forata sopra il tubo del combustibile
    jr = 0.024
    jz0, jz1 = zm + 0.05, zc + 0.002
    jk = lathe([(jz0 - 0.008, jr * 0.85), (jz0, jr), (jz1, jr)], 'z', 28)
    cc = [cyl((0, 0, (jz0 + jz1) / 2), jr - 0.003, 1.0, 'z', 28)]
    n = int((jz1 - jz0 - 0.04) / 0.032)
    for i in range(n):
        zcn = jz0 + 0.03 + i * 0.032
        for a in (math.pi / 2, math.pi / 2 + 0.9, math.pi / 2 - 0.9, -math.pi / 2):
            c = transform(cyl((0, 0, 0), 0.0055, 0.03, 'x', 12), Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((jr, 0, zcn + (0.016 if a == -math.pi / 2 else 0.0))))
            cc.append(c)
    B.add(translate(boolean_bm(jk, cc), (0, bore, 0)), met)
    B.add(lathe([(jz0, 0.012), (jz1, 0.012)], 'z', 20, (0, bore, 0)), 'brass')                                          # tubo del combustibile dentro
    for z in (jz0 + 0.004, jz1 - 0.012):
        band(B, z, bore, jr + 0.003, jr + 0.003, 0.012, met, bolt=False)
    _flamer_nozzle(B, zm, bore, jz0, met, bar)
    # maniglia di trasporto sopra il corpo
    hz0, hz1 = zc + 0.02, zr - 0.04
    B.add(P([(hz0, top), (hz0 + 0.012, top + 0.05), (hz1 - 0.012, top + 0.05), (hz1, top), (hz1 - 0.014, top), (hz1 - 0.02, top + 0.036), (hz0 + 0.02, top + 0.036), (hz0 + 0.014, top)], 0.016, 0.003, 2), met)
    # impugnatura anteriore a pistola sotto la camicia
    B.add(box((0, bore - jr - 0.004, zl), (0.03, 0.014, 0.05), 0.003), met)
    fg = transform(box((0, 0, 0), (0.026, 0.08, 0.032), 0.004), Matrix.Translation((0, bore - jr - 0.05, zl + 0.008)) @ Matrix.Rotation(math.radians(-12), 4, 'X'))
    B.add(fg, 'rubber')
    for k in range(4):
        B.add(transform(box((0, 0, 0), (0.028, 0.004, 0.034), 0.001), Matrix.Translation((0, bore - jr - 0.03 - k * 0.014, zl + 0.012 + k * 0.003)) @ Matrix.Rotation(math.radians(-12), 4, 'X')), 'rubber')
    # impugnatura, ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    # attacco del tubo sotto dietro e tubo corrugato che scende verso lo zaino
    az = zr - 0.02
    B.add(lathe([(-0.01, 0.0), (-0.008, 0.012), (0.012, 0.012), (0.014, 0.0)], 'y', 18, (0, bot - 0.008, az)), 'brass')
    hose = [(0, bot - 0.02, az), (0, bot - 0.06, az + 0.02), (0.01, bot - 0.1, az + 0.08), (0.02, bot - 0.13, az + 0.18), (0.03, bot - 0.12, az + 0.28)]
    _ribbed_hose(B, smooth_path(hose, 6), 0.011, 'rubber', step=0.011)
    # calcio corto
    y0, y1 = top - 0.006, bot - 0.05
    st_ = P([(zr - 0.004, y0), (zb - 0.02, y0 - 0.004), (zb, y0 - 0.016), (zb, y1), (zb - 0.02, y1 - 0.004), (zr + 0.03, bot - 0.02), (zr - 0.004, bot)], 0.04, 0.006, 3)
    B.add(st_, paint)
    B.add(box((0, (y0 + y1) / 2 - 0.006, zb + 0.006), (0.044, y0 - y1 - 0.01, 0.012), 0.004), 'rubber')


def fuel_pack(B, lay, st, rng):
    """Zaino di carica del Lanciafiamme Standard Pesante (Zeughaus): telaio a piastra, due bombole verticali con le
    fasce e le strisce di pericolo, ponte con la valvola a volantino in cima, regolatore col manometro in basso,
    attacco del tubo. Sulla schiena: larghezza lungo Z, altezza lungo Y, spessore lungo X (+X verso fuori, piastra verso -X)."""
    B.bore = 0.0
    met, paint = 'parkerized', 'paint_k'
    H = 0.4                     # altezza delle bombole
    tr = 0.055                  # raggio
    zo = 0.068                  # distanza delle bombole dal centro (lungo Z)
    xt = 0.005                  # asse delle bombole (lungo X)
    # piastra del telaio contro la schiena, con le cinghie
    B.add(box((xt - tr - 0.008, 0.0, 0.0), (0.012, H + 0.04, 0.27), 0.004), met)
    for y in (H * 0.32, -H * 0.3):
        B.add(box((xt - tr - 0.016, y, 0.0), (0.006, 0.04, 0.3), 0.002), 'rubber')
    for s in (1, -1):
        # bombola
        B.add(lathe([(-H / 2 - 0.02, 0.0), (-H / 2 - 0.012, tr * 0.75), (-H / 2, tr), (H / 2, tr), (H / 2 + 0.012, tr * 0.75), (H / 2 + 0.02, 0.0)], 'y', 36, (xt, 0.0, s * zo)), paint)
        for y in (-H * 0.3, H * 0.3):
            B.add(lathe([(y - 0.008, tr + 0.003), (y + 0.008, tr + 0.003)], 'y', 36, (xt, 0.0, s * zo)), met)
        B.add(lathe([(-0.025, tr + 0.0012), (0.025, tr + 0.0012)], 'y', 36, (xt, 0.0, s * zo)), 'hazard')
        B.add(box((xt + tr + 0.0005, H * 0.12, s * zo), (0.002, 0.05, 0.04), 0.0006), 'brass')            # targhetta
        # collo della bombola
        B.add(lathe([(H / 2 + 0.018, 0.012), (H / 2 + 0.04, 0.012)], 'y', 18, (xt, 0.0, s * zo)), 'brass')
    # ponte con la valvola e il volantino
    yb = H / 2 + 0.045
    B.add(lathe([(-zo - 0.012, 0.011), (zo + 0.012, 0.011)], 'z', 18, (xt, yb, 0.0)), 'brass')
    B.add(lathe([(yb, 0.008), (yb + 0.035, 0.008)], 'y', 14, (xt, 0.0, 0.0)), met)
    B.add(lathe([(yb + 0.035, 0.026), (yb + 0.042, 0.026)], 'y', 24, (xt, 0.0, 0.0)), 'blued')
    B.add(box((xt, yb + 0.039, 0.0), (0.004, 0.006, 0.05), 0.0), 'blued')
    B.add(box((xt, yb + 0.039, 0.0), (0.05, 0.006, 0.004), 0.0), 'blued')
    # regolatore in basso col manometro e l'attacco del tubo
    ry = -H / 2 - 0.04
    B.add(box((xt, ry, 0.0), (0.05, 0.045, 0.07), 0.006), met)
    B.add(lathe([(ry + 0.03, 0.009), (-H / 2 - 0.01, 0.009)], 'y', 14, (xt, 0.0, -zo * 0.6)), 'brass')
    B.add(lathe([(ry + 0.03, 0.009), (-H / 2 - 0.01, 0.009)], 'y', 14, (xt, 0.0, zo * 0.6)), 'brass')
    B.add(cyl((xt + 0.027, ry, 0.012), 0.016, 0.01, 'x', 24, 0.002), met)
    B.add(cyl((xt + 0.033, ry, 0.012), 0.013, 0.001, 'x', 24), 'glass')
    B.add(lathe([(-0.02, 0.0), (-0.016, 0.013), (0.012, 0.013), (0.016, 0.0)], 'z', 18, (xt, ry - 0.005, -0.045)), 'brass')   # attacco del tubo
    _ribbed_hose(B, smooth_path([(xt, ry - 0.005, -0.06), (xt + 0.01, ry - 0.03, -0.09), (xt + 0.03, ry - 0.08, -0.1), (xt + 0.05, ry - 0.12, -0.08)], 6), 0.011, 'rubber', step=0.011)


def _gl_round(B, x, y, z, axis='z', r=0.019, L=0.05):
    """granata da 40 mm: bossolo d'ottone, ogiva verde oliva con la fascia gialla"""
    if axis == 'z':
        B.add(lathe([(z, r), (z + L * 0.45, r)], 'z', 18, (x, y, 0)), 'brass')
        B.add(lathe([(z - L * 0.5, 0.0), (z - L * 0.42, r * 0.7), (z - L * 0.2, r * 0.98), (z, r * 0.98)], 'z', 18, (x, y, 0)), 'paint_k')
        B.add(lathe([(z - L * 0.12, r), (z - L * 0.06, r)], 'z', 18, (x, y, 0)), 'hazard')


def _gl_barrel(B, zm, z1, bore, r, met, bar, sight=True):
    """canna larga da 40 mm con la bocca svasata, fori di sfiato e mirino a ribalta"""
    b = lathe([(zm, r * 1.12), (zm + 0.012, r * 1.12), (zm + 0.016, r), (z1, r)], 'z', 32)
    b = boolean_bm(b, [cyl((0, 0, zm), r - 0.004, 0.6, 'z', 28)])
    B.add(translate(b, (0, bore, 0)), bar)
    B.add(cyl((0, bore, zm + 0.04), r - 0.004, 0.002, 'z', 24), 'blued')
    for k in range(4):
        B.add(cyl((r * 0.98 * math.cos(k * math.pi / 2 + math.pi / 4), bore + r * 0.98 * math.sin(k * math.pi / 2 + math.pi / 4), zm + 0.03), 0.0035, 0.004, 'z', 10), 'blued')
    if sight:   # mirino a ribalta (scala) sul dorso
        sz = zm + 0.11
        B.add(box((0, bore + r + 0.004, sz), (0.022, 0.008, 0.02), 0.002), met)
        for s in (1, -1):
            B.add(box((s * 0.008, bore + r + 0.035, sz - 0.004), (0.003, 0.06, 0.004), 0.0006), met)
        B.add(box((0, bore + r + 0.064, sz - 0.004), (0.019, 0.004, 0.004), 0.0006), met)
        B.add(box((0, bore + r + 0.045, sz - 0.004), (0.019, 0.003, 0.003), 0.0), met)
        B.add(box((0, bore + r + 0.006, zm + 0.008), (0.005, 0.012, 0.006), 0.0006), met)   # palo in punta


def gl_single(B, lay, st, rng):
    """Lanciagranate Standard Singolo (Zeughaus). Disegno proprio da idee generali dei lanciagranate a canna basculante:
    canna larga sotto la quale sta l'astina, castello squadrato con la leva d'apertura e la cerniera, mirino a scala,
    calcio pieno sagomato con il calciolo di gomma, ponticello largo per i guanti."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.0, -0.3])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.34
    B.muzzle = (0.0, bore, zm)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    r = 0.026
    W = 0.05
    top, bot = bore + r + 0.004, bore - r - 0.02
    zr1, zr0 = gz - 0.12, gz + 0.04
    _gl_barrel(B, zm, zr1 + 0.005, bore, r, met, bar)
    # astina sotto la canna
    hz0, hz1 = zm + 0.12, zr1
    B.add(P([(hz0, bore - r * 0.2), (hz0 + 0.012, bore - r - 0.016), (hz1, bore - r - 0.018), (hz1, bore - r * 0.2)], W - 0.004, 0.004, 3), paint)
    for z in np.arange(hz0 + 0.03, hz1 - 0.01, 0.022):
        B.add(box((0, bore - r - 0.019, z), (W - 0.008, 0.004, 0.008), 0.0012), 'rubber')
    # castello: cerniera davanti, leva d'apertura sul dorso
    B.add(P([(zr1, bot + 0.006), (zr1, top), (zr0 - 0.01, top), (zr0, top - 0.012), (zr0, bot), (zr1 + 0.01, bot)], W, 0.003, 2), met)
    B.add(cyl((0, bore - r - 0.008, zr1 + 0.012), 0.009, W + 0.008, 'x', 18, 0.001), 'bare')
    B.add(P([(zr0 - 0.06, top), (zr0 - 0.02, top + 0.012), (zr0 - 0.005, top + 0.012), (zr0 - 0.01, top)], 0.012, 0.002, 2), 'bare')
    for s in (1, -1):
        screws(B, [(s * W / 2, y, z) for y in (top - 0.008, bot + 0.008) for z in (zr1 + 0.03, zr0 - 0.014)], 0.003, s)
        B.add(box((s * (W / 2 + 0.001), bore, gz - 0.06), (0.003, 0.012, 0.02), 0.0006), 'hazard')
    B.add(box((W / 2 + 0.001, top - 0.014, zr1 + 0.07), (0.002, 0.01, 0.04), 0.0006), 'brass')
    # impugnatura (piena, a pistola dentro il calcio) e ponticello largo
    trigger_guard(B, gz - 0.05, bot, 1.2, met)
    # calcio pieno sagomato
    y0 = top - 0.006
    stk = [(zr0 - 0.004, y0), (zb - 0.02, y0 - 0.016), (zb, y0 - 0.02), (zb, bot - 0.1), (zb - 0.03, bot - 0.1), (gz + 0.14, bot - 0.06),
           (gz + 0.07, bot - 0.075), (gz + 0.03, bot - 0.075), (gz + 0.01, bot - 0.02), (zr0 - 0.004, bot)]
    B.add(P(stk, 0.044, 0.012, 4), paint)
    B.add(box((0, (y0 - 0.02 + bot - 0.1) / 2, zb + 0.008), (0.048, y0 - bot + 0.08, 0.016), 0.005), 'rubber')
    for s in (1, -1):
        B.add(P([(gz + 0.01, bot - 0.025), (gz + 0.03, bot - 0.07), (gz + 0.065, bot - 0.07), (gz + 0.055, bot - 0.02)], 0.002, 0.0005, 1, s * 0.0225), 'rubber')
    _gl_round(B, 0.0, bore, zr1 - 0.005)   # granata in canna (si vede dalla culatta)


def gl_auto(B, lay, st, rng):
    """Lanciagranate Standard Automatico (Zeughaus). Disegno proprio da idee generali dei lanciagranate a tamburo:
    tamburo rotante da 6 a costole fra due telai, canna larga con il manicotto, castello alto con la guida e il mirino
    a scala, impugnatura anteriore, calcio a telaio ripiegabile."""
    B.bore = bore = lay.bore
    gR = lay.gR
    gL = lay.gL if lay.gL is not None else gR + np.array([0, 0.0, -0.3])
    gz, gy = float(gR[2]), float(gR[1])
    zl = float(gL[2])
    zm = float(lay.front)
    zb = gz + 0.3
    B.muzzle = (0.0, bore, zm)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    r = 0.026
    W = 0.05
    top = bore + r + 0.01
    bot = bore - 0.04
    # tamburo rotante: asse sotto la canna
    dz0, dz1 = gz - 0.21, gz - 0.07
    dy = bore - 0.038
    dr = 0.064
    drum = lathe([(dz0, dr * 0.9), (dz0 + 0.008, dr), (dz1 - 0.008, dr), (dz1, dr * 0.9)], 'z', 36)
    dc = []
    for k in range(6):   # scanalature fra le camere
        a = k * math.pi / 3
        dc.append(transform(cyl((0, 0, (dz0 + dz1) / 2), 0.016, dz1 - dz0 - 0.03, 'z', 16), Matrix.Translation((math.cos(a + math.pi / 6) * dr * 1.08, math.sin(a + math.pi / 6) * dr * 1.08, 0))))
    B.add(translate(boolean_bm(drum, dc), (0, dy, 0)), paint)
    for z in (dz0 + 0.012, dz1 - 0.012):
        B.add(lathe([(z - 0.004, dr + 0.002), (z + 0.004, dr + 0.002)], 'z', 36, (0, dy, 0)), met)
    B.add(lathe([(dz0 - 0.03, 0.012), (dz1 + 0.01, 0.012)], 'z', 16, (0, dy, 0)), 'bare')     # perno
    # telai davanti e dietro il tamburo, uniti dal ponte superiore
    for z in (dz0 - 0.012, dz1 + 0.012):
        B.add(box((0, (top + dy - dr) / 2, z), (W + 0.006, top - dy + dr, 0.024), 0.004), met)
    B.add(box((0, top - 0.006, (dz0 + dz1) / 2), (W - 0.01, 0.014, dz1 - dz0 + 0.03), 0.003), met)
    for z in np.arange(dz0 - 0.02, dz1 + 0.06, 0.01):
        B.add(box((0, top + 0.004, z), (0.024, 0.006, 0.0045), 0.0006), met)
    for s in (1, -1):
        screws(B, [(s * (W / 2 + 0.003), y, z) for y in (top - 0.01, dy - dr + 0.012) for z in (dz0 - 0.012, dz1 + 0.012)], 0.003, s)
    # canna con manicotto
    _gl_barrel(B, zm, dz0 - 0.02, bore, r, met, bar)
    B.add(lathe([(zm + 0.09, r + 0.006), (dz0 - 0.024, r + 0.006)], 'z', 28, (0, bore, 0)), paint)
    for z in np.arange(zm + 0.1, dz0 - 0.03, 0.02):
        B.add(lathe([(z - 0.003, r + 0.008), (z + 0.003, r + 0.008)], 'z', 28, (0, bore, 0)), met)
    # impugnatura anteriore sotto la canna
    B.add(box((0, bore - r - 0.01, zl), (0.028, 0.016, 0.05), 0.003), met)
    B.add(transform(box((0, 0, 0), (0.028, 0.085, 0.034), 0.005), Matrix.Translation((0, bore - r - 0.055, zl + 0.006)) @ Matrix.Rotation(math.radians(-10), 4, 'X')), 'rubber')
    # castello dietro il tamburo, impugnatura, ponticello
    zr0 = gz + 0.05
    B.add(P([(dz1 + 0.012, bot), (dz1 + 0.012, top), (zr0 - 0.01, top), (zr0, top - 0.012), (zr0, bot + 0.01), (zr0 - 0.01, bot)], W, 0.003, 2), paint)
    B.add(box((W / 2 + 0.001, bore, gz - 0.035), (0.003, 0.012, 0.02), 0.0006), 'hazard')
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.3, None, True)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    # mirino a scala sul ponte
    sz = dz1 - 0.01
    for s in (1, -1):
        B.add(box((s * 0.008, top + 0.04, sz), (0.003, 0.06, 0.004), 0.0006), met)
    B.add(box((0, top + 0.07, sz), (0.019, 0.004, 0.004), 0.0006), met)
    # calcio a telaio su due tubi
    y0, y1 = top - 0.012, bot - 0.05
    for y in (y0 - 0.006, bot + 0.008):
        B.add(lathe([(zr0, 0.008), (zb - 0.03, 0.008)], 'z', 14, (0, y, 0)), met)
    B.add(P([(zb - 0.04, y0 + 0.004), (zb, y0), (zb, y1), (zb - 0.03, y1), (zb - 0.04, bot - 0.01)], 0.04, 0.005, 2), paint)
    B.add(box((0, (y0 + y1) / 2, zb + 0.006), (0.044, y0 - y1 + 0.004, 0.012), 0.004), 'rubber')


def gl_heavy(B, lay, st, rng):
    """Lanciagranate Standard Pesante (Zeughaus). Disegno proprio da idee generali dei lanciagranate automatici
    d'appoggio: castello lungo e squadrato con il coperchio d'alimentazione, il nastro di granate che sale dal
    caricatore rettangolare da 12 sul fianco, canna con lo spegnifiamma e il manicotto di raffreddamento. Si porta
    all'anca: impugnatura dall'alto dietro (mano destra, leva di sparo) e maniglia dall'alto sopra il manicotto
    (mano sinistra); le due prese le scrive la forgia nel modello a blocchi."""
    B.bore = bore = lay.bore
    gz, gy = 0.12, -0.09                      # fisso: le prese le riscrive la forgia (impugnature dall'alto)
    zm = gz - 0.8                             # fisso: la forgia riscrive la bocca nel modello a blocchi
    zb = gz + 0.26
    B.muzzle = (0.0, bore, zm)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    r = 0.034
    W = 0.11
    top, bot = bore + 0.085, bore - 0.07
    zr1, zr0 = gz - 0.34, gz + 0.07
    # castello lungo
    rec = P([(zr1, bot + 0.01), (zr1, top - 0.012), (zr1 + 0.014, top), (zr0 - 0.014, top), (zr0, top - 0.016), (zr0, bot + 0.01), (zr0 - 0.016, bot), (zr1 + 0.012, bot)], W, 0.004, 2)
    rec = boolean_bm(rec, [box((-W / 2, bore + 0.01, zr1 + 0.16), (0.014, 0.03, 0.08), 0.002)])        # finestra d'espulsione
    B.add(rec, paint)
    B.add(box((-W / 2 + 0.004, bore + 0.01, zr1 + 0.16), (0.006, 0.026, 0.076), 0.001), 'bare')
    for s in (1, -1):
        B.add(box((s * (W / 2 + 0.002), bot + 0.02, (zr1 + zr0) / 2), (0.004, 0.012, zr0 - zr1 - 0.04), 0.001), met)
        screws(B, [(s * W / 2, y, z) for y in (top - 0.01, bot + 0.01) for z in (zr1 + 0.02, zr1 + 0.12, zr0 - 0.02)], 0.0034, s)
    for s_ in (1, -1):   # piastre di rinforzo e costole sui fianchi: corpo massiccio
        B.add(box((s_ * (W / 2 + 0.004), (top + bot) / 2, zr0 - 0.08), (0.008, top - bot - 0.03, 0.1), 0.002), met)
        for z in np.arange(zr1 + 0.24, zr0 - 0.14, 0.018):
            B.add(box((s_ * (W / 2 + 0.003), bore + 0.03, z), (0.006, 0.03, 0.008), 0.001), met)
        screws(B, [(s_ * (W / 2 + 0.008), y, z) for y in (top - 0.025, bot + 0.025) for z in (zr0 - 0.12, zr0 - 0.04)], 0.0038, s_)
    B.add(box((0, bot - 0.006, (zr1 + zr0) / 2 + 0.03), (W - 0.02, 0.012, zr0 - zr1 - 0.12), 0.003), met)   # chiglia sotto
    # coperchio d'alimentazione a costole e cerniera
    cz0, cz1 = zr1 + 0.06, zr1 + 0.22
    B.add(P([(cz0, top), (cz0 + 0.012, top + 0.02), (cz1 - 0.01, top + 0.02), (cz1, top + 0.01), (cz1, top)], W - 0.006, 0.003, 2), met)
    for z in np.arange(cz0 + 0.02, cz1 - 0.01, 0.018):
        B.add(box((0, top + 0.022, z), (W * 0.7, 0.004, 0.006), 0.001), met)
    B.add(lathe([(-W / 2, 0.007), (W / 2, 0.007)], 'x', 14, (0, top + 0.008, cz1 + 0.004)), 'bare')
    # leva d'armamento ad arco sul fianco sinistro
    arc = []
    for t in np.linspace(0, 1, 12):
        a = math.pi * (0.15 + 0.6 * t)
        arc.append((-W / 2 - 0.01, bore + 0.05 * math.sin(a) - 0.01, zr1 + 0.25 + 0.05 * math.cos(a)))
    B.add(tube(arc, 0.005, segs=8), met)
    # canna lunga, manicotto di raffreddamento, spegnifiamma
    B.add(lathe([(zm + 0.05, r), (zr1 + 0.004, r)], 'z', 28, (0, bore, 0)), bar)
    jz0, jz1 = zr1 - 0.2, zr1 + 0.002
    B.add(lathe([(jz0 - 0.01, r * 1.2), (jz0, r * 1.45), (jz1, r * 1.45)], 'z', 28, (0, bore, 0)), paint)
    for z in np.arange(jz0 + 0.015, jz1 - 0.008, 0.02):
        B.add(lathe([(z - 0.004, r * 1.52), (z + 0.004, r * 1.52)], 'z', 28, (0, bore, 0)), met)
    fh = lathe([(zm, r * 1.3), (zm + 0.006, r * 1.35), (zm + 0.05, r * 1.35), (zm + 0.056, r * 1.05)], 'z', 28)
    fc = [cyl((0, 0, zm), r - 0.004, 0.3, 'z', 24)]
    for a in range(6):
        fc.append(transform(box((0, 0, 0), (0.006, 0.05, 0.03)), Matrix.Rotation(a * math.pi / 3, 4, 'Z') @ Matrix.Translation((0, 0.03, zm + 0.024))))
    B.add(translate(boolean_bm(fh, fc), (0, bore, 0)), bar)
    B.add(box((0, bore + r * 1.45 + 0.012, jz0 + 0.004), (0.006, 0.022, 0.008), 0.0008), met)                      # mirino
    # caricatore rettangolare da 12 sul fianco destro, sotto la canna: piastra verde con le asole
    bz0, bz1 = zr1 - 0.05, zr1 + 0.17
    bx = W / 2 + 0.044
    by0, by1 = bore - 0.03, bot - 0.19
    bw = 0.075
    box_ = box((bx, (by0 + by1) / 2, (bz0 + bz1) / 2), (bw, by0 - by1, bz1 - bz0), 0.004)
    cuts = [box((bx, by0, (bz0 + bz1) / 2), (bw - 0.012, 0.04, bz1 - bz0 - 0.03), 0.002)]          # bocca in alto
    for k, z in enumerate((bz0 + 0.04, (bz0 + bz1) / 2, bz1 - 0.04)):                            # asole a buco di serratura
        yk = by1 + 0.06
        cuts.append(cyl((bx + bw / 2, yk, z), 0.009, 0.02, 'x', 16))
        cuts.append(box((bx + bw / 2, yk - 0.014, z), (0.02, 0.022, 0.007), 0.001))
    cuts.append(box((bx + bw / 2, by1, (bz0 + bz1) / 2 + 0.02), (0.02, 0.03, 0.012), 0.002))       # tacca in basso
    B.add(boolean_bm(box_, cuts), paint)
    B.add(box((bx, by1 + 0.004, (bz0 + bz1) / 2), (bw + 0.006, 0.008, bz1 - bz0 + 0.006), 0.002), met)   # fondello
    B.add(box((bx - bw / 2 - 0.003, by0 - 0.03, (bz0 + bz1) / 2), (0.006, 0.05, bz1 - bz0 - 0.04), 0.002), met)
    for s_ in (bz0 + 0.008, bz1 - 0.008):   # guide delle granate fra caricatore e castello
        B.add(box((bx, by0 + 0.035, s_), (bw - 0.01, 0.07, 0.006), 0.001), met)   # attacco al castello
    # granate che salgono dalla bocca del caricatore ed entrano nel castello
    for k in range(2):
        _gl_round(B, bx - 0.004, bore + 0.03 - k * 0.04, zr1 + 0.03, 'z', 0.018, 0.055)
    B.add(box((W / 2 + 0.008, bore + 0.012, zr1 + 0.03), (0.016, 0.05, 0.07), 0.002), met)        # finestra d'alimentazione
    # leva di sgancio ad arco sul fianco del caricatore
    B.add(tube([(bx + bw / 2 + 0.004, bore - 0.02, bz1 - 0.01), (bx + bw / 2 + 0.012, bore - 0.04, bz1 + 0.04), (W / 2 + 0.01, bot - 0.02, zr1 + 0.2)], 0.004, segs=8), met)
    # impugnatura dall'alto dietro (mano destra), col grilletto a leva sotto il pollice
    rz0, rz1 = zr0 - 0.13, zr0 - 0.02
    ry = top + 0.075
    for z in (rz0, rz1):
        B.add(box((0, (top + ry) / 2, z), (0.02, ry - top + 0.01, 0.018), 0.003), met)
    B.add(lathe([(rz0 + 0.01, 0.0165), (rz1 - 0.01, 0.0165)], 'z', 18, (0, ry, 0)), 'rubber')
    for z in np.arange(rz0 + 0.02, rz1 - 0.012, 0.014):
        B.add(lathe([(z - 0.002, 0.0178), (z + 0.002, 0.0178)], 'z', 18, (0, ry, 0)), 'rubber')
    B.add(box((0, ry - 0.026, rz0 + 0.03), (0.012, 0.02, 0.008), 0.002), 'bare')                    # leva di sparo
    B.add(box((W / 2 + 0.001, top - 0.02, rz1), (0.003, 0.012, 0.022), 0.0006), 'hazard')           # sicura
    B.grip_r = (0.0, ry, (rz0 + rz1) / 2)
    # maniglia dall'alto davanti, sopra il manicotto (mano sinistra)
    jt = bore + r * 1.45
    fz0, fz1 = jz0 + 0.025, jz0 + 0.14
    fy = jt + 0.07
    for z in (fz0, fz1):
        B.add(lathe([(z - 0.012, r * 1.5), (z + 0.012, r * 1.5)], 'z', 28, (0, bore, 0)), met)       # fascette sul manicotto
        B.add(box((0, (jt + fy) / 2, z), (0.018, fy - jt + 0.01, 0.016), 0.003), met)
    B.add(lathe([(fz0 + 0.01, 0.015), (fz1 - 0.01, 0.015)], 'z', 18, (0, fy, 0)), 'rubber')
    for z in np.arange(fz0 + 0.02, fz1 - 0.012, 0.014):
        B.add(lathe([(z - 0.002, 0.0162), (z + 0.002, 0.0162)], 'z', 18, (0, fy, 0)), 'rubber')
    B.grip_l = (0.0, fy, (fz0 + fz1) / 2)
    # piastra di coda e attacchi della cinghia
    B.add(box((0, (top + bot) / 2, zr0 + 0.008), (W - 0.01, top - bot - 0.012, 0.016), 0.004), met)
    for s_ in (1, -1):
        B.add(tube([(s_ * (W / 2 + 0.002), bot + 0.02, zr0 - 0.02), (s_ * (W / 2 + 0.014), bot + 0.01, zr0 - 0.01), (s_ * (W / 2 + 0.002), bot + 0.0, zr0)], 0.003, segs=6), 'bare')
    # mirino a ritto sul dorso
    B.add(box((0, top + 0.05, zr1 + 0.26), (0.016, 0.07, 0.014), 0.002), 'bare')


def pistol_infantry(B, lay, st, rng):
    """Pistola da Fanteria (Zeughaus). Disegno proprio da idee generali delle semiautomatiche militari: carrello lungo
    squadrato con le zigrinature inclinate dietro e davanti e le finestre allungate, canna che sporge con la punta
    filettata, fusto con la guida sotto, ponticello squadrato, impugnatura con le guance zigrinate, cane esterno,
    codetta, sicura e mire con i punti."""
    B.bore = bore = lay.bore
    gz, gy = 0.07, -0.06                     # fisso: le prese le scrive la forgia
    zm = gz - 0.205
    B.muzzle = (0.0, bore, zm - 0.022)
    met, paint, bar = 'parkerized', 'paint_k', 'blued'
    W = 0.03
    st_top, st_bot = bore + 0.018, bore - 0.012          # carrello
    fr_top, fr_bot = bore - 0.012, bore - 0.034          # fusto
    zs0, zs1 = zm, gz + 0.045                            # carrello: davanti / dietro
    # carrello con le zigrinature e le finestre
    sl = P([(zs0, st_bot), (zs0, st_top - 0.006), (zs0 + 0.008, st_top), (zs1 - 0.004, st_top), (zs1, st_top - 0.006), (zs1, st_bot)], W, 0.002, 2)
    cuts = []
    for s in (1, -1):
        for k in range(7):   # zigrinature dietro, inclinate
            z = zs1 - 0.012 - k * 0.0055
            c = transform(box((0, 0, 0), (0.004, 0.024, 0.0022)), Matrix.Translation((s * W / 2, bore + 0.003, z)) @ Matrix.Rotation(math.radians(-12), 4, 'X'))
            cuts.append(c)
        for k in range(4):   # zigrinature davanti
            cuts.append(transform(box((0, 0, 0), (0.004, 0.02, 0.0022)), Matrix.Translation((s * W / 2, bore + 0.004, zs0 + 0.018 + k * 0.0055)) @ Matrix.Rotation(math.radians(-12), 4, 'X')))
        for z0, z1 in ((zs0 + 0.05, zs0 + 0.09), (zs0 + 0.1, zs0 + 0.135)):   # finestre allungate
            cuts.append(box((s * W / 2, bore + 0.008, (z0 + z1) / 2), (0.006, 0.006, z1 - z0), 0.002))
    cuts.append(box((W / 2, bore + 0.006, gz - 0.01), (0.012, 0.012, 0.03), 0.001))     # finestra d'espulsione
    B.add(boolean_bm(sl, cuts), met)
    B.add(box((W / 2 - 0.004, bore + 0.006, gz - 0.01), (0.006, 0.01, 0.028), 0.0008), 'bare')
    B.add(box((0, st_top + 0.0005, (zs0 + zs1) / 2), (0.008, 0.002, zs1 - zs0 - 0.02), 0.0006), met)   # costola del dorso
    # mire con i punti
    B.add(box((0, st_top + 0.004, zs0 + 0.01), (0.004, 0.008, 0.006), 0.0006), met)
    B.add(cyl((0, st_top + 0.0055, zs0 + 0.0065), 0.0011, 0.001, 'z', 8), 'glow')
    B.add(box((0, st_top + 0.004, zs1 - 0.008), (0.016, 0.008, 0.008), 0.001), met)
    for s in (1, -1):
        B.add(cyl((s * 0.005, st_top + 0.006, zs1 - 0.0125), 0.001, 0.001, 'z', 8), 'glow')
    # canna che sporge con la punta filettata
    B.add(lathe([(zm - 0.024, 0.0068), (zs0 + 0.004, 0.0068)], 'z', 18, (0, bore, 0)), bar)
    for k in range(6):
        z = zm - 0.022 + k * 0.0035
        B.add(lathe([(z - 0.0012, 0.0076), (z + 0.0012, 0.0076)], 'z', 18, (0, bore, 0)), bar)
    B.add(cyl((0, bore, zm - 0.0245), 0.0042, 0.002, 'z', 14), 'blued')
    # fusto con la guida sotto
    fz0 = zs0 + 0.014
    fr = P([(fz0, fr_bot + 0.004), (fz0, fr_top), (zs1 - 0.002, fr_top), (zs1 + 0.006, fr_top - 0.01), (gz + 0.02, fr_bot), (fz0 + 0.004, fr_bot)], W - 0.002, 0.002, 2)
    B.add(fr, paint)
    for z in np.arange(fz0 + 0.008, gz - 0.07, 0.008):
        B.add(box((0, fr_bot - 0.002, z), (W - 0.004, 0.004, 0.004), 0.0006), paint)
    for s in (1, -1):
        B.add(cyl((s * (W / 2 - 0.0005), fr_top - 0.004, gz - 0.035), 0.0035, 0.003, 'x', 12, 0.0005), 'bare')   # perno del carrello
        B.add(box((s * (W / 2 - 0.0002), fr_top - 0.004, gz - 0.028), (0.002, 0.004, 0.012), 0.0004), met)       # leva di smontaggio
    B.add(box((-W / 2 - 0.001, fr_top - 0.002, gz + 0.022), (0.004, 0.006, 0.014), 0.0008), met)                # sicura (sinistra)
    B.add(box((W / 2 + 0.001, fr_top - 0.002, gz + 0.022), (0.004, 0.006, 0.014), 0.0008), met)
    # ponticello squadrato con la punta per il dito
    tz0, tz1 = gz - 0.07, gz - 0.006
    ty = fr_bot - 0.03
    tg = P([(tz0, fr_bot), (tz0 - 0.004, ty + 0.004), (tz0 + 0.004, ty), (tz1, ty), (tz1, fr_bot)], 0.012, 0.0015, 1)
    tg = boolean_bm(tg, [P([(tz0 + 0.006, fr_bot + 0.002), (tz0 + 0.004, ty + 0.006), (tz0 + 0.01, ty + 0.005), (tz1 - 0.004, ty + 0.005), (tz1 - 0.004, fr_bot + 0.002)], 0.03, 0.0, 1)])
    B.add(tg, paint)
    B.add(transform(box((0, 0, 0), (0.006, 0.02, 0.005), 0.001), Matrix.Translation((0, fr_bot - 0.012, gz - 0.028)) @ Matrix.Rotation(math.radians(8), 4, 'X')), 'bare')   # grilletto
    # impugnatura con le guance zigrinate e il fondello
    ga = math.radians(16)
    gh = 0.088
    def gp(y, z):   # punto lungo l'impugnatura inclinata
        return (gz + 0.012 + (fr_bot - y) * math.tan(ga) + z, y)
    gpts = [gp(fr_bot, -0.02), gp(fr_bot - gh, -0.024), gp(fr_bot - gh, 0.026), gp(fr_bot, 0.034)]
    B.add(P([(z, y) for z, y in gpts], W - 0.002, 0.004, 3), paint)
    for s in (1, -1):
        pan = [(z, y) for z, y in (gp(fr_bot - 0.01, -0.015), gp(fr_bot - gh + 0.012, -0.018), gp(fr_bot - gh + 0.012, 0.018), gp(fr_bot - 0.01, 0.024))]
        B.add(P(pan, 0.004, 0.001, 1, s * (W / 2 + 0.0005)), 'rubber')
        for k in range(7):   # zigrinatura delle guance
            y = fr_bot - 0.018 - k * 0.0095
            z0, _ = gp(y, -0.008); z1, _ = gp(y, 0.012)
            B.add(box((s * (W / 2 + 0.0026), y, (z0 + z1) / 2), (0.0015, 0.003, z1 - z0), 0.0003), 'rubber')
        B.add(cyl((s * (W / 2 + 0.0028), fr_bot - 0.03, gp(fr_bot - 0.03, 0.002)[0]), 0.0028, 0.0015, 'x', 10), 'bare')
        B.add(cyl((s * (W / 2 + 0.0028), fr_bot - gh + 0.025, gp(fr_bot - gh + 0.025, 0.002)[0]), 0.0028, 0.0015, 'x', 10), 'bare')
    zf, yf = gp(fr_bot - gh, 0.001)
    B.add(transform(box((0, 0, 0), (W + 0.002, 0.008, 0.054), 0.002), Matrix.Translation((0, yf - 0.002, zf)) @ Matrix.Rotation(-ga, 4, 'X')), met)   # fondello
    B.add(box((0, fr_bot - 0.004, gp(fr_bot, 0.03)[0] - 0.004), (W - 0.006, 0.012, 0.012), 0.002), met)              # codetta
    # cane esterno
    B.add(transform(box((0, 0, 0), (0.008, 0.016, 0.006), 0.0015), Matrix.Translation((0, st_bot + 0.002, zs1 + 0.006)) @ Matrix.Rotation(math.radians(-25), 4, 'X')), 'bare')
    B.grip_r = (0.0, fr_bot - 0.04, gp(fr_bot - 0.04, 0.004)[0])


def heavy_pistol_vanguard(B, lay, st, rng, energy=False):
    """Pistola a Proiettili Pesanti (Vanguard, per le Vanguard Armor). Disegno proprio da idee generali delle pistole
    pesanti: corpo a blocco unico (niente carrello sottile) con la guida a feritoie sul dorso e le piastre rivettate,
    blocco di bocca squadrato col foro grande e il foro di sfiato, fessure di raffreddamento sul fianco, torcia
    cilindrica sotto la canna, caricatore dritto che sporge sotto davanti all'impugnatura, impugnatura larga con le
    scanalature per le dita e il caricatore dentro, cane a sperone e coda alta. Calibro .50: compensatore forato e
    anello di bocca d'ottone.
    energy=True (Pistola a Impulsi del Candidato): la stessa pistola pesante a energia, a misura d'uomo (niente x1,35):
    fessure, scanalature e sfoghi accesi, bobina accesa nella finestra, lente accesa in bocca, condensatore acceso
    sotto la canna al posto della torcia, e la BATTERIA da cambiare che entra dal fondo dell'impugnatura e sporge
    sotto, con le tacche di carica accese e i cavi di rame che risalgono al corpo."""
    B.bore = bore = 0.0275                     # fisso: la forgia riscrive la bocca (scalata) nel modello a blocchi
    gz, gy = 0.055, -0.077                   # fisso: le prese le scrive la forgia
    zm = gz - 0.37                           # canna lunga
    B.muzzle = (0.0, bore, zm - 0.004)
    met, paint, bar = 'gunmetal', 'paint_v', 'blued'
    if energy:
        col = lay.emissive_color()
        B.glow_color = tuple(min(1.0, c * 1.4) for c in col) if col else (1.0, 0.35, 0.1)
    W = 0.068
    top, bot = bore + 0.046, bore - 0.04
    zr = gz + 0.06                                     # coda del corpo
    zf = zm + 0.11                                     # davanti del corpo (dietro il compensatore lungo)
    # corpo a blocco con la coda alta e il gradino davanti
    body = P([(zf, bot), (zf, top - 0.012), (zf + 0.01, top), (zr - 0.03, top), (zr - 0.012, top + 0.006), (zr + 0.004, top + 0.006),
              (zr + 0.006, top - 0.01), (zr, bore - 0.004), (zr - 0.01, bot), ], W, 0.004, 2)
    cuts = []
    for s in (1, -1):
        for k in range(3):   # fessure verticali di raffreddamento dietro
            cuts.append(box((s * W / 2, bore + 0.012, zr - 0.035 - k * 0.012), (0.008, 0.03, 0.005), 0.002))
        for y in (bore - 0.008, bore - 0.022):   # scanalature orizzontali davanti
            cuts.append(box((s * W / 2, y, zf + 0.06), (0.006, 0.006, 0.09), 0.002))
    cuts.append(box((W / 2, bore + 0.018, gz - 0.06), (0.012, 0.014, 0.05), 0.002))      # finestra d'espulsione
    B.add(boolean_bm(body, cuts), met)
    B.add(box((W / 2 - 0.004, bore + 0.018, gz - 0.06), (0.006, 0.012, 0.046), 0.001), 'bare' if not energy else 'glow')   # otturatore / bobina accesa
    if energy:
        for s in (1, -1):
            B.add(box((s * (W / 2 - 0.003), bore + 0.012, zr - 0.047), (0.002, 0.028, 0.036), 0.0), 'glow')     # dietro le fessure
            for y in (bore - 0.008, bore - 0.022):
                B.add(box((s * (W / 2 - 0.0026), y, zf + 0.06), (0.002, 0.004, 0.086), 0.0), 'glow')         # nelle scanalature
    # piastre verniciate rivettate sui fianchi
    for s in (1, -1):
        B.add(box((s * (W / 2 + 0.002), bore + 0.02, (zf + gz - 0.03) / 2), (0.004, 0.026, gz - 0.03 - zf - 0.02), 0.0015), paint)
        screws(B, [(s * (W / 2 + 0.004), y, z) for y in (bore + 0.03, bore + 0.01) for z in (zf + 0.02, gz - 0.06)], 0.0035, s)
        B.add(cyl((s * (W / 2 + 0.002), bore + 0.0, zr - 0.02), 0.012, 0.004, 'x', 24, 0.001), met)   # mozzo tondo dietro
        B.add(cyl((s * (W / 2 + 0.004), bore + 0.0, zr - 0.02), 0.006, 0.003, 'x', 16), 'bare')
        B.add(box((s * (W / 2 + 0.002), bot + 0.008, gz - 0.02), (0.004, 0.008, 0.02), 0.001), 'bare')   # sicura
    # guida a feritoie sul dorso
    rz0, rz1 = zf + 0.02, gz - 0.035
    rail = box((0, top + 0.006, (rz0 + rz1) / 2), (0.028, 0.012, rz1 - rz0), 0.002)
    rc = [box((0, top + 0.009, z), (0.034, 0.008, 0.014), 0.002) for z in np.arange(rz0 + 0.02, rz1 - 0.01, 0.026)]
    B.add(boolean_bm(rail, rc), met)
    B.add(box((0, top + 0.011, zf + 0.008), (0.006, 0.022, 0.008), 0.001), met)               # mirino
    B.add(box((0, top + 0.01, rz1 + 0.012), (0.024, 0.02, 0.012), 0.002), met)                # tacca
    # blocco di bocca squadrato col foro grande e lo sfiato
    mb = box((0, bore + 0.002, zm + 0.055), (W + 0.004, top - bot + 0.004, 0.112), 0.007)
    mc = [cyl((0, bore, zm), 0.0095, 0.2, 'z', 24)]
    for z in (zm + 0.016, zm + 0.034, zm + 0.052, zm + 0.07, zm + 0.088):   # sfoghi del compensatore lungo, sopra e sui fianchi
        mc.append(box((0, top + 0.004, z), (0.02, 0.03, 0.008), 0.002))
        mc.append(box((0, bore + 0.004, z), (W + 0.03, 0.012, 0.008), 0.002))
    B.add(boolean_bm(mb, mc), met)
    B.add(lathe([(zm + 0.004, 0.0095), (zf + 0.01, 0.0095)], 'z', 24, (0, bore, 0)), 'blued')
    B.add(lathe([(zm - 0.003, 0.0105), (zm + 0.003, 0.0135), (zm + 0.006, 0.0135)], 'z', 28, (0, bore, 0)), 'brass')   # anello di bocca d'ottone
    if energy:
        B.add(cyl((0, bore, zm + 0.004), 0.009, 0.003, 'z', 24), 'glow')                                     # lente
        for z in (zm + 0.016, zm + 0.034, zm + 0.052, zm + 0.07, zm + 0.088):
            B.add(box((0, bore + 0.004, z), (W - 0.004, 0.008, 0.005), 0.0), 'glow')                         # sfoghi accesi
    for s in (1, -1):
        screws(B, [(s * (W / 2 + 0.003), bot + 0.008, zm + 0.015), (s * (W / 2 + 0.003), bot + 0.008, zm + 0.045)], 0.003, s)
    # torcia cilindrica sotto la canna
    ty = bot - 0.016
    B.add(box((0, bot - 0.004, zf + 0.03), (0.022, 0.012, 0.06), 0.002), met)
    if not energy:
        B.add(lathe([(zm + 0.004, 0.012), (zm + 0.008, 0.0145), (zf + 0.07, 0.0145), (zf + 0.076, 0.011)], 'z', 24, (0, ty, 0)), bar)
        B.add(cyl((0, ty, zm + 0.003), 0.011, 0.002, 'z', 20), 'glass')
        B.add(box((0.0145, ty, zf + 0.035), (0.004, 0.008, 0.022), 0.001), 'rubber')            # pulsante
    else:   # condensatore acceso sotto la canna, con i tappi e gli anelli di rame
        B.add(lathe([(zm + 0.014, 0.0095), (zf + 0.064, 0.0095)], 'z', 18, (0, ty, 0)), 'glow')
        for z in (zm + 0.01, zf + 0.07):
            B.add(lathe([(z - 0.008, 0.0145), (z + 0.008, 0.0145)], 'z', 24, (0, ty, 0)), bar)
        for z in np.linspace(zm + 0.035, zf + 0.045, 4):
            B.add(lathe([(z - 0.002, 0.0115), (z + 0.002, 0.0115)], 'z', 18, (0, ty, 0)), 'copper')
    # ponticello squadrato e grilletto
    tz0, tz1 = gz - 0.085, gz - 0.008
    tyb = bot - 0.034
    tg = P([(tz0, bot), (tz0, tyb + 0.004), (tz0 + 0.004, tyb), (tz1, tyb), (tz1, bot)], 0.014, 0.002, 1)
    tg = boolean_bm(tg, [box((0, (bot + tyb) / 2 + 0.002, (tz0 + tz1) / 2), (0.03, bot - tyb - 0.008, tz1 - tz0 - 0.01), 0.002)])
    B.add(tg, met)
    B.add(transform(box((0, 0, 0), (0.008, 0.022, 0.007), 0.0015), Matrix.Translation((0, bot - 0.014, gz - 0.035)) @ Matrix.Rotation(math.radians(10), 4, 'X')), 'bare')
    # impugnatura larga inclinata con le scanalature per le dita
    ga = math.radians(14)
    gh = 0.12
    GW = W + 0.016                                     # impugnatura piu' larga del corpo
    def gp(y, z): return (gz + (bot - y) * math.tan(ga) + z, y)
    gpts = [gp(bot, -0.016), gp(bot - gh, -0.026), gp(bot - gh, 0.04), gp(bot - gh * 0.5, 0.058), gp(bot, 0.064)]
    grip_bm = P([(z, y) for z, y in gpts], GW, 0.008, 3)
    fc = []
    for k in range(3):   # scanalature per le dita davanti
        y = bot - 0.022 - k * 0.026
        z, _ = gp(y, -0.026)
        fc.append(cyl((0, y, z - 0.004), 0.0095, 0.1, 'x', 16))
    B.add(boolean_bm(grip_bm, fc), 'rubber')
    for s in (1, -1):   # guance a quadretti
        pan = [gp(bot - 0.012, -0.004), gp(bot - gh + 0.014, -0.012), gp(bot - gh + 0.014, 0.032), gp(bot - 0.012, 0.05)]
        B.add(P(pan, 0.004, 0.001, 1, s * (GW / 2 - 0.001)), paint)
        for k in range(9):
            y = bot - 0.02 - k * 0.011
            z0, _ = gp(y, -0.002); z1, _ = gp(y, 0.036)
            B.add(box((s * (GW / 2 + 0.0014), y, (z0 + z1) / 2), (0.0016, 0.0035, z1 - z0), 0.0004), 'rubber')
    zfb, yfb = gp(bot - gh, 0.007)
    B.add(transform(box((0, 0, 0), (GW + 0.002, 0.012, 0.074), 0.003), Matrix.Translation((0, yfb - 0.004, zfb)) @ Matrix.Rotation(-ga, 4, 'X')), met)   # fondello
    # calcio della pistola: coda massiccia sopra la mano (beavertail) con il dorso rinforzato
    bz = gp(bot, 0.064)[0]
    B.add(P([(zr - 0.02, top - 0.004), (zr + 0.012, top - 0.004), (bz + 0.03, bot + 0.012), (bz + 0.028, bot - 0.006), (bz - 0.004, bot - 0.014), (zr - 0.02, bot)], GW - 0.004, 0.006, 3), met)
    for s in (1, -1):
        screws(B, [(s * (GW / 2 - 0.002), bot + 0.012, bz - 0.01), (s * (GW / 2 - 0.002), bore - 0.004, zr - 0.004)], 0.0035, s)
    B.add(transform(box((0, 0, 0), (GW - 0.008, 0.07, 0.01), 0.003), Matrix.Translation(Vector(gp(bot - 0.045, 0.062)[::-1] if False else (0, bot - 0.045, gp(bot - 0.045, 0.062)[0]))) @ Matrix.Rotation(-ga, 4, 'X')), met)   # dorso rinforzato
    # cane a sperone
    B.add(transform(box((0, 0, 0), (0.012, 0.024, 0.008), 0.002), Matrix.Translation((0, top - 0.008, zr + 0.016)) @ Matrix.Rotation(math.radians(-30), 4, 'X')), 'bare')
    # caricatore dentro l'impugnatura: fondello largo che sporge sotto e finestra dei colpi .50 sul fianco
    if not energy:
        zmg, ymg = gp(bot - gh - 0.014, 0.008)
        B.add(transform(box((0, 0, 0), (GW + 0.004, 0.016, 0.08), 0.004), Matrix.Translation((0, ymg, zmg)) @ Matrix.Rotation(-ga, 4, 'X')), met)
        B.add(transform(box((0, 0, 0), (GW - 0.01, 0.004, 0.06), 0.001), Matrix.Translation((0, ymg - 0.009, zmg)) @ Matrix.Rotation(-ga, 4, 'X')), 'brass')
        zw, yw = gp(bot - 0.06, 0.044)
        B.add(transform(box((0, 0, 0), (0.0014, 0.05, 0.008), 0.0004), Matrix.Translation((-GW / 2 - 0.0005, yw, zw)) @ Matrix.Rotation(-ga, 4, 'X')), 'brass')
    else:
        # batteria da cambiare: entra dal fondo dell'impugnatura e sporge sotto, rossa con le fasce, tacche accese,
        # linguetta di gomma per estrarla; cavi di rame dal fianco della batteria al corpo
        bh = 0.05
        zb_, yb_ = gp(bot - gh - bh / 2 + 0.006, 0.008)
        Mb = Matrix.Translation((0, yb_, zb_)) @ Matrix.Rotation(-ga, 4, 'X')
        B.add(transform(box((0, 0, 0), (GW + 0.006, bh, 0.084), 0.006), Mb), paint)
        for dy in (bh / 2 - 0.006, -bh / 2 + 0.006):
            B.add(transform(box((0, dy, 0), (GW + 0.01, 0.007, 0.088), 0.002), Mb), met)
        for s in (1, -1):
            for k in range(4):
                B.add(transform(box((s * (GW / 2 + 0.0036), 0.006 - k * 0.0, -0.026 + k * 0.016), (0.0012, 0.014, 0.01), 0.0), Mb), 'glow')
            B.add(transform(box((s * (GW / 2 + 0.0036), -0.012, 0.0), (0.0012, 0.005, 0.06), 0.0), Mb), 'hazard')
        B.add(transform(box((0, -bh / 2 - 0.006, 0.0), (0.018, 0.01, 0.04), 0.003), Mb), 'rubber')   # linguetta
        for x in (-0.018, 0.018):
            p0 = Mb @ Vector((x * 1.9, 0.012, 0.04))
            pts = [tuple(p0), (x * 2.1, bot - gh * 0.45, gp(bot - gh * 0.45, 0.07)[0]), (x * 1.6, bot - 0.004, zr - 0.03)]
            B.add(tube(pts, 0.0032, segs=8), 'copper')
    # costola di rinforzo e targhetta d'ottone incisa sul fianco destro
    B.add(box((W / 2 + 0.0045, bore + 0.034, (zf + gz - 0.03) / 2), (0.002, 0.008, 0.05), 0.0005), 'brass')
    B.add(box((0, top + 0.001, zr - 0.012), (W - 0.01, 0.004, 0.03), 0.001), met)
    B.grip_r = (0.0, bot - 0.045, gp(bot - 0.045, 0.018)[0])
    # pistola da armatura potenziata: tutto il pezzo piu' grosso, attorno all'impugnatura (la mano resta li')
    SC = 1.35 if not energy else 1.0
    c = Vector(B.grip_r)
    M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
    for bm_, _, _ in B.parts: transform(bm_, M)
    for bm_ in B.glow: transform(bm_, M)
    B.muzzle = tuple(M @ Vector(B.muzzle))


def revolver(B, lay, st, rng, heavy=False):
    """Revolver Standard (Zeughaus) e Revolver Pesante (Vanguard Armor). Disegno proprio da idee generali dei revolver
    classici e moderni: telaio pieno col ponte sopra il tamburo, tamburo scanalato, canna con la bindella a finestre e
    il sottocanna pieno lungo tutta la canna, cane a sperone, ponticello tondo, impugnatura con le scanalature per le
    dita. Il Pesante e' un revolver da armatura potenziata: enorme, tamburo da 5 con le cartucce-razzo che si vedono
    davanti, canna a bocca larga con il compensatore e le prese d'aria, piastre rivettate."""
    B.bore = bore = lay.bore
    gz, gy = 0.05, -0.07                     # fisso: le prese le scrive la forgia
    K = 1.0                                  # misure del revolver standard; il pesante e' scalato alla fine
    met = 'gunmetal' if heavy else 'parkerized'
    paint = 'paint_v' if heavy else 'paint_k'
    bar = 'blued'
    W = 0.034 if not heavy else 0.04
    top = bore + 0.022
    bot = bore - 0.03
    cr = 0.0215 if not heavy else 0.026      # raggio del tamburo
    cyl_y = bore - 0.004
    cz0, cz1 = gz - 0.1, gz - 0.035          # tamburo
    zm = gz - (0.27 if not heavy else 0.3)   # bocca
    nch = 6 if not heavy else 5
    chr_ = 0.0055 if not heavy else 0.0085   # camere
    # --- telaio: ponte sopra il tamburo, finestra del tamburo, coda verso il cane
    fr = P([(cz0 - 0.008, bot + 0.002), (cz0 - 0.008, top), (gz + 0.006, top), (gz + 0.024, top - 0.012), (gz + 0.028, bore - 0.004),
            (gz + 0.02, bot - 0.008), (gz - 0.01, bot - 0.012), (cz1 + 0.004, bot - 0.012), (cz0 - 0.008, bot - 0.012)], W, 0.003, 2)
    fr = boolean_bm(fr, [box((0, cyl_y, (cz0 + cz1) / 2), (W + 0.02, cr * 2 + 0.004, cz1 - cz0 + 0.002), 0.004)])
    B.add(fr, met)
    B.add(box((0, top - 0.003, (cz0 + cz1) / 2), (W - 0.004, 0.006, cz1 - cz0 + 0.004), 0.002), met)   # ponte
    for s in (1, -1):
        screws(B, [(s * W / 2, bot + 0.002, gz - 0.008), (s * W / 2, top - 0.008, gz + 0.008), (s * W / 2, bot - 0.004, cz1 + 0.012)], 0.0028, s)
    B.add(box((-W / 2 - 0.001, top - 0.012, gz - 0.012), (0.004, 0.008, 0.012), 0.001), 'bare')          # sgancio del tamburo (sinistra)
    # --- tamburo scanalato
    drum = lathe([(cz0 + 0.002, cr * 0.92), (cz0 + 0.006, cr), (cz1 - 0.004, cr), (cz1, cr * 0.94)], 'x' if False else 'z', 36)
    dc = []
    for k in range(nch):
        a = k * 2 * math.pi / nch + math.pi / nch
        dc.append(transform(cyl((0, 0, (cz0 + cz1) / 2 + 0.006), (0.004 if not heavy else 0.006), cz1 - cz0 - 0.018, 'z', 12),
                            Matrix.Translation((math.cos(a) * cr * 1.02, math.sin(a) * cr * 1.02, 0))))   # scanalature
        b = k * 2 * math.pi / nch
        dc.append(transform(cyl((0, 0, cz0), chr_, 0.03, 'z', 14), Matrix.Translation((math.cos(b + math.pi / 2) * cr * 0.55, math.sin(b + math.pi / 2) * cr * 0.55, 0))))   # camere
    B.add(translate(boolean_bm(drum, dc), (0, cyl_y, 0)), met if not heavy else bar)
    B.add(lathe([(cz0 - 0.004, 0.005), (cz1 + 0.004, 0.005)], 'z', 14, (0, cyl_y, 0)), 'bare')          # perno
    # cartucce nelle camere (davanti): ottone, nel pesante la punta-razzo
    for k in range(nch):
        b = k * 2 * math.pi / nch
        x, y = math.cos(b + math.pi / 2) * cr * 0.55, cyl_y + math.sin(b + math.pi / 2) * cr * 0.55
        if heavy:
            B.add(lathe([(cz0 + 0.003, chr_ * 0.9), (cz0 + 0.012, chr_ * 0.9)], 'z', 14, (x, y, 0)), 'brass')
            B.add(lathe([(cz0 - 0.006, 0.0), (cz0 - 0.002, chr_ * 0.6), (cz0 + 0.004, chr_ * 0.86)], 'z', 14, (x, y, 0)), 'copper')
        else:
            B.add(cyl((x, y, cz0 + 0.004), chr_ * 0.85, 0.002, 'z', 12), 'brass')
    # --- canna, bindella a finestre, sottocanna pieno
    br = 0.0095 if not heavy else 0.014
    bz1 = cz0 - 0.008
    B.add(lathe([(zm, br), (bz1, br)], 'z', 24, (0, bore, 0)), bar)
    rib = box((0, top - 0.002, (zm + bz1) / 2 + 0.004), (0.016 if not heavy else 0.024, 0.014, bz1 - zm - 0.004), 0.003)
    rc = [box((0, top, zm + 0.04 + k * 0.05), (0.04, 0.006, 0.032), 0.002) for k in range(int((bz1 - zm - 0.06) / 0.05))]
    B.add(boolean_bm(rib, rc), met)
    ul_h = 0.026 if not heavy else 0.034
    ul = box((0, bore - br - ul_h / 2 + 0.004, (zm + bz1) / 2 + 0.002), (W - 0.004, ul_h, bz1 - zm - 0.002), 0.004)
    uc = []
    for s in (1, -1):   # scanalatura lunga sul fianco del sottocanna
        uc.append(box((s * (W / 2), bore - br - ul_h / 2 + 0.004, (zm + bz1) / 2 + 0.01), (0.006, 0.007, bz1 - zm - 0.05), 0.002))
    B.add(boolean_bm(ul, uc), paint)
    B.add(lathe([(zm + 0.004, 0.006), (bz1 - 0.01, 0.006)], 'z', 12, (0, bore - br - ul_h * 0.6, 0)), 'bare')   # asta dell'estrattore
    # mire
    B.add(box((0, top + 0.009, zm + 0.008), (0.004, 0.01, 0.01), 0.0006), met)
    B.add(box((0, top + 0.004, gz - 0.008), (0.014, 0.008, 0.012), 0.001), met)
    # --- cane a sperone, grilletto, ponticello tondo
    B.add(transform(box((0, 0, 0), (0.008, 0.026, 0.01), 0.002), Matrix.Translation((0, top - 0.004, gz + 0.022)) @ Matrix.Rotation(math.radians(-35), 4, 'X')), 'bare')
    for k in range(3):
        B.add(transform(box((0, 0, 0), (0.0085, 0.002, 0.004), 0.0), Matrix.Translation((0, top + 0.006 + k * 0.003, gz + 0.028 + k * 0.002)) @ Matrix.Rotation(math.radians(-35), 4, 'X')), met)
    tg = []
    for t in np.linspace(0, 1, 16):
        a = math.pi * (0.05 + 0.95 * t)
        tg.append((0, bot - 0.012 - 0.024 * math.sin(a), gz - 0.03 + 0.03 * math.cos(a)))
    B.add(tube(tg, 0.0032, segs=8), met)
    B.add(transform(box((0, 0, 0), (0.006, 0.022, 0.006), 0.0012), Matrix.Translation((0, bot - 0.022, gz - 0.028)) @ Matrix.Rotation(math.radians(12), 4, 'X')), 'bare')
    # --- impugnatura curva con le scanalature per le dita
    ga = math.radians(22)
    gh = 0.095
    def gp(y, z): return (gz + 0.012 + (bot - 0.012 - y) * math.tan(ga) + z, y)
    y0 = bot - 0.008
    gpts = [gp(y0, -0.016), gp(y0 - gh, -0.022), gp(y0 - gh - 0.008, 0.002), gp(y0 - gh, 0.03), gp(y0 - gh * 0.45, 0.034), gp(y0, 0.024)]
    g_ = P([(z, y) for z, y in gpts], W + 0.006, 0.007, 3)
    gc = [cyl((0, y0 - 0.018 - k * 0.022, gp(y0 - 0.018 - k * 0.022, -0.022)[0] - 0.004), 0.0075, 0.1, 'x', 14) for k in range(3)]
    B.add(boolean_bm(g_, gc), 'rubber')
    for s in (1, -1):
        pan = [gp(y0 - 0.008, -0.008), gp(y0 - gh + 0.01, -0.014), gp(y0 - gh + 0.01, 0.02), gp(y0 - 0.008, 0.016)]
        B.add(P(pan, 0.004, 0.001, 1, s * ((W + 0.006) / 2)), paint)
        for k in range(8):
            y = y0 - 0.014 - k * 0.0095
            z0, _ = gp(y, -0.006); z1, _ = gp(y, 0.016)
            B.add(box((s * ((W + 0.006) / 2 + 0.0024), y, (z0 + z1) / 2), (0.0014, 0.003, z1 - z0), 0.0003), 'rubber')
        zs, ys = gp(y0 - gh * 0.5, 0.004)
        B.add(cyl((s * ((W + 0.006) / 2 + 0.003), ys, zs), 0.0035, 0.002, 'x', 12), 'bare')
    zb_, yb_ = gp(y0 - gh - 0.004, 0.004)
    B.add(transform(box((0, 0, 0), (W + 0.008, 0.008, 0.05), 0.003), Matrix.Translation((0, yb_, zb_)) @ Matrix.Rotation(-ga, 4, 'X')), met)   # tallone
    B.grip_r = (0.0, y0 - 0.035, gp(y0 - 0.035, 0.006)[0])
    B.muzzle = (0.0, bore, zm - 0.002)
    if heavy:
        # --- compensatore a bocca larga con le prese d'aria e piastre rivettate
        mb = box((0, bore + 0.002, zm + 0.03), (W + 0.012, br * 2 + 0.024, 0.06), 0.006)
        mc = [cyl((0, bore, zm), br - 0.002, 0.2, 'z', 24)]
        for z in (zm + 0.014, zm + 0.03, zm + 0.046):
            mc.append(box((0, bore + br + 0.012, z), (0.026, 0.02, 0.008), 0.002))
            mc.append(box((0, bore, z), (W + 0.04, 0.01, 0.008), 0.002))
        B.add(boolean_bm(mb, mc), met)
        B.add(lathe([(zm - 0.003, br + 0.002), (zm + 0.004, br + 0.006), (zm + 0.006, br + 0.006)], 'z', 28, (0, bore, 0)), 'brass')
        B.add(cyl((0, bore, zm + 0.05), br - 0.003, 0.002, 'z', 20), 'blued')
        for s in (1, -1):
            B.add(box((s * (W / 2 + 0.0025), bore + 0.004, (zm + 0.07 + bz1) / 2), (0.004, 0.022, bz1 - zm - 0.09), 0.0015), paint)
            screws(B, [(s * (W / 2 + 0.005), y, z) for y in (bore + 0.012, bore - 0.004) for z in (zm + 0.08, bz1 - 0.012)], 0.003, s)
            B.add(box((s * (W / 2 + 0.003), top - 0.006, (cz0 + cz1) / 2), (0.003, 0.008, cz1 - cz0), 0.001), 'brass')   # bordo del ponte
        # tutto piu' grosso, attorno all'impugnatura
        SC = 1.45
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))


def revolver2(B, lay, st, rng, heavy=False):
    """Revolver Standard (Zeughaus) e Revolver Pesante (Vanguard Armor). Disegno proprio da idee generali dei revolver
    moderni a canna lunga: tamburo grande e tondo ben in vista, telaio col ponte, canna dentro una camicia alta e
    squadrata (sopra la canna, sotto il sottocanna pieno) con la lunga scanalatura incassata sul fianco, mire alte,
    cane a sperone, ponticello squadrato, impugnatura di gomma a costole orizzontali, torcia sotto la canna.
    Il Pesante e' lo stesso revolver molto piu' grosso, tamburo da 5 con le cartucce-razzo e bocca larga."""
    B.bore = bore = 0.025                     # fisso: la forgia riscrive la bocca (scalata) nel modello a blocchi
    gz, gy = 0.05, -0.07                     # fisso: le prese le scrive la forgia
    met = 'gunmetal' if heavy else 'bare'
    frame = 'gunmetal' if heavy else 'parkerized'
    paint = 'paint_v' if heavy else 'paint_k'
    bar = 'blued'
    W = 0.032 if not heavy else 0.038
    cr = 0.026 if not heavy else 0.03          # raggio del tamburo
    cyl_y = bore - 0.006
    top = cyl_y + cr + 0.006                   # ponte
    bot = cyl_y - cr - 0.002                   # sotto il tamburo
    cz0, cz1 = gz - 0.115, gz - 0.04           # tamburo
    zm = gz - (0.31 if not heavy else 0.33)    # bocca
    nch = 6 if not heavy else 5
    chr_ = 0.0058 if not heavy else 0.0095
    # --- telaio: ponte, piastra di rinculo, coda del cane, parte sotto il tamburo
    ylow = cyl_y - cr * 0.45                    # sotto il tamburo il telaio e' aperto: il tamburo sporge in basso
    fr = P([(cz0 - 0.01, ylow), (cz0 - 0.01, top), (gz + 0.002, top), (gz + 0.02, top - 0.006), (gz + 0.028, cyl_y),
            (gz + 0.02, bot - 0.004), (gz - 0.012, bot - 0.012), (cz1 + 0.002, bot - 0.012), (cz1 + 0.002, ylow)], W, 0.003, 2)
    fr = boolean_bm(fr, [box((0, cyl_y, (cz0 + cz1) / 2), (W + 0.02, cr * 2 + 0.003, cz1 - cz0 + 0.003), 0.004)])
    B.add(fr, frame)
    B.add(box((0, top - 0.003, (cz0 + cz1) / 2), (W - 0.006, 0.006, cz1 - cz0 + 0.006), 0.002), frame)    # ponte
    for s in (1, -1):
        screws(B, [(s * W / 2, bot - 0.004, gz - 0.006), (s * W / 2, top - 0.008, gz + 0.006), (s * W / 2, top - 0.008, cz0 - 0.004)], 0.0028, s)
        for k in range(3):   # tacche del selettore sul fianco dietro il tamburo
            B.add(box((s * (W / 2 + 0.0005), cyl_y + 0.004, gz - 0.026 + k * 0.006), (0.002, 0.004, 0.003), 0.0), 'bare')
    B.add(box((-W / 2 - 0.001, top - 0.012, gz - 0.016), (0.004, 0.008, 0.012), 0.001), 'bare')          # sgancio del tamburo
    # --- tamburo grande, tondo, scanalato, ben in vista
    drum = lathe([(cz0 + 0.002, cr * 0.9), (cz0 + 0.007, cr), (cz1 - 0.005, cr), (cz1, cr * 0.92)], 'z', 40)
    dc = []
    for k in range(nch):
        a = k * 2 * math.pi / nch + math.pi / nch
        dc.append(transform(cyl((0, 0, (cz0 + cz1) / 2 + 0.008), cr * 0.2, cz1 - cz0 - 0.02, 'z', 14),
                            Matrix.Translation((math.cos(a) * cr * 1.04, math.sin(a) * cr * 1.04, 0))))   # scanalature
        b = k * 2 * math.pi / nch + math.pi / 2
        dc.append(transform(cyl((0, 0, cz0), chr_, 0.03, 'z', 14), Matrix.Translation((math.cos(b) * cr * 0.56, math.sin(b) * cr * 0.56, 0))))
    B.add(translate(boolean_bm(drum, dc), (0, cyl_y, 0)), 'steel' if not heavy else bar)
    B.add(lathe([(cz0 - 0.004, 0.0055), (cz1 + 0.004, 0.0055)], 'z', 14, (0, cyl_y, 0)), 'bare')
    for k in range(nch):   # cartucce davanti
        b = k * 2 * math.pi / nch + math.pi / 2
        x, y = math.cos(b) * cr * 0.56, cyl_y + math.sin(b) * cr * 0.56
        if heavy:
            B.add(lathe([(cz0 + 0.003, chr_ * 0.9), (cz0 + 0.012, chr_ * 0.9)], 'z', 14, (x, y, 0)), 'brass')
            B.add(lathe([(cz0 - 0.007, 0.0), (cz0 - 0.002, chr_ * 0.6), (cz0 + 0.004, chr_ * 0.86)], 'z', 14, (x, y, 0)), 'copper')
        else:
            B.add(cyl((x, y, cz0 + 0.004), chr_ * 0.85, 0.002, 'z', 12), 'brass')
    # --- camicia alta e squadrata attorno alla canna: parte sopra e sottocanna, scanalatura incassata sul fianco
    sz0, sz1 = zm, cz0 - 0.008
    sh_top, sh_bot = top - 0.002, cyl_y - cr * 0.75
    shell = P([(sz0, sh_bot + 0.004), (sz0, sh_top - 0.004), (sz0 + 0.006, sh_top), (sz1, sh_top), (sz1, sh_bot), (sz0 + 0.006, sh_bot)], W - 0.002, 0.003, 2)
    cuts = [cyl((0, bore, sz0), (0.0062 if not heavy else 0.011), 0.1, 'z', 20)]
    ymid = (sh_top + sh_bot) / 2 + 0.004
    for s in (1, -1):   # lunga scanalatura incassata con la punta a scalpello davanti
        cuts.append(P([(sz0 + 0.03, ymid + 0.003), (sz0 + 0.045, ymid + 0.011), (sz1 - 0.03, ymid + 0.011), (sz1 - 0.03, ymid + 0.003)], 0.006, 0.0, 1, s * (W - 0.002) / 2))
        cuts.append(box((s * (W - 0.002) / 2, ymid - 0.007, (sz0 + sz1) / 2 + 0.01), (0.002, 0.0016, sz1 - sz0 - 0.04), 0.0))   # linea fra canna e sottocanna
    B.add(boolean_bm(shell, cuts), met)
    for s in (1, -1):
        B.add(box((s * ((W - 0.002) / 2 - 0.0012), ymid + 0.007, (sz0 + sz1) / 2 + 0.012), (0.002, 0.006, sz1 - sz0 - 0.07), 0.0005), paint)   # fondo della scanalatura
    B.add(box((0, sh_top + 0.0015, (sz0 + sz1) / 2), (0.012, 0.003, sz1 - sz0 - 0.01), 0.0008), frame)      # bindella
    B.add(lathe([(zm - 0.002, 0.0075 if not heavy else 0.0125), (zm + 0.003, 0.0085 if not heavy else 0.0145)], 'z', 24, (0, bore, 0)), 'brass' if heavy else 'blued')
    # mire alte
    B.add(box((0, sh_top + 0.008, zm + 0.01), (0.006, 0.016, 0.012), 0.001), frame)
    B.add(box((0, sh_top + 0.0105, zm + 0.0045), (0.004, 0.004, 0.002), 0.0), 'glow')
    for s in (1, -1):
        B.add(box((s * 0.005, top + 0.007, gz - 0.006), (0.004, 0.014, 0.012), 0.001), frame)
    # --- torcia sotto la canna, su un attacco
    ty = sh_bot - 0.016
    tz0, tz1 = zm + 0.05, zm + 0.13
    B.add(box((0, sh_bot - 0.005, (tz0 + tz1) / 2 + 0.01), (0.016, 0.01, 0.04), 0.002), frame)
    B.add(lathe([(tz0, 0.0105), (tz0 + 0.004, 0.0125), (tz1 - 0.01, 0.0125), (tz1, 0.0095), (tz1 + 0.012, 0.0095)], 'z', 20, (0, ty, 0)), bar)
    B.add(cyl((0, ty, tz0 - 0.001), 0.009, 0.002, 'z', 18), 'glass')
    for z in (tz0 + 0.014, tz1 - 0.018):
        B.add(lathe([(z - 0.002, 0.0132), (z + 0.002, 0.0132)], 'z', 20, (0, ty, 0)), frame)
    # --- cane a sperone, grilletto, ponticello squadrato
    B.add(transform(box((0, 0, 0), (0.008, 0.026, 0.01), 0.002), Matrix.Translation((0, top - 0.002, gz + 0.022)) @ Matrix.Rotation(math.radians(-38), 4, 'X')), 'bare')
    for k in range(3):
        B.add(transform(box((0, 0, 0), (0.0085, 0.002, 0.004), 0.0), Matrix.Translation((0, top + 0.008 + k * 0.003, gz + 0.03 + k * 0.002)) @ Matrix.Rotation(math.radians(-38), 4, 'X')), frame)
    g0, g1 = gz - 0.062, gz - 0.006
    gyb = bot - 0.04
    tg = P([(g0, bot - 0.012), (g0 + 0.004, gyb + 0.004), (g0 + 0.01, gyb), (g1, gyb), (g1, bot - 0.012)], 0.01, 0.0015, 1)
    tg = boolean_bm(tg, [P([(g0 + 0.006, bot - 0.01), (g0 + 0.009, gyb + 0.006), (g1 - 0.004, gyb + 0.006), (g1 - 0.004, bot - 0.01)], 0.03, 0.0, 1)])
    B.add(tg, frame)
    B.add(transform(box((0, 0, 0), (0.006, 0.022, 0.006), 0.0012), Matrix.Translation((0, bot - 0.024, gz - 0.026)) @ Matrix.Rotation(math.radians(12), 4, 'X')), 'bare')
    # --- impugnatura di gomma a costole orizzontali
    ga = math.radians(16)
    gh = 0.1
    y0 = bot - 0.004
    def gp(y, z): return (gz + 0.006 + (y0 - y) * math.tan(ga) + z, y)
    gpts = [gp(y0, -0.014), gp(y0 - gh, -0.02), gp(y0 - gh - 0.006, 0.0), gp(y0 - gh, 0.03), gp(y0 - gh * 0.5, 0.034), gp(y0 + 0.006, 0.03)]
    GW = W + 0.008
    B.add(P([(z, y) for z, y in gpts], GW, 0.008, 3), 'rubber')
    for k in range(9):   # costole orizzontali che girano attorno
        y = y0 - 0.016 - k * 0.0092
        za, _ = gp(y, -0.019); zb, _ = gp(y, 0.033)
        B.add(transform(box((0, 0, 0), (GW + 0.004, 0.004, zb - za + 0.004), 0.0018), Matrix.Translation((0, y, (za + zb) / 2)) @ Matrix.Rotation(-ga * 0.4, 4, 'X')), 'rubber')
    B.add(box((0, y0 + 0.002, gz + 0.03), (W - 0.004, 0.014, 0.024), 0.003), frame)                         # coda sopra la mano
    B.grip_r = (0.0, y0 - 0.035, gp(y0 - 0.035, 0.008)[0])
    B.muzzle = (0.0, bore, zm - 0.003)
    if heavy:
        SC = 1.5
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))



def revolver3(B, lay, st, rng, heavy=False):
    """Revolver Standard (Zeughaus) e Revolver Pesante (Vanguard Armor). Disegno proprio da idee generali dei revolver
    a canna lunga: telaio nero sottile che abbraccia un tamburo grande e lucido (scanalato, camere in vista), ponte
    sopra il tamburo, canna con la bindella a finestre e il sottocanna pieno, scanalatura incassata sul fianco,
    mira a rampa e tacca, cane a sperone, ponticello tondo, impugnatura curva di gomma con le scanalature per le dita.
    Il Pesante e' lo stesso revolver x1,5 in acciaio scuro e ottone, tamburo da 5 con le cartucce-razzo."""
    B.bore = bore = 0.025                     # fisso
    frame = 'gunmetal' if heavy else 'steel'
    dark = 'blued'
    cylm = 'bare'
    acc = 'brass' if heavy else 'bare'
    nch = 5 if heavy else 6
    rcyl = 0.0235
    rch = 0.0135
    ay = bore - rch
    cz0, cz1 = -0.066, -0.006
    zm = -0.215
    Wf = 0.022
    Wb = 0.019
    ytop = ay + rcyl + 0.0045                 # dorso del ponte
    yfb = ay - rcyl - 0.002                   # fondo del telaio
    # --- telaio: ponte sottile, piastra di rinculo, gobba del cane, fondo che scende nel ponticello e nell'impugnatura
    fpts = [(cz0 - 0.010, ay - 0.004), (cz0 - 0.010, ytop - 0.001), (cz0 - 0.006, ytop), (0.016, ytop), (0.03, ytop + 0.003),
            (0.04, ytop - 0.002), (0.046, ay - 0.004), (0.05, yfb - 0.006), (0.044, yfb - 0.014), (0.02, yfb - 0.007), (-0.03, yfb - 0.006), (cz0 - 0.006, yfb + 0.004)]
    fr = P(fpts, Wf, 0.003, 2)
    fr = boolean_bm(fr, [translate(cyl((0, 0, (cz0 + cz1) / 2), rcyl + 0.0012, cz1 - cz0 + 0.002, 'z', 40), (0, ay, 0))])
    B.add(fr, frame)
    for s in (1, -1):
        screws(B, [(s * Wf / 2, ytop - 0.007, 0.03), (s * Wf / 2, yfb - 0.002, 0.03)], 0.0018, s)
    B.add(box((-Wf / 2 - 0.0012, ay + 0.004, 0.012), (0.003, 0.006, 0.011), 0.0012), 'bare')   # sgancio del tamburo
    # --- tamburo grande e lucido
    drum = lathe([(cz0 + 0.0005, rcyl * 0.86), (cz0 + 0.0045, rcyl), (cz1 - 0.0045, rcyl), (cz1 - 0.0005, rcyl * 0.9)], 'z', 56)
    dc = []
    for k in range(nch):
        a = (k + 0.5) * 2 * math.pi / nch + math.pi / 2
        dc.append(lathe([(cz0 + 0.012, 0.0), (cz0 + 0.016, rcyl * 0.24), (cz1 - 0.008, rcyl * 0.24), (cz1 - 0.004, 0.0)], 'z', 16,
                        (math.cos(a) * rcyl * 1.07, math.sin(a) * rcyl * 1.07, 0)))
        b = k * 2 * math.pi / nch + math.pi / 2
        dc.append(cyl((math.cos(b) * rch, math.sin(b) * rch, cz0), 0.0055 * (1.3 if heavy else 1.0), 0.02, 'z', 16))
    B.add(translate(boolean_bm(drum, dc), (0, ay, 0)), cylm)
    B.add(cyl((0, ay, (cz0 + cz1) / 2), 0.004, cz1 - cz0 + 0.006, 'z', 12), dark)    # asse
    for k in range(nch):
        b = k * 2 * math.pi / nch + math.pi / 2
        x, y = math.cos(b) * rch, ay + math.sin(b) * rch
        if heavy:
            B.add(lathe([(cz0 - 0.007, 0.0), (cz0 - 0.003, 0.0042), (cz0 + 0.004, 0.0066), (cz0 + 0.01, 0.0066)], 'z', 14, (x, y, 0)), 'copper')
        else:
            B.add(lathe([(cz0 + 0.004, 0.0), (cz0 + 0.0045, 0.0035), (cz0 + 0.008, 0.0046)], 'z', 12, (x, y, 0)), 'copper')
    # --- canna: camicia con il sottocanna pieno, bindella a finestre, scanalatura incassata
    sz0, sz1 = zm, cz0 - 0.009
    sh_top = bore + 0.0085
    sh_bot = ay - 0.006
    sh = P([(sz0, sh_bot + 0.004), (sz0, sh_top - 0.0015), (sz0 + 0.002, sh_top), (sz1, sh_top), (sz1, sh_bot - 0.002), (sz1 - 0.012, sh_bot),
            (sz0 + 0.004, sh_bot)], Wb, 0.0025, 2)
    sc = [cyl((0, bore, sz0), 0.0048 * (1.4 if heavy else 1.0), 0.05, 'z', 20)]
    gyy = bore - 0.0045
    for s in (1, -1):
        sc.append(P([(sz0 + 0.02, gyy - 0.003), (sz0 + 0.032, gyy + 0.003), (sz1 - 0.012, gyy + 0.003), (sz1 - 0.012, gyy - 0.003)], 0.005, 0.0, 1, s * Wb / 2))
    B.add(boolean_bm(sh, sc), frame)
    rib = box((0, sh_top + 0.0025, (sz0 + sz1) / 2 + 0.003), (0.0095, 0.005, sz1 - sz0 - 0.006), 0.0015)
    rcuts = [box((0, sh_top + 0.003, z), (0.02, 0.003, 0.016), 0.001) for z in np.arange(sz0 + 0.03, sz1 - 0.018, 0.026)]
    B.add(boolean_bm(rib, rcuts), frame)
    B.add(lathe([(zm - 0.001, 0.0058 * (1.4 if heavy else 1.0)), (zm + 0.0005, 0.0058 * (1.4 if heavy else 1.0))], 'z', 20, (0, bore, 0)), acc)
    # --- mire
    B.add(P([(zm + 0.003, sh_top + 0.005), (zm + 0.003, sh_top + 0.0125), (zm + 0.01, sh_top + 0.0125), (zm + 0.024, sh_top + 0.005)], 0.0038, 0.0005, 1), frame)
    B.add(box((0, sh_top + 0.0105, zm + 0.0066), (0.0042, 0.0028, 0.004), 0.0), 'hazard' if not heavy else 'brass')
    B.add(P([(0.006, ytop), (0.006, ytop + 0.006), (0.02, ytop + 0.006), (0.024, ytop)], 0.012, 0.001, 1), dark)
    B.add(box((0, ytop + 0.0045, 0.007), (0.004, 0.004, 0.003), 0.0), frame)   # tacca
    # --- cane a sperone che si piega indietro
    hp = [(0.032, ytop - 0.004), (0.034, ytop + 0.006), (0.041, ytop + 0.013), (0.054, ytop + 0.016), (0.058, ytop + 0.012),
          (0.046, ytop + 0.007), (0.041, ytop - 0.001), (0.04, ytop - 0.008)]
    B.add(P(hp, 0.0075, 0.0015, 2), dark)
    for k in range(4):
        B.add(transform(box((0, 0, 0), (0.008, 0.0012, 0.0035), 0.0),
                        Matrix.Translation((0, ytop + 0.0135 + k * 0.0006, 0.044 + k * 0.0032)) @ Matrix.Rotation(math.radians(-70), 4, 'X')), frame)
    # --- ponticello tondo e grilletto curvo
    g0, g1 = -0.032, 0.014
    gb = yfb - 0.03
    def oval(r0, r1, y0, y1, n=20):
        pts = []
        cy, ry = y1, y1 - y0
        cz, rz = (r0 + r1) / 2, (r1 - r0) / 2
        for i in range(n + 1):
            t = math.pi + i * math.pi / n
            pts.append((cz + math.cos(t) * rz, cy + math.sin(t) * ry))
        return pts
    outer = oval(g0, g1, gb, yfb - 0.004) + [(g1, yfb), (g0, yfb)]
    inner = oval(g0 + 0.004, g1 - 0.004, gb + 0.004, yfb - 0.004) + [(g1 - 0.004, yfb + 0.01), (g0 + 0.004, yfb + 0.01)]
    B.add(boolean_bm(P(outer, 0.0075, 0.0015, 2), [P(inner, 0.03, 0.0, 1)]), frame)
    B.add(P([(-0.011, yfb - 0.004), (-0.016, yfb - 0.014), (-0.014, yfb - 0.022), (-0.009, yfb - 0.021), (-0.006, yfb - 0.012), (-0.004, yfb - 0.004)], 0.0055, 0.0015, 2), 'bare')
    # --- impugnatura: curva, inclinata indietro, scanalature per le dita davanti, gobba sul dorso
    gt = yfb - 0.004
    L = 0.088
    ang = math.radians(20)
    def gp(u, v):   # u lungo l'impugnatura (0 in alto), v da davanti (0) a dietro
        return (0.02 + v + math.sin(ang) * u, gt - math.cos(ang) * u)
    gpts = [gp(0.0, -0.004), gp(0.016, 0.003), gp(0.028, -0.002), gp(0.04, 0.003), gp(0.052, -0.002), gp(0.064, 0.003), gp(0.074, -0.001),
            gp(0.084, 0.002), gp(L, 0.01), gp(L + 0.002, 0.024), gp(L - 0.004, 0.033), gp(0.06, 0.035), gp(0.02, 0.033),
            (0.05, gt + 0.004), (0.046, gt + 0.012), (0.036, gt + 0.008)]
    Wg = 0.029
    B.add(P(gpts, Wg, 0.008, 3), 'rubber')
    for s in (1, -1):   # pannello liscio con la vite e la piastra d'ottone/acciaio
        c = gp(0.05, 0.02)
        B.add(transform(box((0, 0, 0), (0.002, 0.05, 0.018), 0.003), Matrix.Translation((s * (Wg / 2 - 0.0002), c[1], c[0])) @ Matrix.Rotation(ang, 4, 'X')), 'rubber')
        B.add(cyl((s * (Wg / 2 + 0.0008), c[1], c[0]), 0.0035, 0.0016, 'x', 14), acc)
    hb = [gp(L - 0.004, 0.006), gp(L + 0.003, 0.01), gp(L + 0.005, 0.024), gp(L - 0.002, 0.034), gp(L - 0.006, 0.031), gp(L - 0.002, 0.022), gp(L - 0.004, 0.01)]
    B.add(P(hb, Wg - 0.004, 0.002, 2), frame)   # tallone d'acciaio
    B.grip_r = (0.0, gt - 0.04, 0.04)
    B.muzzle = (0.0, bore, zm - 0.002)
    # --- torcia sotto la canna
    tz = zm + 0.05
    B.add(box((0, sh_bot - 0.004, tz + 0.012), (0.012, 0.006, 0.04), 0.0015), dark)
    B.add(lathe([(tz - 0.012, 0.0085), (tz + 0.03, 0.0085), (tz + 0.036, 0.006)], 'z', 20, (0, sh_bot - 0.013, 0)), dark)
    B.add(cyl((0, sh_bot - 0.013, tz - 0.0125), 0.0068, 0.001, 'z', 20), 'glass')
    if heavy:
        for s in (1, -1):
            B.add(box((s * (Wb / 2 + 0.0004), sh_top - 0.003, (sz0 + sz1) / 2), (0.0012, 0.0025, sz1 - sz0 - 0.03), 0.0), 'brass')
        SC = 1.5
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))


def revolver4(B, lay, st, rng, heavy=False):
    """Revolver Standard e Revolver Pesante. Disegno proprio da proprieta' generali delle grosse pistole a blocco:
    un unico blocco superiore a fianchi piatti che corre dal cane alla bocca (spigoli smussati in alto, slitta sopra,
    tagli obliqui davanti, faccia di bocca a trapezio), tamburo tondo da rivoltella in vista in una finestra del blocco,
    ponticello squadrato con l'uncino davanti, impugnatura angolare con la guancia avvolgente. Il Pesante e' lo stesso
    x1,5 in acciaio scuro e ottone, tamburo con 5 camere per le cartucce-razzo."""
    B.bore = bore = 0.025                     # fisso
    frame = 'gunmetal' if heavy else 'steel'
    dark = 'blued'
    acc = 'brass' if heavy else 'bare'
    nch = 5 if heavy else 6
    W = 0.03                                  # larghezza del blocco
    ytop = bore + 0.02
    ybot = bore - 0.03
    zr, zm = 0.05, -0.185 - (0.07 / 1.5 if heavy else 0.07)   # dietro / bocca: canna +7 cm (il pesante x1,5 dopo)
    # --- blocco superiore: profilo laterale con il dorso dritto, bocca leggermente inclinata, gobba dietro
    prof = [(zm, ybot + 0.004), (zm - 0.002, ytop - 0.004), (zm + 0.004, ytop), (zr - 0.01, ytop), (zr, ytop - 0.008),
            (zr + 0.002, ybot + 0.01), (zr - 0.004, ybot), (zm + 0.006, ybot)]
    blk = P(prof, W, 0.002, 2)
    # smussi in alto (sezione a trapezio): due tagli obliqui lungo tutta la lunghezza
    cuts = []
    for s in (1, -1):
        cuts.append(transform(box((0, 0, 0), (0.02, 0.02, zr - zm + 0.04), 0.0),
                              Matrix.Translation((s * (W / 2 + 0.004), ytop + 0.004, (zr + zm) / 2)) @ Matrix.Rotation(math.radians(s * 40), 4, 'Z')))
    # finestra del tamburo
    hz0, hz1 = -0.04, 0.012
    rh = 0.0245                               # apotema dell'esagono
    ay = bore - 0.012
    cuts.append(cyl((0, ay, (hz0 + hz1) / 2), rh + 0.0018, hz1 - hz0 + 0.003, 'z', 48))
    cuts.append(cyl((0, bore, zm), 0.0065 * (1.4 if heavy else 1.0), 0.06, 'z', 6 if heavy else 20))   # anima
    for s in (1, -1):   # tagli obliqui davanti sui fianchi
        for k in range(4):
            z = zm + 0.03 + k * 0.012
            cuts.append(transform(box((0, 0, 0), (0.006, 0.022, 0.004), 0.0),
                                  Matrix.Translation((s * W / 2, bore - 0.004, z)) @ Matrix.Rotation(math.radians(30), 4, 'X')))
        cuts.append(box((s * W / 2, bore - 0.017, (zm + 0.09 + hz0 - 0.01) / 2), (0.004, 0.006, hz0 - 0.01 - zm - 0.09), 0.001))  # scanalatura
    B.add(boolean_bm(blk, cuts), frame)
    for s in (1, -1):
        screws(B, [(s * W / 2, ytop - 0.012, 0.03), (s * W / 2, ybot + 0.008, 0.03), (s * W / 2, ybot + 0.008, hz0 - 0.02)], 0.002, s)
        B.add(box((s * (W / 2 + 0.0006), ytop - 0.011, (zm + hz0) / 2 - 0.005), (0.0012, 0.003, hz0 - zm - 0.06), 0.0), acc)   # filetto
    # --- slitta in alto
    rz0, rz1 = zm + 0.012, zr - 0.012
    B.add(box((0, ytop + 0.002, (rz0 + rz1) / 2), (0.014, 0.004, rz1 - rz0), 0.0008), dark)
    for z in np.arange(rz0 + 0.006, rz1 - 0.004, 0.01):
        B.add(box((0, ytop + 0.0048, z), (0.015, 0.0022, 0.0055), 0.0005), dark)
    B.add(P([(zm + 0.004, ytop + 0.006), (zm + 0.004, ytop + 0.014), (zm + 0.012, ytop + 0.014), (zm + 0.02, ytop + 0.006)], 0.005, 0.0006, 1), dark)  # mirino
    B.add(box((0, ytop + 0.0115, zm + 0.0085), (0.005, 0.003, 0.004), 0.0), 'hazard' if not heavy else 'brass')
    for s in (1, -1):
        B.add(box((s * 0.006, ytop + 0.01, zr - 0.016), (0.004, 0.012, 0.008), 0.0008), dark)   # tacca
    # --- tamburo da rivoltella: tondo, bordi smussati, scanalature tra le camere, camere in vista davanti
    rc = rh + 0.0005
    clen = hz1 - hz0 - 0.002
    drum = lathe([(-clen / 2, rc * 0.84), (-clen / 2 + 0.005, rc), (clen / 2 - 0.005, rc), (clen / 2, rc * 0.88)], 'z', 64)
    hc = []
    rch = 0.0145
    for k in range(nch):
        b = k * 2 * math.pi / nch + math.pi / 2
        hc.append(cyl((math.cos(b) * rch, math.sin(b) * rch, -clen / 2), 0.0058 * (1.25 if heavy else 1.0), 0.02, 'z', 16))
        a_ = b + math.pi / nch
        hc.append(lathe([(-clen / 2 + 0.01, 0.0), (-clen / 2 + 0.016, rc * 0.26), (clen / 2 - 0.009, rc * 0.26), (clen / 2 - 0.004, 0.0)], 'z', 16,
                        (math.cos(a_) * rc * 1.08, math.sin(a_) * rc * 1.08, 0)))
    B.add(translate(boolean_bm(drum, hc), (0, ay, (hz0 + hz1) / 2)), 'bare')
    for k in range(nch):   # tacche d'arresto dietro
        b = k * 2 * math.pi / nch + math.pi / 2 + math.pi / nch
        B.add(box((math.cos(b) * rc * 0.995, ay + math.sin(b) * rc * 0.995, hz1 - 0.006), (0.003, 0.003, 0.004), 0.0), dark)
    B.add(cyl((0, ay, (hz0 + hz1) / 2), 0.005, hz1 - hz0 + 0.006, 'z', 12), dark)   # asse
    for k in range(nch):
        b = k * 2 * math.pi / nch + math.pi / 2
        x, y = math.cos(b) * rch, ay + math.sin(b) * rch
        r = 0.0058 * (1.25 if heavy else 1.0)
        if heavy:
            B.add(lathe([(hz0 - 0.008, 0.0), (hz0 - 0.004, r * 0.6), (hz0 + 0.004, r), (hz0 + 0.01, r)], 'z', 14, (x, y, 0)), 'copper')
        else:
            B.add(lathe([(hz0 + 0.003, 0.0), (hz0 + 0.0035, r * 0.6), (hz0 + 0.007, r * 0.85)], 'z', 12, (x, y, 0)), 'copper')
    # --- corona di bocca
    B.add(cyl((0, bore, zm - 0.001), 0.009 * (1.4 if heavy else 1.0), 0.0025, 'z', 6 if heavy else 20, 0.0005), acc)
    # --- cane a sperone squadrato
    hp = [(zr - 0.006, ytop - 0.012), (zr - 0.002, ytop + 0.002), (zr + 0.008, ytop + 0.01), (zr + 0.016, ytop + 0.009),
          (zr + 0.012, ytop + 0.002), (zr + 0.006, ytop - 0.012)]
    B.add(P(hp, 0.01, 0.0012, 1), dark)
    # --- ponticello squadrato con l'uncino davanti e grilletto
    g0, g1 = -0.03, 0.018
    gb = ybot - 0.034
    outer = [(g1, ybot), (g1, gb + 0.008), (g1 - 0.006, gb), (g0 + 0.004, gb), (g0 - 0.002, gb + 0.004), (g0 - 0.008, gb + 0.004),
             (g0 - 0.008, gb + 0.008), (g0 - 0.002, gb + 0.012), (g0 - 0.004, ybot)]
    inner = [(g1 - 0.005, ybot + 0.01), (g1 - 0.005, gb + 0.009), (g1 - 0.009, gb + 0.005), (g0 + 0.006, gb + 0.005),
             (g0 + 0.002, gb + 0.009), (g0 + 0.001, ybot + 0.01)]
    B.add(boolean_bm(P(outer, 0.009, 0.0012, 1), [P(inner, 0.03, 0.0, 1)]), frame)
    B.add(P([(-0.008, ybot), (-0.012, ybot - 0.012), (-0.011, ybot - 0.022), (-0.006, ybot - 0.021), (-0.004, ybot - 0.01), (-0.002, ybot)], 0.006, 0.0012, 2), 'bare')
    # --- impugnatura angolare
    ang = math.radians(17)
    L = 0.092
    gt = ybot + 0.002
    def gp(u, v):
        return (0.012 + v + math.sin(ang) * u, gt - math.cos(ang) * u)
    gpts = [gp(0.0, 0.0), gp(L - 0.004, 0.0), gp(L, 0.004), gp(L, 0.04), gp(L - 0.004, 0.044), gp(0.02, 0.046), (zr + 0.004, gt - 0.004), (zr, gt + 0.004)]
    Wg = W + 0.002
    g = P(gpts, Wg, 0.004, 2)
    gc = []
    for s in (1, -1):   # guancia incassata
        pan = [gp(0.012, 0.008), gp(L - 0.014, 0.008), gp(L - 0.014, 0.036), gp(0.012, 0.038)]
        gc.append(P(pan, 0.004, 0.0, 1, s * Wg / 2))
    B.add(boolean_bm(g, gc), frame)
    for s in (1, -1):
        pan = [gp(0.013, 0.009), gp(L - 0.015, 0.009), gp(L - 0.015, 0.035), gp(0.013, 0.037)]
        B.add(P(pan, 0.0035, 0.0008, 1, s * (Wg / 2 - 0.0012)), 'rubber')
        for k in range(10):
            u = 0.018 + k * 0.0062
            a_, b_ = gp(u, 0.011), gp(u, 0.033)
            B.add(transform(box((0, 0, 0), (0.0012, 0.0024, b_[0] - a_[0]), 0.0002),
                            Matrix.Translation((s * (Wg / 2 + 0.0006), (a_[1] + b_[1]) / 2, (a_[0] + b_[0]) / 2))), 'rubber')
        c = gp(0.05, 0.022)
        B.add(cyl((s * (Wg / 2 + 0.0009), c[1], c[0]), 0.003, 0.0016, 'x', 6), acc)
    B.add(P([gp(L - 0.002, -0.002), gp(L + 0.006, -0.002), gp(L + 0.006, 0.046), gp(L - 0.002, 0.046)], Wg + 0.002, 0.0015, 1), dark)  # fondello
    B.grip_r = (0.0, gt - 0.042, 0.03)
    B.muzzle = (0.0, bore, zm - 0.003)
    if heavy:
        SC = 1.5
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))


def revolver5(B, lay, st, rng, heavy=False):
    """Revolver Standard e Revolver Pesante. Disegno proprio da proprieta' generali dei revolver tattici moderni:
    telaio da rivoltella col ponte sopra e la gobba del cane, tamburo grande, tondo e scanalato che sporge dai
    fianchi e sotto; camicia della canna squadrata a filo del ponte con la slitta sopra, finestre lunghe sui fianchi,
    canale incassato e sottocanna pieno, fori di sfogo vicino alla bocca, slitta corta sotto; ponticello tondo;
    impugnatura di gomma tonda e inclinata, scanalature per le dita, gobba sul dorso e fondello svasato.
    Il Pesante: x1,5, sottocanna profondo che chiude il tamburo davanti, piastre d'ottone e una striscia ardente."""
    B.bore = bore = 0.025                     # fisso
    frame = 'gunmetal' if heavy else 'steel'
    dark = 'blued'
    acc = 'brass' if heavy else 'bare'
    nch = 5 if heavy else 6
    rc = 0.0235
    rch = 0.0138
    ay = bore - rch
    cz0, cz1 = -0.062, -0.004
    zm = -0.255 + (0.07 - 0.07 / 1.5 if heavy else 0.0)   # canna +7 cm (il pesante x1,5 dopo)
    Wf = 0.026
    Wb = 0.025
    ytop = ay + rc + 0.0055
    yfb = ay - rc - 0.003
    # --- telaio
    fpts = [(cz0 - 0.012, yfb + 0.003), (cz0 - 0.012, ytop), (0.018, ytop), (0.032, ytop - 0.001), (0.042, ytop - 0.008),
            (0.047, ay - 0.004), (0.046, yfb - 0.004), (0.03, yfb - 0.012), (0.012, yfb - 0.012), (-0.03, yfb - 0.006), (cz0 - 0.006, yfb - 0.002)]
    fr = P(fpts, Wf, 0.0025, 2)
    fr = boolean_bm(fr, [cyl((0, ay, (cz0 + cz1) / 2), rc + 0.0012, cz1 - cz0 + 0.0015, 'z', 48)])
    B.add(fr, frame)
    for s in (1, -1):
        screws(B, [(s * Wf / 2, ytop - 0.008, 0.03), (s * Wf / 2, yfb - 0.004, 0.028), (s * Wf / 2, yfb + 0.002, cz0 - 0.007)], 0.0019, s)
    B.add(P([(0.004, ay + 0.002), (0.004, ay + 0.012), (0.016, ay + 0.012), (0.018, ay + 0.002)], 0.004, 0.001, 1, -Wf / 2 - 0.0015), dark)  # sgancio
    # --- tamburo da rivoltella
    clen = cz1 - cz0 - 0.0015
    drum = lathe([(-clen / 2, rc * 0.84), (-clen / 2 + 0.005, rc), (clen / 2 - 0.006, rc), (clen / 2, rc * 0.9)], 'z', 64)
    hc = []
    for k in range(nch):
        b = k * 2 * math.pi / nch + math.pi / 2
        hc.append(cyl((math.cos(b) * rch, math.sin(b) * rch, -clen / 2), 0.0058 * (1.25 if heavy else 1.0), 0.02, 'z', 16))
        a_ = b + math.pi / nch
        hc.append(lathe([(-clen / 2 + 0.01, 0.0), (-clen / 2 + 0.017, rc * 0.27), (clen / 2 - 0.01, rc * 0.27), (clen / 2 - 0.004, 0.0)], 'z', 16,
                        (math.cos(a_) * rc * 1.08, math.sin(a_) * rc * 1.08, 0)))
    B.add(translate(boolean_bm(drum, hc), (0, ay, (cz0 + cz1) / 2)), 'bare' if not heavy else 'steel')
    for k in range(nch):
        b = k * 2 * math.pi / nch + math.pi / 2 + math.pi / nch
        B.add(box((math.cos(b) * rc * 0.995, ay + math.sin(b) * rc * 0.995, cz1 - 0.006), (0.003, 0.003, 0.004), 0.0), dark)
        b = k * 2 * math.pi / nch + math.pi / 2
        x, y = math.cos(b) * rch, ay + math.sin(b) * rch
        r = 0.0058 * (1.25 if heavy else 1.0)
        if heavy:
            B.add(lathe([(cz0 - 0.009, 0.0), (cz0 - 0.004, r * 0.6), (cz0 + 0.004, r), (cz0 + 0.01, r)], 'z', 14, (x, y, 0)), 'copper')
        else:
            B.add(lathe([(cz0 + 0.003, 0.0), (cz0 + 0.0035, r * 0.6), (cz0 + 0.007, r * 0.85)], 'z', 12, (x, y, 0)), 'copper')
    B.add(cyl((0, ay, (cz0 + cz1) / 2), 0.0048, cz1 - cz0 + 0.006, 'z', 12), dark)
    # --- camicia della canna
    sz0, sz1 = zm, cz0 - 0.011
    sbot = (ay - rc - 0.002) if heavy else (ay - rc * 0.45)
    sh = P([(sz0, sbot + 0.003), (sz0, ytop - 0.003), (sz0 + 0.003, ytop), (sz1, ytop), (sz1, sbot), (sz0 + 0.004, sbot)], Wb, 0.0025, 2)
    cuts = [cyl((0, bore, sz0), 0.0052 * (1.35 if heavy else 1.0), 0.05, 'z', 20)]
    for s in (1, -1):
        x = s * Wb / 2
        # finestre lunghe in alto (due, separate da un ponte)
        zA, zB = sz0 + 0.025, sz1 - 0.012
        zmid = (zA + zB) / 2
        for (a0, a1) in ((zA, zmid - 0.006), (zmid + 0.006, zB)):
            cuts.append(P([(a0 + 0.004, bore + 0.002), (a0, bore + 0.006), (a0 + 0.004, bore + 0.010), (a1 - 0.004, bore + 0.010), (a1, bore + 0.006),
                           (a1 - 0.004, bore + 0.002)], 0.006, 0.0, 1, x))
        # canale incassato sotto
        cuts.append(P([(zA + 0.01, bore - 0.009), (zA + 0.016, bore - 0.004), (zB, bore - 0.004), (zB, bore - 0.009)], 0.004, 0.0, 1, x))
        # fori di sfogo vicino alla bocca
        for k in range(4):
            cuts.append(cyl((x, bore + 0.005, sz0 + 0.006 + k * 0.0055), 0.0018, 0.006, 'x', 10))
    B.add(boolean_bm(sh, cuts), frame)
    for s in (1, -1):   # fondo scuro nelle finestre
        B.add(box((s * (Wb / 2 - 0.0028), bore + 0.006, (sz0 + 0.025 + sz1 - 0.012) / 2), (0.001, 0.007, sz1 - sz0 - 0.04), 0.0), dark)
    # slitta sopra (dal ponte alla bocca) e corta sotto
    rz0, rz1 = zm + 0.004, 0.012
    B.add(box((0, ytop + 0.002, (rz0 + rz1) / 2), (0.014, 0.004, rz1 - rz0), 0.0008), dark)
    for z in np.arange(rz0 + 0.005, rz1 - 0.003, 0.01):
        B.add(box((0, ytop + 0.0048, z), (0.0155, 0.0024, 0.0055), 0.0005), dark)
    uz0, uz1 = zm + 0.006, zm + 0.07
    B.add(box((0, sbot - 0.002, (uz0 + uz1) / 2), (0.014, 0.004, uz1 - uz0), 0.0008), dark)
    for z in np.arange(uz0 + 0.005, uz1 - 0.003, 0.01):
        B.add(box((0, sbot - 0.0045, z), (0.0155, 0.0022, 0.0055), 0.0005), dark)
    # mire
    B.add(P([(zm + 0.006, ytop + 0.007), (zm + 0.006, ytop + 0.015), (zm + 0.013, ytop + 0.015), (zm + 0.022, ytop + 0.007)], 0.004, 0.0005, 1), dark)
    B.add(box((0, ytop + 0.0125, zm + 0.0095), (0.0045, 0.003, 0.004), 0.0), 'hazard' if not heavy else 'brass')
    for s in (1, -1):
        B.add(box((s * 0.0055, ytop + 0.0075, 0.008), (0.0035, 0.007, 0.007), 0.0008), dark)
    B.add(cyl((0, bore, zm - 0.0008), 0.0085 * (1.35 if heavy else 1.0), 0.002, 'z', 24), acc)
    # --- cane a sperone
    hp = [(0.034, ytop - 0.012), (0.036, ytop + 0.004), (0.043, ytop + 0.013), (0.055, ytop + 0.017), (0.059, ytop + 0.013),
          (0.048, ytop + 0.006), (0.044, ytop - 0.004), (0.043, ytop - 0.012)]
    B.add(P(hp, 0.0075, 0.0015, 2), dark)
    for k in range(4):
        B.add(transform(box((0, 0, 0), (0.008, 0.0012, 0.0035), 0.0),
                        Matrix.Translation((0, ytop + 0.0145 + k * 0.0006, 0.046 + k * 0.0032)) @ Matrix.Rotation(math.radians(-70), 4, 'X')), frame)
    # --- ponticello tondo e grilletto curvo
    g0, g1 = -0.028, 0.016
    gb = yfb - 0.034
    def oval(r0, r1, y0, y1, n=22):
        cz, rz, ry = (r0 + r1) / 2, (r1 - r0) / 2, y1 - y0
        return [(cz + math.cos(math.pi + i * math.pi / n) * rz, y1 + math.sin(math.pi + i * math.pi / n) * ry) for i in range(n + 1)]
    outer = oval(g0, g1, gb, yfb - 0.004) + [(g1, yfb), (g0, yfb)]
    inner = oval(g0 + 0.0045, g1 - 0.0045, gb + 0.0045, yfb - 0.004) + [(g1 - 0.0045, yfb + 0.01), (g0 + 0.0045, yfb + 0.01)]
    B.add(boolean_bm(P(outer, 0.0075, 0.0015, 2), [P(inner, 0.03, 0.0, 1)]), frame)
    B.add(P([(-0.009, yfb - 0.006), (-0.014, yfb - 0.016), (-0.012, yfb - 0.025), (-0.007, yfb - 0.024), (-0.004, yfb - 0.014), (-0.002, yfb - 0.006)],
            0.0055, 0.0015, 2), 'bare')
    # --- impugnatura di gomma tonda e inclinata
    ang = math.radians(24)
    L = 0.085
    gt = yfb - 0.006
    def gp(u, v):
        return (0.018 + v + math.sin(ang) * u, gt - math.cos(ang) * u)
    gpts = [gp(-0.004, -0.002), gp(0.012, 0.003), gp(0.024, -0.002), gp(0.036, 0.003), gp(0.048, -0.002), gp(0.06, 0.003), gp(0.072, 0.0),
            gp(L - 0.004, -0.006), gp(L + 0.004, -0.004), gp(L + 0.006, 0.014), gp(L + 0.003, 0.036), gp(L - 0.004, 0.042),
            gp(0.06, 0.039), gp(0.03, 0.04), gp(0.012, 0.044), (0.058, gt + 0.006), (0.05, gt + 0.014), (0.04, gt + 0.012)]
    Wg = 0.031
    B.add(P(gpts, Wg, 0.009, 3), 'rubber')
    for s in (1, -1):   # zona zigrinata
        for i in range(7):
            for j in range(4):
                c = gp(0.018 + i * 0.0085, 0.01 + j * 0.0075 + (i % 2) * 0.0035)
                B.add(cyl((s * (Wg / 2 - 0.0004), c[1], c[0]), 0.0017, 0.0024, 'x', 8), 'rubber')
    B.add(P([gp(L - 0.002, -0.006), gp(L + 0.008, -0.005), gp(L + 0.01, 0.014), gp(L + 0.007, 0.038), gp(L - 0.001, 0.043),
             gp(L - 0.002, 0.03), gp(L - 0.001, 0.0)], Wg - 0.003, 0.002, 2), frame)   # fondello svasato
    B.grip_r = (0.0, gt - 0.04, 0.042)
    B.muzzle = (0.0, bore, zm - 0.002)
    if heavy:
        for s in (1, -1):   # piastre d'ottone e striscia ardente sul fianco della camicia
            B.add(box((s * (Wb / 2 + 0.0006), sbot + 0.006, (sz0 + sz1) / 2), (0.0014, 0.006, sz1 - sz0 - 0.03), 0.0005), 'brass')
            B.add(box((s * (Wb / 2 + 0.0004), ytop - 0.0025, (sz0 + sz1) / 2 + 0.01), (0.0012, 0.0018, sz1 - sz0 - 0.06), 0.0), 'glow')
        SC = 1.5
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))


def impulse_pistol_infantry(B, lay, st, rng, hotshot=False):
    """Pistola a Impulsi da Fanteria (Zeughaus). Il Fucile ad Impulsi Standard ridotto a pistola, con idee generali da
    varie pistole a energia: corpo a blocco verde-oliva col dorso a gradino e i pannelli incassati, finestra lunga
    accesa sul fianco e tagli obliqui davanti; collare smussato in diagonale, poi un tubo emettitore forato con le alette
    di raffreddamento e la lente accesa in fondo; staffa piatta sotto il tubo; cella d'energia cilindrica incassata sul
    dorso con la fascia di pericolo e il cavo di rame scoperto che torna dietro; impugnatura inclinata col fondello
    svasato, ponticello, nottolino di carica dietro.
    hotshot=True (Pistola a Impulsi ad Alta Potenza): altre due celle accanto a quella centrale sulla culla allargata,
    ognuna col suo cavo di rame che torna in un collettore sul gradino."""
    B.bore = bore = 0.025                     # fisso: niente deriva a ogni forgiatura
    gz, gy = 0.06, -0.052
    col = lay.emissive_color()
    B.glow_color = tuple(min(1.0, c * 1.4) for c in col) if col else (1.0, 0.4, 0.15)
    met, paint = 'parkerized', 'paint_k'
    W = 0.04
    top, bot = bore + 0.024, bore - 0.03
    zr = gz + 0.035
    zf = -0.11
    zm = -0.235
    # --- corpo a blocco col dorso a gradino
    side = [(zf, bot + 0.008), (zf + 0.008, bot), (zr - 0.012, bot), (zr, bot + 0.012), (zr, top + 0.01), (zr - 0.075, top + 0.01),
            (zr - 0.085, top), (zf + 0.02, top), (zf, top - 0.01)]
    body = P(side, W, 0.003, 2)
    cuts = []
    zp0, zp1 = zf + 0.025, zr - 0.1
    for s in (1, -1):
        x = s * W / 2
        cuts.append(box((x, bore - 0.004, (zp0 + zp1) / 2), (0.005, 0.03, zp1 - zp0), 0.0015))          # pannello incassato
        for k in range(4):   # tagli obliqui davanti
            cuts.append(transform(box((0, 0, 0), (0.005, 0.022, 0.0028), 0.0),
                                  Matrix.Translation((x, bore + 0.006, zf + 0.008 + k * 0.007)) @ Matrix.Rotation(math.radians(-28), 4, 'X')))
    for i in range(5):
        cuts.append(box((0, top + 0.01, zr - 0.065 + i * 0.012), (W * 0.6, 0.006, 0.005)))           # sfoghi sul gradino
    B.add(boolean_bm(body, cuts), paint)
    for s in (1, -1):
        x = s * W / 2
        B.add(box((s * (W / 2 - 0.002), bore - 0.004, (zp0 + zp1) / 2), (0.003, 0.026, zp1 - zp0 - 0.004), 0.001), met)
        B.add(box((s * (W / 2 - 0.0002), bore - 0.001, (zp0 + zp1) / 2 - 0.004), (0.003, 0.006, zp1 - zp0 - 0.022), 0.0008), 'glow')   # finestra accesa
        for k in range(6):
            B.add(box((s * (W / 2 + 0.0006), bore - 0.001, zp0 + 0.012 + k * (zp1 - zp0 - 0.024) / 5), (0.0016, 0.008, 0.0025), 0.0), met)
        screws(B, [(x, bot + 0.006, zf + 0.012), (x, bot + 0.006, zr - 0.014), (x, top + 0.004, zr - 0.012), (x, top - 0.005, zp1 + 0.01)], 0.0022, s)
    B.add(box((W / 2 + 0.0012, top + 0.002, zr - 0.04), (0.002, 0.01, 0.03), 0.0005), 'brass')         # matricola
    # --- collare smussato in diagonale davanti al corpo
    cz0, cz1 = zf - 0.03, zf + 0.002
    ch = 0.036
    cpro = [(cz0 + 0.01, bore + ch / 2), (cz1, bore + ch / 2), (cz1, bore - ch / 2), (cz0 + 0.022, bore - ch / 2), (cz0, bore - 0.004)]
    coll = P(cpro, 0.034, 0.0025, 2)
    B.add(boolean_bm(coll, [cyl((0, bore, cz0), 0.012, 0.03, 'z', 24)]), met)
    # --- tubo emettitore forato con le alette
    rt = 0.0125
    tz0, tz1 = zm + 0.004, cz0 + 0.004
    tb = lathe([(tz0, rt * 0.94), (tz0 + 0.003, rt), (tz1, rt)], 'z', 32)
    holes = []
    for k in range(5):
        z = tz0 + 0.016 + k * 0.011
        holes.append(cyl((0, bore + 0.0, z), 0.0028, 0.04, 'x', 12))
        holes.append(cyl((0, bore + 0.0, z + 0.0055), 0.0024, 0.04, 'y', 12))
    tb = boolean_bm(translate(tb, (0, bore, 0)), holes + [cyl((0, bore, tz0), rt - 0.0022, 0.2, 'z', 24)])
    B.add(tb, 'steel')
    B.add(cyl((0, bore, (tz0 + tz1) / 2), rt - 0.0026, tz1 - tz0 - 0.01, 'z', 20), 'glow')     # anima accesa dietro i fori
    for k in range(7):   # alette di raffreddamento
        z = tz1 - 0.006 - k * 0.0042
        B.add(cyl((0, bore, z), rt + 0.0035, 0.0022, 'z', 28), met)
    B.add(lathe([(zm - 0.002, rt + 0.0018), (zm + 0.006, rt + 0.0018)], 'z', 28, (0, bore, 0)), met)     # anello di bocca
    B.add(cyl((0, bore, zm + 0.004), rt - 0.0015, 0.002, 'z', 24), 'glow')                         # lente
    # --- staffa piatta sotto il tubo
    sy = bore - rt - 0.007
    st_ = P([(zm + 0.02, sy + 0.003), (zf + 0.01, sy + 0.003), (zf + 0.02, bot + 0.004), (zf + 0.03, bot + 0.004), (zf + 0.012, sy - 0.004),
             (zm + 0.022, sy - 0.004)], 0.006, 0.001, 1)
    st_ = boolean_bm(st_, [box((0, sy - 0.0005, zf - 0.035), (0.02, 0.003, 0.022), 0.001)])
    B.add(st_, met)
    B.add(box((0, sy + 0.003 + 0.0045, zm + 0.024), (0.006, 0.009, 0.006), 0.0008), met)          # piede che tiene il tubo
    # --- celle d'energia sul dorso (una; tre nella versione ad alta potenza)
    ey = top + 0.006
    ez0, ez1 = zf + 0.006, zf + 0.07
    cells = [(0.0, ey)] if not hotshot else [(0.0, ey), (-(W / 2 + 0.0085), top - 0.006), (W / 2 + 0.0085, top - 0.006)]
    B.add(box((0, top + 0.001, (ez0 + ez1) / 2), (0.022, 0.006, ez1 - ez0 + 0.008), 0.0015), met)   # culla
    if hotshot:
        for s_ in (1, -1):   # staffe che reggono le celle sui fianchi
            for z in (ez0 + 0.008, ez1 - 0.01):
                B.add(box((s_ * (W / 2 + 0.003), top - 0.006, z), (0.008, 0.02, 0.006), 0.001), met)
    for (cx, cy) in cells:
        B.add(lathe([(ez0, 0.0), (ez0, 0.0075), (ez1, 0.0075), (ez1, 0.0)], 'z', 24, (cx, cy, 0)), 'brass')
        B.add(lathe([(ez0 + 0.012, 0.0081), (ez1 - 0.018, 0.0081)], 'z', 24, (cx, cy, 0)), 'hazard')
        B.add(lathe([(ez1 - 0.016, 0.0079), (ez1 - 0.006, 0.0079)], 'z', 24, (cx, cy, 0)), 'glow')
        for z in (ez0 - 0.002, ez1 + 0.002):
            B.add(cyl((cx, cy, z), 0.0085, 0.004, 'z', 20, 0.0008), met)
    if hotshot:
        for s_ in (1, -1):
            B.add(lathe([(ez0 + 0.003, 0.0088), (ez0 + 0.007, 0.0088)], 'z', 24, (s_ * (W / 2 + 0.0085), top - 0.006, 0)), met)   # fascetta
    zc = zr - 0.09
    if not hotshot:
        cab = []
        for t in np.linspace(0, 1, 14):
            z = (ez1 + 0.004) * (1 - t) + zc * t
            cab.append((0.007, top + 0.009 + 0.008 * math.sin(math.pi * t), z))
        B.add(tube(cab, 0.003, segs=8), 'copper')
        B.add(box((0.007, top + 0.006, zc), (0.01, 0.01, 0.01), 0.0015), met)
    else:
        B.add(P([(zc - 0.008, top), (zc - 0.008, top + 0.014), (zc + 0.012, top + 0.014), (zc + 0.016, top)], 0.05, 0.002, 2), met)   # collettore
        for k, (cx, cy) in enumerate(cells):
            cab = []
            for t in np.linspace(0, 1, 16):
                z = (ez1 + 0.004) * (1 - t) + (zc - 0.008) * t
                x = cx * (1 - 0.7 * t)
                cab.append((x, cy + 0.004 + (0.012 + 0.004 * k) * math.sin(math.pi * t) + 0.004 * t, z))
            B.add(tube(cab, 0.0026, segs=8), 'copper')
            B.add(cyl((cx * 0.3, top + 0.006 + 0.002 * k, zc - 0.009), 0.0042, 0.004, 'z', 12), 'brass')
        B.add(box((-0.026, top + 0.007, zc + 0.002), (0.002, 0.005, 0.016), 0.0), 'glow')   # spia di carica
    # --- mire
    B.add(box((0, top + 0.016, zr - 0.012), (0.02, 0.008, 0.01), 0.0015), met)
    B.add(box((0, top + 0.022, zr - 0.012), (0.012, 0.005, 0.006), 0.0), met)
    B.add(box((0, bore + ch / 2 + 0.005, cz0 + 0.018), (0.004, 0.01, 0.006), 0.0006), met)
    B.add(box((0, bore + ch / 2 + 0.0085, cz0 + 0.018), (0.0045, 0.003, 0.0035), 0.0), 'hazard')
    # --- nottolino di carica dietro
    B.add(cyl((0, top - 0.004, zr + 0.004), 0.0075, 0.008, 'z', 16, 0.001), met)
    for k in range(8):
        a = k * math.pi / 4
        B.add(box((math.cos(a) * 0.0078, top - 0.004 + math.sin(a) * 0.0078, zr + 0.004), (0.002, 0.002, 0.007), 0.0), 'steel')
    # --- impugnatura, fondello svasato, ponticello
    grip(B, gz, gy, bot, 1.0, 'rubber', 0.35, None, True)
    hgt = bot - (gy - 0.055)
    dz = 0.35 * hgt
    yb = bot - hgt
    B.add(P([(gz - 0.026 + dz * 0.65, yb + 0.004), (gz + 0.034 + dz * 0.65, yb + 0.004), (gz + 0.038 + dz * 0.65, yb - 0.006),
             (gz - 0.03 + dz * 0.65, yb - 0.008)], 0.036, 0.0015, 1), met)
    trigger_guard(B, gz - 0.045, bot, 1.0, met)
    B.grip_r = (0.0, bot - 0.045, gz + 0.004)
    B.muzzle = (0.0, bore, zm - 0.004)


def cross_pattee(B, x, y, z, size, thick, mat, rot=0.0):
    """croce patente (bracci che si allargano verso la punta), nel piano z-y, spessa thick lungo x"""
    a_, b_, L = 0.13 * size, 0.36 * size, size
    pts = [(a_, a_), (b_, L), (-b_, L), (-a_, a_), (-L, b_), (-L, -b_), (-a_, -a_), (-b_, -L), (b_, -L), (a_, -a_), (L, -b_), (L, b_)]
    c, s_ = math.cos(rot), math.sin(rot)
    pts = [(z + pz * c - py * s_, y + pz * s_ + py * c) for pz, py in pts]
    B.add(P(pts, thick, 0.0006 if thick > 0.002 else 0.0, 1, x), mat)


def heavy_rifle_vanguard(B, lay, st, rng, kind=None):
    """Fucile a Proiettili Pesanti (Difensore Vanguardio). Stesso stile del Fucile a pompa Vanguard e della Pistola a
    Proiettili Pesanti (acciaio canna di fucile, piastre rosse rivettate, ottone, gomma), con idee generali dai fucili
    pesanti a blocco: castello massiccio con la maniglia di trasporto sopra; carenatura lunga sopra la canna con la
    finestra laterale da cui si vede un proiettile pesante in camera di scorta, i denti di raffreddamento sotto e la
    guida a feritoie sul dorso; blocco di bocca squadrato col foro grande e gli sfoghi; tubo del gas sotto la canna
    che risale alla bocca con un gomito; caricatore a scatola grande davanti all'impugnatura con i proiettili esplosivi
    in vista in cima; guardamano a lamelle; impugnatura fasciata di cuoio; calcio angolare a telaio.
    kind='sniper' (Fucile di Precisione dell'Iniziato): canna lunga, cannocchiale grande al posto della maniglia,
    caricatore corto, bipiede ripiegato sotto il guardamano, appoggio guancia sul calcio.
    kind='laser' (Fucile a Impulsi del Candidato): nella finestra la bobina accesa al posto del proiettile, cella
    d'energia al posto del caricatore con i cavi di rame, bocca a lente accesa e alette, sfoghi accesi sotto la
    carenatura; tutto x1,12.
    kind='ordo' (Fucile P.P. di Konrad): colori dell'Ordo Domus Humilitatis (acciaio brunito quasi nero, piastre bianche
    con la croce nera, finiture d'acciaio nudo), croci sui fianchi, sul caricatore e sul calcio, e una croce teutonica
    appesa con la catenella sotto la canna."""
    B.bore = bore = 0.033                       # fisso: niente deriva a ogni forgiatura
    gz, gy = 0.11, -0.1
    zm = {'sniper': -0.95, 'laser': -0.7}.get(kind, -0.66)
    zb = gz + 0.25
    met, paint, bar = 'gunmetal', 'paint_v', 'blued'
    if kind == 'ordo':
        met, paint, bar = 'blued', 'paint_w', 'steel'
    if kind == 'laser':
        col = lay.emissive_color()
        B.glow_color = tuple(min(1.0, c * 1.4) for c in col) if col else (1.0, 0.35, 0.1)
    W = 0.088
    top, bot = bore + 0.07, bore - 0.05
    zr = gz + 0.05                              # dietro del castello
    zc = gz - 0.2                               # davanti del castello
    zs = zm + 0.09                              # davanti della carenatura (dietro il blocco di bocca)
    # ------------------------------------------------------------------ castello massiccio
    rb = bot - 0.01
    rec = P([(zc, rb), (zc, top), (zr - 0.03, top), (zr, top - 0.014), (zr, rb + 0.012), (zr - 0.02, rb)], W, 0.005, 3)
    cuts = [box((W / 2, bore + 0.012, gz - 0.07), (0.014, 0.022, 0.07), 0.002)]                 # finestra d'espulsione
    for s in (1, -1):
        for k in range(3):   # fessure verticali dietro
            cuts.append(box((s * W / 2, bore + 0.01, zr - 0.035 - k * 0.013), (0.008, 0.032, 0.005), 0.002))
    B.add(boolean_bm(rec, cuts), met)
    B.add(box((W / 2 - 0.004, bore + 0.012, gz - 0.07), (0.006, 0.019, 0.066), 0.001), 'bare')     # otturatore lucido
    B.add(box((W / 2 + 0.005, bore + 0.004, gz - 0.025), (0.01, 0.008, 0.016), 0.001), 'bare')     # leva d'armamento
    for s in (1, -1):
        x = s * (W / 2 + 0.002)
        B.add(box((x, bore + 0.006, zc + 0.06), (0.004, 0.05, 0.09), 0.0015), paint)                # piastra rossa
        screws(B, [(s * (W / 2 + 0.004), y, z) for y in (bore + 0.026, bore - 0.014) for z in (zc + 0.022, zc + 0.098)], 0.0035, s)
        B.add(cyl((x, bore - 0.004, zr - 0.075), 0.013, 0.004, 'x', 24, 0.001), met)               # mozzo tondo
        B.add(cyl((s * (W / 2 + 0.004), bore - 0.004, zr - 0.075), 0.006, 0.003, 'x', 16), 'bare')
        B.add(box((x, rb + 0.008, gz - 0.02), (0.004, 0.008, 0.02), 0.001), 'bare')                  # sicura
    B.add(box((W / 2 + 0.0045, top - 0.01, zc + 0.06), (0.002, 0.01, 0.06), 0.0005), 'brass')       # targhetta
    # maniglia di trasporto sopra il castello
    hz0, hz1 = zc + 0.03, gz - 0.02
    for z in ((hz0, hz1) if kind != 'sniper' else ()):
        B.add(P([(z - 0.012, top), (z - 0.006, top + 0.04), (z + 0.006, top + 0.04), (z + 0.012, top)], 0.018, 0.003, 2), met)
    if kind == 'sniper':   # cannocchiale grande sugli anelli
        sy = top + 0.045
        B.top = top
        scope(B, zc - 0.1, gz + 0.04, sy + 0.008, 1.7, 'blued', True)
    else:
        B.add(lathe([(hz0, 0.0), (hz0, 0.011), (hz1, 0.011), (hz1, 0.0)], 'z', 20, (0, top + 0.047, 0)), 'rubber')
    for k in (range(5) if kind != 'sniper' else ()):
        B.add(lathe([(hz0 + 0.014 + k * 0.02, 0.0118), (hz0 + 0.018 + k * 0.02, 0.0118)], 'z', 20, (0, top + 0.047, 0)), met)
    B.add(box((0, top + 0.012, zr - 0.03), (0.03, 0.024, 0.016), 0.002), met)                        # tacca di mira
    B.add(box((0, top + 0.026, zr - 0.03), (0.02, 0.008, 0.006), 0.001), met)
    # ------------------------------------------------------------------ carenatura lunga sopra la canna
    sb = bore - 0.05
    sh = P([(zs, sb), (zs, top - 0.008), (zs + 0.01, top), (zc + 0.002, top), (zc + 0.002, sb)], W - 0.004, 0.004, 3)
    sc = [cyl((0, bore, zs), 0.016, 0.1, 'z', 24)]
    wz0, wz1 = zs + 0.05, zs + 0.24             # finestra laterale col proiettile di scorta
    for s in (1, -1):
        sc.append(box((s * W / 2, bore + 0.04, (wz0 + wz1) / 2), (0.072, 0.036, wz1 - wz0), 0.004))
    nt = 9
    for k in range(nt):                          # denti di raffreddamento sotto
        z = zs + 0.03 + k * (zc - zs - 0.06) / (nt - 1)
        sc.append(box((0, sb, z), (W + 0.02, 0.036, 0.016), 0.003))
    B.add(boolean_bm(sh, sc), met)
    B.add(lathe([(zs, 0.014), (zc, 0.014)], 'z', 24, (0, bore, 0)), bar)                            # canna dentro
    if kind == 'laser':   # sfoghi accesi tra i denti
        B.add(box((0, sb + 0.01, (zs + zc) / 2), (W - 0.02, 0.006, zc - zs - 0.04), 0.0), 'glow')
        # condensatori di vetro accesi sui fianchi della carenatura, con le fascette e i cavi
        cz0_, cz1_ = wz1 + 0.03, zc - 0.03
        for s in (1, -1):
            x = s * (W / 2 + 0.008)
            for y in (bore - 0.006, bore - 0.026):
                B.add(lathe([(cz0_ + 0.004, 0.0062), (cz1_ - 0.004, 0.0062)], 'z', 16, (x, y, 0)), 'glow')
                for z in (cz0_, cz1_):
                    B.add(lathe([(z - 0.006, 0.0088), (z + 0.006, 0.0088)], 'z', 18, (x, y, 0)), met)
                for z in np.linspace(cz0_ + 0.03, cz1_ - 0.03, 3):
                    B.add(lathe([(z - 0.002, 0.0082), (z + 0.002, 0.0082)], 'z', 18, (x, y, 0)), 'copper')
            for z in (cz0_ + 0.015, cz1_ - 0.015):
                B.add(box((s * (W / 2 + 0.003), bore - 0.016, z), (0.008, 0.036, 0.01), 0.0015), met)   # staffe
        for s in (1, -1):   # fessure del castello accese
            B.add(box((s * (W / 2 - 0.0035), bore + 0.01, zr - 0.061), (0.002, 0.03, 0.036), 0.0), 'glow')
    # proiettile pesante visibile nella finestra (bossolo d'ottone, ogiva rossa, fascia gialla)
    rz0, rz1 = wz0 + 0.012, wz1 - 0.012
    ry = bore + 0.04
    if kind == 'laser':   # bobina accesa
        B.add(lathe([(rz0 - 0.006, 0.0125), (rz1 + 0.006, 0.0125)], 'z', 24, (0, ry, 0)), 'glow')
        for z in np.arange(rz0, rz1, 0.011):
            B.add(lathe([(z, 0.016), (z + 0.004, 0.016)], 'z', 24, (0, ry, 0)), 'copper')
        for z in (rz0 - 0.008, rz1 + 0.008):
            B.add(lathe([(z - 0.004, 0.015), (z + 0.004, 0.015)], 'z', 24, (0, ry, 0)), met)
    else:
      B.add(lathe([(rz1, 0.0), (rz1, 0.0135), (rz0 + 0.075, 0.0135), (rz0 + 0.07, 0.012), (rz0 + 0.03, 0.0105), (rz0, 0.0)], 'z', 24, (0, ry, 0)), 'bare')
      B.add(lathe([(rz0 + 0.075, 0.014), (rz1 - 0.004, 0.014)], 'z', 24, (0, ry, 0)), 'brass')
      B.add(lathe([(rz0 - 0.004, 0.0), (rz0 + 0.006, 0.006), (rz0 + 0.022, 0.0106), (rz0 + 0.03, 0.0108)], 'z', 24, (0, ry, 0)), paint)
      B.add(lathe([(rz0 + 0.05, 0.0138), (rz0 + 0.056, 0.0138)], 'z', 24, (0, ry, 0)), 'hazard')
    for s in (1, -1):   # guide della finestra
        B.add(box((s * (W / 2 - 0.004), bore + 0.022, (wz0 + wz1) / 2), (0.006, 0.004, wz1 - wz0), 0.0008), 'bare')
        screws(B, [(s * (W / 2 - 0.002), top - 0.008, z) for z in (zs + 0.02, wz1 + 0.02, zc - 0.02)], 0.0032, s)
        B.add(box((s * (W / 2 - 0.001), top - 0.016, (wz1 + zc) / 2), (0.004, 0.016, zc - wz1 - 0.05), 0.0012), paint)   # piastra rossa davanti
        if kind == 'laser':
            B.add(box((s * (W / 2 + 0.0012), top - 0.016, (wz1 + zc) / 2), (0.0014, 0.004, zc - wz1 - 0.07), 0.0), 'glow')
    # guida a feritoie sul dorso
    gr0, gr1 = zs + 0.02, zc + 0.12
    rail = box((0, top + 0.006, (gr0 + gr1) / 2), (0.026, 0.012, gr1 - gr0), 0.002)
    B.add(boolean_bm(rail, [box((0, top + 0.009, z), (0.032, 0.008, 0.014), 0.002) for z in np.arange(gr0 + 0.02, gr1 - 0.01, 0.026)]), met)
    B.add(box((0, top + 0.02, zs + 0.012), (0.006, 0.02, 0.01), 0.001), met)                         # mirino
    # ------------------------------------------------------------------ blocco di bocca squadrato con gli sfoghi
    mb = box((0, bore, (zm + zs) / 2 + 0.002), (W + 0.004, top - sb + 0.006, zs - zm + 0.004), 0.007)
    mc = [cyl((0, bore, zm), 0.0145, 0.3, 'z', 28)]
    for k in range(4):
        z = zm + 0.018 + k * 0.018
        mc.append(box((0, bore, z), (W + 0.03, 0.012, 0.008), 0.002))
        mc.append(box((0, top + 0.004, z), (0.024, 0.03, 0.008), 0.002))
    B.add(boolean_bm(mb, mc), met)
    B.add(lathe([(zm - 0.004, 0.0155), (zm + 0.004, 0.019), (zm + 0.008, 0.019)], 'z', 28, (0, bore, 0)), 'brass')
    if kind == 'laser':   # lente accesa e alette di raffreddamento sul blocco di bocca
        B.add(cyl((0, bore, zm + 0.006), 0.0135, 0.003, 'z', 24), 'glow')
        for k in range(4):   # sfoghi del blocco di bocca accesi dentro
            B.add(box((0, bore, zm + 0.018 + k * 0.018), (W - 0.002, 0.009, 0.006), 0.0), 'glow')
        for k in range(3):   # anelli accesi attorno alla bocca
            B.add(lathe([(zm - 0.006 - k * 0.006, 0.0195), (zm - 0.003 - k * 0.006, 0.0195)], 'z', 28, (0, bore, 0)), 'glow' if k % 2 == 0 else met)
        for k in range(5):
            B.add(box((0, top + 0.006, zm + 0.012 + k * 0.016), (W - 0.01, 0.012, 0.005), 0.001), met)
    for s in (1, -1):
        screws(B, [(s * (W / 2 + 0.003), sb + 0.006, zm + 0.02), (s * (W / 2 + 0.003), sb + 0.006, zm + 0.07)], 0.0032, s)
    # ------------------------------------------------------------------ tubo del gas sotto, col gomito che risale alla bocca
    gy_ = sb - 0.018
    gt = [(0.0, gy_, zc + 0.04), (0.0, gy_, zm + 0.13), (0.0, gy_ + 0.002, zm + 0.105), (0.0, sb - 0.002, zm + 0.095)]
    B.add(tube(gt, 0.008, segs=12), 'bare')
    for z in (zs + 0.12, zs + 0.3):
        B.add(box((0, (sb + gy_) / 2, z), (0.014, sb - gy_ + 0.004, 0.012), 0.002), met)            # staffe
    B.add(cyl((0, gy_, zc + 0.04), 0.011, 0.02, 'z', 16, 0.002), met)
    # ------------------------------------------------------------------ guardamano a lamelle (la mano sinistra)
    hz0, hz1 = zc - 0.17, zc + 0.002
    hy = gy_ - 0.012
    B.add(P([(hz0, sb), (hz1, sb), (hz1, hy - 0.016), (hz0 + 0.02, hy - 0.02), (hz0, hy)], W - 0.008, 0.006, 3), paint)
    for k in range(6):
        B.add(box((0, hy - 0.022, hz0 + 0.03 + k * 0.024), (W - 0.004, 0.008, 0.01), 0.002), 'rubber')
    for s in (1, -1):
        for k in range(3):
            B.add(box((s * (W / 2 - 0.003), hy - 0.002, hz0 + 0.05 + k * 0.045), (0.004, 0.006, 0.03), 0.001), met)
    # ------------------------------------------------------------------ caricatore a scatola grande coi colpi in vista
    mz = gz - 0.13
    mw, ml, mh = (W - 0.01, 0.1, 0.085) if kind == 'sniper' else (W - 0.01, 0.12, 0.16)
    if kind == 'laser':
        # batteria da cambiare per sparare: innesto metallico, corpo rosso con le fasce d'acciaio, indicatore di carica
        # acceso sui fianchi, fascia di pericolo, maniglia sotto per estrarla, morsetti e cavi di rame verso il castello
        bw, bl, bh = mw - 0.004, 0.105, 0.15
        B.add(box((0, rb - 0.006, mz), (mw + 0.01, 0.016, bl + 0.016), 0.003), met)                    # innesto
        B.add(box((0, rb - 0.016 - bh / 2, mz), (bw, bh, bl), 0.01), paint)                             # corpo
        for y in (rb - 0.03, rb - 0.016 - bh + 0.014):                                                  # fasce d'acciaio
            B.add(box((0, y, mz), (bw + 0.004, 0.01, bl + 0.004), 0.003), met)
        for s in (1, -1):
            x = s * (bw / 2 + 0.0015)
            B.add(box((x, rb - 0.016 - bh * 0.5, mz - 0.025), (0.003, bh * 0.62, 0.02), 0.001), bar)   # cornice
            for k in range(5):                                                                        # tacche di carica
                B.add(box((s * (bw / 2 + 0.0026), rb - 0.04 - k * 0.014, mz - 0.025), (0.0012, 0.01, 0.014), 0.0), 'glow')
            B.add(box((x, rb - 0.016 - bh + 0.03, mz + 0.012), (0.0016, 0.012, bl * 0.55), 0.0005), 'hazard')
            B.add(box((s * (bw / 2 + 0.0012), rb - 0.05, mz + 0.026), (0.0016, 0.02, 0.03), 0.0005), 'brass')   # targhetta
            screws(B, [(x, rb - 0.03, mz + z) for z in (-0.04, 0.04)], 0.0028, s)
        # maniglia sotto
        hy0 = rb - 0.016 - bh
        for z in (mz - 0.03, mz + 0.03):
            B.add(box((0, hy0 - 0.012, z), (0.016, 0.026, 0.01), 0.002), met)
        B.add(box((0, hy0 - 0.026, mz), (0.022, 0.012, 0.074), 0.004), 'rubber')
        # morsetti sopra e cavi di rame che entrano nel castello
        for k, x in enumerate((-0.022, 0.022)):
            B.add(cyl((x, rb - 0.001, mz + 0.03), 0.006, 0.01, 'y', 14), 'brass')
            pts = [(x * 1.7, rb - 0.03, mz + bl / 2 + 0.002), (x * 2.1, rb - 0.012, mz + bl / 2 + 0.03), (x * 1.7, rb + 0.006, gz - 0.06)]
            B.add(tube(pts, 0.0045, segs=8), 'copper')
    else:
        mag = P([(mz - ml / 2, rb + 0.002), (mz + ml / 2, rb + 0.002), (mz + ml / 2 + 0.012, rb - mh), (mz - ml / 2 + 0.012, rb - mh)], mw, 0.006, 3)
        mag = boolean_bm(mag, [box((s * mw / 2, rb - mh * 0.45, mz + 0.006), (0.006, mh * 0.55, ml * 0.55), 0.003) for s in (1, -1)])
        B.add(mag, met)
        for s in (1, -1):
            B.add(box((s * (mw / 2 - 0.002), rb - mh * 0.45, mz + 0.006), (0.004, mh * 0.5, ml * 0.5), 0.002), bar)
            B.add(box((s * (mw / 2 + 0.001), rb - mh * 0.84, mz + 0.01), (0.002, 0.012, ml * 0.7), 0.0005), 'hazard')
            B.add(box((s * (mw / 2 + 0.0015), rb - mh * 0.2, mz + 0.005), (0.002, 0.008, 0.03), 0.0004), 'brass')   # targhetta
        B.add(box((0, rb - mh - 0.004, mz + 0.012), (mw + 0.004, 0.01, ml + 0.004), 0.003), met)        # fondello
    # proiettili esplosivi in cima, tra il caricatore e il castello
    for k in (range(2) if kind != 'laser' else ()):
        x = (k - 0.5) * 0.024
        B.add(lathe([(mz - 0.032, 0.0), (mz - 0.026, 0.006), (mz - 0.01, 0.0105), (mz + 0.04, 0.0105), (mz + 0.04, 0.0)], 'z', 18,
                    (x, rb + 0.006 - k * 0.006, 0)), 'brass')
        B.add(lathe([(mz - 0.036, 0.0), (mz - 0.03, 0.005), (mz - 0.02, 0.0085)], 'z', 18, (x, rb + 0.006 - k * 0.006, 0)), paint)
    # ------------------------------------------------------------------ impugnatura fasciata di cuoio, ponticello
    grip(B, gz, gy, rb, 1.15, met, 0.3, None, False)
    hgt = rb - (gy - 0.055 * 1.15)
    for k in range(5):
        y = rb - 0.012 - k * hgt / 5.5
        z = gz + 0.3 * (rb - y) * 0.98
        B.add(transform(box((0, 0, 0), (0.036, 0.008, 0.042), 0.003), Matrix.Translation((0, y, z + 0.004)) @ Matrix.Rotation(-0.29, 4, 'X')), 'leather')
    trigger_guard(B, gz - 0.045, rb, 1.15, met)
    # ------------------------------------------------------------------ calcio angolare a telaio
    y0, y1 = top - 0.004, rb - 0.09
    fr = boolean_bm(P([(zr - 0.004, y0), (zb - 0.02, y0 - 0.008), (zb, y0 - 0.016), (zb, y1), (zb - 0.03, y1 - 0.004), (gz + 0.075, rb - 0.016), (zr - 0.004, rb)], 0.054, 0.008, 2),
                    [P([(zr + 0.02, y0 - 0.016), (zb - 0.032, y0 - 0.022), (zb - 0.032, y1 + 0.02), (gz + 0.1, rb - 0.022)], 0.06, 0.0, 1)])
    B.add(fr, paint)
    B.add(box((0, (y0 - 0.016 + y1) / 2, zb + 0.008), (0.06, y0 - y1 - 0.01, 0.018), 0.005), 'rubber')
    for s in (1, -1):
        screws(B, [(s * 0.02, y0 - 0.012, zr + 0.03), (s * 0.02, y1 + 0.01, zb - 0.04)], 0.003, s)
    if kind == 'sniper':
        B.add(box((0, y0 + 0.01, zr + 0.09), (0.056, 0.03, 0.14), 0.01), 'rubber')                  # appoggio guancia
        bz = hz0 - 0.004
        B.add(box((0, hy - 0.012, bz), (0.03, 0.014, 0.02), 0.002), met)                              # perno del bipiede
        for s in (1, -1):                                                                             # gambe ripiegate in avanti
            B.add(box((s * 0.016, hy - 0.016, bz - 0.11), (0.008, 0.01, 0.2), 0.002), 'bare')
            B.add(box((s * 0.016, hy - 0.016, bz - 0.215), (0.012, 0.014, 0.014), 0.003), 'rubber')
    if kind == 'ordo':
        for s in (1, -1):
            cross_pattee(B, s * (W / 2 + 0.0045), bore + 0.006, zc + 0.06, 0.021, 0.0012, 'blued')    # piastra del castello
            cross_pattee(B, s * (mw / 2 + 0.0012), rb - mh * 0.45, mz + 0.006, 0.02, 0.0012, 'paint_w') # caricatore
            cross_pattee(B, s * (W / 2 + 0.0026), top - 0.017, (zm + zs) / 2, 0.012, 0.0012, 'paint_w')    # blocco di bocca
            for z in np.linspace(wz1 + 0.04, zc - 0.04, 3):                                          # croci piccole sulla piastra davanti
                cross_pattee(B, s * (W / 2 + 0.0012), top - 0.016, z, 0.006, 0.0008, 'blued')
        # croce teutonica appesa con la catenella sotto la carenatura, vicino alla bocca
        cz_ = zs + 0.05
        B.add(lathe([(cz_ - 0.005, 0.0), (cz_ - 0.005, 0.006), (cz_ + 0.005, 0.006), (cz_ + 0.005, 0.0)], 'z', 12, (0, sb - 0.002, 0)), 'bare')   # occhiello
        ly = sb - 0.006
        for k in range(5):                                                                           # maglie della catena
            yk = ly - k * 0.011
            ring = lathe([(-0.0016, 0.0052), (0.0016, 0.0052)], 'z', 12)
            ring = boolean_bm(ring, [cyl((0, 0, -0.01), 0.0032, 0.02, 'z', 12)])
            ring = transform(ring, Matrix.Rotation(math.pi / 2, 4, 'X') if k % 2 == 0 else Matrix.Rotation(math.pi / 2, 4, 'Y') @ Matrix.Rotation(math.pi / 2, 4, 'X'))
            B.add(translate(ring, (0, yk, cz_)), 'bare')
        cy_ = ly - 5 * 0.011 - 0.03
        cross_pattee(B, 0.0, cy_, cz_, 0.034, 0.006, 'bare')                                       # croce d'acciaio
        for s in (1, -1):
            cross_pattee(B, s * 0.0032, cy_, cz_, 0.027, 0.0008, 'blued')                            # croce nera incassata
    B.grip_r = (0.0, gy, gz)
    B.grip_l = (0.0, hy - 0.01, (hz0 + hz1) / 2)
    B.muzzle = (0.0, bore, zm - 0.004)
    if kind == 'laser':
        B.muzzle = (0.0, bore, zm - 0.02)
        SC = 1.12
        c = Vector(B.grip_r)
        M = Matrix.Translation(c) @ Matrix.Diagonal((SC, SC, SC, 1.0)) @ Matrix.Translation(-c)
        for bm_, _, _ in B.parts: transform(bm_, M)
        for bm_ in B.glow: transform(bm_, M)
        B.muzzle = tuple(M @ Vector(B.muzzle))
        B.grip_l = tuple(M @ Vector(B.grip_l))


def heavy_mg_vanguard(B, lay, st, rng, ultra=False):
    """Mitragliatrice a Proiettili Pesanti (Vanguard). Lo stesso stile del Fucile a Proiettili Pesanti in versione
    ultra pesante, con idee generali dalle mitragliatrici pesanti: castello enorme con le piastre rosse rivettate e il
    mozzo, maniglia di trasporto a telaio sopra; manicotto di raffreddamento tondo e scanalato attorno alla canna, con le
    fasce e il tappo; rompifiamma conico forato in fondo; cassetta delle munizioni grande sotto con la finestra dei
    proiettili e il nastro che entra nel castello; bipiede ripiegato sotto il manicotto; impugnatura fasciata di cuoio
    e calcio angolare a telaio. Acciaio canna di fucile, vernice della Vanguardia, ottone.
    ultra=True (Mitragliatrice Ultrapesante): ancora piu' grossa, si impugna da sopra (presa all'anca): due maniglie
    sul dorso, quella dietro col grilletto a leva e quella davanti sul manicotto; niente impugnatura sotto ne' calcio,
    dietro c'e' la piastra di rinculo imbottita; cassetta delle munizioni doppia col nastro che penzola."""
    B.bore = bore = 0.036                       # fisso
    gz, gy = 0.12, -0.11
    zm = -0.82 if not ultra else -1.0
    zb = gz + 0.26
    met, paint, bar = 'gunmetal', 'paint_v', 'blued'
    W = 0.11 if not ultra else 0.135
    top, bot = (bore + 0.08, bore - 0.06) if not ultra else (bore + 0.095, bore - 0.075)
    zr = gz + 0.055
    zc = gz - 0.26 if not ultra else gz - 0.32  # davanti del castello
    rb = bot - 0.01
    # ------------------------------------------------------------------ castello enorme
    rec = P([(zc, rb), (zc, top - 0.012), (zc + 0.012, top), (zr - 0.035, top), (zr, top - 0.02), (zr, rb + 0.015), (zr - 0.025, rb)], W, 0.006, 3)
    cuts = [box((W / 2, bore + 0.02, gz - 0.09), (0.016, 0.028, 0.09), 0.003)]                     # finestra d'espulsione
    for s in (1, -1):
        for k in range(4):
            cuts.append(box((s * W / 2, bore + 0.012, zr - 0.035 - k * 0.014), (0.01, 0.04, 0.006), 0.002))
        cuts.append(box((s * W / 2, top - 0.016, (zc + gz) / 2 - 0.04), (0.008, 0.008, 0.16), 0.002))   # scanalatura alta
    B.add(boolean_bm(rec, cuts), met)
    B.add(box((W / 2 - 0.005, bore + 0.02, gz - 0.09), (0.008, 0.025, 0.086), 0.001), 'bare')
    B.add(box((W / 2 + 0.007, bore + 0.006, gz - 0.04), (0.014, 0.012, 0.022), 0.002), 'bare')      # leva d'armamento
    for s in (1, -1):
        x = s * (W / 2 + 0.0025)
        B.add(box((x, bore + 0.004, zc + 0.1), (0.005, 0.07, 0.15), 0.002), paint)                  # piastra rossa
        screws(B, [(s * (W / 2 + 0.005), y, z) for y in (bore + 0.034, bore - 0.026) for z in (zc + 0.035, zc + 0.165)], 0.004, s)
        B.add(cyl((x, bore - 0.004, zr - 0.1), 0.018, 0.005, 'x', 28, 0.001), met)                 # mozzo tondo
        B.add(cyl((s * (W / 2 + 0.005), bore - 0.004, zr - 0.1), 0.008, 0.004, 'x', 18), 'bare')
        B.add(box((s * (W / 2 + 0.0055), top - 0.012, zc + 0.1), (0.002, 0.012, 0.08), 0.0005), 'brass')   # targhetta
    # maniglia di trasporto a telaio
    hz0, hz1 = zc + 0.04, gz - 0.05
    if ultra:
        hz0, hz1 = zc + 0.06, zc + 0.2              # niente maniglia di trasporto: ci sono le due maniglie di presa
    hp = [(hz0 - 0.02, top), (hz0, top + 0.06), (hz1, top + 0.06), (hz1 + 0.02, top)]
    hi = [(hz0 + 0.004, top - 0.01), (hz0 + 0.012, top + 0.046), (hz1 - 0.012, top + 0.046), (hz1 - 0.004, top - 0.01)]
    if not ultra:
        B.add(boolean_bm(P(hp, 0.03, 0.004, 2), [P(hi, 0.06, 0.0, 1)]), met)
        B.add(lathe([(hz0 + 0.02, 0.0), (hz0 + 0.02, 0.0125), (hz1 - 0.02, 0.0125), (hz1 - 0.02, 0.0)], 'z', 20, (0, top + 0.053, 0)), 'rubber')
    B.add(box((0, top + 0.012, zr - 0.035), (0.034, 0.024, 0.018), 0.002), met)                     # tacca
    # ------------------------------------------------------------------ manicotto di raffreddamento scanalato
    jr = 0.052 if not ultra else 0.066
    jz0, jz1 = zm + 0.1, zc + 0.002
    B.add(lathe([(jz0, 0.0), (jz0, jr * 0.85), (jz0 + 0.012, jr), (jz1, jr), (jz1, 0.0)], 'z', 40, (0, bore, 0)), met)
    for k in range(16):                                                                              # scanalature
        a = k * 2 * math.pi / 16
        B.add(transform(box((0, 0, 0), (0.006, 0.006, jz1 - jz0 - 0.05), 0.0015),
                        Matrix.Translation((math.cos(a) * jr, bore + math.sin(a) * jr, (jz0 + jz1) / 2 + 0.01)) @ Matrix.Rotation(a, 4, 'Z')), met)
    for z in (jz0 + 0.012, (jz0 + jz1) / 2, jz1 - 0.03):                                             # fasce
        B.add(lathe([(z - 0.01, jr + 0.005), (z + 0.01, jr + 0.005)], 'z', 40, (0, bore, 0)), bar)
    B.add(cyl((jr * 0.6, bore + jr * 0.75, (jz0 + jz1) / 2 + 0.06), 0.008, 0.016, 'y', 14, 0.002), 'brass')   # tappo di riempimento
    for s in (1, -1):                                                                                # targa rossa sul manicotto
        B.add(box((s * (jr + 0.006), bore, jz1 - 0.12), (0.004, 0.03, 0.1), 0.002), paint)
        screws(B, [(s * (jr + 0.008), bore, jz1 - 0.16), (s * (jr + 0.008), bore, jz1 - 0.08)], 0.003, s)
    # rompifiamma conico forato
    B.add(lathe([(zm, 0.034), (zm + 0.006, 0.037), (zm + 0.07, 0.027), (zm + 0.1, 0.027)], 'z', 32, (0, bore, 0)), met)
    holes = []
    for k in range(8):
        a = k * math.pi / 4
        holes.append(transform(box((0, 0, 0), (0.06, 0.007, 0.03), 0.002), Matrix.Translation((0, bore, zm + 0.04)) @ Matrix.Rotation(a, 4, 'Z')))
    fh = boolean_bm(lathe([(zm + 0.012, 0.035), (zm + 0.066, 0.029)], 'z', 32, (0, bore, 0)), holes)
    B.add(fh, bar)
    B.add(lathe([(zm - 0.004, 0.026), (zm + 0.004, 0.03), (zm + 0.008, 0.03)], 'z', 28, (0, bore, 0)), 'brass')
    B.add(lathe([(zm - 0.01, 0.0), (zm - 0.01, 0.02), (zm + 0.1, 0.02), (zm + 0.1, 0.0)], 'z', 24, (0, bore, 0)), bar)
    B.add(box((0, bore + jr + 0.012, jz0 + 0.03), (0.008, 0.026, 0.012), 0.001), met)               # mirino
    # bipiede ripiegato sotto il manicotto
    bz = jz1 - 0.04
    B.add(box((0, bore - jr - 0.012, bz), (0.04, 0.02, 0.03), 0.003), met)
    for s in (1, -1):
        B.add(box((s * 0.02, bore - jr - 0.018, bz - 0.15), (0.01, 0.012, 0.27), 0.002), 'bare')
        B.add(box((s * 0.02, bore - jr - 0.018, bz - 0.29), (0.016, 0.018, 0.018), 0.004), 'rubber')
    # ------------------------------------------------------------------ cassetta delle munizioni col nastro
    mz = gz - 0.15
    mw, ml, mh = (W + 0.004, 0.16, 0.17) if not ultra else (W + 0.01, 0.2, 0.2)
    box_ = P([(mz - ml / 2, rb + 0.002), (mz + ml / 2, rb + 0.002), (mz + ml / 2, rb - mh + 0.02), (mz + ml / 2 - 0.02, rb - mh),
              (mz - ml / 2 + 0.02, rb - mh), (mz - ml / 2, rb - mh + 0.02)], mw, 0.008, 3)
    wcut = [box((s * mw / 2, rb - mh * 0.45, mz - 0.02), (0.01, mh * 0.6, 0.03), 0.004) for s in (1, -1)]
    for k in range(4):
        wcut.append(box((0, rb - mh - 0.002, mz - ml / 2 + 0.03 + k * 0.034), (mw + 0.02, 0.012, 0.012), 0.003))   # costole sotto
    B.add(boolean_bm(box_, wcut), paint)
    for s in (1, -1):
        for k in range(4):                                                                           # proiettili in vista
            y = rb - 0.035 - k * 0.026
            B.add(lathe([(-0.012, 0.0), (-0.012, 0.011), (0.012, 0.011), (0.012, 0.0)], 'x', 18, (s * (mw / 2 - 0.006), y, mz - 0.02)), 'brass')
        B.add(box((s * (mw / 2 + 0.001), rb - mh + 0.03, mz + 0.03), (0.002, 0.014, 0.08), 0.0005), 'hazard')
        B.add(box((s * (mw / 2 + 0.0015), rb - 0.04, mz + 0.045), (0.002, 0.02, 0.04), 0.0005), 'brass')
        screws(B, [(s * (mw / 2 + 0.002), y, z) for y in (rb - 0.015, rb - mh + 0.015) for z in (mz - ml / 2 + 0.015, mz + ml / 2 - 0.015)], 0.0035, s)
    # nastro: maglie con le cartucce che salgono nel castello
    for k in range(6):
        t = k / 5.0
        z = mz + ml / 2 - 0.01 + 0.04 * math.sin(math.pi * t * 0.9)
        y = rb - 0.01 + t * 0.03
        B.add(box((0, y, z - 0.016 + t * 0.03), (0.07, 0.006, 0.01), 0.001), bar)
        B.add(lathe([(-0.03, 0.0), (-0.028, 0.008), (0.03, 0.008), (0.03, 0.0)], 'x', 14, (0, y + 0.006, z - 0.016 + t * 0.03)), 'brass')
    # ------------------------------------------------------------------ impugnatura e calcio
    if not ultra:
        grip(B, gz, gy, rb, 1.2, met, 0.3, None, False)
        hgt = rb - (gy - 0.055 * 1.2)
        for k in range(5):
            y = rb - 0.012 - k * hgt / 5.5
            z = gz + 0.3 * (rb - y) * 0.98
            B.add(transform(box((0, 0, 0), (0.038, 0.008, 0.044), 0.003), Matrix.Translation((0, y, z + 0.004)) @ Matrix.Rotation(-0.29, 4, 'X')), 'leather')
        trigger_guard(B, gz - 0.045, rb, 1.2, met)
        y0, y1 = top - 0.006, rb - 0.09
        fr = boolean_bm(P([(zr - 0.004, y0), (zb - 0.02, y0 - 0.01), (zb, y0 - 0.02), (zb, y1), (zb - 0.03, y1 - 0.004), (gz + 0.08, rb - 0.016), (zr - 0.004, rb)], 0.064, 0.008, 2),
                        [P([(zr + 0.022, y0 - 0.02), (zb - 0.034, y0 - 0.026), (zb - 0.034, y1 + 0.022), (gz + 0.105, rb - 0.022)], 0.08, 0.0, 1)])
        B.add(fr, paint)
        B.add(box((0, (y0 - 0.02 + y1) / 2, zb + 0.009), (0.07, y0 - y1 - 0.012, 0.02), 0.006), 'rubber')
        for s in (1, -1):
            screws(B, [(s * 0.024, y0 - 0.014, zr + 0.03), (s * 0.024, y1 + 0.012, zb - 0.04)], 0.0035, s)
    else:
        # piastra di rinculo imbottita dietro
        B.add(box((0, (top + rb) / 2, zr + 0.012), (W - 0.01, top - rb - 0.01, 0.024), 0.006), met)
        B.add(box((0, (top + rb) / 2, zr + 0.032), (W - 0.03, top - rb - 0.04, 0.02), 0.008), 'rubber')
        # maniglia di presa dietro, col grilletto a leva sotto il tubo
        def top_handle(z0, z1, ybase, h, r=0.014):
            for z in (z0, z1):
                B.add(P([(z - 0.014, ybase), (z - 0.008, ybase + h), (z + 0.008, ybase + h), (z + 0.014, ybase)], 0.026, 0.004, 2), met)
            B.add(lathe([(z0, 0.0), (z0, r), (z1, r), (z1, 0.0)], 'z', 20, (0, ybase + h + 0.004, 0)), met)
            B.add(lathe([(z0 + 0.012, r + 0.003), (z1 - 0.012, r + 0.003)], 'z', 20, (0, ybase + h + 0.004, 0)), 'rubber')
            for k in range(4):
                z = z0 + 0.02 + k * (z1 - z0 - 0.04) / 3
                B.add(lathe([(z - 0.003, r + 0.0045), (z + 0.003, r + 0.0045)], 'z', 20, (0, ybase + h + 0.004, 0)), 'leather')
            return ybase + h + 0.004
        rz0, rz1 = zr - 0.15, zr - 0.02
        yh = top_handle(rz0, rz1, top, 0.07)
        B.add(transform(box((0, 0, 0), (0.01, 0.03, 0.012), 0.002), Matrix.Translation((0, yh - 0.03, (rz0 + rz1) / 2)) @ Matrix.Rotation(math.radians(12), 4, 'X')), 'bare')   # grilletto a leva
        B.add(box((0, yh - 0.044, (rz0 + rz1) / 2), (0.016, 0.006, 0.05), 0.002), met)
        # maniglia davanti sul manicotto
        fz0, fz1 = zc - 0.2, zc - 0.07
        yf = top_handle(fz0, fz1, bore + jr, 0.06)
        for z in (fz0, fz1):
            B.add(lathe([(z - 0.016, jr + 0.006), (z + 0.016, jr + 0.006)], 'z', 40, (0, bore, 0)), bar)   # collari
        # nastro di cartucce che penzola dalla cassetta
        for k in range(9):
            t = k / 8.0
            z = mz - ml / 2 - 0.01 - 0.05 * math.sin(math.pi * t)
            y = rb - mh * (0.2 + 0.9 * t)
            B.add(box((0, y, z), (0.08, 0.007, 0.014), 0.001), bar)
            B.add(lathe([(-0.034, 0.0), (-0.032, 0.009), (0.034, 0.009), (0.034, 0.0)], 'x', 14, (0, y, z - 0.004)), 'brass')
        B.grip_r = (0.0, yh, (rz0 + rz1) / 2)
        B.grip_l = (0.0, yf, (fz0 + fz1) / 2)
    if not ultra:
        B.grip_r = (0.0, gy, gz)
        B.grip_l = (0.0, bore - jr - 0.004, jz1 - 0.09)  # la sinistra sotto il manicotto
    B.muzzle = (0.0, bore, zm - 0.012)


def scrap_pistol(B, lay, st, rng):
    """Pistola di Scarto del Condannato (Meatshield). La Pistola da Fanteria rifatta coi rottami, con idee generali
    dalle pistole improvvisate: corpo a lamiere sovrapposte e storte, imbullonate agli angoli; canna in un blocco
    squadrato col foro grande; molla di ritorno scoperta sul dorso tra due bulloni; pezza di stoffa e nastro legati
    attorno; ponticello di tondino piegato e grilletto di lamiera; impugnatura di due assi di legno con la fascetta
    di ferro e il caricatore da 5 che sporge sotto. Deve sembrare un'arma che si inceppa."""
    B.bore = bore = 0.02                         # fisso
    gz, gy = 0.045, -0.06
    zm = -0.15
    zr = gz + 0.035
    top, bot = bore + 0.022, bore - 0.022
    W = 0.032
    # lamiere sovrapposte (leggermente storte)
    B.add(transform(P([(zm + 0.04, bot), (zm + 0.04, top - 0.004), (zr - 0.01, top), (zr, top - 0.008), (zr, bot + 0.004), (zr - 0.008, bot)], W, 0.002, 1),
                    Matrix.Rotation(math.radians(1.5), 4, 'X')), 'scrap')
    for s in (1, -1):   # piastre di rinforzo storte sui fianchi
        B.add(transform(box((s * (W / 2 + 0.0015), bore + 0.004, gz - 0.06), (0.003, 0.026, 0.06), 0.001),
                        Matrix.Translation((0, 0, 0)) @ Matrix.Rotation(math.radians(s * 2.5), 4, 'Y')), 'scrap_red')
        B.add(box((s * (W / 2 + 0.002), bore - 0.012, zr - 0.03), (0.003, 0.012, 0.03), 0.001), 'steel')
        screws(B, [(s * (W / 2 + 0.003), y, z) for y in (top - 0.006, bot + 0.006) for z in (zm + 0.05, gz - 0.09, zr - 0.012)], 0.0025, s)
    # blocco della canna squadrato col foro grande
    mb = box((0, bore, zm + 0.022), (W + 0.004, top - bot + 0.002, 0.044), 0.002)
    B.add(boolean_bm(mb, [cyl((0, bore, zm), 0.008, 0.06, 'z', 16)]), 'steel')
    B.add(lathe([(zm + 0.002, 0.0078), (zr - 0.02, 0.0078)], 'z', 14, (0, bore, 0)), 'scrap')
    # bulloni grossi in cima agli angoli e molla scoperta sul dorso
    for z in (zm + 0.03, zr - 0.012):
        B.add(cyl((0, top + 0.006, z), 0.0055, 0.01, 'y', 6, 0.0006), 'steel')
    sp0, sp1 = gz - 0.07, gz - 0.005
    for k in range(9):   # spire della molla
        z = sp0 + k * (sp1 - sp0) / 8
        B.add(lathe([(z - 0.0012, 0.0062), (z + 0.0012, 0.0062)], 'z', 12, (0, top + 0.008, 0)), 'bare')
    for z in (sp0 - 0.004, sp1 + 0.004):
        B.add(box((0, top + 0.006, z), (0.01, 0.014, 0.004), 0.0008), 'steel')
    B.add(box((0, top + 0.004, sp1 + 0.02), (0.014, 0.012, 0.02), 0.002), 'scrap')   # tacca saldata storta
    # pezza di stoffa legata attorno al davanti e giri di nastro
    B.add(transform(box((0, 0, 0), (W + 0.008, 0.03, 0.026), 0.004), Matrix.Translation((0, bore - 0.004, zm + 0.065)) @ Matrix.Rotation(math.radians(8), 4, 'Z')), 'cloth')
    for z in (zm + 0.056, zm + 0.074):
        B.add(box((0, bore - 0.004, z), (W + 0.011, 0.034, 0.004), 0.001), 'rubber')
    # ponticello di tondino piegato e grilletto di lamiera
    tg = [(0, bot, gz - 0.07), (0, bot - 0.022, gz - 0.068), (0, bot - 0.028, gz - 0.05), (0, bot - 0.026, gz - 0.018), (0, bot - 0.004, gz - 0.012)]
    B.add(tube(tg, 0.0022, segs=8), 'bare')
    B.add(transform(box((0, 0, 0), (0.004, 0.018, 0.006), 0.001), Matrix.Translation((0, bot - 0.01, gz - 0.04)) @ Matrix.Rotation(math.radians(15), 4, 'X')), 'scrap')
    # impugnatura: due assi di legno inclinate con la fascetta di ferro, caricatore che sporge
    ga = math.radians(16)
    gh = 0.085
    def gp(u, v): return (gz + v + math.sin(ga) * u, bot - math.cos(ga) * u)
    for s in (1, -1):
        pts = [gp(0, -0.014), gp(gh, -0.018), gp(gh + 0.004, 0.022), gp(0, 0.026)]
        B.add(P(pts, 0.012, 0.002, 1, s * 0.009), 'wood')
        for k in range(3):   # chiodi nelle assi
            c = gp(0.02 + k * 0.028, 0.004)
            B.add(cyl((s * 0.0155, c[1], c[0]), 0.0018, 0.002, 'x', 8), 'steel')
    B.add(P([gp(0, -0.01), gp(gh - 0.002, -0.014), gp(gh, 0.016), gp(0, 0.02)], 0.01, 0.001, 1), 'scrap')   # anima di lamiera
    fz, fy = gp(gh * 0.55, 0.004)
    B.add(transform(box((0, 0, 0), (0.032, 0.012, 0.046), 0.001), Matrix.Translation((0, fy, fz)) @ Matrix.Rotation(-ga, 4, 'X')), 'steel')   # fascetta
    mz_, my_ = gp(gh + 0.012, 0.004)
    B.add(transform(box((0, 0, 0), (0.016, 0.024, 0.03), 0.001), Matrix.Translation((0, my_, mz_)) @ Matrix.Rotation(-ga, 4, 'X')), 'scrap_red')   # caricatore da 5
    B.add(transform(box((0, 0, 0), (0.02, 0.005, 0.034), 0.001), Matrix.Translation((0, my_ - 0.013, mz_)) @ Matrix.Rotation(-ga, 4, 'X')), 'steel')
    B.grip_r = (0.0, bot - 0.035, gp(0.035, 0.004)[0])
    B.muzzle = (0.0, bore, zm - 0.002)


def lead_pipe(B, lay, st, rng):
    """Tubo di Piombo del Condannato (Meatshield). Un pezzo di tubo dell'acqua: grigio opaco, ammaccato, con il gomito
    filettato in cima che fa da testa, un raccordo a manicotto a meta' e l'impugnatura fasciata di stracci e nastro."""
    r = 0.016
    z0, z1 = 0.13, -0.34                         # fondo / punta (la punta verso -Z)
    B.add(lathe([(z1 + 0.05, r), (z0, r)], 'z', 18), 'bare')
    B.add(boolean_bm(lathe([(z0 - 0.002, r * 0.98), (z0 + 0.004, r * 0.98)], 'z', 18), [cyl((0, 0, z0), r * 0.7, 0.02, 'z', 14)]), 'steel')   # bocca aperta del tubo
    # ammaccature
    for z in (-0.08, -0.2):
        B.add(transform(box((0, 0, 0), (r * 0.5, 0.004, 0.02), 0.002), Matrix.Translation((r * 0.9, 0.0, z)) @ Matrix.Rotation(0.3, 4, 'Z')), 'scrap')
    # raccordo a manicotto con i filetti
    B.add(lathe([(-0.13, r + 0.005), (-0.09, r + 0.005)], 'z', 8), 'steel')
    for z in np.arange(-0.135, -0.085, 0.006):
        B.add(lathe([(z, r + 0.0015), (z + 0.002, r + 0.0015)], 'z', 18), 'bare')
    # gomito in cima: testa pesante
    B.add(lathe([(z1 + 0.06, r + 0.006), (z1 + 0.02, r + 0.006)], 'z', 8), 'steel')
    el = [(0.0, 0.0, z1 + 0.03), (0.0, 0.0, z1 + 0.005), (0.0, 0.012, z1 - 0.012), (0.0, 0.04, z1 - 0.02)]
    B.add(tube(el, r + 0.002, segs=16), 'steel')
    B.add(lathe([(-0.003, r + 0.005), (0.008, r + 0.005)], 'y', 8, (0, 0.04, z1 - 0.02)), 'steel')
    # impugnatura di stracci e nastro
    B.add(lathe([(0.02, r + 0.004), (0.125, r + 0.004)], 'z', 16), 'cloth')
    for z in (0.025, 0.06, 0.095, 0.12):
        B.add(lathe([(z - 0.004, r + 0.0055), (z + 0.004, r + 0.0055)], 'z', 16), 'rubber')
    B.grip_r = (0.0, 0.0, 0.08)
    B.muzzle = (0.0, 0.0, z1 - 0.03)


def scrap_rifle(B, lay, st, rng):
    """Fucile di Scarto del Condannato (Meatshield, l'ultimo sbloccabile). Fucile a otturatore girevole-scorrevole
    di idee generali dei vecchi fucili militari a ripetizione, rifatto coi pezzi di scarto e di ricambio: canna di
    tubo lunga con le fascette di filo e un mirino saldato storto; castello tondo con l'otturatore scoperto e la
    leva piegata in giu' a destra (parte mobile: arretra e torna avanti fra un colpo e l'altro); caricatore da 3
    che sporge poco sotto; calcio e astina di assi di legno spaiate inchiodate, con una lamiera rossa di
    ricambio, stracci e nastro; cinghia di corda."""
    B.bore = bore = 0.03                         # fisso
    gz, gy = 0.12, -0.075
    zm = -0.78
    zr = gz - 0.02                               # fondo del castello
    zc = gz - 0.2                                # davanti del castello
    # canna di tubo con le fascette e il mirino saldato
    B.add(lathe([(zm, 0.0105), (zc - 0.01, 0.0105), (zc, 0.013)], 'z', 18, (0, bore, 0)), 'scrap')
    B.add(boolean_bm(lathe([(zm - 0.004, 0.012), (zm + 0.012, 0.012)], 'z', 18, (0, bore, 0)), [cyl((0, bore, zm - 0.01), 0.006, 0.04, 'z', 12)]), 'steel')
    B.add(transform(box((0, 0, 0), (0.004, 0.02, 0.008), 0.001), Matrix.Translation((0.002, bore + 0.018, zm + 0.03)) @ Matrix.Rotation(math.radians(6), 4, 'Z')), 'steel')
    for z in (zm + 0.12, zm + 0.3, zc - 0.12):                     # fascette di filo che tengono canna e astina
        for k in range(3):
            B.add(lathe([(z + k * 0.004 - 0.0012, 0.0135), (z + k * 0.004 + 0.0012, 0.0135)], 'z', 14, (0, bore - 0.004, 0)), 'bare')
    # astina: asse di legno sotto la canna, piu' corta della canna, con una lamiera rossa di ricambio
    af0, af1 = zm + 0.18, zc + 0.01
    B.add(P([(af0, bore - 0.006), (af1, bore - 0.006), (af1, bore - 0.034), (af0 + 0.03, bore - 0.03), (af0, bore - 0.022)], 0.03, 0.003, 2), 'wood')
    B.add(transform(box((0, 0, 0), (0.033, 0.02, 0.1), 0.001), Matrix.Translation((0, bore - 0.02, (af0 + af1) / 2 + 0.05)) @ Matrix.Rotation(math.radians(2), 4, 'X')), 'scrap_red')
    B.add(box((0, bore - 0.02, af0 + 0.06), (0.034, 0.024, 0.03), 0.003), 'cloth')
    # castello tondo con la finestra dell'otturatore
    rec = lathe([(zc, 0.0175), (zr, 0.0175), (zr + 0.006, 0.014)], 'z', 22, (0, bore, 0))
    rec = boolean_bm(rec, [box((0.012, bore + 0.008, (zc + zr) / 2 + 0.02), (0.02, 0.016, 0.1), 0.002)])
    B.add(rec, 'steel')
    for s in (1, -1):
        screws(B, [(s * 0.0175, bore, zc + 0.02), (s * 0.0175, bore, zr - 0.02)], 0.0024, s)
    # caricatore corto da 3 colpi sotto il castello
    B.add(P([(zc + 0.03, bore - 0.014), (zc + 0.1, bore - 0.014), (zc + 0.098, bore - 0.05), (zc + 0.036, bore - 0.05)], 0.026, 0.002, 1), 'scrap')
    B.add(box((0, bore - 0.052, zc + 0.067), (0.03, 0.005, 0.066), 0.001), 'steel')
    # otturatore scoperto con la leva piegata in giu' a destra: PARTE MOBILE
    B.action = True
    B.action_travel = 0.075
    bz = zr - 0.045
    B.add(lathe([(bz - 0.055, 0.0095), (bz + 0.03, 0.0095), (bz + 0.034, 0.007)], 'z', 16, (0, bore + 0.004, 0)), 'bare')
    hd = [(0.0, bore + 0.004, bz + 0.012), (0.03, bore + 0.002, bz + 0.012), (0.042, bore - 0.014, bz + 0.016), (0.044, bore - 0.026, bz + 0.02)]
    B.add(tube(hd, 0.0035, segs=10), 'bare')
    B.add(lathe([(-0.008, 0.0), (-0.006, 0.0075), (0.006, 0.0075), (0.008, 0.0)], 'y', 14, (0.044, bore - 0.032, bz + 0.02)), 'wood')   # pomello
    B.add(cyl((0, bore + 0.004, bz + 0.036), 0.006, 0.01, 'z', 12, 0.001), 'steel')                                                  # coda del percussore
    B.action = False
    # ponticello di tondino e grilletto
    tg = [(0, bore - 0.017, gz - 0.07), (0, bore - 0.045, gz - 0.066), (0, bore - 0.05, gz - 0.04), (0, bore - 0.045, gz - 0.012), (0, bore - 0.017, gz - 0.01)]
    B.add(tube(tg, 0.0025, segs=8), 'bare')
    B.add(transform(box((0, 0, 0), (0.004, 0.022, 0.006), 0.001), Matrix.Translation((0, bore - 0.03, gz - 0.035)) @ Matrix.Rotation(math.radians(14), 4, 'X')), 'steel')
    # calcio: tre assi spaiate inchiodate, collo stretto, calciolo di gomma vecchia
    zb = gz + 0.36
    stock = [(zr - 0.03, bore - 0.012), (zr + 0.02, bore - 0.002), (zb - 0.01, bore - 0.01), (zb, bore - 0.02), (zb, bore - 0.12), (zb - 0.02, bore - 0.125),
             (gz + 0.06, bore - 0.06), (gz + 0.01, bore - 0.06), (gz - 0.02, bore - 0.03), (zr - 0.06, bore - 0.03)]
    B.add(P(stock, 0.034, 0.004, 2), 'wood')
    for s in (1, -1):   # assi di legno diverse inchiodate sui fianchi
        B.add(P([(gz + 0.08, bore - 0.02), (zb - 0.02, bore - 0.024), (zb - 0.02, bore - 0.07), (gz + 0.1, bore - 0.055)], 0.006, 0.0015, 1, s * 0.019), 'wood_dark' if s > 0 else 'wood')
        for z in (gz + 0.11, zb - 0.05):
            for y in (bore - 0.03, bore - 0.055):
                B.add(cyl((s * 0.0225, y, z), 0.0018, 0.002, 'x', 8), 'steel')
    B.add(box((0, bore - 0.068, zb + 0.006), (0.036, 0.1, 0.012), 0.004), 'rubber')
    B.add(box((0, bore - 0.045, gz + 0.04), (0.04, 0.03, 0.012), 0.002), 'cloth')                   # stracci al collo del calcio
    for z in (gz + 0.034, gz + 0.046):
        B.add(box((0, bore - 0.045, z), (0.042, 0.034, 0.003), 0.001), 'rubber')
    # cinghia di corda
    rope = [(-0.02, bore - 0.03, zm + 0.3), (-0.024, bore - 0.09, zm + 0.5), (-0.024, bore - 0.12, gz - 0.1), (-0.022, bore - 0.11, gz + 0.2), (-0.02, bore - 0.08, zb - 0.06)]
    B.add(tube(smooth_path(rope, 6) if 'smooth_path' in globals() else rope, 0.003, segs=6), 'cloth')
    B.grip_r = (0.0, bore - 0.06, gz + 0.02)
    B.grip_l = (0.0, bore - 0.03, (af0 + af1) / 2)
    B.muzzle = (0.0, bore, zm - 0.006)
