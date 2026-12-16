# Armi dei Vrepigh: ferro preso dove capita, rimasticato e risputato montato (i Mastica-Forgia ingeriscono parti
# d'arma e le risputano saldate). Rozze ma sensate: ogni pezzo fa il suo lavoro (canna, castello, otturatore,
# caricatore, grilletto, calcio; filo, lama, codolo, manico), con le misure delle armi vere dello stesso ruolo.
#
# Cosa le distingue dalle altre famiglie:
#   - lamiere tagliate a mano, col bordo seghettato e storto (jag_plate);
#   - morsi: mezzelune e file di buchi di denti lungo i bordi (bites), metallo ammaccato e bozzato (chew);
#   - pezzi uniti da cordoni di saldatura grossi e irregolari (weld), dadi, bulloni, filo e fascette;
#   - tubi da idraulico, tondino da cemento, molle di balestra, latte e barattoli, assi e stracci.
# Dalle opere di riferimento (40k, Fallout, Judge Dredd, Doom, Trench Crusade) solo proprieta' generali: massa,
# funzione leggibile, usura, materiali veri. Nessun disegno riconoscibile.
#
# Spazio dell'arma come i modelli a blocchi: canna verso -z, alto +y, metri.
import math
import numpy as np
import bmesh
from mathutils import Matrix, Vector
from kit import *
from arch3 import P, ring, hose_clamp, smooth_path, sag, trigger_guard, belt as cart_belt, strap


# ==================================================================================================== rimasticare
def _fields(rng, n=7, k0=40.0, k1=140.0):
    """campo di rumore liscio: somma di onde con direzioni a caso (niente dipendenze)"""
    dirs = rng.normal(size=(n, 3)); dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    ks = rng.uniform(k0, k1, n); ph = rng.uniform(0, 2 * math.pi, n); amp = 1.0 / np.sqrt(ks / k0)
    def f(P):
        return (np.sin(P @ (dirs * ks[:, None]).T + ph) * amp).sum(1) / amp.sum()
    return f


def densify(bm, maxlen):
    """triangola e spezza gli spigoli piu' lunghi di maxlen (serve per ammaccare superfici piatte)"""
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for _ in range(6):
        bm.edges.ensure_lookup_table()
        long_ = [e for e in bm.edges if e.calc_length() > maxlen]
        if not long_: break
        bmesh.ops.subdivide_edges(bm, edges=long_, cuts=1, use_grid_fill=False)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    return bm


def chew(bm, rng, amp=0.0012, dents=6, dent_r=(0.006, 0.014), dent_d=(0.0012, 0.003), maxlen=0.02, sharp=True):
    """lamiera rimasticata: bozze leggere ovunque e ammaccature tonde (impronte di denti e martello)"""
    if maxlen: densify(bm, maxlen)
    bm.normal_update()
    V = list(bm.verts)
    if not V: return bm
    Pp = np.array([v.co[:] for v in V]); N = np.array([v.normal[:] for v in V])
    d = _fields(rng)(Pp) * amp
    if dents and len(V) > 10:
        for _ in range(dents):
            c = Pp[rng.integers(len(V))]; r = rng.uniform(*dent_r); dd = rng.uniform(*dent_d)
            w = np.exp(-((Pp - c) ** 2).sum(1) / (r * r))
            d -= dd * w
    for v, n_, dv in zip(V, N, d):
        v.co = Vector(np.array(v.co[:]) + n_ * dv)
    return bm


def jag(pts, rng, step=0.012, amp=0.0025, closed=True):
    """bordo tagliato a mano: punti in piu' lungo i lati, spostati a caso di traverso"""
    out = []
    n = len(pts)
    for i in range(n if closed else n - 1):
        a = np.array(pts[i], float); b = np.array(pts[(i + 1) % n], float)
        L = np.linalg.norm(b - a); k = max(1, int(L / step))
        t = b - a; nrm = np.array([-t[1], t[0]]) / (L + 1e-9)
        for j in range(k):
            u = j / k
            off = 0.0 if j == 0 else rng.uniform(-amp, amp)
            out.append(tuple(a + t * u + nrm * off))
    if not closed: out.append(tuple(pts[-1]))
    return out


def jag_plate(pts, x0, x1, rng, step=0.012, amp=0.0025, bev=0.0008):
    """lamiera di sagoma pts (punti (z, y)) col bordo tagliato a mano, spessa da x0 a x1"""
    return profile(jag(pts, rng, step, amp), x0, x1, bev, 1, 40)


def bites(bm, rng, edge, n=2, th=0.04, r=(0.012, 0.02), teeth=5, side=None):
    """morsi lungo un bordo: mezzaluna strappata via e una fila di buchi di denti attorno.
    edge = [(z, y, dz, dy)] punti del bordo con la direzione verso fuori; i tagli attraversano lo spessore (x)."""
    cuts = []
    for k in range(n):
        z, y, dz, dy = edge[rng.integers(len(edge))]
        o = np.array([dz, dy]); o /= np.linalg.norm(o) + 1e-9
        t = np.array([-o[1], o[0]])
        R = rng.uniform(*r)
        c = np.array([z, y]) + o * R * 0.55
        cuts.append(cyl((0, c[1], c[0]), R, th, 'x', 18))
        for j in range(teeth):                             # impronte dei denti sull'arco del morso
            a = (j / max(teeth - 1, 1) - 0.5) * 2.4
            p = c + (-o * math.cos(a) + t * math.sin(a)) * (R + rng.uniform(0.003, 0.006))
            cuts.append(cyl((0, p[1], p[0]), rng.uniform(0.0016, 0.0028), th, 'x', 8))
    return boolean_bm(bm, cuts)


def weld(B, pts, r=0.0035, rng=None, mat='weld', step=None):
    """cordone di saldatura: un salsicciotto bitorzoluto (anelli di raggio diverso) lungo una polilinea"""
    rng = rng or np.random.default_rng(1)
    P_ = [np.array(p, float) for p in pts]
    step = step or r * 1.9
    path = []
    for a, b in zip(P_[:-1], P_[1:]):
        L = np.linalg.norm(b - a); k = max(1, int(L / step))
        for j in range(k): path.append(a + (b - a) * j / k)
    path.append(P_[-1])
    if len(path) < 2: return
    n = len(path); segs = 6
    T = [path[min(i + 1, n - 1)] - path[max(i - 1, 0)] for i in range(n)]
    T = [t / (np.linalg.norm(t) + 1e-9) for t in T]
    up = np.array([0, 1.0, 0]) if abs(T[0][1]) < 0.9 else np.array([1.0, 0, 0])
    verts, faces = [], []
    nprev = np.cross(T[0], up); nprev /= np.linalg.norm(nprev) + 1e-9
    for i in range(n):
        nn = nprev - T[i] * (nprev @ T[i]); nn /= np.linalg.norm(nn) + 1e-9; nprev = nn
        bb = np.cross(T[i], nn)
        rr = r * (0.35 if i in (0, n - 1) else rng.uniform(0.7, 1.25))
        for k in range(segs):
            a = 2 * math.pi * k / segs
            verts.append(tuple(path[i] + rr * (math.cos(a) * nn + 0.65 * math.sin(a) * bb)))
    for i in range(n - 1):
        for k in range(segs):
            k1 = (k + 1) % segs
            faces.append([i * segs + k, i * segs + k1, (i + 1) * segs + k1, (i + 1) * segs + k])
    faces.append(list(range(segs))[::-1]); faces.append([(n - 1) * segs + k for k in range(segs)])
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    for f in faces:
        try: bm.faces.new([vs[i] for i in f])
        except ValueError: pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    B.add(bm, mat)


def nut(c, r, h, axis='x'):
    """dado esagonale"""
    bm = cyl((0, 0, 0), r, h, 'z', 6, r * 0.12)
    bm = boolean_bm(bm, [cyl((0, 0, 0), r * 0.45, h * 2, 'z', 10)])
    M = {'z': Matrix.Identity(4), 'x': Matrix.Rotation(math.pi / 2, 4, 'Y'), 'y': Matrix.Rotation(math.pi / 2, 4, 'X')}[axis]
    return transform(bm, Matrix.Translation(Vector(c)) @ M)


def bolt(B, c, r, length, axis='x', mat='steel', head=True):
    """bullone passante: testa esagonale, gambo, dado"""
    ax = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}[axis]
    a = np.array(ax, float); c = np.array(c, float)
    B.add(cyl(tuple(c), r * 0.45, length, axis, 8), 'bare')
    if head: B.add(nut(tuple(c - a * length / 2), r, r * 0.7, axis), mat)
    B.add(nut(tuple(c + a * length / 2), r, r * 0.7, axis), mat)


def pipe(B, z0, z1, r, y, mat='scrap', wall=0.0028, rng=None, dents=3, x=0.0, segs=20):
    """tubo da idraulico da z0 (davanti) a z1: anima vuota in punta, qualche ammaccatura"""
    zs = np.linspace(z0, z1, max(2, int(abs(z1 - z0) / 0.03) + 1))
    bm = lathe([(z, r) for z in zs], 'z', segs)
    translate(bm, (x, y, 0))
    if rng is not None and dents: chew(bm, rng, amp=0.0004, dents=dents, dent_r=(r * 0.8, r * 1.6), dent_d=(r * 0.08, r * 0.18), maxlen=None)
    bm = boolean_bm(bm, [cyl((x, y, z0), r - wall, 0.05, 'z', segs)])
    B.add(bm, mat)


