# Altre due mappe del Vs Bot 5 contro 5, oltre alle Trincee (battlefield.py):
#
#   python3 Tools/MapForge/arenas.py [--only piana|fonderia]
#
#   vsbot_piana     Piana di Grauvel: APERTA. Campi lunghi e viste lunghe, tre corsie: a sinistra la cappella in rovina,
#                   al centro l'acquedotto spezzato fra i crateri, a destra il treno deragliato. Muretti dei campi, massi spaccati,
#                   alberi morti e tronchi bruciati. Premia chi tira da lontano e chi sa muoversi fra un
#                   riparo e l'altro.
#   vsbot_fonderia  Fonderia di Kessel: STRETTA E VERTICALE. Vicoli fra capannoni, un edificio a due piani con la scala
#                   dentro e le finestre sul cortile, un capannone col tetto praticabile, una passerella sospesa fra i due,
#                   l'altoforno al centro fra casse e macchinari. Premia la mischia e chi prende l'alto.
#
# Come le Trincee: simmetriche (rotazione di 180 gradi), si disegna la meta' della squadra 0 (base a +z) e si ruota.
# I blocchi sono collisioni e navmesh (position.y = base del blocco); gradini al massimo 0.35 m (la navmesh sale 0.5).
import json, math, os, random, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ARGV = sys.argv[1:]
ONLY = ARGV[ARGV.index('--only') + 1] if '--only' in ARGV else ''

EARTH = [0.34, 0.27, 0.19, 1]
SAND = [0.55, 0.5, 0.38, 1]
CONC = [0.36, 0.36, 0.38, 1]
CONC_DARK = [0.25, 0.25, 0.27, 1]
RUBBLE = [0.42, 0.4, 0.37, 1]
STONE = [0.44, 0.42, 0.38, 1]
BRICK = [0.36, 0.2, 0.15, 1]
RUST = [0.32, 0.21, 0.15, 1]
IRON = [0.2, 0.19, 0.19, 1]
TRUNK = [0.3, 0.2, 0.12, 1]
WOOD = [0.33, 0.24, 0.16, 1]


# misure dei modelli Sketchfab (x, y, z in metri), lette dai .glb: servono per scalarli sui blocchi
MS = {
    'sf_mattoni_macerie': (4.0, 1.34, 3.3), 'concrete_rubble': (3.0, 1.25, 2.5),   # macerie: le nostre (la scansione si stira sui fianchi)
    'sf_mattoni_mucchio': (2.4, 0.81, 2.26), 'sf_cemento_macerie': (2.34, 0.71, 2.4),
    'sf_macchina': (2.18, 1.85, 2.2), 'sf_quadro_rotto': (1.36, 1.36, 1.4), 'sf_cisternetta': (1.62, 2.8, 1.44),
    'sf_calderone': (0.56, 0.7, 0.48),
}


