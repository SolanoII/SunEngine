# Oggetti scansionati di Poly Haven (CC0, pubblico dominio) -> prop delle mappe (Models/Props/ph_<id>.glb).
#
#   python3 Tools/AssetImport/importa_polyhaven.py Sandbox/GameData [id...]
#
# Per ogni oggetto dell'elenco si scarica il glTF a 1k, poi con gltf-transform (serve Node: "npm install" in questa
# cartella una volta): trasformazioni dei nodi applicate e origine al centro della base (bake.mjs), vertici uniti, triangoli ridotti fino al budget (PC deboli: gli oggetti sparsi ne hanno pochi), texture ridotte, tutto
# in un solo .glb, colori di base smorzati verso il grigio (grim.mjs, estetica grimdark). Le misure di Poly Haven sono gia' in metri e con l'asse Y in alto, come il motore.
# Scrive anche Models/Props/scatter.json (come e dove si spargono nelle mappe, con l'ingombro per la collisione: lo
# legge MapLoader) e i crediti in Models/Props/CREDITI_POLYHAVEN.md.
import sys, os, json, subprocess, urllib.request, tempfile, struct, shutil

GD = sys.argv[1]
ONLY = sys.argv[2:]
OUT = os.path.join(GD, 'Models', 'Props')
HERE = os.path.dirname(os.path.abspath(__file__))
# strumenti di Node: in Tools/AssetImport "npm install" (package.json), oppure ASSET_TOOLS_DIR con bake.mjs e node_modules
TOOLS = os.environ.get('ASSET_TOOLS_DIR', HERE)
GT = ['node', os.path.join(TOOLS, 'node_modules', '@gltf-transform', 'cli', 'bin', 'cli.js')]
UA = {'User-Agent': 'SunEngine-AssetImport/1.0'}