def rebar(B, pts, r=0.0055, mat='scrap', ribs=True):
    """tondino da cemento piegato: costolature in giro"""
    pts = smooth_path(pts, 5) if len(pts) > 2 else pts
    B.add(tube(pts, r, segs=10), mat)
    if ribs:
        P_ = [np.array(p, float) for p in pts]
        tot = sum(np.linalg.norm(b - a) for a, b in zip(P_[:-1], P_[1:]))
        k = int(tot / (r * 2.2))
        acc = 0.0; seg = 0; out = []
        lens = [np.linalg.norm(b - a) for a, b in zip(P_[:-1], P_[1:])]
        for j in range(k):
            s = j * tot / max(k, 1)
            while seg < len(lens) - 1 and s > acc + lens[seg]: acc += lens[seg]; seg += 1
            u = (s - acc) / max(lens[seg], 1e-9)
            p = P_[seg] + (P_[seg + 1] - P_[seg]) * u
            d = P_[seg + 1] - P_[seg]; d /= np.linalg.norm(d) + 1e-9
            rb = tube([tuple(p - d * r * 0.25), tuple(p + d * r * 0.25)], r * 1.18, segs=10)
            out.append(rb)
        if out: B.add(merge(out), mat)


def wrap(B, c, r, length, turns, wire=0.0018, axis='z', mat='steel'):
    B.add(helix(c, r + wire, length / max(turns, 1), length, wire, axis), mat)


def rag(B, c, size, rng, mat='cloth'):
    """straccio avvolto e annodato"""
    bm = box(c, size, min(size) * 0.3, 2)
    chew(bm, rng, amp=min(size) * 0.12, dents=3, dent_r=(min(size) * 0.4, min(size) * 0.8), dent_d=(min(size) * 0.1, min(size) * 0.2), maxlen=min(size) * 0.5)
    B.add(bm, mat)


def tape(B, z, y, r, w, mat='rubber', x=0.0, sy=1.0):
    """giro di nastro isolante"""
    B.add(translate(ring(z, r + 0.0015, 0.0, w, 18, 0.0, sy), (x, y, 0)), mat)


def plank(B, pts, x0, x1, rng, mat='wood_dark', nails=(), chew_amp=0.0008):
    """asse di legno sbozzata a colpi d'ascia, inchiodata"""
    bm = profile(jag(pts, rng, 0.02, 0.0018), x0, x1, 0.002, 1, 40)
    chew(bm, rng, amp=chew_amp, dents=4, dent_r=(0.01, 0.02), dent_d=(0.001, 0.0025), maxlen=0.02)
    B.add(bm, mat)
    for (y, z) in nails:
        for x in (x0, x1):
            B.add(cyl((x + (0.001 if x > 0 else -0.001), y, z), 0.0026, 0.002, 'x', 8), 'steel')


def tooth(B, c, size, axis, mat='bone'):
    """dente di bestia (trofeo o rinforzo)"""
    B.add(wedge(c, (size * 0.5, size * 0.4), tuple(np.array(c) + np.array(axis) * size), axis), mat)


# ==================================================================================================== pezzi delle armi da fuoco
def receiver_box(B, z0, z1, y0, y1, w, rng, mat='scrap', bites_n=1):
    """castello: tubo quadro saldato da lamiere sovrapposte, finestra d'espulsione tagliata a fiamma"""
    top = jag_plate([(z0, y1), (z1, y1), (z1, y0), (z0, y0)], -w / 2, w / 2, rng, 0.02, 0.0012, 0.0018)
    top = boolean_bm(top, [box((w / 2, (y0 + y1) / 2 + 0.004, (z0 + z1) / 2 - 0.01), (0.02, (y1 - y0) * 0.38, (z1 - z0) * 0.32), 0.002)])
    chew(top, rng, amp=0.0012, dents=8, dent_r=(0.01, 0.022), dent_d=(0.0025, 0.005))
    B.add(top, mat)
    # coperchio: lamiera piu' larga del castello, morsicata sul bordo, saldata a punti
    cz0, cz1 = z0 + (z1 - z0) * rng.uniform(0.05, 0.15), z1 - (z1 - z0) * rng.uniform(0.0, 0.1)
    cv = jag_plate([(cz0, y1 + 0.005), (cz1, y1 + 0.004), (cz1 + 0.01, y1), (cz0 - 0.012, y1 + 0.001)], -w / 2 - 0.006, w / 2 + 0.006, rng, 0.012, 0.002, 0.001)
    cv = bites(cv, rng, [(z, y1 + 0.003, 0.0, 1.0) for z in np.linspace(cz0 + 0.02, cz1 - 0.02, 6)], 2, w + 0.04, (0.016, 0.024), 0)
    chew(cv, rng, amp=0.0008, dents=4, dent_r=(0.008, 0.014), dent_d=(0.0015, 0.003))
    B.add(cv, 'scrap_red' if rng.uniform() < 0.5 else mat)
    for s in (1, -1):
        for z in np.linspace(cz0 + 0.01, cz1 - 0.01, 4):
            weld(B, [(s * (w / 2 + 0.003), y1 + 0.001, z - 0.006), (s * (w / 2 + 0.003), y1 + 0.001, z + 0.006)], 0.0028, rng)
    # lamiere di rinforzo sovrapposte e storte sui fianchi, saldate
    for s in (1, -1):
        zz0 = z0 + rng.uniform(0.01, 0.04); zz1 = z1 - rng.uniform(0.01, 0.05)
        pl = jag_plate([(zz0, y1 - 0.004), (zz1, y1 - 0.008), (zz1, y0 + 0.006), (zz0, y0 + 0.003)], -0.0015, 0.0015, rng, 0.012, 0.0022)
        if bites_n and s == 1:
            edge = [(zz0 + (zz1 - zz0) * u, y1 - 0.006, 0.0, 1.0) for u in np.linspace(0.2, 0.8, 6)]
            pl = bites(pl, rng, edge, bites_n, 0.03, (0.012, 0.02), 5)
        transform(pl, Matrix.Translation((s * (w / 2 + 0.0015), 0, 0)) @ Matrix.Rotation(rng.uniform(-0.03, 0.03), 4, 'X'))
        B.add(pl, mat)
        weld(B, [(s * (w / 2 + 0.003), y0 + 0.004, zz0), (s * (w / 2 + 0.003), y0 + 0.006, zz1)], 0.003, rng)
        weld(B, [(s * (w / 2 + 0.003), y1 - 0.004, zz0), (s * (w / 2 + 0.003), y0 + 0.004, zz0)], 0.003, rng)
    return top


def pipe_barrel(B, zm, zr, rb, rng, shroud=True, mat='steel'):
    """canna di tubo: camicia di lattina forata e fascette stringitubo, bocca con un dado saldato"""
    pipe(B, zm, zr, rb, B.bore, mat, 0.0035, rng, 2)
    if shroud:
        zs0, zs1 = zm + (zr - zm) * 0.25, zr - 0.02
        sh = lathe([(z, rb * 2.0) for z in np.linspace(zs0, zs1, int((zs1 - zs0) / 0.025) + 2)], 'z', 16)
        chew(sh, rng, amp=0.0006, dents=5, dent_r=(0.01, 0.02), dent_d=(0.0015, 0.003), maxlen=None)
        sh = boolean_bm(sh, [cyl((0, 0, (zs0 + zs1) / 2), rb * 1.75, zs1 - zs0 + 0.02, 'z', 16)] +
                        [transform(cyl((0, 0, 0), rb * 0.5, rb * 6, 'x', 6), Matrix.Translation((0, 0, z)) @ Matrix.Rotation(a, 4, 'Z'))
                         for z in np.linspace(zs0 + 0.03, zs1 - 0.03, int((zs1 - zs0) / 0.04)) for a in (0.0,)])
        translate(sh, (0, B.bore, 0))
        B.add(sh, 'scrap')
        for z in (zs0 + 0.006, zs1 - 0.008):
            hose_clamp(B, z, rb * 2.0 + 0.001, 1.0)
    # bocca: dado grosso saldato in punta
    B.add(nut((0, B.bore, zm - 0.006), rb * 1.6, 0.016, 'z'), 'steel')
    weld(B, [(rb * 1.4 * math.cos(a), B.bore + rb * 1.4 * math.sin(a), zm + 0.003) for a in np.linspace(0, 2 * math.pi, 14)], 0.0018, rng)
    return zm - 0.014


def scrap_grip(B, zg, top, h, rng, mat='wood_dark', rake=0.28, w=0.034):
    """impugnatura a pistola: pezzo d'asse sbozzato, fasciato di stracci e nastro"""
    dz = rake * h
    pts = [(zg - 0.022 - dz * 0.3, top + 0.004), (zg + 0.028 - dz * 0.3, top + 0.004), (zg + 0.032 + dz * 0.6, top - h), (zg - 0.018 + dz * 0.6, top - h - 0.006)]
    plank(B, pts, -w / 2, w / 2, rng, mat)
    for k in range(3):
        t = 0.28 + k * 0.2
        z = zg + 0.005 - dz * 0.3 + dz * 0.9 * t; y = top - h * t
        bm = box((0, 0, 0), (w + 0.004, rng.uniform(0.008, 0.014), 0.056), 0.003)
        transform(bm, Matrix.Translation((0, y, z)) @ Matrix.Rotation(-rake + rng.uniform(-0.15, 0.15), 4, 'X'))
        B.add(bm, 'cloth' if k != 1 else 'rubber')