class Map:
    def __init__(self, seed):
        self.S, self.SHARED, self.HOLES = [], [], []
        self.rng = random.Random(seed)

    def block(self, x, y, z, sx, sy, sz, color, material=None, out=None, **kw):
        b = {'type': 'block', 'position': [round(x, 3), round(y, 3), round(z, 3)], 'scale': [round(sx, 3), round(sy, 3), round(sz, 3)], 'color': color}
        if material: b['material'] = material
        b.update(kw)
        (self.S if out is None else out).append(b)

    def prop(self, model, x, z, yaw=0.0, scale=1.0, y=0.0, out=None):
        p = {'type': 'prop', 'model': model, 'position': [round(x, 3), round(y, 3), round(z, 3)], 'yaw': round(yaw, 1)}
        p['scale'] = [round(v, 3) for v in scale] if isinstance(scale, (list, tuple)) else round(scale, 3)
        (self.S if out is None else out).append(p)

    def dressed(self, model, x, z, yaw, size, msize, color, material, y=0.0, out=None):
        """blocco di collisione con sopra un modello vero (stand_in): il modello e' scalato alla misura del blocco.
        size = (sx, sy, sz) del blocco nel suo orientamento, msize = misura del modello (larghezza x, altezza, profondita' z)"""
        sx, sy, sz = size
        a = round(yaw) % 180 == 90                                   # ruotato di 90 gradi: x e z del modello si scambiano
        mx, mz = (sz, sx) if a else (sx, sz)
        self.block(x, y, z, sx, sy, sz, color, material, out, stand_in=model)
        self.prop(model, x, z, yaw, [mx / msize[0], sy / msize[1], mz / msize[2]], y=y, out=out)

    def deco(self, model, x, z, yaw, size, color, material, scale=1.0, y=0.0, out=None):
        """modello a misura naturale con la sua collisione nascosta (size = ingombro gia' orientato)"""
        self.prop(model, x, z, yaw, scale, y=y, out=out)
        self.block(x, y, z, size[0], size[1], size[2], color, material, out, hidden=True)

    def stairs(self, x0, z0, dirx, dirz, top, width, color, material, out=None, run=0.55):
        """scala piena di blocchi: dal punto (x0, z0) a terra sale nella direzione (dirx, dirz) fino a 'top'"""
        n = max(1, math.ceil(top / 0.35))
        rise = top / n
        for k in range(n):
            h = rise * (k + 1)
            cx, cz = x0 + dirx * run * (k + 0.5), z0 + dirz * run * (k + 0.5)
            if dirx: self.block(cx, 0, cz, run, h, width, color, material, out)
            else: self.block(cx, 0, cz, width, h, run, color, material, out)
        return x0 + dirx * run * n, z0 + dirz * run * n

    def wall_x(self, x0, x1, z, h, t, color, material, gaps=(), gap_w=1.8, y=0.0, out=None):
        """muro lungo x da x0 a x1, con varchi (x del centro)"""
        cur = x0
        for g in sorted(gaps):
            if g - gap_w / 2 - cur > 0.2: self.block((cur + g - gap_w / 2) / 2, y, z, g - gap_w / 2 - cur, h, t, color, material, out)
            cur = g + gap_w / 2
        if x1 - cur > 0.2: self.block((cur + x1) / 2, y, z, x1 - cur, h, t, color, material, out)

    def wall_z(self, x, z0, z1, h, t, color, material, gaps=(), gap_w=1.8, y=0.0, out=None):
        cur = z0
        for g in sorted(gaps):
            if g - gap_w / 2 - cur > 0.2: self.block(x, y, (cur + g - gap_w / 2) / 2, t, h, g - gap_w / 2 - cur, color, material, out)
            cur = g + gap_w / 2
        if z1 - cur > 0.2: self.block(x, y, (cur + z1) / 2, t, h, z1 - cur, color, material, out)

    def crater(self, x, z, yaw, s, sy):
        self.prop('crater', x, z, yaw, [s, sy, s])
        self.HOLES.append((x, z, 2.2 * s, 0.8 * sy))

    def border(self, hx, hz):
        """muri invisibili sul bordo coperti da terrapieni, e colline oltre il bordo verso la nebbia"""
        self.block(0, 0, -hz + 2.25, hx * 2, 6, 4.5, CONC, 'concrete', self.SHARED, hidden=True)
        self.block(0, 0, hz - 2.25, hx * 2, 6, 4.5, CONC, 'concrete', self.SHARED, hidden=True)
        self.block(-hx + 1.75, 0, 0, 3.5, 6, hz * 2, CONC, 'concrete', self.SHARED, hidden=True)
        self.block(hx - 1.75, 0, 0, 3.5, 6, hz * 2, CONC, 'concrete', self.SHARED, hidden=True)
        HV = [0.8, 0.74, 0.86, 0.77, 0.83, 0.72, 0.88, 0.79]
        JY = [0.0, 5.0, -4.0, 7.0, -6.0, 3.0, -2.0, 6.0]
        for dist, sx, sy, sz, step, k0 in ((0.0, 1.2, 0.8, 0.45, 8.5, 0), (9.0, 2.2, 1.25, 0.9, 15.0, 1), (22.0, 3.4, 1.8, 1.4, 23.0, 2)):
            for side in range(4):
                horiz = side < 2; sgn = 1 if side in (0, 2) else -1
                half = hx if horiz else hz
                n = int((half + dist + 6) // step) + 1
                for k in range(-n, n + 1):
                    i = k + k0 + side * 3
                    u = k * step + (step * 0.3 if (i % 2) else 0.0)
                    h = sy * HV[i % 8] / 0.8
                    if horiz: self.prop('earth_bank', u, sgn * (hz - 4.1 + dist), (180.0 if sgn > 0 else 0.0) + JY[i % 8], [sx, h, sz], out=self.SHARED)
                    else: self.prop('earth_bank', sgn * (hx - 3.8 + dist), u, (-90.0 if sgn > 0 else 90.0) + JY[i % 8], [sx, h * 0.95, sz], out=self.SHARED)

    def write(self, mid, name, comment, hx, hz, color, spawns0):
        def rotated(e):
            e = json.loads(json.dumps(e))
            p = e['position']; p[0] = -p[0]; p[2] = -p[2]
            if e['type'] == 'prop': e['yaw'] = round((e.get('yaw', 0.0) + 180.0) % 360.0, 1)
            return e
        structures = self.S + [rotated(e) for e in self.S] + self.SHARED
        data = {
            'id': mid, 'name': name,
            'comment': f"Generata da Tools/MapForge/arenas.py (non modificare a mano: rilancia lo script). {comment} "
                       "Simmetrica (rotazione di 180 gradi). player_spawn_points = squadra 0 (base a +z), enemy_spawn_points = squadra 1 (base a -z).",
            'terrain': {'size': [hx * 2, 1.0, hz * 2], 'color': color, 'skirt': 60.0,
                        'holes': [[round(v, 3) for v in h] for h in self.HOLES + [(-x, -z, a, d) for x, z, a, d in self.HOLES]]},
            'scatter_props': False,
            'player_spawn_points': [list(p) for p in spawns0],
            'enemy_spawn_points': [[-p[0], p[1], -p[2]] for p in spawns0],
            'structures': structures,
        }
        out = os.path.join(ROOT, 'Sandbox/GameData/Maps', mid + '.json')
        json.dump(data, open(out, 'w'), indent=1)
        nb = sum(1 for e in structures if e['type'] == 'block')
        print(f'scritta {out}: {nb} blocchi, {len(structures) - nb} prop')


# ====================================================================== Piana di Grauvel (aperta)
def piana():
    m = Map(11)
    HX, HZ = 56.0, 78.0
    rng = m.rng
    # base: rovine di una masseria e muretti di sacchi
    for x in (-15.0, 15.0):
        m.block(x, 0, 66.0, 8.0, 2.8, 0.7, STONE, 'stone'); m.block(x + (3.6 if x > 0 else -3.6), 0, 68.6, 0.7, 2.2, 5.6, STONE, 'stone')
        m.dressed('sf_mattoni_mucchio', x - (2.4 if x > 0 else -2.4), 63.6, 0.0 if x > 0 else 180.0, (2.6, 1.0, 0.9), MS['sf_mattoni_mucchio'], RUBBLE, 'rubble')
    for x in (-6.5, 0.0, 6.5):
        m.block(x, 0, 63.0, 4.0, 1.0, 0.8, SAND, 'sandbags')
    # muretti a secco dei campi: lunghe file basse con i varchi, si combatte da dietro
    for (z, x0, x1, gaps) in ((54.0, -50, -18, (-34,)), (54.0, 18, 50, (32,)), (40.0, -44, -8, (-26, -14)), (40.0, 12, 46, (20, 36)), (26.0, -50, -30, ()), (24.0, 22, 48, (34,))):
        m.wall_x(x0, x1, z, 0.95, 0.7, STONE, 'stone', gaps, 2.4)
    m.wall_z(-8.0, 44.0, 52.0, 0.95, 0.7, STONE, 'stone')
    m.wall_z(10.0, 30.0, 38.0, 0.95, 0.7, STONE, 'stone')
    # corsia sinistra: la cappella in rovina (muri alti con le finestre, abside crollata, campanile mozzo)
    cx, cz = -34.0, 14.0
    m.wall_x(cx - 6, cx + 6, cz - 5, 3.6, 0.8, STONE, 'stone', (cx - 3, cx + 3), 1.4)      # facciata verso il centro, due brecce
    m.wall_z(cx - 6, cz - 5, cz + 6, 3.2, 0.8, STONE, 'stone', (cz,), 1.6)
    m.wall_z(cx + 6, cz - 5, cz + 3, 2.2, 0.8, STONE, 'stone')                            # muro est crollato a meta'
    m.wall_x(cx - 6, cx - 1, cz + 6, 2.6, 0.8, STONE, 'stone')
    m.dressed('concrete_rubble', cx + 3.5, cz + 6.5, 0.0, (3.0, 1.0, 2.0), MS['concrete_rubble'], RUBBLE, 'rubble')   # macerie dell'abside
    m.block(cx - 6, 0, cz - 5, 2.4, 6.5, 2.4, STONE, 'stone')                              # campanile mozzo
    for k in range(3): m.block(cx - 2 + k * 2.2, 0, cz + 1.0, 0.8, 0.5, 2.6, WOOD, 'wood')    # panche rovesciate
    m.prop('grave_cross', cx + 8.5, cz + 2.0, 10); m.block(cx + 8.5, 0, cz + 2.0, 0.2, 1.55, 0.2, TRUNK, 'wood', hidden=True)
    m.prop('grave_cross', cx + 9.5, cz - 1.5, -8); m.block(cx + 9.5, 0, cz - 1.5, 0.2, 1.55, 0.2, TRUNK, 'wood', hidden=True)
    # il camposanto della cappella: lapidi storte, un angelo senza testa, una tomba scoperchiata
    m.deco('sf_lapide_3', cx + 7.6, cz + 4.6, 96.0, (0.4, 1.14, 0.7), STONE, 'stone')
    m.deco('sf_lapide_2', cx + 7.9, cz - 3.8, 84.0, (0.3, 0.94, 0.7), STONE, 'stone')
    m.deco('sf_angelo_2', cx + 8.2, cz + 0.3, -95.0, (0.7, 1.9, 0.7), STONE, 'stone')
    m.deco('sf_croce_4', cx + 6.9, cz - 1.6, 4.0, (1.4, 0.68, 2.0), STONE, 'stone')
    # dentro: il santo caduto dal suo altare, i moncherini delle colonne della navata
    m.deco('sf_statua_giacente', cx - 3.0, cz + 4.4, 90.0, (1.0, 1.17, 1.8), STONE, 'stone')
    for (ox, oz) in ((-4.2, -2.6), (4.2, -2.6)): m.deco('sf_colonna_pietra', cx + ox, cz + oz, ox * 9.0, (0.85, 1.6, 0.85), STONE, 'stone')
    # la chiesa grande del villaggio, sventrata, fuori dal campo: si vede da tutta la piana
    m.prop('sf_chiesa_rovina', -44.0, 96.0, 200.0, 1.15, out=m.SHARED)
    # corsia destra: il treno deragliato (vagoni lungo z, uno rovesciato di traverso, la locomotiva nel campo)
    tx = 34.0
    for (z0, length, tipped) in ((30.0, 9.0, False), (19.0, 9.0, False), (9.5, 8.0, True)):
        if tipped: m.block(tx + 2.5, 0, z0, 8.0, 2.2, 2.8, RUST, 'metal')                    # di traverso, sul fianco
        else:
            m.block(tx, 0, z0, 2.8, 2.9, length, RUST, 'metal', behavior='cavo', roof=False, wall=0.25)   # vagone cavo: si entra dalle porte sui fianchi
            m.block(tx, 2.9, z0, 2.4, 0.3, length - 0.6, IRON, 'metal')                      # tetto
    m.block(tx - 3.0, 0, 37.0, 2.6, 2.4, 4.4, IRON, 'metal')                                  # locomotiva sbandata
    m.block(tx - 3.0, 2.4, 38.0, 1.2, 1.4, 1.2, IRON, 'metal')                                # comignolo
    for k in range(7): m.block(tx + 0.6, 0, 3.0 + k * 5.5, 3.6, 0.18, 0.4, WOOD, 'wood')     # traversine
    # centro: acquedotto spezzato (pilastri e archi caduti) e crateri attorno
    for (x, standing) in ((-14.0, True), (-7.0, False), (7.0, True), (14.0, True)):
        if standing:
            m.block(x, 0, 5.0, 2.2, 6.0, 2.2, STONE, 'stone')
            m.deco('sf_mattoni_mucchio', x + 1.5, 3.7, x * 23.0, (1.3, 0.5, 1.3), RUBBLE, 'rubble', scale=0.6)   # pietre cadute ai piedi
        else:
            m.block(x, 0, 5.0, 2.2, 2.0, 2.2, STONE, 'stone')
            m.dressed('concrete_rubble', x + 1.5, 8.0, 0.0, (5.0, 1.2, 2.0), MS['concrete_rubble'], RUBBLE, 'rubble')
    m.block(10.5, 6.0, 5.0, 9.2, 1.2, 2.2, STONE, 'stone')                                 # arco rimasto in piedi (sopra la testa)
    m.dressed('concrete_rubble', 0, 0, 0.0, (3.0, 1.4, 3.0), MS['concrete_rubble'], RUBBLE, 'rubble', out=m.SHARED)   # pilastro crollato al centro
    for sgn in (1, -1): m.dressed('concrete_rubble', sgn * 3.5, sgn * -1.0, 0.0 if sgn > 0 else 180.0, (5.0, 1.1, 1.6), MS['concrete_rubble'], RUBBLE, 'rubble', out=m.SHARED)
    # massi e alberi morti sparsi: ripari isolati in campo aperto
    taken = [(cx, cz, 9.0), (tx, 20.0, 8.0), (0, 0, 6.0), (-14, 5, 3), (-7, 5, 4), (7, 5, 3), (14, 5, 3)]
    def free(x, z, r): return all(math.hypot(x - a, z - b) > c + r for a, b, c in taken) and abs(z - 54) > 2 and abs(z - 40) > 2
    for _ in range(14):
        for _ in range(80):
            x, z = rng.uniform(-48, 48), rng.uniform(2, 50)
            if free(x, z, 2.5): break
        s = rng.uniform(0.9, 2.2)
        bx, by, bz = s * rng.uniform(1.0, 1.8), s * rng.uniform(0.6, 1.0), s * rng.uniform(0.8, 1.4)
        m.prop('rock_cluster', x, z, round(x * 37.0 + z * 11.0) % 360, [bx / 3.1, by / 1.3, bz / 2.1])   # massi spaccati
        m.block(x, 0, z, bx, by, bz, RUBBLE, 'rubble', hidden=True)
        taken.append((x, z, 2.5))
    for _ in range(9):
        for _ in range(80):
            x, z = rng.uniform(-48, 48), rng.uniform(2, 56)
            if free(x, z, 1.5): break
        m.block(x, 0, z, 0.6, rng.uniform(3.5, 5.5), 0.6, TRUNK, 'wood'); taken.append((x, z, 1.5))
    for _ in range(5):
        for _ in range(80):
            hx_, hz_ = rng.uniform(-44, 44), rng.uniform(8, 34)
            if free(hx_, hz_, 1.5): break
        hs = rng.uniform(0.9, 1.2)
        m.prop('czech_hedgehog', hx_, hz_, rng.uniform(0, 360), hs); m.block(hx_, 0, hz_, 1.1 * hs, 1.15 * hs, 1.1 * hs, RUBBLE, 'metal', hidden=True)
        taken.append((hx_, hz_, 1.5))
    craters = 0
    for _ in range(800):
        if craters >= 22: break
        x, z = rng.uniform(-48, 48), rng.uniform(-2.0, 50.0)
        s = rng.uniform(0.6, 1.5)
        if abs(x) > HX - 6 - 2.2 * s * 1.42 or z + 3.2 * s > 52: continue
        if not free(x, z, 3.2 * s): continue
        if any(abs(z - zz) < 1.2 + 2.2 * s * 1.42 for zz in (54, 40, 26, 24)): continue
        taken.append((x, z, 3.2 * s)); taken.append((-x, -z, 3.2 * s))
        m.crater(x, z, rng.uniform(0, 360), s, rng.uniform(0.7, 1.2) * s); craters += 1
    # tronchi bruciati abbattuti nei campi (riparo basso, ci si accuccia dietro) e il ceppo con l'ascia alla masseria;
    # un generatore a parte, cosi' crateri e massi restano dove erano
    lrng = random.Random(23)
    for _ in range(4):
        for _ in range(200):
            x, z = lrng.uniform(-46, 46), lrng.uniform(4, 50)
            walls = any(abs(z - zz) < 1.4 for zz in (54, 40, 26, 24)) or (abs(x + 8) < 3.2 and 43 < z < 53) or (abs(x - 10) < 3.2 and 29 < z < 39)
            if free(x, z, 3.4) and abs(x) < HX - 8 and not walls: break
        along_x = lrng.random() < 0.5
        yaw = (0.0 if along_x else 90.0) + lrng.uniform(-6, 6) + (180.0 if lrng.random() < 0.5 else 0.0)
        m.prop('burnt_log', x, z, yaw)
        m.block(x, 0, z, 5.4 if along_x else 0.8, 0.75, 0.8 if along_x else 5.4, TRUNK, 'wood', hidden=True)
        taken.append((x, z, 3.4))
    m.prop('axe_stump', -11.0, 61.5, 40.0); m.block(-11.0, 0, 61.5, 0.7, 0.55, 0.7, TRUNK, 'wood', hidden=True)
    m.border(HX, HZ)
    m.write('vsbot_piana', 'Piana di Grauvel (5 contro 5)', 'Mappa aperta: cappella, acquedotto, treno deragliato.', HX, HZ,
            [0.19, 0.17, 0.12, 1.0], [[-8, 0, 70], [-4, 0, 72], [0, 0, 70], [4, 0, 72], [8, 0, 70]])


# ====================================================================== Fonderia di Kessel (stretta e verticale)
def fonderia():
    m = Map(23)
    HX, HZ = 38.0, 56.0
    rng = m.rng
    FLOOR = 3.1                       # piano di sopra, tetti praticabili e passerella
    # base: cortile murato col cancello sfondato
    m.wall_x(-26, 26, 39.0, 3.0, 0.8, BRICK, 'brick', (-14, 0, 14), 3.0)
    for x in (-8.0, 8.0): m.block(x, 0, 42.5, 4.0, 1.0, 0.8, SAND, 'sandbags')
    for x in (-20.0, 20.0): m.dressed('sf_cisternetta', x, 46.0, 0.0 if x < 0 else 180.0, (3.0, 3.2, 3.0), MS['sf_cisternetta'], RUST, 'metal')   # cisterne (alte: non si scavalcano)
    # negli angoli del cortile: il maglio a vapore e la caldaia spenta, i fusti
    m.deco('sf_maglio', -25.0, 46.5, 0.0, (1.4, 3.45, 2.7), IRON, 'metal')
    m.deco('sf_caldaia', 25.0, 45.5, 0.0, (1.4, 0.95, 3.0), RUST, 'metal')
    for (x, z) in ((-26.6, 41.0), (-25.9, 41.6), (26.4, 49.5)): m.deco('sf_fusto_vecchio', x, z, x * 17.0, (0.66, 0.9, 0.66), RUST, 'metal')
    # ---------------- edificio A a due piani (ovest): scala dentro, finestre sul cortile della fonderia
    ax0, ax1, az0, az1 = -30.0, -14.0, 16.0, 30.0
    m.wall_x(ax0, ax1, az1, FLOOR, 0.6, BRICK, 'brick', (-22.0,), 2.0)                     # retro, porta verso la base
    m.wall_z(ax0, az0, az1, FLOOR, 0.6, BRICK, 'brick')
    m.wall_z(ax1, az0, az1, FLOOR, 0.6, BRICK, 'brick', (20.0,), 2.0)                       # porta sul vicolo est
    m.wall_x(ax0, ax1, az0, FLOOR, 0.6, BRICK, 'brick', (-26.0, -18.0), 2.0)               # davanti, due porte
    m.block((ax0 + ax1) / 2 - 2.5, FLOOR - 0.3, (az0 + az1) / 2, ax1 - ax0 - 5.0, 0.3, az1 - az0, CONC_DARK, 'concrete')   # solaio (buco per la scala a est)
    m.block(ax1 - 2.5, FLOOR - 0.3, az0 + 3.025, 5.0, 0.3, 6.05, CONC_DARK, 'concrete')     # fino in cima alla scala
    m.block(ax1 - 2.5, FLOOR - 0.3, az1 - 1.5, 5.0, 0.3, 3.0, CONC_DARK, 'concrete')
    m.stairs(ax1 - 3.4, az1 - 3.0 - 0.0, 0, -1, FLOOR, 1.6, CONC_DARK, 'concrete')            # scala interna verso il fronte
    # piano di sopra: parapetti con le finestre sul fronte, muro pieno sul retro
    m.wall_x(ax0, ax1, az0, 1.0, 0.6, BRICK, 'brick', y=FLOOR)                              # davanzale
    for x in (-29.0, -23.0, -17.0, -14.7): m.block(x, FLOOR + 1.0, az0, 1.4, 1.6, 0.6, BRICK, 'brick')   # montanti fra le finestre
    m.block((ax0 + ax1) / 2, FLOOR + 2.6, az0, ax1 - ax0, 0.5, 0.6, BRICK, 'brick')        # architrave
    m.wall_x(ax0, ax1, az1, 3.1, 0.6, BRICK, 'brick', y=FLOOR)
    m.wall_z(ax0, az0, az1, 3.1, 0.6, BRICK, 'brick', y=FLOOR)
    m.wall_z(ax1, az0, az1, 3.1, 0.6, BRICK, 'brick', (22.0,), 2.0, y=FLOOR)                # porta sulla passerella
    m.block((ax0 + ax1) / 2, FLOOR + 3.1, (az0 + az1) / 2, ax1 - ax0 + 0.6, 0.4, az1 - az0 + 0.6, CONC_DARK, 'concrete')   # tetto
    for k in range(3): m.block(-27.0 + k * 4.5, 0, 24.0, 1.6, 0.9, 1.2, WOOD, 'wood')          # casse al pianterreno
    m.deco('sf_argano', -27.0, 29.1, 0.0, (2.2, 1.25, 1.0), IRON, 'metal')                     # argano contro il muro di fondo
    m.deco('sf_stufa', -29.2, 17.0, 90.0, (0.75, 2.2, 0.6), IRON, 'metal')                     # stufa nell'angolo
    m.deco('sf_impalcatura', -30.75, 23.0, 90.0, (0.85, 6.5, 7.9), WOOD, 'wood')               # ponteggio sul fianco ovest, nel vicolo
    # ---------------- capannone B (est): un piano, tetto praticabile con la scala esterna
    bx0, bx1, bz0, bz1 = 6.0, 26.0, 18.0, 28.0
    m.wall_x(bx0, bx1, bz1, FLOOR, 0.6, RUST, 'corrugated', (16.0,), 3.0)
    m.wall_x(bx0, bx1, bz0, FLOOR, 0.6, RUST, 'corrugated', (11.0, 21.0), 2.2)
    m.wall_z(bx0, bz0, bz1, FLOOR, 0.6, RUST, 'corrugated', (23.0,), 2.0)
    m.wall_z(bx1, bz0, bz1, FLOOR, 0.6, RUST, 'corrugated')
    m.block((bx0 + bx1) / 2, FLOOR - 0.3, (bz0 + bz1) / 2, bx1 - bx0 + 0.6, 0.3, bz1 - bz0 + 0.6, IRON, 'corrugated')   # tetto
    m.stairs(bx1 + 1.2, bz1 + 4.0, 0, -1, FLOOR - 0.3, 1.6, IRON, 'metal')                     # scala esterna sul retro
    m.block(12.0, FLOOR, bz0 + 0.6, 5.0, 0.9, 0.8, SAND, 'sandbags'); m.block(21.0, FLOOR, bz0 + 0.6, 4.0, 0.9, 0.8, SAND, 'sandbags')   # sacchi sul tetto
    for k, (x, z) in enumerate(((10.0, 22.0), (14.0, 25.0), (20.0, 21.5), (23.0, 25.5))):   # macchinari
        mod = 'sf_macchina' if k % 2 == 0 else 'sf_quadro_rotto'
        m.dressed(mod, x, z, 90.0 * k, (1.8, 1.4, 1.8), MS[mod], RUST, 'metal')
    m.deco('sf_tubi_acqua', 26.75, 21.0, 90.0, (0.8, 2.52, 4.9), IRON, 'metal')                 # tubature sul fianco est
    # ---------------- passerella sospesa fra A (piano di sopra) e B (tetto), sopra il vicolo centrale
    pz = 22.0
    m.block((ax1 + bx0) / 2, FLOOR - 0.3, pz, bx0 - ax1, 0.3, 2.2, IRON, 'metal')
    for s in (1, -1): m.block((ax1 + bx0) / 2, FLOOR, pz + s * 1.05, bx0 - ax1, 1.0, 0.12, IRON, 'metal')   # ringhiere
    m.block(-4.0, 0, pz, 0.5, FLOOR - 0.3, 0.5, IRON, 'metal'); m.block(2.0, 0, pz, 0.5, FLOOR - 0.3, 0.5, IRON, 'metal')   # piloni
    # vicoli: muri e cataste fra i capannoni e il cortile della fonderia
    m.wall_z(-8.0, 30.0, 37.0, 2.6, 0.6, BRICK, 'brick')
    m.wall_z(4.0, 29.0, 36.0, 2.6, 0.6, BRICK, 'brick')
    for (x, z) in ((-11.0, 34.0), (-2.0, 32.5), (31.0, 34.0), (-34.0, 35.0)): m.block(x, 0, z, 2.0, 1.2, 1.6, WOOD, 'wood')
    # ---------------- cortile della fonderia (centro, condiviso): l'altoforno, i crogioli, le casse
    m.block(0, 0, 0, 7.0, 9.0, 7.0, CONC_DARK, 'concrete', m.SHARED)                           # altoforno
    m.block(0, 9.0, 0, 4.0, 4.0, 4.0, RUST, 'metal', m.SHARED)                                 # bocca del forno
    m.block(0, 13.0, 0, 1.6, 6.0, 1.6, IRON, 'metal', m.SHARED)                                 # ciminiera
    for sgn in (1, -1):
        m.dressed('sf_calderone', sgn * 9.0, sgn * -3.0, 0.0 if sgn > 0 else 180.0, (3.0, 2.0, 3.0), MS['sf_calderone'], RUST, 'metal', out=m.SHARED)   # crogioli
        m.block(sgn * 6.0, 0, sgn * 7.0, 6.0, 1.1, 1.2, CONC, 'concrete', m.SHARED)              # banchi di colata
        m.block(sgn * -10.0, 0, sgn * 6.0, 1.4, 1.4, 4.0, IRON, 'metal', m.SHARED)              # lingotti
        m.block(sgn * 14.0, 4.0, 0.0, 8.0, 0.6, 0.6, IRON, 'metal', m.SHARED)                   # tubo alto (sopra la testa)
        m.block(sgn * 18.0, 0, 0.0, 0.6, 4.0, 0.6, IRON, 'metal', m.SHARED)                     # suo sostegno
    for (x, z) in ((-20.0, 8.0), (-15.0, 12.5), (17.0, 10.0), (26.0, 6.0), (-27.0, 4.0), (8.5, 13.0), (-6.0, 11.5)):
        m.block(x, 0, z, 1.6, 1.5, 1.6, WOOD, 'wood')                                          # casse sparse
    m.block(-32.0, 0, 10.0, 5.0, 2.8, 0.6, BRICK, 'brick'); m.block(32.0, 0, 12.0, 0.6, 2.4, 6.0, BRICK, 'brick')
    m.border(HX, HZ)
    m.write('vsbot_fonderia', 'Fonderia di Kessel (5 contro 5)', 'Mappa stretta e verticale: piano di sopra, tetti, passerella.', HX, HZ,
            [0.12, 0.11, 0.1, 1.0], [[-8, 0, 48], [-4, 0, 50], [0, 0, 48], [4, 0, 50], [8, 0, 48]])


# ====================================================================== Arena dei duelli (banco di bilanciamento)
def duel():
    """arena piccola per i duelli 1 contro 1 del banco di bilanciamento (SUN_DUEL): piatta, simmetrica, pochi ripari
    (due muretti, un pilastro, due casse) perche' chi tira da lontano e chi carica abbiano entrambi una possibilita'"""
    m = Map(5)
    HX, HZ = 26.0, 22.0
    m.wall_x(-9.0, -3.0, 5.0, 1.0, 0.7, STONE, 'concrete')
    m.block(7.0, 0, 3.0, 1.6, 1.4, 1.6, WOOD, 'wood')
    m.block(0, 0, 0, 2.0, 3.0, 2.0, CONC, 'concrete', m.SHARED)
    m.border(HX, HZ)
    m.write('duel_arena', 'Arena dei duelli (banco di bilanciamento)', 'Duelli 1 contro 1 del banco SUN_DUEL.', HX, HZ,
            [0.18, 0.16, 0.13, 1.0], [[22, 0, 18]])


if ONLY in ('', 'duel'): duel()
if ONLY in ('', 'piana'): piana()
if ONLY in ('', 'fonderia'): fonderia()
