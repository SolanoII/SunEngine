# Sciame: unita', armi vive, nodi dell'albero di ricerca e razza (tier I-III). Rigenera i JSON del gioco.
#   python3 Tools/ModelForge/sciame/data.py
import json, os, copy
HERE = os.path.dirname(os.path.abspath(__file__))
GD = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'Sandbox', 'GameData'))

def dump(path, d):
    with open(path, 'w', encoding='utf-8') as f: json.dump(d, f, indent=2, ensure_ascii=False); f.write('\n')

claws = json.load(open(os.path.join(GD, 'Weapons', 'Melee1h', 'feral_claws.json'), encoding='utf-8'))
def moveset(speed=1.0, heavy=1.85):
    m = copy.deepcopy(claws['moveset'])
    for n in m['nodes'].values():
        n['stamina_cost'] = round(n['stamina_cost'] * speed, 1)
    m['nodes']['heavy_1']['damage_multiplier'] = heavy
    return m

# Tempi dei colpi in fotogrammi a 30 al secondo (alla For Honor): (partenza, partenza concatenata, attivi, recupero)
FRAMES_LIGHT = {'fast': (10, 10, 3, 18), 'medium': (14, 12, 3, 18), 'heavy': (24, 21, 4, 27)}   # artigli leggeri
FRAMES_HEAVY = {'fast': (14, 14, 3, 24), 'medium': (21, 18, 4, 24), 'heavy': (30, 27, 6, 33)}   # grandi falci
def frames(fs, name):
    return {k: {'startup': v[0], 'chained': v[1], 'active': v[2], 'recovery': v[3]} for k, v in fs.items()}

def melee(wid, name, units, dmg, reach, types, speed=1.0, comment='', heavy=1.85, backstab=1.0, lunge=0.0):
    d = {'id': wid, 'look_type': 'claws', 'damage_types': types, 'displayName': name,
         'comment': comment, 'faction': 'Sciame', 'manufacturer': 'sciame', 'allowed_units': units,
         'is_melee': True, 'hand_type': 'OneHanded', 'slot_type': 'Melee', 'weight_kg': 0.0, 'point_cost': 0,
         'base_damage': dmg, 'melee_reach': reach, 'backstab_multiplier': backstab, 'default_melee_type': 'Light',
         'weapon_scale': [0.0, 0.0, 0.0], 'hold_offset': [0.0, 0.0, 0.0], 'primary_color': [0.42, 0.12, 0.6, 1.0],
         'melee_frames_comment': "Tempi in fotogrammi a 30 al secondo (alla For Honor): %s. fast = basso, medium = normale, heavy = pesante; chained = partenza nei colpi concatenati. L'abilita' in mischia li accelera o rallenta del 20%%." % ('arma pesante' if speed > 1.0 else 'artigli leggeri'),
         'melee_frames': frames(FRAMES_HEAVY if speed > 1.0 else FRAMES_LIGHT, name),
         'moveset': moveset(speed, heavy)}
    if lunge: d['heavy_lunge_distance'] = lunge
    dump(os.path.join(GD, 'Weapons', 'Melee1h', wid + '.json'), d)

def ranged(wid, name, units, slot, extra, comment=''):
    d = {'id': wid, 'look_type': 'bio_' + wid.split('_', 1)[1], 'displayName': name, 'comment': comment,
         'faction': 'Sciame', 'manufacturer': 'sciame', 'allowed_units': units, 'slot_type': slot,
         'hand_type': 'TwoHanded', 'weight_kg': 0.0, 'point_cost': 3, 'has_scope': False, 'has_underbarrel': False,
         'is_melee': False, 'spare_magazines': 0, 'reload_time_sec': 0.5, 'heat_capacity': 100000.0,
         'weapon_scale': [0.0, 0.0, 0.0], 'hold_offset': [0.0, 0.0, 0.0], 'barrel_offset': [0.0, 0.0, 0.0],
         'primary_color': [0.55, 0.12, 0.85, 0.95], 'core_color': [0.9, 0.6, 1.0, 1.0]}
    if slot != 'secondary': d['cqc'] = True   # armi vive del corpo: niente impaccio in mischia
    d.update(extra)
    sub = 'Ranged1h' if slot == 'secondary' else 'Ranged2h'
    dump(os.path.join(GD, 'Weapons', sub, wid + '.json'), d)

