# Modelli scaricati da Sketchfab (CC-BY e CC0, gratuiti) -> prop delle mappe (Models/Props/sf_<id>.glb).
#
#   python3 Tools/AssetImport/importa_sketchfab.py Sandbox/GameData <cartella con i .glb> [id...]
#
# I file si scaricano dal sito (serve un account, "Download 3D Model" -> GLB 1k) e si chiamano
# sf_<nome>__<codice del modello>.glb: il codice dice di quale modello si tratta. Ogni modello passa per gli stessi
# strumenti di importa_polyhaven.py (bake.mjs, gltf-transform, grim.mjs), con in piu':
#   - misure: su Sketchfab ognuno usa le sue (centimetri, pollici, a caso): "scale" le moltiplica, "fit" porta il
#     lato piu' lungo a quei metri;
#   - raccolte (lapidi, statue, attrezzi, travi in un solo file): "split" le divide in un prop per pezzo (split.mjs);
#   - "lay" corica a terra gli oggetti modellati in piedi;
#   - scansioni che simplify non riduce (UV a pezzetti): sloppy.mjs; oggetti sotto i 3 m: texture a 512.
# Licenze: CC-BY chiede di citare l'autore. I crediti vanno in Models/Props/CREDITI_SKETCHFAB.md (e nei crediti del
# gioco). Il catalogo con titolo, autore e licenza di ogni modello e' in sketchfab.json, accanto a questo script.
import sys, os, json, subprocess, tempfile, shutil, re, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
GD, SRC = sys.argv[1], sys.argv[2]
ONLY = sys.argv[3:]
OUT = os.path.join(GD, 'Models', 'Props')
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.environ.get('ASSET_TOOLS_DIR', HERE)
GT = ['node', os.path.join(TOOLS, 'node_modules', '@gltf-transform', 'cli', 'bin', 'cli.js')]
META = json.load(open(os.path.join(HERE, 'sketchfab.json'), encoding='utf-8'))