# id Poly Haven -> (nome, triangoli massimi, lato texture, solido, dove, densita' per 1000 m2 per mappa)
#   solido: blocca il passaggio e i colpi (blocco nascosto dell'ingombro, anche nella navmesh); se no e' un detrito da
#           vedere (si spegne con l'opzione "Detriti sparsi")
#   dove:   "free" sul terreno libero, "walls" accanto a muri, casse e strutture (al piede, verso l'esterno)
T, P, F = 'vsbot_trincee', 'vsbot_piana', 'vsbot_fonderia'
ASSETS = {
    'dead_tree_trunk':         ('Tronco morto',           6000, 1024, True,  'free',  {T: 0.25, P: 0.2}),
    'dead_tree_trunk_02':      ('Tronco spezzato',        8000, 1024, True,  'free',  {T: 0.12, P: 0.12}),
    'tree_stump_01':           ('Ceppo',                  5000, 1024, True,  'free',  {T: 0.25, P: 0.25}),
    'dry_branches_medium_01':  ('Rami secchi',            2500,  512, False, 'free',  {T: 0.9, P: 0.8}),
    'namaqualand_boulder_05':  ('Masso',                  5000, 1024, True,  'free',  {T: 0.08, P: 0.18}),
    'rock_07':                 ('Sasso',                  1200,  512, False, 'free',  {T: 1.2, P: 1.2, F: 0.5}),
    'namaqualand_stones_01':   ('Pietre',                 1500,  512, False, 'free',  {T: 0.6, P: 0.8, F: 0.3}),
    'wooden_military_crate':   ('Cassa militare',         3000, 1024, True,  'walls', {T: 0.35, P: 0.3, F: 0.35}),
    'old_military_crate':      ('Casse militari aperte',  4000, 1024, True,  'walls', {T: 0.15, P: 0.15, F: 0.2}),
    'ammo_box':                ('Cassetta munizioni',     1500,  512, False, 'walls', {T: 0.6, P: 0.4, F: 0.4}),
    'wooden_crate_02':         ('Baule di legno',         3000, 1024, True,  'walls', {T: 0.1, P: 0.1, F: 0.1}),
    'wooden_barrels_01':       ('Barili sfasciati',       6000, 1024, False, 'free',  {P: 0.08, F: 0.12}),
    'metal_jerrycan_green':    ('Tanica',                 2000,  512, False, 'walls', {T: 0.3, P: 0.3, F: 0.4}),
    'can_rusted':              ('Barattolo arrugginito',   800,  256, False, 'free',  {T: 0.8, P: 0.6, F: 0.6}),
    'old_gas_mask':            ('Maschera antigas',       3000,  512, False, 'none',  {}),
    'rusted_spade_01':         ('Badile arrugginito',     1500,  512, False, 'walls', {T: 0.3, P: 0.1}),
    'old_tyre':                ('Copertone',              3000,  512, False, 'free',  {P: 0.2, F: 0.3}),
    'rusted_wheel_rim_01':     ('Cerchione arrugginito',  2500,  512, False, 'free',  {P: 0.15, F: 0.25}),
    'concrete_road_barrier':   ('Blocco di cemento',      2500, 1024, True,  'free',  {P: 0.15, F: 0.2}),
    'old_military_compressor': ('Compressore',            8000, 1024, True,  'walls', {F: 0.1}),
    'Lantern_01':              ('Lanterna',               3000,  512, False, 'walls', {T: 0.25, P: 0.1, F: 0.1}),
    'hanging_industrial_lamp': ('Lampada industriale',    4000,  512, False, 'none',  {}),
    # secondo blocco: rottami, attrezzi e macchine (fonderia), legno morto
    'Barrel_01':               ('Fusto di metallo',       2000,  512, True,  'walls', {T: 0.15, P: 0.15, F: 0.35}),
    'barrel_03':               ('Fusto arrugginito',      1500,  512, True,  'free',  {T: 0.1, P: 0.15, F: 0.25}),
    'barrel_stove':            ('Bidone-braciere',        4000,  512, True,  'walls', {T: 0.1, F: 0.15}),
    'concrete_road_barrier_02':('Barriera di cemento',    3000, 1024, True,  'free',  {P: 0.12, F: 0.2}),
    'wooden_crate_01':         ('Cassa di legno',         2500,  512, True,  'walls', {T: 0.2, P: 0.2, F: 0.2}),
    'medical_box':             ('Cassetta medica',        1500,  512, False, 'walls', {T: 0.15, P: 0.1, F: 0.1}),
    'stick_grenade':           ('Granata a manico',        800,  256, False, 'free',  {T: 0.25, P: 0.15}),
    'picke_dirty_01':          ('Piccone',                1500,  512, False, 'walls', {T: 0.2, P: 0.1, F: 0.1}),
    'sledgehammer_01':         ('Mazza',                  1200,  512, False, 'walls', {T: 0.1, F: 0.15}),
    'wooden_bucket_01':        ('Secchio di legno',       2000,  512, False, 'walls', {T: 0.15, P: 0.1}),
    'kite_shield':             ('Scudo spezzato',         3000,  512, False, 'free',  {T: 0.08, P: 0.1}),
    'propane_tank':            ('Bombola',                2000,  512, False, 'walls', {F: 0.25}),
    'small_lpg_tank':          ('Bombola grande',         3000,  512, True,  'walls', {F: 0.15}),
    'portable_generator':      ('Generatore',             5000, 1024, True,  'walls', {F: 0.12, T: 0.04}),
    'utility_box_02':          ('Quadro elettrico',       2500,  512, True,  'walls', {F: 0.15}),
    'metal_trash_can':         ('Cassone di metallo',     4000, 1024, True,  'walls', {F: 0.1}),
    'worn_metal_rack':         ('Scaffale di ferro',      3000,  512, True,  'walls', {F: 0.12}),
    'old_drill_press':         ('Trapano a colonna',      5000, 1024, True,  'walls', {F: 0.08}),
    'tool_cart':               ('Carrello degli attrezzi',5000, 1024, True,  'walls', {F: 0.08}),
    'water_manhole_cover':     ('Tombino',                1000,  512, False, 'free',  {F: 0.15}),
    'tree_stump_02':           ('Ceppo con radici',       6000, 1024, True,  'free',  {T: 0.15, P: 0.15}),
    'dead_quiver_trunk':       ('Fusto secco',            5000, 1024, True,  'free',  {T: 0.12, P: 0.15}),
    'dead_quiver_branch_01':   ('Ramo secco',             2000,  512, False, 'free',  {T: 0.5, P: 0.5}),
    'namaqualand_boulders_01': ('Massi piccoli',          5000, 1024, False, 'free',  {T: 0.15, P: 0.25, F: 0.1}),
}

# tinta grimdark (grim.mjs): saturazione dei colori di base, 1 = come l'originale. Default GRIM_SAT; piu' bassa per
# quelli dai colori accesi (fusti rossi, bombole, cassetta medica, generatore giallo...)
GRIM_SAT = 0.5
GRIM = {'Barrel_01': 0.3, 'propane_tank': 0.3, 'small_lpg_tank': 0.3, 'medical_box': 0.25, 'portable_generator': 0.3,
        'kite_shield': 0.35, 'namaqualand_boulder_05': 0.35, 'metal_jerrycan_green': 0.6, 'Lantern_01': 0.7}

# modellati in piedi: si coricano a terra
LAY = {'stick_grenade', 'picke_dirty_01', 'sledgehammer_01', 'kite_shield', 'old_tyre', 'rusted_wheel_rim_01'}


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()