# ---------------------------------------------------------------- armi (organi: nessun modello in mano)
melee('sciame_mandibole', 'Mandibole', ['sciame_sciamante', 'sciame_sputacido'], 13.0, 1.15, {'slash': 40, 'pierce': 60}, 0.9,
      "Arma naturale: le mandibole della creatura. Colpi rapidissimi e corti; in sciame contano i numeri, non il singolo morso.")
melee('sciame_uncini', 'Uncini', ['sciame_sciamante'], 11.0, 1.35, {'slash': 70, 'pierce': 30}, 0.9,
      "Le due zampe anteriori a uncino. Arrivano piu' lontano delle mandibole e alle spalle squarciano (x2,5).", 1.6, 2.5)
melee('sciame_falci_uncinate', 'Falci Uncinate', ['sciame_artigliante'], 21.0, 1.8, {'slash': 80, 'pierce': 20}, 1.0,
      "Due falci d'osso dentate. Il colpo pesante cala con entrambe.")
melee('sciame_falci_seghettate', 'Falci Seghettate', ['sciame_artigliante'], 18.0, 1.75, {'slash': 65, 'pierce': 35}, 0.85,
      "Falci piu' corte e fitte di denti: colpi piu' rapidi, meno fatica.", 1.7)
melee('sciame_grandi_falci', 'Grandi Falci', ['sciame_predone'], 32.0, 2.25, {'slash': 75, 'pierce': 25}, 1.1,
      "Le falci del primo bipede: lunghe come un uomo. Il pesante e' un affondo che copre due metri e mezzo.", 2.0, 1.0, 2.5)
ranged('sciame_lanciaspine', 'Lanciaspine', ['sciame_predone'], 'secondary', {
    'damage_types': {'pierce': 100}, 'magazine_size': 10, 'living_ammo_per_sec': 2.5, 'fire_modes': ['auto'],
    'rate_of_fire': 360.0, 'base_damage': 15.0, 'armor_penetration': 6, 'impact_force': 6.0, 'range_effective': 28.0,
    'damage_falloff_start': 18.0, 'damage_falloff_end': 40.0, 'spread_base': 0.035, 'recoil_force': 0.25,
    'projectile_type': 'ballistic', 'is_beam': False, 'projectile_speed': 70.0, 'projectile_length': 0.35, 'projectile_width': 0.05,
    'suppression_value': 4}, "Organo sul braccio che spara spine d'osso. Arma viva: niente caricatori, 10 spine che ricrescono (2,5 al secondo).")
ranged('sciame_sacca_acida', 'Sacca Acida', ['sciame_sputacido'], 'primary', {
    'damage_types': {'acid': 100}, 'damage_pure': True, 'magazine_size': 4, 'living_ammo_per_sec': 0.7, 'fire_modes': ['semi'],
    'rate_of_fire': 70.0, 'base_damage': 0.0, 'armor_penetration': 8, 'impact_force': 20.0, 'range_effective': 35.0,
    'spread_base': 0.03, 'recoil_force': 0.6, 'projectile_type': 'explosive', 'is_beam': False, 'projectile_speed': 22.0,
    'projectile_length': 0.4, 'projectile_width': 0.22, 'explosion_radius': 2.6, 'explosion_damage': 55.0,
    'launches_grenade': True, 'fuse_time': 3.0, 'explode_on_impact': True, 'suppression_value': 10, 'suppression_slow': 0.3},
    "Lo Sputacido sputa in arco un grumo di bile dal sifone: scoppia all'impatto e scioglie l'armatura. Arma viva: 4 sputi, uno ogni 1,4 s.")