T, P, F, M = 'vsbot_trincee', 'vsbot_piana', 'vsbot_fonderia', 'vsbot_metro'
# codice Sketchfab -> (id, nome, misure, opzioni, triangoli massimi, lato texture, solido, dove, densita' per 1000 m2)
#   misure: ('fit', metri del lato piu' lungo) oppure ('scale', fattore); opzioni: 'split', 'lay', e per le raccolte
#   'min=m' (si tengono i pezzi con il lato piu' lungo di almeno m metri) e 'mind=m' (il lato piu' corto almeno m)
#   dove: free / walls / none (none = solo a mano, nell'editor delle mappe)
ASSETS = {
    # trincee e campo
    'cfa712e8851a4881989ea890bfc6910e': ('riccio_ceco',        'Riccio ceco',             ('fit', 1.8),  '',      2500, 1024, True,  'free',  {T: 0.12, P: 0.08}),
    'a99f8daa113a4439b24869e41643ecb4': ('cavallo_frisia',     'Cavallo di Frisia',       ('fit', 4.0),  '',      2500, 1024, True,  'free',  {T: 0.1, P: 0.06}),
    '0a61ae606efb493f94b9f126d2273d1e': ('barricata_punte',    'Barricata a punte',       ('fit', 2.6),  '',      5000, 1024, True,  'free',  {T: 0.08, P: 0.06}),
    '0b8ae84babcf402ebc55e1b55d4a84a3': ('reticolato',         'Reticolato',              ('scale', 1),  '',      6000, 1024, True,  'free',  {T: 0.03, P: 0.03}),
    '593800671c8e45eca93b8b7c765c0f77': ('sacchi_barriera',    'Barriera di sacchi',      ('fit', 4.0),  '',      5000, 1024, True,  'free',  {T: 0.15, P: 0.1}),
    '07c4a89f45824a52b6c6055b615b11e6': ('sacchi_mucchio',     'Mucchio di sacchi',       ('fit', 3.5),  '',      5000, 1024, True,  'free',  {T: 0.12, P: 0.08}),
    '6de05c8525cd4498b4f7f31e7a7c132a': ('sacchi_angolo',      'Angolo di sacchi',        ('fit', 1.7),  '',      5000, 1024, True,  'free',  {T: 0.12, P: 0.06}),
    'd52b9c947f994d528e872f71a1cabba1': ('sacco_juta',         'Sacco di juta',           ('fit', 0.7),  '',      2000,  512, False, 'walls', {T: 0.25, P: 0.15, F: 0.1}),
    '6a834e917e4f4194a29e9f66e6915d8a': ('cassa_munizioni',    'Cassa di munizioni',      ('fit', 0.9),  '',      2000, 1024, True,  'walls', {T: 0.2, P: 0.1, M: 0.05}),
    'd5d50decc3464768ad979bbee29e51af': ('cassa_guerra',       'Cassa da guerra',         ('fit', 0.8),  '',      3000, 1024, True,  'walls', {T: 0.15, P: 0.1}),
    'e8566467ba3f4dffb686a669add07b3f': ('cassa_armi',         'Cassa di armi',           ('fit', 0.9),  '',      3000, 1024, True,  'walls', {T: 0.12, M: 0.05}),
    'ea28a6a5dc554a6a92653a80b9acca34': ('granata_artiglieria','Granata d\'artiglieria',  ('fit', 0.7),  '',      1500,  512, False, 'free',  {T: 0.3, P: 0.15}),
    'b087652da1b6446c856494df7804503c': ('mina',               'Mina anticarro',          ('fit', 0.3),  '',      1500,  512, False, 'free',  {T: 0.15, P: 0.1}),
    'a2338f3c15a94b75948b966cf141ae7a': ('elmo_piatto',        'Elmo a piatto',           ('fit', 0.32), '',      2000,  512, False, 'free',  {T: 0.25, P: 0.12}),
    'dd42667505104df8b3de54ecbbac08ec': ('pala_trincea',       'Pala da trincea',         ('fit', 0.75), '',      1200,  512, False, 'free',  {T: 0.2, P: 0.1}),
    'be9b034525c246cebab3620acb5a8027': ('caduto',             'Caduto sotto il telo',    ('fit', 1.85), '',      1500, 1024, False, 'free',  {T: 0.12, P: 0.06}),
    'dd6ee450adfc400c91c524e74ed28de9': ('cingoli',            'Cingoli e rottami',       ('fit', 3.6),  '',      8000, 1024, True,  'free',  {T: 0.04, P: 0.05}),
    '4579db0196964cca89d322bfb930f67d': ('locomotiva_trincea', 'Locomotiva da trincea',   ('fit', 4.5),  '',     10000, 1024, True,  'free',  {T: 0.02, M: 0.03}),
    # rovine e cimiteri
    'a61ea99ff8da40c8998741afb8a57a84': ('mattoni_mucchio',    'Mucchio di mattoni',      ('fit', 2.4),  '',      3000, 1024, False, 'free',  {P: 0.12, F: 0.1, M: 0.06}),
    '574936e3c130421e97e503c8dba2e5d5': ('mattoni_macerie',    'Macerie di mattoni',      ('fit', 4.0),  '',      6000, 1024, False, 'free',  {P: 0.05, F: 0.04}),
    '194bec2429da4b74b3926ac981616da8': ('cemento_macerie',    'Macerie di cemento',      ('fit', 2.4),  '',      6000, 1024, True,  'free',  {P: 0.1, F: 0.12, M: 0.08}),
    '87687f3171cb4474b1885bfba33f1020': ('asfalto_macerie',    'Asfalto e cemento rotti', ('fit', 2.0),  '',      5000, 1024, False, 'free',  {P: 0.12, F: 0.12, M: 0.08}),
    'fa6b7acf284041428b8a0fbe9fd5e762': ('colonna_pietra',     'Colonna di pietra',       ('fit', 1.6),  '',      4000, 1024, True,  'free',  {P: 0.05}),
    '78882f19551b41fdb740cd1d78c62aae': ('pilastro_cemento',   'Pilastro di cemento',     ('fit', 3.0),  '',      5000, 1024, True,  'free',  {P: 0.04, F: 0.05, M: 0.04}),
    '2e87f00f53b447a58c87f4eee9801e0b': ('muro_crollato',      'Muro crollato',           ('fit', 2.8),  '',      4000, 1024, True,  'free',  {P: 0.05, F: 0.05}),
    'ad241cfdc0f249749b3fd3a3717cacad': ('chiesa_rovina',      'Rovina di chiesa',        ('fit', 16.0), '',     12000, 1024, True,  'none',  {}),
    '4797a1710dd84e1cbe7a25585e4d3f20': ('angelo',             'Angelo di pietra',        ('fit', 1.9),  'split', 6000, 1024, True,  'walls', {P: 0.04}),
    '8ac9f760bc7e4931a491d56a57986199': ('statua',             'Statua',                  ('fit', 1.7),  'split mind=0.25', 3000, 1024, True,  'walls', {P: 0.03}),
    'cb31805592fc4a4a99d9a294cbe50694': ('gargoyle',           'Gargoyle',                ('fit', 1.0),  '',      6000, 1024, True,  'walls', {P: 0.03, F: 0.02}),
    'f6a0f3a5057e4d66b14f4dbce03218f3': ('statua_giacente',    'Statua giacente',         ('fit', 1.8),  '',      6000, 1024, True,  'free',  {P: 0.03}),
    '216711532d5a4078b9c0d5020af01eb1': ('lapide',             'Lapide',                  ('scale', 0.01), 'split', 1000, 512, True, 'free',  {P: 0.08, T: 0.03}),
    'ae35b6086e0b45d3941a61086b5e3d10': ('croce',              'Croce',                   ('scale', 0.01), 'split', 1000, 512, False, 'free', {T: 0.06, P: 0.06}),
    'deac0035a6f4445a8cf720b84b8bdec9': ('gabbia',             'Gabbia arrugginita',      ('fit', 1.4),  '',      5000, 1024, True,  'walls', {P: 0.03, F: 0.03}),
    'f7f218975c8449c48c41b4c096f8a5b7': ('gancio',             'Gancio da macellaio',     ('fit', 0.25), 'lay',    800,  256, False, 'walls', {F: 0.06}),
    '9dc8e9f790484ac3a2ec5a89e0d0f623': ('reliquiario',        'Reliquiario',             ('fit', 0.7),  '',      4000, 1024, True,  'walls', {P: 0.03, T: 0.02}),
    # fonderia e officina
    '6062d49e2897428da70b2c3e4878bc9d': ('caldaia',            'Caldaia',                 ('fit', 3.0),  '',      8000, 1024, True,  'walls', {F: 0.05}),
    '2f5d5647fc3a413ea195934209bfa983': ('stufa',              'Stufa con camino',        ('fit', 2.2),  '',      2000, 1024, True,  'walls', {F: 0.06, T: 0.03}),
    'd80b52dc800e4c76b6b27749bbd8e782': ('maglio',             'Maglio a vapore',         ('fit', 3.45), '',     10000, 1024, True,  'walls', {F: 0.04}),
    '2cd85a013c69451781fb207b5c2f3e22': ('argano',             'Argano',                  ('fit', 2.2),  '',      8000, 1024, True,  'walls', {F: 0.06}),
    'e1aa6b17ff2a4f7d9b7be67756e12848': ('macchina',           'Macchina arrugginita',    ('fit', 2.2),  '',      6000, 1024, True,  'walls', {F: 0.06}),
    '20defba0caf04a5d9e589bf5a1ac4adf': ('quadro_rotto',       'Quadro elettrico rotto',  ('fit', 1.4),  '',      4000, 1024, True,  'walls', {F: 0.08, M: 0.06}),
    '41cb527dd5b340878799559d5ed3abd7': ('cisternetta',        'Cisternetta',             ('fit', 2.8),  '',      8000, 1024, True,  'walls', {F: 0.06, M: 0.05}),
    '5a81fe9284a44a5a86b2141822a4af99': ('fusto_vecchio',      'Fusto vecchio',           ('fit', 0.9),  '',      2500, 1024, True,  'walls', {F: 0.15, T: 0.08, P: 0.08, M: 0.08}),
    '0b391322171c449fa0eb9092416fd2a6': ('carrello_miniera',   'Carrello da miniera',     ('fit', 1.6),  '',      4000, 1024, True,  'free',  {F: 0.05, M: 0.08}),
    '94889355601e4dbb90b14d460407ac96': ('tubi_hangar',        'Tubi arrugginiti',        ('fit', 4.0),  '',      8000, 1024, True,  'walls', {F: 0.04}),
    'aed9bc4e429243d98bf640b5a37a9532': ('tubi_acqua',         'Tubi e valvole',          ('fit', 4.9),  '',      8000, 1024, True,  'walls', {F: 0.04, M: 0.04}),
    '629d9deb3e4e4ac6af28c8136933a919': ('volantino',          'Volantini',               ('fit', 0.6),  '',      1500,  512, False, 'walls', {F: 0.08}),
    '5b8d5bb5ecdd4d8a80f71eabd4d08249': ('valvola',            'Valvola',                 ('fit', 0.6),  '',      2000,  512, False, 'walls', {F: 0.08, M: 0.05}),
    '506c9743618f4d4aa28c24fbcf720036': ('trave',              'Trave d\'acciaio',        ('scale', 0.01), 'split lay min=1.5', 600, 512, True, 'free', {F: 0.06, M: 0.04}),
    'c1f03864ec72449c8968f0630c287c8d': ('impalcatura',        'Impalcatura',             ('fit', 7.9),  '',      8000, 1024, True,  'walls', {F: 0.02}),
    '1ecacae62f8e47a887c324a542ef6dbe': ('calderone',          'Calderone',               ('fit', 0.7),  '',      2000,  512, False, 'walls', {F: 0.06, T: 0.04}),
    '970427a0aff3465689ac509f4fde9d94': ('incudine',           'Incudine sul ceppo',      ('fit', 0.9),  '',      4000, 1024, True,  'walls', {F: 0.08}),
    '2cc3a34bdd7f48799474878334673116': ('incudine_morsa',     'Incudine con morsa',      ('fit', 1.0),  '',      4000, 1024, True,  'walls', {F: 0.05}),
    'e543a102465a4fbdb2eb89e3b8d3afb0': ('attrezzo',           'Attrezzo da fabbro',      ('scale', 1),  'split lay min=0.6', 600, 512, False, 'walls', {F: 0.012, T: 0.005}),
    'c87b96181fd249ae8de1ac14575ec475': ('carro_cisterna',     'Carro cisterna',          ('fit', 12.0), '',     10000, 1024, True,  'none',  {}),
    '222560774f6f4ab9b0d5cbbe87c84e10': ('trave_paranco',      'Trave con paranco',       ('fit', 4.1),  '',      2500,  512, True,  'none',  {}),
}
# nomi dei singoli pezzi di una raccolta, quando non sono tutti la stessa cosa
PIECE_NAMES = {'sf_croce_4': 'Bara', 'sf_croce_5': 'Bara aperta'}
# tinta grimdark (grim.mjs): saturazione dei colori di base
GRIM_SAT = 0.5
GRIM = {'gargoyle': 0.4, 'quadro_rotto': 0.45, 'cisternetta': 0.35, 'locomotiva_trincea': 0.45}