def scrap_mag(B, z, top, L, rng, mat='scrap', t=0.03, w=0.024, curve=0.06):
    """caricatore di lamiera piegata e saldata, col fondello di un pezzo di piastra"""
    n = 5; front, back = [], []
    for i in range(n + 1):
        u = i / n; dz = curve * L * u * u; y = top - L * u
        front.append((z - t / 2 - dz, y)); back.append((z + t / 2 - dz, y))
    m = profile(jag(front + back[::-1], rng, 0.02, 0.0008), -w / 2, w / 2, 0.0015, 1, 40)
    chew(m, rng, amp=0.0006, dents=3, dent_r=(0.008, 0.014), dent_d=(0.001, 0.0022))
    B.add(m, mat)
    dz = curve * L
    B.add(box((0, top - L - 0.004, z - dz), (w + 0.006, 0.008, t + 0.01), 0.002), 'steel')
    weld(B, [(w / 2 + 0.001, top - L * 0.35, z - t / 2 - curve * L * 0.12), (w / 2 + 0.001, top - L * 0.35, z + t / 2 - curve * L * 0.12)], 0.0018, rng)


def bent_stock(B, zr, zb, y_top, y_bot, rng, mat='scrap'):
    """calcio: tubo piegato sopra, lamiera rimasticata come corpo (con buchi di denti), piastra del calciolo saldata"""
    top = [(0, y_top - 0.004, zr), (0, y_top - 0.01, zb - 0.03), (0, y_top - 0.02, zb - 0.004)]
    B.add(tube(smooth_path(top, 6), 0.0095, segs=12), mat)
    body = [(zr + 0.01, y_top - 0.012), (zb - 0.012, y_top - 0.02), (zb - 0.012, y_bot + 0.006), (zr + 0.09, y_bot + 0.035), (zr + 0.02, y_top - 0.07)]
    pl = jag_plate(body, -0.003, 0.003, rng, 0.014, 0.003)
    holes = [cyl((0, y, z), rng.uniform(0.008, 0.014), 0.03, 'x', 12) for y, z in
             (((y_top + y_bot) / 2 + 0.01, zr + 0.13), ((y_top + y_bot) / 2 - 0.02, zr + 0.2))]
    edge = [(zr + 0.04 + (zb - zr - 0.06) * u, y_bot + 0.02 + 0.03 * (1 - u), -0.3, -1.0) for u in np.linspace(0.1, 0.9, 6)]
    pl = boolean_bm(pl, holes)
    pl = bites(pl, rng, edge, 2, 0.03, (0.014, 0.02), 5)
    chew(pl, rng, amp=0.0012, dents=5, dent_r=(0.01, 0.02), dent_d=(0.0015, 0.0035), maxlen=0.02)
    B.add(pl, mat)
    bp = jag_plate([(zb - 0.012, y_top + 0.006), (zb + 0.012, y_top + 0.002), (zb + 0.012, y_bot - 0.006), (zb - 0.012, y_bot)], -0.024, 0.024, rng, 0.014, 0.0025, 0.002)
    chew(bp, rng, amp=0.0008, dents=2, maxlen=0.02)
    B.add(bp, 'scrap_red')
    for s_ in (1, -1):
        weld(B, [(s_ * 0.004, y_top - 0.014, zb - 0.014), (s_ * 0.004, y_bot + 0.004, zb - 0.014)], 0.0032, rng)
        weld(B, [(s_ * 0.004, y_top - 0.012, zr + 0.012), (s_ * 0.004, y_top - 0.065, zr + 0.022)], 0.003, rng)


# ==================================================================================================== fucili
def crude_rifle(B, lay, st, rng, variant='gunner'):
    """Fucile Rozzo (Gunner): automatico di tubi e lamiere. Castello di tubo quadro con lamiere saldate sopra i
    morsi, canna di tubo d'acqua con la camicia di una latta forata, dado per bocca; caricatore di lamiera piegata;
    impugnatura d'asse fasciata; calcio di tubo piegato e lamiera rimasticata; astina d'asse fissata col filo."""
    B.bore = bore = float(lay.bore)
    gz, gy = float(lay.gR[2]), float(lay.gR[1])
    zm = -0.62
    zr0, zr1 = -0.13, gz - 0.015                     # castello
    ytop, ybot = bore + 0.034, bore - 0.05
    receiver_box(B, zr0, zr1, ybot, ytop, 0.052, rng)
    zmz = pipe_barrel(B, zm, zr0 + 0.01, 0.0135, rng)
    # leva d'armamento: bullone piegato che esce a destra da una feritoia
    B.add(box((0.0275, bore + 0.008, zr0 + 0.12), (0.004, 0.012, 0.09), 0.001), 'blued')
    B.add(tube([(0.027, bore + 0.01, zr0 + 0.09), (0.045, bore + 0.012, zr0 + 0.09), (0.053, bore + 0.004, zr0 + 0.096)], 0.005, segs=8), 'bare')
    B.add(nut((0.055, bore, zr0 + 0.098), 0.009, 0.008, 'x'), 'steel')
    # mirini: lamiera con la tacca saldata dietro, chiodo piegato davanti
    rs = jag_plate([(zr1 - 0.045, ytop + 0.004), (zr1 - 0.02, ytop + 0.004), (zr1 - 0.02, ytop + 0.03), (zr1 - 0.045, ytop + 0.026)], -0.01, 0.01, rng, 0.006, 0.0008)
    rs = boolean_bm(rs, [box((0, ytop + 0.03, zr1 - 0.032), (0.006, 0.014, 0.04))])
    B.add(rs, 'scrap')
    weld(B, [(-0.01, ytop + 0.006, zr1 - 0.045), (-0.01, ytop + 0.006, zr1 - 0.02)], 0.0022, rng)
    B.add(tube([(0, bore + 0.02, zm + 0.02), (0, bore + 0.038, zm + 0.024), (0.003, bore + 0.043, zm + 0.032)], 0.002, segs=6), 'bare')
    # caricatore di lamiera piegata davanti all'impugnatura
    scrap_mag(B, zr0 + 0.085, ybot, 0.18, rng, 'scrap', 0.036, 0.026, 0.09)
    # impugnatura e ponticello di tondino
    scrap_grip(B, gz, ybot, 0.11, rng)
    tg = [(0, ybot - 0.001, gz - 0.078), (0, ybot - 0.032, gz - 0.072), (0, ybot - 0.038, gz - 0.042), (0, ybot - 0.032, gz - 0.018), (0, ybot - 0.001, gz - 0.014)]
    rebar(B, tg, 0.003, 'scrap', ribs=False)
    B.add(transform(box((0, 0, 0), (0.006, 0.026, 0.008), 0.001), Matrix.Translation((0, ybot - 0.013, gz - 0.045)) @ Matrix.Rotation(math.radians(16), 4, 'X')), 'bare')
    # astina: asse sotto la camicia stretta col filo, impugnata dalla sinistra
    af0, af1 = float(lay.gL[2]) - 0.09, zr0 - 0.004
    plank(B, [(af0, bore - 0.016), (af1, bore - 0.016), (af1, bore - 0.058), (af0 + 0.02, bore - 0.052)], -0.019, 0.019, rng, 'wood_dark',
          [(bore - 0.034, af0 + 0.03), (bore - 0.034, af1 - 0.03)])
    for z in (af0 + 0.014, af1 - 0.014):
        wrap(B, (0, bore - 0.014, z), 0.034, 0.012, 5, 0.0017, 'z', 'steel')
    # calcio di tubo piegato e lamiera rimasticata
    zb = gz + 0.33
    bent_stock(B, zr1 - 0.01, zb, bore + 0.02, bore - 0.125, rng)
    wrap(B, (0, bore + 0.01, zb - 0.1), 0.0095, 0.05, 10, 0.0016, 'z', 'steel')
    rag(B, (0, bore - 0.03, zr1 + 0.06), (0.034, 0.05, 0.034), rng)
    # cinghia di corda dalla canna al calcio
    rope = [(-0.03, bore - 0.012, zm + 0.16), (-0.034, bore - 0.08, -0.25), (-0.034, bore - 0.13, gz - 0.05), (-0.03, bore - 0.12, zb - 0.06), (-0.022, bore - 0.09, zb - 0.02)]
    B.add(tube(smooth_path(rope, 6), 0.0034, segs=6), 'cloth')
    B.grip_r = (0.0, gy, gz)
    B.grip_l = (0.0, float(lay.gL[1]), float(lay.gL[2]))
    B.muzzle = (0.0, bore, zmz)


def _common_gun(B, lay):
    B.bore = float(lay.bore)
    return B.bore, float(lay.gR[2]), float(lay.gR[1])


