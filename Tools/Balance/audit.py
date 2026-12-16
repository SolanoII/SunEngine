# Verifica di unita', armi, equipaggiamento e armature (Sandbox/GameData): riferimenti, slot, unita' ammesse, valori.
#
#   python3 Tools/Balance/audit.py [--json problemi.json]
#
# Stampa i problemi trovati, dal piu' grave. Gravita': ERRORE (il gioco usa un dato che non c'e' o e' sbagliato),
# AVVISO (probabile svista), NOTA (da guardare).
import json, os, sys, glob, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
GD = os.path.join(ROOT, 'Sandbox', 'GameData')


def load_all():
    units = {}
    for f in glob.glob(os.path.join(GD, 'Units', '*.json')):
        d = json.load(open(f)); d['_file'] = os.path.relpath(f, GD); units[d['id']] = d
    items = {}
    for f in glob.glob(os.path.join(GD, 'Weapons', '**', '*.json'), recursive=True):
        d = json.load(open(f)); d['_file'] = os.path.relpath(f, GD); d['_folder'] = f.split(os.sep)[-2]; items[d['id']] = d
    armors = {}
    for f in glob.glob(os.path.join(GD, 'Armors', '**', '*.json'), recursive=True):
        d = json.load(open(f)); d['_file'] = os.path.relpath(f, GD); armors[d['id']] = d
    research = json.load(open(os.path.join(GD, 'Research', 'research_tree.json')))
    return units, items, armors, research


SLOT_OF = {'primary': 'primary', 'secondary': 'secondary', 'melee': 'Melee'}
ARMOR_SLOTS = ['head', 'torso', 'arm_l', 'arm_r', 'leg_l', 'leg_r']
LOC = {'head': 'Head', 'torso': 'Torso', 'arm_l': 'LeftArm', 'arm_r': 'RightArm', 'leg_l': 'LeftLeg', 'leg_r': 'RightLeg'}
LOCS = set(LOC.values()) | {'Waist', 'Back', 'BackDeco', 'HeadDeco', 'Face'}   # pezzi in piu' (BlueprintManager.h, ArmorSlot)