def gt(*a):
    subprocess.run(GT + list(a), check=True, stdout=subprocess.DEVNULL)


def node(script, *a):
    return subprocess.run(['node', os.path.join(TOOLS, script)] + list(a), check=True, capture_output=True, text=True).stdout


def glb_info(path):
    from importa_polyhaven import glb_info as gi
    return gi(path)


def main():
    files = {}
    for f in glob.glob(os.path.join(SRC, '*.glb')):
        m = re.search(r'__([0-9a-f]{32})\.glb$', f)
        if m: files[m.group(1)] = f
    cat_path = os.path.join(OUT, 'scatter.json')
    cat = json.load(open(cat_path, encoding='utf-8'))
    credits = ['# Crediti dei modelli da Sketchfab', '',
               'Modelli gratuiti scaricati da Sketchfab, convertiti da `Tools/AssetImport/importa_sketchfab.py` (misure, triangoli, '
               'texture e colori cambiati). Licenza CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) salvo dove scritto CC0.', '']
    for uid, (aid, name, meas, opts, maxTris, tex, solid, place, dens) in ASSETS.items():
        meta = META[uid]
        lic = 'CC0' if 'CC0' in meta['license'] else 'CC BY 4.0'
        credits.append(f"- `sf_{aid}`: \"{meta['title']}\" di {meta['author']} (https://sketchfab.com/{meta['username']}), {lic}, "
                       f"https://sketchfab.com/3d-models/{uid}")
        if ONLY and aid not in ONLY: continue
        made = []
        if uid not in files:
            print('manca il file di', aid, uid); continue
        for old in glob.glob(os.path.join(OUT, f'sf_{aid}_*.glb')) + glob.glob(os.path.join(OUT, f'sf_{aid}.glb')):
            os.remove(old)
            cat['assets'].pop(os.path.basename(old)[:-4], None)
        omin = float(next((o[4:] for o in opts.split() if o.startswith('min=')), 0))
        omind = float(next((o[5:] for o in opts.split() if o.startswith('mind=')), 0))
        with tempfile.TemporaryDirectory() as tmp:
            pieces = [files[uid]]
            if 'split' in opts:
                n = int(node('split.mjs', files[uid], os.path.join(tmp, 'p')).strip().splitlines()[-1])
                pieces = [os.path.join(tmp, f'p_{i + 1}.glb') for i in range(n)]
            for k, src in enumerate(pieces):
                a = os.path.join(tmp, 'a.glb'); b = os.path.join(tmp, 'b.glb')
                gt('metalrough', src, b)
                if omin or omind:   # pezzi troppo piccoli o sottili di una raccolta (bulloni, piastrine, schegge): via
                    node('bake.mjs', b, a, *(['lay'] if 'lay' in opts else []), f'{meas[0]}={meas[1]}')
                    _, lo0, hi0 = glb_info(a)
                    d0 = sorted(h - l for l, h in zip(lo0, hi0))
                    if d0[2] < omin or d0[0] < omind: continue
                node('bake.mjs', b, a, *(['lay'] if 'lay' in opts else []), f'{meas[0]}={meas[1]}')
                gt('flatten', a, b)
                gt('join', b, a)
                gt('weld', a, b)
                tris, _, _ = glb_info(b)
                if tris > maxTris:
                    for err in ('0.02', '0.2'):
                        gt('simplify', b, a, '--ratio', f'{maxTris / tris:.4f}', '--error', err, '--lock-border', 'false')
                        if glb_info(a)[0] <= maxTris * 1.5: break
                    if glb_info(a)[0] > maxTris * 1.5:   # scansione con le UV a pezzetti: riduzione a grana grossa
                        node('sloppy.mjs', a, b, str(maxTris)); gt('prune', b, a)
                    shutil.copy(a, b)
                _, lo1, hi1 = glb_info(b)
                t = tex if max(h - l for l, h in zip(lo1, hi1)) >= 3.0 else min(tex, 512)   # sotto i 3 m: texture a 512
                gt('resize', b, a, '--width', str(t), '--height', str(t))
                gt('prune', a, b)
                node('grim.mjs', b, a, str(GRIM.get(aid, GRIM_SAT)))
                made.append(None)
                oid = f'sf_{aid}' + (f'_{len(made)}' if len(pieces) > 1 else '')
                out = os.path.join(OUT, oid + '.glb')
                shutil.copy(a, out)
                t2, lo, hi = glb_info(out)
                size = [round(h - l, 3) for l, h in zip(lo, hi)]
                print(f'{oid}: {tris} -> {t2} triangoli, {os.path.getsize(out) // 1024} KB, ingombro {size}')
                # pezzi di una raccolta: la densita' si divide fra i pezzi
                d = {m: round(v / len(pieces), 4) for m, v in dens.items()} if len(pieces) > 1 else dens   # (pezzi di partenza)
                cat['assets'][oid] = {'name': PIECE_NAMES.get(oid, name), 'solid': solid, 'place': place, 'size': size,
                                      'min': [round(v, 3) for v in lo], 'density': d}
    keep = set()
    for uid, v in ASSETS.items(): keep.add('sf_' + v[0])
    for oid in [k for k in cat['assets'] if k.startswith('sf_') and re.sub(r'_\d+$', '', k) not in keep and k not in keep]:
        del cat['assets'][oid]
        if os.path.exists(os.path.join(OUT, oid + '.glb')): os.remove(os.path.join(OUT, oid + '.glb'))
        print('tolto', oid)
    json.dump(cat, open(cat_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, 'CREDITI_SKETCHFAB.md'), 'w', encoding='utf-8').write('\n'.join(credits) + '\n')


main()