def old_rifle(B, lay, st, rng):
    """Fucile del Vecchio (Zhelvar): il fucile di un vecchio tiratore, rifatto mille volte. Canna lunga di tubo
    ottagonale stretta da fasce di filo, castello di tubo tondo con l'otturatore a leva, cannocchiale di tubo
    legato con le fascette, calcio d'asse grossa sbozzata con i denti delle prede inchiodati, caricatore corto."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.7
    zr0, zr1 = -0.1, gz - 0.02
    # canna lunga ottagonale
    bm = lathe([(z, 0.014) for z in np.linspace(zm, zr0 + 0.01, 12)], 'z', 8)
    chew(bm, rng, amp=0.0003, dents=3, dent_r=(0.01, 0.02), dent_d=(0.001, 0.002), maxlen=None)
    bm = boolean_bm(bm, [cyl((0, 0, zm), 0.006, 0.05, 'z', 10)])
    B.add(translate(bm, (0, bore, 0)), 'chewed')
    for z in np.linspace(zm + 0.08, zr0 - 0.06, 4): wrap(B, (0, bore, z), 0.014, 0.012, 5, 0.0016, 'z', 'steel')
    B.add(translate(ring(zm + 0.008, 0.019, 0.006, 0.02, 8), (0, bore, 0)), 'scrap')
    # castello tondo (tubo grosso) con la finestra e l'otturatore a leva sotto
    rec = lathe([(z, 0.024) for z in np.linspace(zr0, zr1, 6)], 'z', 18)
    chew(rec, rng, amp=0.0005, dents=4, dent_r=(0.008, 0.016), dent_d=(0.0012, 0.0025), maxlen=None)
    rec = boolean_bm(rec, [box((0.02, 0.008, (zr0 + zr1) / 2), (0.02, 0.018, 0.09), 0.002)])
    B.add(translate(rec, (0, bore, 0)), 'scrap')
    for z in (zr0, zr1): weld(B, [(0.025 * math.cos(a), bore + 0.025 * math.sin(a), z) for a in np.linspace(0, 2 * math.pi, 12)], 0.0026, rng)
    lever = [(0, bore - 0.025, zr1 - 0.02), (0, bore - 0.06, zr1 - 0.012), (0, bore - 0.075, zr1 + 0.03), (0, bore - 0.062, zr1 + 0.07), (0, bore - 0.03, zr1 + 0.06)]
    rebar(B, lever, 0.004, 'bare', ribs=False)
    # cannocchiale di tubo legato con le fascette, lenti di vetro di bottiglia
    sz0, sz1, sy = zr0 - 0.02, zr1 - 0.01, bore + 0.055
    pipe(B, sz0, sz1, 0.012, sy, 'scrap', 0.002, rng, 2)
    for z in (sz0 + 0.004, sz1 - 0.004): B.add(cyl((0, sy, z), 0.0105, 0.003, 'z', 14), 'glass')
    for z in (sz0 + 0.04, sz1 - 0.04):
        B.add(box((0, bore + 0.037, z), (0.008, 0.024, 0.012), 0.001), 'steel')
        hose_clamp(B, z, 0.012, 1.0, sy)
    # caricatore corto, ponticello, grilletto
    scrap_mag(B, zr0 + 0.07, bore - 0.024, 0.08, rng, 'scrap', 0.03, 0.022, 0.0)
    # calcio d'asse grossa con l'impugnatura ricavata, denti inchiodati
    zb = gz + 0.3
    stock = [(zr1 - 0.01, bore + 0.02), (zb, bore + 0.01), (zb + 0.01, bore - 0.12), (zb - 0.02, bore - 0.13), (gz + 0.07, bore - 0.06),
             (gz + 0.03, bore - 0.13), (gz - 0.02, bore - 0.13), (gz - 0.01, bore - 0.05), (zr1 - 0.02, bore - 0.026)]
    plank(B, stock, -0.02, 0.02, rng, 'wood', [(bore - 0.02, zb - 0.06), (bore - 0.08, zb - 0.04)], 0.0012)
    for k in range(5):
        tooth(B, (0.021, bore - 0.035 - k * 0.012, zb - 0.1 + k * 0.01), 0.022, (1, -0.3, 0.2), 'bone')
    B.add(tube([(0.021, bore - 0.03, zb - 0.105), (0.021, bore - 0.09, zb - 0.055)], 0.0012, segs=6), 'leather')
    tg = [(0, bore - 0.028, gz - 0.085), (0, bore - 0.055, gz - 0.08), (0, bore - 0.06, gz - 0.05), (0, bore - 0.05, gz - 0.03)]
    rebar(B, tg, 0.0026, 'scrap', ribs=False)
    B.add(box((0, bore - 0.04, gz - 0.058), (0.005, 0.022, 0.007), 0.001), 'bare')
    B.add(box((0, bore - 0.06, zb + 0.008), (0.042, 0.14, 0.014), 0.004), 'rubber')
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(lay.gL[1]), float(lay.gL[2])); B.muzzle = (0.0, bore, zm - 0.012)


def burst_rifle(B, lay, st, rng):
    """Fucile a Raffica Pesante (Raider): canne gemelle di tubo una sopra l'altra, castello enorme di piastre,
    tamburo da una latta di vernice, maniglia di tondino, lama di sega circolare sotto le canne (adatto alla
    mischia), calciolo corto di piastra."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.66
    zr0, zr1 = -0.18, gz + 0.02
    ytop, ybot = bore + 0.05, bore - 0.07
    receiver_box(B, zr0, zr1, ybot, ytop, 0.075, rng, 'scrap', 2)
    for dy in (0.0, -0.034):
        B.bore = bore + dy
        pipe_barrel(B, zm + (0.0 if dy == 0 else 0.05), zr0 + 0.01, 0.0135, rng, shroud=False)
    B.bore = bore
    for z in (zm + 0.1, -0.35, zr0 - 0.03):           # fascette che tengono insieme le canne
        jp = jag_plate([(z - 0.012, bore + 0.018), (z + 0.012, bore + 0.018), (z + 0.012, bore - 0.052), (z - 0.012, bore - 0.052)], -0.018, 0.018, rng, 0.01, 0.0015)
        jp = boolean_bm(jp, [cyl((0, bore, z), 0.014, 0.05, 'z', 14), cyl((0, bore - 0.034, z), 0.014, 0.05, 'z', 14)])
        B.add(jp, 'chewed')
    # tamburo da latta di vernice sotto il castello
    dc = (0, ybot - 0.075, zr0 + 0.11)
    dr = cyl(dc, 0.075, 0.07, 'x', 24, 0.004)
    chew(dr, rng, amp=0.0012, dents=6, dent_r=(0.02, 0.035), dent_d=(0.002, 0.005), maxlen=0.03)
    B.add(dr, 'scrap_red')
    B.add(box((0, ybot - 0.008, zr0 + 0.11), (0.04, 0.03, 0.05), 0.003), 'scrap')
    B.add(cyl((0.037, dc[1], dc[2]), 0.012, 0.01, 'x', 12), 'steel')
    # maniglia di tondino sul castello
    rebar(B, [(0, ytop, zr0 + 0.05), (0, ytop + 0.06, zr0 + 0.08), (0, ytop + 0.065, zr1 - 0.1), (0, ytop, zr1 - 0.06)], 0.007)
    # lama di sega circolare sotto le canne
    sc = (0, bore - 0.075, zm + 0.12)
    saw = cyl(sc, 0.07, 0.004, 'x', 24)
    saw = boolean_bm(saw, [transform(box((0, 0, 0), (0.02, 0.02, 0.03)), Matrix.Translation(sc) @ Matrix.Rotation(a, 4, 'X') @ Matrix.Translation((0, 0.075, 0)) @ Matrix.Rotation(0.6, 4, 'X')) for a in np.linspace(0, 2 * math.pi, 18, endpoint=False)]
                       + [box((0, sc[1] + 0.05, sc[2] + 0.03), (0.02, 0.06, 0.08))])
    B.add(saw, 'chewed')
    bolt(B, sc, 0.009, 0.02, 'x')
    weld(B, [(0.004, bore - 0.03, zm + 0.12), (0.004, bore - 0.055, zm + 0.16)], 0.003, rng)
    # impugnatura, ponticello, calciolo di piastra
    scrap_grip(B, gz, ybot, 0.12, rng, 'wood_dark', 0.25, 0.04)
    rebar(B, [(0, ybot - 0.001, gz - 0.085), (0, ybot - 0.035, gz - 0.08), (0, ybot - 0.04, gz - 0.045), (0, ybot - 0.001, gz - 0.02)], 0.0034, 'scrap', ribs=False)
    zb = float(lay.hi[2])
    rebar(B, [(0.02, bore + 0.02, zr1), (0.02, bore + 0.01, zb - 0.02)], 0.009)
    rebar(B, [(-0.02, bore + 0.02, zr1), (-0.02, bore + 0.01, zb - 0.02)], 0.009)
    bp = jag_plate([(zb - 0.02, bore + 0.05), (zb, bore + 0.045), (zb, bore - 0.1), (zb - 0.02, bore - 0.09)], -0.035, 0.035, rng, 0.014, 0.003, 0.002)
    chew(bp, rng, amp=0.0008, dents=3, maxlen=0.02)
    B.add(bp, 'scrap')
    B.grip_r = (0.0, gy, gz); B.muzzle = (0.0, bore, zm - 0.014)