def audit():
    units, items, armors, research = load_all()
    P = []
    def add(sev, what, where, msg): P.append(dict(gravita=sev, oggetto=what, dove=where, problema=msg))

    for uid, u in sorted(units.items()):
        lo = u.get('default_loadout', {})
        for slot in ('primary', 'secondary', 'melee'):
            iid = lo.get(slot, '')
            if not iid:
                if slot == 'melee' and u.get('ai_role') == 'melee' and not u.get('creature'):
                    add('AVVISO', uid, 'dotazione', "unita' da mischia senza arma da mischia")
                continue
            it = items.get(iid.split('#')[0])
            if not it: add('ERRORE', uid, f'dotazione.{slot}', f"'{iid}' non esiste"); continue
            if it.get('slot_type') != SLOT_OF[slot]:
                add('ERRORE', uid, f'dotazione.{slot}', f"'{iid}' e' uno slot '{it.get('slot_type')}', non '{SLOT_OF[slot]}'")
            al = it.get('allowed_units') or []
            if al and uid not in al: add('ERRORE', uid, f'dotazione.{slot}', f"'{iid}' non ammette questa unita' (ammesse: {', '.join(al)})")
        for k, iid in enumerate(lo.get('equipment', []) or []):
            if not iid: continue
            it = items.get(iid.split('#')[0])
            if not it: add('ERRORE', uid, f'dotazione.equipaggiamento[{k}]', f"'{iid}' non esiste"); continue
            if it.get('slot_type') != 'equipment': add('ERRORE', uid, f'dotazione.equipaggiamento[{k}]', f"'{iid}' non e' un equipaggiamento")
            al = it.get('allowed_units') or []
            if al and uid not in al: add('ERRORE', uid, f'dotazione.equipaggiamento[{k}]', f"'{iid}' non ammette questa unita'")
        for slot in ARMOR_SLOTS:
            aid = (lo.get('armor') or {}).get(slot, '')
            if not aid: continue
            a = armors.get(aid.split('#')[0])
            if not a: add('ERRORE', uid, f'armatura.{slot}', f"'{aid}' non esiste"); continue
            if a.get('location') and a['location'] != LOC[slot]: add('ERRORE', uid, f'armatura.{slot}', f"'{aid}' va su '{a['location']}'")
            al = a.get('allowed_units') or []
            if al and uid not in al: add('AVVISO', uid, f'armatura.{slot}', f"'{aid}' non ammette questa unita'")
        if not lo.get('primary') and not lo.get('secondary') and not lo.get('melee') and not u.get('creature'):
            add('ERRORE', uid, 'dotazione', 'nessuna arma')
        for k in ('health', 'base_speed', 'point_cost'):
            if not u.get(k): add('ERRORE', uid, k, 'manca o vale 0')
        if u.get('ai_role') not in ('ranged', 'melee', 'versatile'): add('ERRORE', uid, 'ai_role', f"valore '{u.get('ai_role')}' sconosciuto")
        if u.get('ai_role') == 'ranged' and not lo.get('primary') and not lo.get('secondary'):
            add('AVVISO', uid, 'ai_role', "tiratore senza armi da fuoco: il bot combattera' in mischia")

    for iid, it in sorted(items.items()):
        st = it.get('slot_type')
        al = it.get('allowed_units') or []
        for x in al:
            if x == '__nessuno__': continue   # di proposito: nessuno puo' equipaggiarla
            if x not in units: add('AVVISO', iid, 'allowed_units', f"unita' '{x}' non e' fra le unita' (forse solo della storia)")
        if not it.get('displayName'): add('AVVISO', iid, 'displayName', 'nome mancante')
        if st in ('primary', 'secondary'):
            if it.get('projectile_type') == 'psychic' or it.get('is_melee'): continue
            for k in ('magazine_size', 'rate_of_fire', 'range_effective', 'base_damage'):
                if k == 'base_damage' and (it.get('explosion_damage') or 0) > 0: continue   # danno dell'esplosione
                if not it.get(k) or it.get(k) <= 0: add('ERRORE', iid, k, 'manca o vale 0')
            fs, fe, r = it.get('damage_falloff_start', 0) or 0, it.get('damage_falloff_end', 0) or 0, it.get('range_effective', 0) or 0
            if fs and fe and fs >= fe: add('ERRORE', iid, 'damage_falloff', f'inizio {fs} >= fine {fe}')
            if fs and r and fs > r: add('NOTA', iid, 'damage_falloff_start', f'il calo inizia ({fs} m) oltre la gittata efficace ({r} m)')
            if it.get('projectile_type') == 'explosive' and not it.get('explosion_radius'): add('ERRORE', iid, 'explosion_radius', 'arma esplosiva senza raggio')
            if not it.get('fire_modes'): add('AVVISO', iid, 'fire_modes', 'nessuna modalita\' di fuoco (il bot usa "auto")')
            if (it.get('reload_time_sec') or 0) <= 0 and not it.get('living_ammo_per_sec'): add('AVVISO', iid, 'reload_time_sec', 'tempo di ricarica 0')
        elif st == 'Melee':
            if not it.get('base_damage'): add('ERRORE', iid, 'base_damage', 'manca o vale 0')
            if not it.get('moveset'): add('AVVISO', iid, 'moveset', 'nessuna sequenza di colpi (attacchi di base)')
        elif st == 'equipment':
            if not it.get('equipment_type'): add('AVVISO', iid, 'equipment_type', 'tipo di equipaggiamento mancante')
            if (it.get('equipment_uses') or 0) <= 0 and not it.get('ammo_capacity_bonus'): add('NOTA', iid, 'equipment_uses', '0 usi')
        used = any(iid in json.dumps(u.get('default_loadout', {})) for u in units.values())
        if not used and iid not in json.dumps(research): add('NOTA', iid, '-', "non e' nella dotazione di nessuna unita' ne' nell'albero della ricerca")

    for aid, a in sorted(armors.items()):
        if (a.get('armor_rating') or 0) < 0: add('ERRORE', aid, 'armor_rating', 'negativo')
        if (a.get('max_durability') or 0) <= 0 and (a.get('armor_rating') or 0) > 0: add('AVVISO', aid, 'max_durability', 'armatura senza durata')
        if (a.get('location') or '') not in LOCS: add('ERRORE', aid, 'location', f"'{a.get('location')}' non e' uno slot")

    # albero della ricerca: id che non esistono
    known = set(units) | set(items) | set(armors)
    for m in sorted(set(re.findall(r'"([a-z]+_[a-z0-9_]+)"', json.dumps(research)))):
        if m.split('_')[0] in ('kingship', 'vanguard', 'vrepighs', 'sciame', 'league', 'footman', 'raider', 'tusker', 'gunner', 'explorer', 'defender',
                               'candidate', 'cadet', 'levy', 'recruit', 'meatshield', 'pighcib', 'zhelvar', 'konrad', 'kragh', 'gorvakh', 'feral') \
           and m not in known and not m.endswith('_comment'):
            add('NOTA', m, 'albero della ricerca', 'nell\'albero ma non ancora creata (unita\' futura?)')

    order = {'ERRORE': 0, 'AVVISO': 1, 'NOTA': 2}
    P.sort(key=lambda p: (order[p['gravita']], p['oggetto']))
    return P, units, items, armors, research


if __name__ == '__main__':
    P = audit()[0]
    for p in P: print(f"{p['gravita']:7s} {p['oggetto']:32s} {p['dove']:28s} {p['problema']}")
    print(f"{sum(p['gravita']=='ERRORE' for p in P)} errori, {sum(p['gravita']=='AVVISO' for p in P)} avvisi, {sum(p['gravita']=='NOTA' for p in P)} note")
    if '--json' in sys.argv: json.dump(P, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1, ensure_ascii=False)