def gt(*args):
    subprocess.run(GT + list(args), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def glb_info(path):
    # triangoli e ingombro (dagli accessor POSITION: min/max) del .glb
    data = open(path, 'rb').read()
    n = struct.unpack_from('<I', data, 12)[0]
    j = json.loads(data[20:20 + n])
    tris, lo, hi = 0, [1e9] * 3, [-1e9] * 3
    nodes = j.get('nodes', [])
    for m in j.get('meshes', []):
        for p in m['primitives']:
            if 'indices' in p: tris += j['accessors'][p['indices']]['count'] // 3
            a = j['accessors'][p['attributes']['POSITION']]
            lo = [min(x, y) for x, y in zip(lo, a['min'])]
            hi = [max(x, y) for x, y in zip(hi, a['max'])]
    # (dopo bake.mjs i nodi non hanno trasformazioni: i vertici sono gia' nel posto giusto)
    return tris, lo, hi


def main():
    os.makedirs(OUT, exist_ok=True)
    cat_path = os.path.join(OUT, 'scatter.json')
    cat = json.load(open(cat_path)) if os.path.exists(cat_path) else {'comment': '', 'assets': {}}
    cat['comment'] = ("Oggetti sparsi nelle mappe (Tools/AssetImport/importa_polyhaven.py, non modificare a mano: rilancia lo "
                      "script). size = ingombro in metri (x, y, z) per la collisione; density = quanti ogni 1000 m2 per mappa; "
                      "place: free = terreno libero, walls = al piede di muri e strutture, none = solo a mano.")
    credits = ['# Crediti dei prop scansionati', '', 'CC0 (pubblico dominio), da Poly Haven. Convertiti da `Tools/AssetImport/importa_polyhaven.py`.', '']
    for pid, (name, maxTris, tex, solid, place, dens) in ASSETS.items():
        oid = 'ph_' + pid.lower()
        credits.append(f'- `{oid}`: {name} - Poly Haven, https://polyhaven.com/a/{pid}')
        if ONLY and pid not in ONLY: continue
        with tempfile.TemporaryDirectory() as tmp:
            files = json.loads(get(f'https://api.polyhaven.com/files/{pid}'))
            g = files['gltf']['1k']['gltf']
            src = os.path.join(tmp, pid + '.gltf')
            open(src, 'wb').write(get(g['url']))
            for rel, inf in g.get('include', {}).items():
                dst = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, 'wb').write(get(inf['url']))
            a = os.path.join(tmp, 'a.glb'); b = os.path.join(tmp, 'b.glb')
            gt('copy', src, b)
            subprocess.run(['node', os.path.join(TOOLS, 'bake.mjs'), b, a] + (['lay'] if pid in LAY else []), check=True)   # trasformazioni nei vertici, origine alla base
            gt('weld', a, b)
            tris, _, _ = glb_info(b)
            if tris > maxTris:
                for err in ('0.02', '0.2'):   # prima con poco errore; se non basta (forme molto dettagliate) si lascia andare
                    gt('simplify', b, a, '--ratio', f'{maxTris / tris:.4f}', '--error', err, '--lock-border', 'false')
                    if glb_info(a)[0] <= maxTris * 1.5: break
                shutil.copy(a, b)
            gt('resize', b, a, '--width', str(tex), '--height', str(tex))
            gt('prune', a, b)
            subprocess.run(['node', os.path.join(TOOLS, 'grim.mjs'), b, a, str(GRIM.get(pid, GRIM_SAT))], check=True)
            shutil.copy(a, b)
            out = os.path.join(OUT, oid + '.glb')
            shutil.copy(b, out)
            t2, lo, hi = glb_info(out)
            size = [round(h - l, 3) for l, h in zip(lo, hi)]
            print(f'{oid}: {tris} -> {t2} triangoli, {os.path.getsize(out) // 1024} KB, ingombro {size}, base {round(lo[1], 3)}')
            cat['assets'][oid] = {'name': name, 'solid': solid, 'place': place, 'size': size,
                                  'min': [round(v, 3) for v in lo], 'density': dens}
    # tolti dall'elenco: via dal catalogo e dalla cartella
    keep = {'ph_' + pid.lower() for pid in ASSETS}
    for oid in [k for k in cat['assets'] if k.startswith('ph_') and k not in keep]:
        del cat['assets'][oid]
        if os.path.exists(os.path.join(OUT, oid + '.glb')): os.remove(os.path.join(OUT, oid + '.glb'))
        print('tolto', oid)
    json.dump(cat, open(cat_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, 'CREDITI_POLYHAVEN.md'), 'w', encoding='utf-8').write('\n'.join(credits) + '\n')


if __name__ == "__main__":
    main()