ranged('sciame_spruzzo_corrosivo', 'Spruzzo Corrosivo', ['sciame_sputacido'], 'primary', {
    'damage_types': {'acid': 100}, 'damage_pure': True, 'magazine_size': 40, 'living_ammo_per_sec': 9.0, 'fire_modes': ['auto'],
    'rate_of_fire': 600.0, 'base_damage': 34.0, 'armor_penetration': 12, 'range_effective': 8.0, 'flamer_cone_angle': 30.0,
    'spread_base': 0.2, 'recoil_force': 0.05, 'projectile_type': 'flamer', 'is_beam': True, 'projectile_width': 0.7,
    'suppression_value': 10, 'suppression_slow': 0.4},
    "Cono di bile a pochi metri: corrode tutto quello che tocca. Arma viva: 40 cariche che si rigenerano (9 al secondo).")

# ---------------------------------------------------------------- unita'
def unit(uid, name, comment, rank, role, ai, cost, maxsq, stats, loadout, version=1):
    d = {'id': uid, 'race': 'sciame', 'displayName': name, 'comment': comment, 'ai_role': ai,
         'skeleton': uid, 'creature': uid.split('_', 1)[1], 'swarm_rank': rank, 'swarm_role': role,
         'point_cost': cost, 'max_per_squad': maxsq}
    d.update(stats)
    d['ammo_multiplier'] = 1.0
    d['default_loadout'] = {'primary': loadout.get('primary', ''), 'secondary': loadout.get('secondary', ''),
                            'melee': loadout.get('melee', ''), 'equipment': ['', '', ''],
                            'armor': {k: '' for k in ('head', 'torso', 'arm_l', 'arm_r', 'leg_l', 'leg_r')}}
    d['loadout_version'] = version
    d['strict_loadout'] = True
    dump(os.path.join(GD, 'Units', uid + '.json'), d)

base = dict(morale=100, suppression_threshold=100, vision_range=100, fov_degrees=110, weight_capacity=0.0, armor_rating=0)
unit('sciame_sciamante', 'Sciamante',
     "Tier I di The Infestation. Un ragno grande come un cane, alterato: il primo paio di zampe e' diventato due uncini, testa corazzata con otto occhi neri e fauci; solo mischia. Costa pochissimo, rende in branco (bonus di Sciame) "
     "e rinasce vicino al suo nodo. Grado 1: obbedisce a chiunque abbia un grado piu' alto.",
     1, 'sciame', 'melee', 3, 12, dict(base, stamina=120.0, stamina_regen=20.0, toughness=6, strength=16, accuracy_skill=20,
                                         melee_skill=42, base_speed=4.1, health=42.0), {'melee': 'sciame_mandibole'})
unit('sciame_artigliante', 'Artigliante',
     "Tier II: la covata cresciuta. Ragno corazzato a sei zampe con gli speroni, due enormi falci d'osso, addome a placche con le spine. Ancora solo mischia e ancora sciame; "
     "e' il primo grado che puo' fare da nodo agli Sciamanti.",
     2, 'sciame', 'melee', 8, 8, dict(base, stamina=140.0, stamina_regen=18.0, toughness=14, strength=28, accuracy_skill=20,
                                        melee_skill=52, base_speed=3.8, health=92.0), {'melee': 'sciame_falci_uncinate'})
unit('sciame_predone', 'Predone',
     "Tier III del ramo principale: si alza sulle zampe posteriori. Predatore bipede ingobbito, busto corazzato e spalle larghe, due grandi falci, addome da ragno come contrappeso. "
     "Elite: niente bonus di Sciame, ma nodo naturale per Sciamanti e Artiglianti.",
     3, 'elite', 'versatile', 18, 4, dict(base, stamina=170.0, stamina_regen=16.0, toughness=24, armor_rating=2, strength=40,
                                          accuracy_skill=32, melee_skill=62, base_speed=3.6, health=170.0), {'melee': 'sciame_grandi_falci'})
