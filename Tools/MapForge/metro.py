# Quarta mappa del Vs Bot 5 contro 5: "Scalo di Tiefenbahn", lo scalo sventrato della ferrovia sotterranea.
#
#   python3 Tools/MapForge/metro.py           -> Sandbox/GameData/Maps/vsbot_metro.json
#
# Una trincea ferroviaria fra muri di contenimento alti 8 m. Tre corsie:
#   - galleria: su un fianco una galleria a tubbing di ghisa lunga 33 m (tre anelli da 11 m), sepolta in un cassone di
#     cemento, con i portali stagni alle due bocche. Corridoio stretto e buio: mischia e agguati.
#   - binari: al centro due binari con le carrozze deragliate come ripari, i portali della sopraelevata crollata
#     (pilastri e trave) e le macerie di cemento. Viste lunghe lungo z.
#   - officina: sull'altro fianco generatore, pompa, cisterna, quadri elettrici, scaffali e casse: ripari a ogni passo.
# Simmetrica (rotazione di 180 gradi) come le altre: la galleria della squadra 0 e' a -x, quella della squadra 1 a +x.
#
# I pezzi della metropolitana (metro_*) vengono dal pacchetto Fab "Modular Subway Tunnels" e non stanno nel repository:
# si fanno con Tools/ModelForge/fab/subway.py. I loro blocchi di collisione hanno "stand_in": se il modello manca, il gioco
# disegna il blocco al suo posto (niente muri invisibili). Le figure fatte da noi (concrete_rubble, sandbag_wall...) ci
# sono sempre. I blocchi sono collisioni e navmesh (position.y = base del blocco); gradini al massimo 0.35 m.
import json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

CONC = [0.3, 0.3, 0.31, 1]
CONC_DARK = [0.22, 0.22, 0.23, 1]
IRON = [0.2, 0.19, 0.19, 1]
RUST = [0.32, 0.21, 0.15, 1]
WOOD = [0.33, 0.24, 0.16, 1]
SAND = [0.55, 0.5, 0.38, 1]
RUBBLE = [0.42, 0.4, 0.37, 1]

HX, HZ = 34.0, 64.0
SEG = 11.0          # un anello di tubbing
RAIL_SEG = 6.0      # un pezzo di binario