def heavy_gun(B, lay, st, rng, shield=False):
    """Mitragliatore pesante: castello lungo di piastre, canna grossa con il radiatore di rondelle infilate,
    cassetta di munizioni da una latta saldata con il nastro, bipiede di tondino, calcio di piastra.
    shield (Tusker): scudo di lamiera morsicata davanti al castello e tamburo sotto invece della cassetta."""
    bore, gz, gy = _common_gun(B, lay)
    zm = -0.82
    zr0, zr1 = -0.22, gz + 0.01
    ytop, ybot = bore + 0.045, bore - 0.055
    receiver_box(B, zr0, zr1, ybot, ytop, 0.064, rng, 'scrap', 2)
    zmz = pipe_barrel(B, zm, zr0 + 0.01, 0.019, rng, shroud=False)
    # radiatore: rondelle e dadi infilati sulla canna, di misure diverse
    for z in np.linspace(zr0 - 0.3, zr0 - 0.03, 13):
        r = rng.uniform(0.032, 0.042)
        B.add(translate(ring(z, r, 0.019, 0.005, 14), (0, bore, 0)), 'chewed' if rng.uniform() < 0.5 else 'steel')
    B.add(translate(ring(zm + 0.03, 0.024, 0.0, 0.03, 10), (0, bore, 0)), 'scrap')   # manicotto della bocca
    # coperchio d'alimentazione con la leva
    cv = jag_plate([(zr0 + 0.04, ytop + 0.01), (zr0 + 0.16, ytop + 0.01), (zr0 + 0.16, ytop), (zr0 + 0.04, ytop)], -0.036, 0.036, rng, 0.012, 0.0015)
    B.add(cv, 'scrap_red')
    B.add(tube([(0.036, ytop + 0.005, zr0 + 0.15), (0.05, ytop + 0.02, zr0 + 0.17)], 0.004, segs=8), 'bare')
    if not shield:
        # cassetta: latta saldata a sinistra, nastro che entra nel castello
        bx = box((-0.07, bore - 0.04, zr0 + 0.1), (0.07, 0.11, 0.15), 0.004)
        chew(bx, rng, amp=0.001, dents=5, dent_r=(0.015, 0.03), dent_d=(0.002, 0.004), maxlen=0.025)
        B.add(bx, 'scrap')
        rebar(B, [(-0.07, bore + 0.015, zr0 + 0.05), (-0.07, bore + 0.035, zr0 + 0.1), (-0.07, bore + 0.015, zr0 + 0.15)], 0.003, 'steel', ribs=False)
        cart_belt(B, (-0.06, bore + 0.01, zr0 + 0.08), (-0.032, bore + 0.03, zr0 + 0.1), 1.0, 4)
    else:
        shp = [(-0.14, bore + 0.15), (0.13, bore + 0.13), (0.14, bore - 0.1), (0.02, bore - 0.13), (-0.12, bore - 0.11)]
        pl = profile(jag([(x, y) for x, y in shp], rng, 0.02, 0.004), -0.003, 0.003, 0.001, 1, 40)   # sagoma in (x, y): poi ruotata
        transform(pl, Matrix.Rotation(math.pi / 2, 4, 'Y'))   # ora la lastra sta nel piano xy
        translate(pl, (0, 0, zr0 - 0.05))
        pl = boolean_bm(pl, [cyl((0, bore, zr0 - 0.05), 0.02, 0.05, 'z', 14), box((0.03, bore + 0.03, zr0 - 0.05), (0.04, 0.012, 0.05))])
        chew(pl, rng, amp=0.0015, dents=7, dent_r=(0.02, 0.04), dent_d=(0.002, 0.005), maxlen=0.025)
        B.add(pl, 'scrap_red')
        weld(B, [(0.025 * math.cos(a), bore + 0.025 * math.sin(a), zr0 - 0.046) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)
        dc = (0, ybot - 0.07, zr0 + 0.12)
        dr = cyl(dc, 0.07, 0.08, 'x', 24, 0.004)
        chew(dr, rng, amp=0.0012, dents=6, dent_r=(0.02, 0.035), dent_d=(0.002, 0.005), maxlen=0.03)
        B.add(dr, 'scrap')
        B.add(box((0, ybot - 0.006, zr0 + 0.12), (0.04, 0.02, 0.05), 0.003), 'scrap')
    # bipiede di tondino ripiegato
    for s in (1, -1):
        rebar(B, [(s * 0.012, bore - 0.02, zm + 0.16), (s * 0.03, bore - 0.04, zm + 0.08), (s * 0.034, bore - 0.05, zm - 0.02)], 0.005)
    B.add(box((0, bore - 0.02, zm + 0.16), (0.04, 0.014, 0.02), 0.002), 'scrap')
    # impugnatura, ponticello, calcio di piastra e tubo
    scrap_grip(B, gz, ybot, 0.115, rng, 'wood_dark', 0.25, 0.038)
    rebar(B, [(0, ybot - 0.001, gz - 0.085), (0, ybot - 0.035, gz - 0.08), (0, ybot - 0.04, gz - 0.045), (0, ybot - 0.001, gz - 0.02)], 0.0032, 'scrap', ribs=False)
    bent_stock(B, zr1 - 0.01, gz + 0.36, bore + 0.03, bore - 0.12, rng)
    # impugnatura anteriore: tubo verticale saldato sotto la canna
    gl = lay.gL
    pipe(B, 0, 0.1, 0.014, 0, 'scrap', 0.002, None, 0)
    B.parts[-1] = (transform(B.parts[-1][0], Matrix.Translation((0, float(gl[1]) + 0.04, float(gl[2]))) @ Matrix.Rotation(math.pi / 2, 4, 'X')), 'scrap', False)
    rag(B, (0, float(gl[1]), float(gl[2])), (0.034, 0.06, 0.034), rng)
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(gl[1]), float(gl[2])); B.muzzle = (0.0, bore, zmz)


def jar_rifle(B, lay, st, rng, kind='beam'):
    """Armi a energia dei Vrepigh: barattoli di vetro accesi legati sul castello, batteria di camion sotto,
    cavi, bobine di filo di rame avvolto a mano. beam: tubo con le bobine e un imbuto in punta; discharge:
    forca di tondino con gli isolatori di ceramica e il condensatore in una latta."""
    bore, gz, gy = _common_gun(B, lay)
    col = lay.emissive_color()
    B.glow_color = tuple(min(1.0, c * 1.4) for c in col) if col else ((1.0, 0.35, 0.15) if kind == 'beam' else (0.35, 0.7, 1.0))
    zm = -0.6 if kind == 'beam' else -0.52
    zr0, zr1 = -0.16, gz + 0.02
    ytop, ybot = bore + 0.045, bore - 0.06
    receiver_box(B, zr0, zr1, ybot, ytop, 0.07, rng, 'scrap', 1)
    # batteria di camion sotto il castello, coi morsetti
    bat = box((0, ybot - 0.05, zr0 + 0.12), (0.09, 0.09, 0.14), 0.006)
    chew(bat, rng, amp=0.0008, dents=4, dent_r=(0.015, 0.03), dent_d=(0.002, 0.004), maxlen=0.025)
    B.add(bat, 'rubber')
    for x in (-0.025, 0.025): B.add(cyl((x, ybot - 0.002, zr0 + 0.07), 0.007, 0.014, 'y', 10), 'brass')
    # barattoli accesi sopra il castello, nelle gabbie di filo
    for k, z in enumerate((zr0 + 0.05, zr0 + 0.13, zr0 + 0.21)):
        c = (0, ytop + 0.032, z)
        B.add(cyl(c, 0.022, 0.05, 'y', 16), 'glow')
        B.add(cyl((0, ytop + 0.06, z), 0.025, 0.008, 'y', 16), 'steel')
        for a in np.linspace(0, 2 * math.pi, 4, endpoint=False):
            B.add(tube([(0.024 * math.cos(a), ytop + 0.006, z + 0.024 * math.sin(a)), (0.024 * math.cos(a), ytop + 0.062, z + 0.024 * math.sin(a))], 0.0014, segs=5), 'steel')
        B.add(tube(smooth_path([(0.01, ytop + 0.064, z), (0.04, ytop + 0.08, z + 0.03), (0.045, ybot - 0.02, zr0 + 0.07)], 5), 0.003, segs=6), 'rubber')
    if kind == 'beam':
        pipe(B, zm + 0.06, zr0 + 0.01, 0.02, bore, 'scrap', 0.004, rng, 3)
        for z0 in np.linspace(zm + 0.1, zr0 - 0.1, 3):
            B.add(helix((0, bore, z0 + 0.04), 0.024, 0.006, 0.08, 0.0022, 'z'), 'copper')
            B.add(translate(ring(z0 - 0.002, 0.03, 0.02, 0.008, 14), (0, bore, 0)), 'ceramic')
        fun = lathe([(zm, 0.045), (zm + 0.02, 0.04), (zm + 0.07, 0.022)], 'z', 20)
        chew(fun, rng, amp=0.0012, dents=4, dent_r=(0.012, 0.02), dent_d=(0.002, 0.004), maxlen=0.02)
        fun = boolean_bm(fun, [lathe([(zm - 0.01, 0.041), (zm + 0.02, 0.036), (zm + 0.075, 0.016)], 'z', 20)])
        B.add(translate(fun, (0, bore, 0)), 'chewed')
        B.add(cyl((0, bore, zm + 0.065), 0.012, 0.01, 'z', 14), 'glow')
        muzzle = (0.0, bore, zm)
    else:
        for s in (1, -1):    # forca: due tondini con gli isolatori
            rebar(B, [(s * 0.012, bore, zr0), (s * 0.03, bore, zr0 - 0.15), (s * 0.03, bore, zm + 0.03), (s * 0.018, bore, zm)], 0.0065)
            for z in np.linspace(zm + 0.08, zr0 - 0.08, 4):
                B.add(lathe([(z - 0.012, 0.009), (z - 0.006, 0.013), (z, 0.009), (z + 0.006, 0.013), (z + 0.012, 0.009)], 'z', 12, (s * 0.03, bore, 0)), 'ceramic')
        can = cyl((0, bore - 0.045, zr0 - 0.08), 0.03, 0.12, 'z', 18, 0.003)
        chew(can, rng, amp=0.0008, dents=4, dent_r=(0.012, 0.02), dent_d=(0.002, 0.003), maxlen=0.025)
        B.add(can, 'scrap_red')
        B.add(cyl((0, bore - 0.045, zr0 - 0.145), 0.016, 0.012, 'z', 14), 'glow')
        B.add(helix((0, bore, zr0 - 0.08), 0.012, 0.005, 0.1, 0.002, 'z'), 'copper')
        B.add(cyl((0, bore, zm + 0.004), 0.007, 0.012, 'z', 10), 'glow')
        muzzle = (0.0, bore, zm)
    scrap_grip(B, gz, ybot, 0.12, rng, 'wood_dark', 0.25, 0.04)
    rebar(B, [(0, ybot - 0.001, gz - 0.085), (0, ybot - 0.035, gz - 0.08), (0, ybot - 0.04, gz - 0.045), (0, ybot - 0.001, gz - 0.02)], 0.0034, 'scrap', ribs=False)
    zb = float(lay.hi[2])
    bent_stock(B, zr1 - 0.01, zb, bore + 0.03, bore - 0.13, rng)
    B.grip_r = (0.0, gy, gz); B.muzzle = muzzle