unit('sciame_sputacido', 'Sputacido',
     "Tier III del ramo della bile: un coleottero bombardiere alterato. Le elitre si aprono sulle ghiandole della bile e la punta dell'addome, ripiegata sopra il dorso, e' una canna da mortaio: lancia bile in arco (arma viva: si "
     "rigenera, non si ricarica). Sciame: bonus in branco e rinascita sul nodo.",
     3, 'sciame', 'ranged', 10, 6, dict(base, stamina=110.0, stamina_regen=14.0, toughness=10, strength=16, accuracy_skill=36,
                                         melee_skill=24, base_speed=3.0, health=78.0), {'primary': 'sciame_sacca_acida', 'melee': 'sciame_mandibole'})

# ---------------------------------------------------------------- razza (a mano in Races/races.json: "sciame", difese di chitina)

# ---------------------------------------------------------------- albero di ricerca
tp = os.path.join(GD, 'Research', 'research_tree.json'); tree = json.load(open(tp, encoding='utf-8'))
col = [0.45, 0.2, 0.62, 1.0]
nodes = [
    {'id': 'sc_sciamante', 'unit': 'sciame_sciamante', 'name': 'Sciamanti', 'tier': 1, 'col': 0, 'row': 2, 'parent': '',
     'research_cost': 0, 'purchase_cost': 8000, 'default_name': 'Ssirk', 'color': col, 'description': 'Covata da mischia: pochi punti, tanti corpi'},
    {'id': 'sc_sciamante_item_uncini', 'item': 'sciame_uncini', 'name': 'Uncini', 'tier': 1, 'col': 1, 'row': 4, 'parent': 'sc_sciamante',
     'research_cost': 6000, 'purchase_cost': 9000},
    {'id': 'sc_artigliante', 'unit': 'sciame_artigliante', 'name': 'Artiglianti', 'tier': 2, 'col': 1, 'row': 2, 'parent': 'sc_sciamante',
     'research_cost': 12000, 'purchase_cost': 25000, 'default_name': 'Krrav', 'color': col, 'description': 'Falci d\'osso, primo nodo della covata'},
    {'id': 'sc_artigliante_item_seghettate', 'item': 'sciame_falci_seghettate', 'name': 'Falci Seghettate', 'tier': 2, 'col': 2, 'row': 4.5,
     'parent': 'sc_artigliante', 'research_cost': 12000, 'purchase_cost': 18000},
    {'id': 'sc_predone', 'unit': 'sciame_predone', 'name': 'Predoni', 'tier': 3, 'col': 2, 'row': 1, 'parent': 'sc_artigliante',
     'research_cost': 25000, 'purchase_cost': 55000, 'default_name': 'Vharrok', 'color': col, 'description': 'Il primo bipede: ramo principale verso le elite'},
    {'id': 'sc_predone_item_lanciaspine', 'item': 'sciame_lanciaspine', 'name': 'Lanciaspine', 'tier': 3, 'col': 3, 'row': 0, 'parent': 'sc_predone',
     'research_cost': 20000, 'purchase_cost': 30000},
    {'id': 'sc_sputacido', 'unit': 'sciame_sputacido', 'name': 'Sputacidi', 'tier': 3, 'col': 2, 'row': 3, 'parent': 'sc_artigliante',
     'research_cost': 20000, 'purchase_cost': 40000, 'default_name': 'Gholl', 'color': col, 'description': 'Ramo della bile: artiglieria acida'},
    {'id': 'sc_sputacido_item_spruzzo', 'item': 'sciame_spruzzo_corrosivo', 'name': 'Spruzzo Corrosivo', 'tier': 3, 'col': 3, 'row': 3.5,
     'parent': 'sc_sputacido', 'research_cost': 20000, 'purchase_cost': 30000},
]
tree['factions'] = [f for f in tree['factions'] if f['id'] != 'sciame']
tree['factions'].append({'id': 'sciame', 'name': 'THE INFESTATION', 'accent': [0.62, 0.32, 0.85], 'nodes': nodes})
dump(tp, tree)
print('ok')