class Map:
    def __init__(self):
        self.S, self.SHARED = [], []

    def block(self, x, y, z, sx, sy, sz, color, material=None, out=None, **kw):
        b = {'type': 'block', 'position': [round(x, 3), round(y, 3), round(z, 3)], 'scale': [round(sx, 3), round(sy, 3), round(sz, 3)], 'color': color}
        if material: b['material'] = material
        b.update(kw)
        (self.S if out is None else out).append(b)

    def prop(self, model, x, z, yaw=0.0, scale=1.0, y=0.0, out=None):
        p = {'type': 'prop', 'model': model, 'position': [round(x, 3), round(y, 3), round(z, 3)], 'yaw': round(yaw, 1)}
        p['scale'] = [round(v, 3) for v in scale] if isinstance(scale, (list, tuple)) else round(scale, 3)
        (self.S if out is None else out).append(p)

    def solid(self, model, x, z, size, yaw=0.0, y=0.0, color=IRON, material='metal', out=None):
        """prop con la sua collisione: size = (lungo x, alto, lungo z) del modello a yaw 0; ruotato di 90 si scambiano"""
        sx, sy, sz = size
        if round(yaw) % 180 == 90: sx, sz = sz, sx
        self.prop(model, x, z, yaw, y=y, out=out)
        self.block(x, 0, z, sx, sy + y, sz, color, material, out, hidden=True, stand_in=model)

    def wall_x(self, x0, x1, z, h, t, color, material, gaps=(), gap_w=1.8, out=None):
        cur = x0
        for g in sorted(gaps):
            if g - gap_w / 2 - cur > 0.2: self.block((cur + g - gap_w / 2) / 2, 0, z, g - gap_w / 2 - cur, h, t, color, material, out)
            cur = g + gap_w / 2
        if x1 - cur > 0.2: self.block((cur + x1) / 2, 0, z, x1 - cur, h, t, color, material, out)

    def tunnel(self, xc, z0, z1):
        """galleria a tubbing lungo z da z0 a z1 (multipli di 11 m), interrata in un cassone di cemento.
        Sezione dei tubbing (Tools/ModelForge/fab/subway.py): luce 6.2 m a terra, 8 m a 2-3 m d'altezza, volta a 6.4 m,
        esterno largo 8.4 m e alto 6.7. Dentro la sagoma della ghisa e' fatta di blocchi nascosti a gradoni."""
        L = z1 - z0; zm = (z0 + z1) / 2
        n = round(L / SEG)
        for k in range(n):
            zc = z0 + SEG * (k + 0.5)
            self.prop('metro_tubing', xc, zc, 90.0)
            self.prop('metro_floor', xc, zc, 90.0)
        for k in range(int(L // RAIL_SEG)):
            self.prop('metro_rail', xc, z0 + RAIL_SEG * (k + 0.5) + (L % RAIL_SEG) / 2, 90.0)
        self.block(xc, 0, zm, 2.7, 0.2, L, IRON, 'metal', hidden=True)                  # binario: ci si cammina sopra
        # cassone di cemento: si vede da fuori e ferma da fuori (le bocche restano aperte)
        for s in (-1, 1):
            self.block(xc + s * 4.85, 0, zm, 1.3, 7.8, L, CONC, 'concrete')
        self.block(xc, 6.8, zm, 11.0, 1.0, L, CONC, 'concrete')
        # dentro: la ghisa a gradoni (nascosta)
        for s in (-1, 1):
            self.block(xc + s * 3.7, 0.0, zm, 1.0, 0.6, L, IRON, 'metal', hidden=True)    # piede: da 3.2 a 4.2
            self.block(xc + s * 4.0, 0.6, zm, 0.4, 3.8, L, IRON, 'metal', hidden=True)    # fianco: da 3.8 a 4.2
            self.block(xc + s * 3.7, 4.4, zm, 1.0, 0.9, L, IRON, 'metal', hidden=True)    # reni della volta
            self.block(xc + s * 3.2, 5.3, zm, 2.0, 0.7, L, IRON, 'metal', hidden=True)
        self.block(xc, 6.0, zm, 8.4, 0.8, L, IRON, 'metal', hidden=True)                 # chiave della volta
        # portali stagni alle due bocche: il varco e' largo 4.8 m e alto 4.3 (spostato di 0.3 m nel modello: qui si
        # rimette in asse), il resto del portale e' muro
        for zp, yaw, dx in ((z0 - 0.28, 0.0, -0.3), (z1 + 0.28, 180.0, 0.3)):
            self.prop('metro_portal', xc + dx, zp, yaw)
            for s in (-1, 1):
                self.block(xc + s * 3.3, 0, zp, 1.8, 4.3, 0.55, CONC, 'concrete', hidden=True)
            self.block(xc, 4.3, zp, 8.4, 2.2, 0.55, CONC, 'concrete', hidden=True)

    def write(self, mid, name, comment, spawns0):
        def rotated(e):
            e = json.loads(json.dumps(e))
            p = e['position']; p[0] = -p[0]; p[2] = -p[2]
            if e['type'] == 'prop': e['yaw'] = round((e.get('yaw', 0.0) + 180.0) % 360.0, 1)
            return e
        structures = self.S + [rotated(e) for e in self.S] + self.SHARED
        data = {
            'id': mid, 'name': name,
            'comment': f"Generata da Tools/MapForge/metro.py (non modificare a mano: rilancia lo script). {comment} "
                       "Simmetrica (rotazione di 180 gradi). player_spawn_points = squadra 0 (base a +z), enemy_spawn_points = squadra 1 (base a -z).",
            'terrain': {'size': [HX * 2, 1.0, HZ * 2], 'color': [0.11, 0.1, 0.09, 1.0], 'skirt': 60.0, 'holes': []},
            'scatter_props': False,
            'player_spawn_points': [list(p) for p in spawns0],
            'enemy_spawn_points': [[-p[0], p[1], -p[2]] for p in spawns0],
            'structures': structures,
        }
        out = os.path.join(ROOT, 'Sandbox/GameData/Maps', mid + '.json')
        json.dump(data, open(out, 'w'), indent=1)
        nb = sum(1 for e in structures if e['type'] == 'block')
        print(f'scritta {out}: {nb} blocchi, {len(structures) - nb} prop')


def metro():
    m = Map()
    # muri di contenimento della trincea ferroviaria (tutto attorno, alti 8 m)
    m.block(-HX - 1.0, 0, 0, 2.0, 8.0, HZ * 2 + 4, CONC_DARK, 'concrete', m.SHARED)
    m.block(HX + 1.0, 0, 0, 2.0, 8.0, HZ * 2 + 4, CONC_DARK, 'concrete', m.SHARED)
    m.block(0, 0, -HZ - 1.0, HX * 2, 8.0, 2.0, CONC_DARK, 'concrete', m.SHARED)
    m.block(0, 0, HZ + 1.0, HX * 2, 8.0, 2.0, CONC_DARK, 'concrete', m.SHARED)

    # --- base (z da 50 a 63): muro con tre varchi, la porta stagna murata sul fondo, casse
    m.wall_x(-33.0, 33.0, 50.0, 2.4, 0.8, CONC, 'concrete', (-15.0, 0.0, 15.0), 3.2)
    m.prop('metro_portal', -0.3, 62.7, 0.0); m.block(0.0, 0, 62.7, 8.1, 6.3, 0.6, CONC, 'concrete', hidden=True)   # porta murata
    for (x, z) in ((-7.0, 52.0), (7.0, 52.0)):
        m.solid('metro_crate_long', x, z, (1.57, 0.79, 0.79), 0.0, color=WOOD, material='wood')
        m.solid('metro_crate', x + 0.4, z + 0.05, (0.79, 0.79, 0.79), 10.0, y=0.79, color=WOOD, material='wood')
    m.solid('metro_shelving', -24.0, 61.5, (2.46, 2.52, 0.86), 0.0, color=WOOD, material='wood')
    m.solid('metro_shelving', 24.0, 61.5, (2.46, 2.52, 0.86), 0.0, color=WOOD, material='wood')

    # --- corsia della galleria (-x): 33 m di tubbing, dalla base fino al centro
    m.tunnel(-27.5, 5.5, 38.5)
    m.block(-17.0, 0, 30.0, 4.0, 1.0, 0.8, SAND, 'sandbags')          # sacchi davanti alla bocca della galleria
    m.block(-15.5, 0, 12.0, 0.8, 1.0, 4.0, SAND, 'sandbags')
    m.prop('concrete_rubble', -17.0, 21.0, 70.0, 1.1); m.block(-17.0, 0, 21.0, 2.4, 0.9, 2.8, RUBBLE, 'rubble', hidden=True)

    # binario di raccordo fra la galleria e i binari principali, con due carri fermi; barriere di cemento
    for k in range(6):
        m.prop('metro_rail', -13.0, 9.0 + RAIL_SEG * (k + 0.5), 90.0)
    m.block(-13.0, 0, 27.0, 2.7, 0.2, 36.0, IRON, 'metal', hidden=True)
    m.solid('metro_wagon_b', -13.0, 31.0, (6.3, 3.29, 2.35), 90.0, y=0.2, color=RUST)
    m.solid('metro_flatcar', -13.0, 17.5, (6.3, 2.08, 2.16), 90.0, y=0.2, color=RUST)
    for (x, z, sx, sz) in ((-19.0, 44.0, 3.0, 0.6), (-8.5, 6.5, 0.6, 3.0), (-19.5, 6.0, 3.0, 0.6), (-8.5, 22.0, 0.6, 3.0)):
        m.block(x, 0, z, sx, 1.1, sz, CONC, 'concrete')
    m.prop('metro_pillar', -20.0, 14.0, 0.0, [1.0, 0.45, 1.0]); m.block(-20.0, 0, 14.0, 0.63, 3.8, 0.63, CONC, 'concrete', hidden=True)   # pilastro mozzo

    # --- corsia dei binari (centro): due binari lungo z, carrozze deragliate
    for x in (-4.0, 4.0):
        for k in range(8):
            m.prop('metro_rail', x, RAIL_SEG * (k + 0.5), 90.0)
        m.block(x, 0, 24.0, 2.7, 0.2, 48.0, IRON, 'metal', hidden=True)
    m.solid('metro_wagon', -4.0, 14.0, (6.3, 3.36, 2.3), 90.0, y=0.2, color=RUST)
    m.solid('metro_wagon_b', 4.0, 27.0, (6.3, 3.29, 2.35), 90.0, y=0.2, color=RUST)
    m.solid('metro_flatcar', -4.0, 36.0, (6.3, 2.08, 2.16), 90.0, y=0.2, color=RUST)
    m.solid('metro_wagon', 8.0, 44.0, (6.3, 3.36, 2.3), 90.0, color=RUST)           # spinta fuori dai binari
    m.prop('concrete_rubble', 10.0, 18.0, 200.0, 1.25); m.block(10.0, 0, 18.0, 3.0, 1.1, 3.4, RUBBLE, 'rubble', hidden=True)
    m.prop('concrete_rubble', -10.0, 44.0, 20.0, 0.9); m.block(-10.0, 0, 44.0, 2.2, 0.8, 2.6, RUBBLE, 'rubble', hidden=True)

    # --- corsia dell'officina (+x): macchine, quadri, casse
    m.solid('metro_generator', 20.0, 22.0, (5.27, 2.03, 2.35), 90.0)
    m.solid('metro_pump', 25.5, 33.5, (5.06, 2.6, 2.89), 0.0)
    m.solid('metro_cistern', 17.0, 41.0, (7.38, 3.33, 3.16), 90.0)
    m.solid('metro_fan', 30.5, 44.0, (2.39, 2.97, 2.08), 0.0)
    for k, z in enumerate((16.5, 17.6, 18.7)):
        m.solid('metro_control', 32.6, z, (1.01, 1.96, 0.41), 270.0)
    m.solid('metro_panel', 32.7, 27.0, (0.95, 2.02, 0.33), 270.0)
    m.solid('metro_panel', 32.7, 28.1, (0.95, 2.02, 0.33), 270.0)
    m.solid('metro_shelving', 30.0, 8.0, (2.46, 2.52, 0.86), 90.0, color=WOOD, material='wood')
    for (x, z, yaw) in ((13.5, 12.5, 0.0), (14.4, 12.5, 8.0), (13.9, 13.4, -6.0), (26.0, 13.0, 0.0), (24.5, 46.5, 15.0)):
        m.solid('metro_crate', x, z, (0.79, 0.79, 0.79), yaw, color=WOOD, material='wood')
    m.solid('metro_crate_long', 26.0, 14.2, (1.57, 0.79, 0.79), 0.0, color=WOOD, material='wood')
    m.solid('metro_crate', 26.0, 14.2, (0.79, 0.79, 0.79), 0.0, y=0.79, color=WOOD, material='wood')
    m.block(22.0, 0, 3.5, 4.0, 1.0, 0.8, SAND, 'sandbags')
    m.solid('metro_shelving', 20.5, 30.0, (2.46, 2.52, 0.86), 0.0, color=WOOD, material='wood')       # corsie fra gli scaffali
    m.solid('metro_shelving', 23.0, 30.0, (2.46, 2.52, 0.86), 0.0, color=WOOD, material='wood')
    m.solid('metro_shelving', 20.5, 34.5, (2.46, 2.52, 0.86), 0.0, color=WOOD, material='wood')
    m.block(28.5, 0, 24.0, 0.8, 1.0, 4.0, SAND, 'sandbags')
    m.block(14.0, 0, 30.0, 0.6, 1.1, 3.0, CONC, 'concrete'); m.block(16.0, 0, 7.5, 3.0, 1.1, 0.6, CONC, 'concrete')
    for (x, z, yaw) in ((22.0, 39.5, 0.0), (22.8, 39.6, 12.0), (19.5, 16.0, -8.0)):
        m.solid('metro_crate', x, z, (0.79, 0.79, 0.79), yaw, color=WOOD, material='wood')
    m.solid('metro_crate_long', 18.5, 16.2, (1.57, 0.79, 0.79), 90.0, color=WOOD, material='wood')

    # --- centro (condiviso): la sopraelevata crollata, due portali di pilastri e trave, e le macerie
    for sx in (-1, 1):
        for px in (8.32, 12.18):
            m.solid('metro_pillar', sx * px, 0.0, (0.63, 8.3, 0.63), 0.0, color=CONC, material='concrete', out=m.SHARED)
        m.prop('metro_beam', sx * 10.25, 0.0, 0.0, y=8.3 - 1.47, out=m.SHARED)          # trave in cima ai pilastri
    m.prop('concrete_rubble', 0.0, 0.0, 35.0, 1.3, out=m.SHARED); m.block(0.0, 0, 0.0, 3.2, 1.1, 2.8, RUBBLE, 'rubble', m.SHARED, hidden=True)
    m.prop('concrete_rubble', 10.0, -0.5, 160.0, 1.0, out=m.SHARED); m.block(10.0, 0, -0.5, 2.6, 0.9, 2.2, RUBBLE, 'rubble', m.SHARED, hidden=True)
    m.prop('concrete_rubble', -10.0, 0.5, 340.0, 1.0, out=m.SHARED); m.block(-10.0, 0, 0.5, 2.6, 0.9, 2.2, RUBBLE, 'rubble', m.SHARED, hidden=True)

    m.write('vsbot_metro', 'Scalo di Tiefenbahn (5 contro 5)',
            'Trincea ferroviaria fra muri alti: galleria a tubbing su un fianco, binari con le carrozze al centro, officina sull\'altro fianco.',
            [[-8, 0, 57], [-4, 0, 59], [0, 0, 57], [4, 0, 59], [8, 0, 57]])


metro()