def rocket_tube(B, lay, st, rng):
    """Lanciarazzi: tubo di scarico ammaccato con il razzo che spunta davanti (testata di latta coi chiodi),
    imbuto di lamiera dietro, mirino a telaio di tondino, piastra paravampa, impugnature d'asse."""
    bore, gz, gy = _common_gun(B, lay)
    zf, zr = -0.62, float(lay.hi[2])
    R = 0.048
    tb = lathe([(z, R) for z in np.linspace(zf, zr - 0.08, 22)], 'z', 22)
    chew(tb, rng, amp=0.0012, dents=9, dent_r=(0.02, 0.04), dent_d=(0.002, 0.006), maxlen=None)
    tb = boolean_bm(tb, [cyl((0, 0, (zf + zr) / 2), R - 0.004, zr - zf + 0.1, 'z', 22)])
    B.add(translate(tb, (0, bore, 0)), 'scrap')
    fun = lathe([(zr - 0.1, R + 0.002), (zr - 0.06, R + 0.006), (zr, R + 0.03)], 'z', 22)
    fun = boolean_bm(fun, [lathe([(zr - 0.11, R - 0.002), (zr - 0.06, R + 0.002), (zr + 0.01, R + 0.027)], 'z', 22)])
    chew(fun, rng, amp=0.001, dents=4, dent_r=(0.015, 0.025), dent_d=(0.002, 0.004), maxlen=0.025)
    B.add(translate(fun, (0, bore, 0)), 'chewed')
    for z in (zf + 0.05, (zf + zr) / 2, zr - 0.14):
        hose_clamp(B, z, R + 0.001, 1.6)
    # razzo che spunta: testata di latta coi chiodi saldati
    B.add(lathe([(zf - 0.13, 0.0), (zf - 0.11, 0.022), (zf - 0.05, 0.04), (zf + 0.01, 0.042)], 'z', 18, (0, bore, 0)), 'scrap_red')
    for a in np.linspace(0, 2 * math.pi, 7, endpoint=False):
        p = np.array([0, bore, zf - 0.07]) + np.array([math.cos(a), math.sin(a), 0]) * 0.036
        B.add(tube([tuple(p), tuple(p + np.array([math.cos(a), math.sin(a), -0.5]) * 0.03)], 0.0018, segs=5), 'bare')
    # piastra paravampa e mirino a telaio
    pv = jag_plate([(zr - 0.25, bore + R), (zr - 0.2, bore + R), (zr - 0.2, bore + R + 0.07), (zr - 0.25, bore + R + 0.08)], -0.004, 0.004, rng, 0.012, 0.003)
    transform(pv, Matrix.Translation((-0.05, 0, 0)) @ Matrix.Rotation(0.4, 4, 'Y'))
    B.add(pv, 'scrap')
    rebar(B, [(0.03, bore + R, -0.1), (0.05, bore + R + 0.05, -0.1), (0.05, bore + R + 0.05, -0.04), (0.03, bore + R, -0.04)], 0.0035)
    # impugnature d'asse e grilletto di lamiera
    for (z, y) in ((gz, gy), (float(lay.gL[2]), float(lay.gL[1]))):
        plank(B, [(z - 0.022, bore - R + 0.004), (z + 0.024, bore - R + 0.004), (z + 0.03, y - 0.05), (z - 0.018, y - 0.055)], -0.017, 0.017, rng)
        B.add(box((0, bore - R - 0.002, z), (0.04, 0.012, 0.07), 0.003), 'scrap')
    rebar(B, [(0, bore - R, gz - 0.08), (0, bore - R - 0.03, gz - 0.075), (0, bore - R - 0.036, gz - 0.045), (0, bore - R, gz - 0.03)], 0.003, 'scrap', ribs=False)
    rag(B, (0.0, bore, zr - 0.34), (0.105, 0.105, 0.05), rng)   # straccio avvolto attorno al tubo
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(lay.gL[1]), float(lay.gL[2])); B.muzzle = (0.0, bore, zf - 0.13)


def scrap_blunderbuss(B, lay, st, rng):
    """Archibugio a Canna Larga (Pighcib): tubo grosso che finisce in un imbuto di latta martellata e morsicata,
    culatta di un raccordo d'idraulico, acciarino di lamiera e bullone, cassa d'asse inchiodata, fasce di filo."""
    bore, gz, gy = _common_gun(B, lay)
    zm, zr0 = -0.56, -0.08
    pipe(B, zm + 0.16, zr0, 0.017, bore, 'scrap', 0.004, rng, 3)
    bell = lathe([(zm, 0.075), (zm + 0.04, 0.05), (zm + 0.1, 0.028), (zm + 0.17, 0.02)], 'z', 22)
    bell = boolean_bm(bell, [lathe([(zm - 0.01, 0.071), (zm + 0.04, 0.046), (zm + 0.1, 0.024), (zm + 0.18, 0.014)], 'z', 22)])
    chew(bell, rng, amp=0.002, dents=10, dent_r=(0.015, 0.03), dent_d=(0.003, 0.007), maxlen=0.02)
    B.add(translate(bell, (0, bore, 0)), 'chewed')
    weld(B, [(0.022 * math.cos(a), bore + 0.022 * math.sin(a), zm + 0.165) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)
    # culatta: raccordo esagonale e tappo
    B.add(nut((0, bore, zr0 + 0.01), 0.03, 0.04, 'z'), 'steel')
    B.add(cyl((0, bore, zr0 + 0.045), 0.024, 0.03, 'z', 6, 0.002), 'scrap')
    # acciarino: lamiera piegata col bullone che batte
    B.add(jag_plate([(zr0 + 0.02, bore + 0.03), (zr0 + 0.06, bore + 0.06), (zr0 + 0.075, bore + 0.05), (zr0 + 0.04, bore + 0.02)], 0.024, 0.028, rng, 0.01, 0.0015), 'scrap')
    bolt(B, (0.026, bore + 0.035, zr0 + 0.03), 0.007, 0.012, 'x')
    for z in np.linspace(zm + 0.2, zr0 - 0.04, 3): wrap(B, (0, bore - 0.01, z), 0.03, 0.012, 5, 0.0018, 'z', 'steel')
    # cassa d'asse, impugnatura ricavata, chiodi
    zb = float(lay.hi[2])
    stock = [(zm + 0.2, bore - 0.012), (zr0 + 0.07, bore - 0.016), (gz + 0.04, bore - 0.03), (zb, bore - 0.02), (zb, bore - 0.12),
             (zb - 0.03, bore - 0.125), (gz + 0.04, bore - 0.075), (gz - 0.01, bore - 0.11), (gz - 0.05, bore - 0.105), (gz - 0.05, bore - 0.045), (zm + 0.22, bore - 0.04)]
    plank(B, stock, -0.019, 0.019, rng, 'wood', [(bore - 0.03, zm + 0.26), (bore - 0.03, zr0), (bore - 0.06, zb - 0.06), (bore - 0.09, zb - 0.03)], 0.0012)
    rebar(B, [(0, bore - 0.045, gz - 0.07), (0, bore - 0.07, gz - 0.066), (0, bore - 0.075, gz - 0.04), (0, bore - 0.06, gz - 0.02)], 0.0026, 'scrap', ribs=False)
    B.add(box((0, bore - 0.055, gz - 0.05), (0.005, 0.02, 0.007), 0.001), 'bare')
    B.grip_r = (0.0, gy, gz); B.grip_l = (0.0, float(lay.gL[1]), float(lay.gL[2])); B.muzzle = (0.0, bore, zm)


# ==================================================================================================== pistole
def crude_pistol(B, lay, st, rng, kind='tusker'):
    """Pistole: tusker = tubo grosso su un castello di piastre; kragh = doppietta di tubi incernierata (pesante);
    pighcib = pistolina monocolpo di tubo, chiodo per percussore, elastico di camera d'aria."""
    bore, gz, gy = _common_gun(B, lay)
    zm = float(lay.M[2])
    if kind == 'pighcib':
        pipe(B, zm, gz - 0.03, 0.01, bore, 'scrap', 0.003, rng, 2)
        fr = jag_plate([(gz - 0.08, bore + 0.014), (gz + 0.02, bore + 0.014), (gz + 0.03, bore - 0.03), (gz - 0.06, bore - 0.03)], -0.013, 0.013, rng, 0.012, 0.0015, 0.002)
        chew(fr, rng, amp=0.0008, dents=4, dent_r=(0.008, 0.014), dent_d=(0.0015, 0.003))
        B.add(fr, 'scrap')
        B.add(tube([(0, bore + 0.012, gz - 0.02), (0, bore + 0.02, gz + 0.01)], 0.0016, segs=6), 'bare')   # chiodo
        B.add(translate(ring(gz - 0.05, 0.016, 0.012, 0.006, 12), (0, bore, 0)), 'rubber')
        B.add(tube([(0.014, bore, gz - 0.05), (0.01, bore + 0.018, gz + 0.012)], 0.0025, segs=6), 'rubber')
        scrap_grip(B, gz, bore - 0.02, 0.085, rng, 'wood_dark', 0.2, 0.026)
        B.add(box((0, bore - 0.032, gz - 0.035), (0.004, 0.018, 0.005), 0.001), 'bare')
        B.grip_r = (0.0, gy, gz); B.muzzle = (0.0, bore, zm)
        return
    w = 0.046 if kind == 'kragh' else 0.04
    zr0, zr1 = -0.1, gz + 0.02
    ytop, ybot = bore + 0.03, bore - 0.04
    receiver_box(B, zr0, zr1, ybot, ytop, w, rng, 'scrap', 1)
    if kind == 'kragh':
        for x in (-0.013, 0.013):
            pipe(B, zm - 0.02, zr0 + 0.01, 0.0125, bore, 'chewed', 0.003, rng, 2, x)
        weld(B, [(0.0, bore + 0.012, zm), (0.0, bore + 0.012, zr0)], 0.0028, rng)
        bolt(B, (0, bore - 0.018, zr0 + 0.005), 0.008, w + 0.01, 'x')                  # cerniera
        B.add(tube([(0, ytop, zr1 - 0.01), (0, ytop + 0.024, zr1 + 0.01), (0, ytop + 0.02, zr1 + 0.03)], 0.004, segs=8), 'bare')   # cane
    else:
        pipe(B, zm, zr0 + 0.01, 0.0145, bore, 'scrap', 0.004, rng, 2)
        B.add(nut((0, bore, zm - 0.004), 0.021, 0.014, 'z'), 'steel')
        hose_clamp(B, zr0 - 0.03, 0.0145, 1.0)
    scrap_mag(B, gz - 0.02, ybot, 0.06, rng, 'scrap', 0.03, 0.026, 0.0)
    scrap_grip(B, gz, ybot, 0.1, rng, 'wood_dark', 0.22, 0.034)
    rebar(B, [(0, ybot - 0.001, gz - 0.07), (0, ybot - 0.028, gz - 0.066), (0, ybot - 0.034, gz - 0.04), (0, ybot - 0.001, gz - 0.02)], 0.0028, 'scrap', ribs=False)
    B.add(box((0, ybot - 0.012, gz - 0.044), (0.005, 0.022, 0.007), 0.001), 'bare')
    B.grip_r = (0.0, gy, gz); B.muzzle = (0.0, bore, zm - 0.012)


# ==================================================================================================== armi bianche
def _handle(B, z0, z1, y, r, rng, mat='scrap', wrap_mat='cloth', pommel=True):
    """manico: tubo fasciato di stracci e nastro, pomolo di un dado grosso saldato"""
    pipe(B, z0, z1, r, y, mat, 0.0025, None, 0)
    L = z1 - z0
    for k in range(int(L / 0.03)):
        z = z0 + 0.015 + k * 0.03 + rng.uniform(-0.004, 0.004)
        bm = box((0, y, z), (r * 2 + 0.006, r * 2 + 0.006, 0.024), 0.006)
        transform(bm, Matrix.Translation((0, y, z)) @ Matrix.Rotation(rng.uniform(-0.25, 0.25), 4, 'X') @ Matrix.Translation((0, -y, -z)))
        B.add(bm, wrap_mat if k % 3 else 'rubber')
    if pommel:
        B.add(nut((0, y, z1 + 0.008), r * 1.7, 0.02, 'z'), 'steel')
        weld(B, [(r * 1.2 * math.cos(a), y + r * 1.2 * math.sin(a), z1) for a in np.linspace(0, 2 * math.pi, 10)], 0.0026, rng)


def scrap_cleaver(B, lay, st, rng, kind='plate'):
    """Mannaie rimasticate. plate (Tusker): lastra di carrozzeria spessa col filo battuto, morsi sul dorso;
    saw (Gunner): settore di lama da sega circolare saldato su un dorso di piatto; brute: dorso di tondino con
    triangoli di lamiera saldati e chiodi; spring (Zhelvar): balestra di carro forgiata, denti di preda sul dorso."""
    gR = lay.gR; tip = lay.M
    yh = float(gR[1]); zg = float(gR[2]); zt = float(tip[2])
    zb = zg - 0.085                                  # dove la lama incontra il manico
    H = {'plate': 0.13, 'saw': 0.12, 'brute': 0.12, 'spring': 0.085}[kind]
    th = {'plate': 0.01, 'saw': 0.006, 'brute': 0.008, 'spring': 0.012}[kind]
    ytop = yh + 0.03; ybot = ytop - H
    if kind == 'spring':
        pts = [(zb, ytop), (zt + 0.06, ytop - 0.004), (zt, ytop - 0.03), (zt + 0.01, ybot + 0.012), (zt + 0.05, ybot), (zb - 0.04, ybot + 0.02), (zb, yh - 0.02)]
    else:
        pts = [(zb, ytop), (zt + 0.03, ytop + 0.006), (zt, ytop - 0.02), (zt - 0.006, ybot + H * 0.4), (zt + 0.02, ybot), (zb - 0.06, ybot + 0.01), (zb - 0.02, yh - 0.03), (zb, yh - 0.02)]
    bl = jag_plate(pts, -th / 2, th / 2, rng, 0.016, 0.003 if kind != 'spring' else 0.0012, 0.001)
    # filo: lo spessore cala verso il basso (battuto a martello)
    for v in bl.verts:
        t = np.clip((ybot + 0.03 - v.co.y) / 0.03, 0, 1)
        v.co.x *= 1.0 - 0.75 * t
    cuts = []
    if kind == 'saw':
        for z in np.arange(zt + 0.02, zb - 0.02, 0.022):
            cuts.append(transform(box((0, 0, 0), (0.05, 0.016, 0.016)), Matrix.Translation((0, ybot - 0.002, z)) @ Matrix.Rotation(0.6, 4, 'X')))
    if kind in ('plate', 'brute'):
        cuts += [cyl((0, ytop - 0.03, zb - 0.05 - i * 0.08), rng.uniform(0.008, 0.013), 0.05, 'x', 12) for i in range(2)]
    if cuts: bl = boolean_bm(bl, cuts)
    spine = [(zt + 0.05 + (zb - zt - 0.1) * u, ytop - 0.002, 0.0, 1.0) for u in np.linspace(0.1, 0.9, 8)]
    edge = [(zt + 0.05 + (zb - zt - 0.12) * u, ybot + 0.004, 0.0, -1.0) for u in np.linspace(0.1, 0.9, 8)]
    bl = bites(bl, rng, spine, 3 if kind != 'spring' else 2, 0.05, (0.018, 0.028), 6)
    if kind != 'saw': bl = bites(bl, rng, edge, 2, 0.05, (0.01, 0.016), 0)    # tacche nel filo
    chew(bl, rng, amp=0.001, dents=10, dent_r=(0.012, 0.025), dent_d=(0.0015, 0.0035), maxlen=0.016)
    B.add(bl, {'plate': 'scrap', 'saw': 'chewed', 'brute': 'scrap', 'spring': 'chewed'}[kind])
    if kind == 'saw':   # dorso: piatto saldato
        B.add(box((0, ytop - 0.01, (zb + zt) / 2 + 0.02), (0.014, 0.02, zb - zt - 0.06), 0.002), 'scrap')
        for s in (1, -1): weld(B, [(s * 0.007, ytop - 0.02, zt + 0.06), (s * 0.007, ytop - 0.02, zb - 0.02)], 0.0026, rng)
    if kind == 'brute':
        rebar(B, [(0, ytop + 0.004, zt + 0.04), (0, ytop + 0.006, zb + 0.02)], 0.008)
        for z in np.linspace(zt + 0.06, zb - 0.04, 5):
            B.add(wedge((0, ytop + 0.008, z), (0.012, 0.02), (0, ytop + rng.uniform(0.03, 0.05), z - 0.01), (0, 1, -0.2)), 'steel')
            weld(B, [(0.006, ytop + 0.008, z - 0.01), (0.006, ytop + 0.008, z + 0.01)], 0.0024, rng)
    if kind == 'plate':
        for s in (1, -1):   # piastre di rinforzo vicino al manico, imbullonate
            pl = jag_plate([(zb - 0.08, ytop - 0.004), (zb, ytop - 0.004), (zb, yh - 0.025), (zb - 0.06, ybot + 0.04)], -0.002, 0.002, rng, 0.012, 0.002)
            B.add(translate(pl, (s * (th / 2 + 0.002), 0, 0)), 'scrap_red')
        for p in ((ytop - 0.02, zb - 0.02), (yh - 0.035, zb - 0.05)): bolt(B, (0, p[0], p[1]), 0.007, th + 0.012, 'x')
    if kind == 'spring':
        for k in range(3):    # foglie della balestra sovrapposte sul dorso, e il morsetto
            B.add(box((0, ytop - 0.004 - k * 0.006, (zb + zt) / 2 + 0.03 + k * 0.03), (th + 0.002, 0.005, zb - zt - 0.08 - k * 0.07), 0.0015), 'scrap')
        B.add(box((0, ytop - 0.01, (zb + zt) / 2 + 0.04), (th + 0.012, 0.03, 0.02), 0.002), 'steel')
        for k in range(4): tooth(B, (0, ytop + 0.002, zt + 0.08 + k * 0.05), 0.026, (0, 1, 0.15), 'bone')
    # manico
    _handle(B, zb, float(lay.hi[2]) - 0.02, yh, 0.016, rng, 'scrap', 'leather' if kind == 'spring' else 'cloth')
    weld(B, [(th / 2 + 0.002, yh + 0.02, zb), (th / 2 + 0.002, yh - 0.02, zb)], 0.003, rng)


def heavy_slab(B, lay, st, rng):
    """Mannaia Pesante (Tusker, due mani): lastra di corazza grossa imbullonata su un tubo lungo; contrappeso di
    un ingranaggio in fondo; morsi grossi sul dorso, filo battuto a scaglie."""
    gR, gL, tip = lay.gR, lay.gL, lay.M
    yh = float(gR[1]); zt = float(tip[2]); zb = float(gL[2]) - 0.1
    H, th = 0.26, 0.018
    ytop, ybot = yh + 0.17, yh - 0.09
    pts = [(zb, ytop - 0.04), (zt + 0.06, ytop), (zt, ytop - 0.06), (zt - 0.01, ybot + 0.06), (zt + 0.03, ybot), (zb - 0.08, ybot + 0.01), (zb, yh - 0.03)]
    bl = jag_plate(pts, -th / 2, th / 2, rng, 0.02, 0.004, 0.0015)
    for v in bl.verts:
        t = np.clip((ybot + 0.04 - v.co.y) / 0.04, 0, 1)
        v.co.x *= 1.0 - 0.7 * t
    bl = boolean_bm(bl, [cyl((0, yh + 0.06, zb - 0.12), 0.022, 0.06, 'x', 16), cyl((0, yh + 0.07, zt + 0.15), 0.014, 0.06, 'x', 14)])
    spine = [(zt + 0.08 + (zb - zt - 0.16) * u, ytop - 0.01, 0.1, 1.0) for u in np.linspace(0.1, 0.9, 8)]
    bl = bites(bl, rng, spine, 3, 0.06, (0.018, 0.028), 6)
    chew(bl, rng, amp=0.0012, dents=10, dent_r=(0.015, 0.03), dent_d=(0.002, 0.004), maxlen=0.02)
    B.add(bl, 'scrap')
    for s in (1, -1):
        pl = jag_plate([(zb - 0.16, ytop - 0.05), (zb + 0.01, ytop - 0.06), (zb + 0.01, yh - 0.04), (zb - 0.12, yh - 0.04)], -0.002, 0.002, rng, 0.014, 0.003)
        B.add(translate(pl, (s * (th / 2 + 0.002), 0, 0)), 'scrap_red')
    for p in ((yh, zb - 0.03), (yh, zb - 0.1), (yh + 0.08, zb - 0.04)): bolt(B, (0, p[0], p[1]), 0.01, th + 0.016, 'x')
    # tubo lungo con le prese fasciate, ingranaggio di contrappeso
    zh1 = float(lay.hi[2]) - 0.04
    pipe(B, zb - 0.16, zh1, 0.023, yh, 'scrap', 0.003, rng, 3)
    for zc in (float(gR[2]), float(gL[2])):
        for k in range(4):
            bm = box((0, yh, zc - 0.045 + k * 0.03), (0.054, 0.054, 0.026), 0.009)
            B.add(bm, 'cloth' if k % 2 else 'leather')
    gear = cyl((0, yh, zh1 + 0.02), 0.065, 0.035, 'z', 12, 0.003)
    gear = boolean_bm(gear, [transform(box((0, 0, 0), (0.02, 0.03, 0.05)), Matrix.Translation((0, yh, zh1 + 0.02)) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0, 0.05, 0))) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
    chew(gear, rng, amp=0.0008, dents=3, maxlen=0.02)
    B.add(gear, 'chewed')
    weld(B, [(0.022 * math.cos(a), yh + 0.022 * math.sin(a), zh1 + 0.004) for a in np.linspace(0, 2 * math.pi, 12)], 0.003, rng)


def shiv(B, lay, st, rng):
    """Lama Corta (Pighcib): pezzo di lima affilato a pietra, manico di tubetto fasciato di nastro e spago."""
    gR, tip = lay.gR, lay.M
    yh = float(gR[1]); zt = float(tip[2]); zb = float(gR[2]) - 0.045
    pts = [(zb, yh + 0.011), (zt + 0.03, yh + 0.01), (zt, yh + 0.002), (zt + 0.02, yh - 0.01), (zb, yh - 0.011)]
    bl = jag_plate(pts, -0.0022, 0.0022, rng, 0.01, 0.0008, 0.0006)
    for v in bl.verts:
        t = np.clip((yh - 0.002 - v.co.y) / 0.009, 0, 1)
        v.co.x *= 1.0 - 0.7 * t
    bl = boolean_bm(bl, [transform(box((0, 0, 0), (0.01, 0.0012, 0.03)), Matrix.Translation((0, yh + 0.004 - k * 0.003, zb - 0.04 - k * 0.01))) for k in range(4)])   # righe della lima
    chew(bl, rng, amp=0.0003, dents=3, dent_r=(0.004, 0.008), dent_d=(0.0004, 0.0008), maxlen=0.012)
    B.add(bl, 'chewed')
    _handle(B, zb, float(lay.hi[2]) - 0.01, yh, 0.009, rng, 'scrap', 'rubber', False)
    B.add(cyl((0, yh, float(lay.hi[2]) - 0.005), 0.0105, 0.012, 'z', 10), 'cloth')


def scrap_wrench(B, lay, st, rng):
    """Chiave Inglese (Pighcib): chiave a tubo enorme rimasticata, dadi saldati sulla ganascia come borchie."""
    gR, tip = lay.gR, lay.M
    yh = float(gR[1]); zt = float(tip[2]); zh1 = float(lay.hi[2]) - 0.01
    bar = jag_plate([(zt + 0.07, yh - 0.012), (zh1, yh - 0.011), (zh1, yh + 0.011), (zt + 0.07, yh + 0.013)], -0.008, 0.008, rng, 0.02, 0.001, 0.002)
    chew(bar, rng, amp=0.0006, dents=4, dent_r=(0.008, 0.014), dent_d=(0.001, 0.002), maxlen=0.02)
    B.add(bar, 'scrap_red')
    head = jag_plate([(zt, yh - 0.032), (zt + 0.08, yh - 0.03), (zt + 0.08, yh + 0.04), (zt, yh + 0.04)], -0.011, 0.011, rng, 0.012, 0.0015, 0.002)
    head = boolean_bm(head, [box((0, yh + 0.012, zt), (0.03, 0.024, 0.07))] +
                      [transform(box((0, 0, 0), (0.03, 0.004, 0.004)), Matrix.Translation((0, yh + 0.0, zt + 0.01 + k * 0.012))) for k in range(4)])
    chew(head, rng, amp=0.0006, dents=3, maxlen=0.02)
    B.add(head, 'chewed')
    B.add(cyl((0, yh - 0.012, zt + 0.045), 0.012, 0.026, 'x', 12, 0.002), 'steel')
    for z in (zt + 0.015, zt + 0.05):
        B.add(nut((0.013, yh + 0.03, z), 0.008, 0.008, 'x'), 'steel')
        B.add(nut((-0.013, yh + 0.03, z), 0.008, 0.008, 'x'), 'steel')
    for k in range(3):
        B.add(box((0, yh, zh1 - 0.03 - k * 0.028), (0.022, 0.03, 0.022), 0.004), 'cloth' if k != 1 else 'rubber')
