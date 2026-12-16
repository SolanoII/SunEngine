# Excel di tutto Project SunCollector: unita', razze, armi, equipaggiamento, armature, ricerca, costi.
# Fonte: GameData del repo (via data.json del Codex, piu' i JSON grezzi per dotazioni e albero di ricerca).
# Uso: python Tools/Codex/build.py --out <cartella>   poi   python Tools/Codex/excel.py <cartella>/data.json <file>.xlsx
import json, os, sys, collections
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.comments import Comment

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
GD = os.path.join(REPO, 'Sandbox', 'GameData')
CODEX = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, 'Tools', 'Codex', 'out', 'data.json')
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, 'Tools', 'Codex', 'out', 'SunCollector_tutto_il_gioco.xlsx')

d = json.load(open(CODEX, encoding='utf-8'))
L = d['labels']; E = d['entries']
LBL = L['labels']; VALS = L.get('values', {}); PCT = set(L.get('percent', []))
FACT = L['factions']
DT = L['damage']['types']; DTN = {t['code']: t['name'] for t in DT}
RACES = L['damage']['races']
MANU = {m['id']: m['name'] for m in L['manufacturers']}

tree = json.load(open(os.path.join(GD, 'Research', 'research_tree.json'), encoding='utf-8'))
raw_units = {}
for f in os.listdir(os.path.join(GD, 'Units')):
    j = json.load(open(os.path.join(GD, 'Units', f), encoding='utf-8')); raw_units[j['id']] = j

byk = collections.defaultdict(list)
for e in E: byk[e['_kind'] if e['_kind'] != 'weapon' else e['_cat']].append(e)
units = sorted(byk['unit'], key=lambda e: e['id'])
ids_weapon = {e['id']: e for e in E if e['_kind'] == 'weapon'}
ids_armor = {e['id']: e for e in E if e['_kind'] == 'armor'}
uname = {e['id']: e['displayName'] for e in units}

# fazione di un'unita': dal blueprint, altrimenti dall'albero di ricerca
TREE_FAC = {'kingship': 'Kingship', 'vanguard': 'Vanguardia', 'ordo': 'Ordo Domus Humilitatis', 'vrepighs': 'Vrepigh', 'sciame': 'The Infestation'}
node_fac = {}
for fa in tree['factions']:
    for n in fa['nodes']:
        if n.get('unit') and n['unit'] not in node_fac: node_fac[n['unit']] = TREE_FAC.get(fa['id'], fa['name'].title())
def fac_of(e):
    f = e.get('faction') or ''
    # oggetti usati solo dall'Ordo (i blueprint li segnano come Vanguard): fazione Ordo, come le sue unita'
    if e['_kind'] in ('weapon', 'armor') and f == 'Vanguard' and e.get('_who') and all(w['id'].startswith('ordo_') for w in e['_who']): return 'Ordo Domus Humilitatis'
    if f: return FACT.get(f, f)
    if e['_kind'] == 'unit': return node_fac.get(e['id'], 'Debug' if e['id'] == 'sfera' else '')
    return ''

# ------------------------------------------------------------------ stile
FONT = 'Arial'
HFILL = PatternFill('solid', fgColor='2B2622')
HFONT = Font(name=FONT, bold=True, color='E8DCC0', size=10)
BFONT = Font(name=FONT, size=10)
TFONT = Font(name=FONT, bold=True, size=16, color='2B2622')
SFONT = Font(name=FONT, italic=True, size=9, color='6B6258')
thin = Side(style='thin', color='CFC6B8')

wb = Workbook()
tables = []

def sheet(title, headers, rows, widths=None, numfmt=None, note=None, comments=None, tname=None):
    ws = wb.create_sheet(title)
    r0 = 1
    if note:
        ws.cell(1, 1, note).font = SFONT
        r0 = 3
    for c, h in enumerate(headers, 1):
        cell = ws.cell(r0, c, h); cell.font = HFONT; cell.fill = HFILL
        cell.alignment = Alignment(wrap_text=True, vertical='center')
        if comments and h in comments: cell.comment = Comment(comments[h], 'SunCollector')
    for i, row in enumerate(rows, r0 + 1):
        for c, v in enumerate(row, 1):
            cell = ws.cell(i, c, v); cell.font = BFONT
            if numfmt and headers[c - 1] in numfmt: cell.number_format = numfmt[headers[c - 1]]
    ws.row_dimensions[r0].height = 42
    for c, h in enumerate(headers, 1):
        w = (widths or {}).get(h)
        if w is None:
            vals = [len(str(h)) * 0.75] + [len(str(r[c - 1])) for r in rows[:200] if r[c - 1] is not None]
            w = min(46, max(8, max(vals) + 2))
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.freeze_panes = ws.cell(r0 + 1, 3 if len(headers) > 3 else 2)
    if rows:
        ref = f"A{r0}:{get_column_letter(len(headers))}{r0 + len(rows)}"
        t = Table(displayName=tname or ''.join(ch for ch in title if ch.isalnum()), ref=ref)
        t.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True)
        ws.add_table(t)
    return ws, r0

EXTRA = {'cqc': ['Adatta al corpo a corpo', ''], 'damage_pure': ['Danno puro (i tratti rinforzano solo il suo tipo)', ''], 'hold': ['Si tiene premuto', ''],
         'living_ammo_per_sec': ['Munizioni vive ricresciute', 'colpi/s'], 'equipment_type': ['Tipo di equipaggiamento', ''], 'equipment_uses': ['Usi', ''],
         'unit_restriction': ['Solo per', ''], 'repair_tags': ['Ripara', '']}
for k, v in EXTRA.items(): LBL.setdefault(k, v)
def lab(k):
    if k in LBL:
        n, u = LBL[k]
        return f"{n} ({u})" if u and u not in ('%',) else n
    return k
def val(k, v):
    if isinstance(v, bool): return 'Sì' if v else 'No'
    if isinstance(v, list): return ', '.join(VALS.get(k, {}).get(str(x), str(x)) for x in v) if v else None
    if isinstance(v, dict): return None
    if isinstance(v, str) and k in VALS: return VALS[k].get(v, v)
    if k in PCT and isinstance(v, (int, float)): return v   # formato %
    return v

def res_cols(entries):
    seen = []
    for t in DT:
        if any(t['code'] in (e.get('resistances') or {}) for e in entries): seen.append(t['code'])
    return seen

def research_cols(e):
    r = e.get('_research')
    if not r: return [None, None, None, None, None]
    return [r.get('tier'), r.get('from'), r.get('research') or 0, r.get('purchase') or 0, ('Sì (' + str(r.get('premium_cost')) + ' Pietra Nera)') if r.get('premium') else 'No']
R_H = ['Grado (tier)', 'Si sblocca da', 'Costo ricerca (punti studio)', 'Costo acquisto (energia)', "Élite (premium)"]

def who(e, base):
    return ', '.join(w['name'] for w in e.get('_who', []) if w.get('base') == base) or None

# ================================================================== UNITA'
STATS = ['health', 'toughness', 'armor_rating', 'strength', 'base_speed', 'stamina', 'stamina_regen', 'accuracy_skill', 'melee_skill',
         'morale', 'suppression_threshold', 'vision_range', 'fov_degrees', 'weight_capacity', 'ammo_multiplier']
U_H = ['ID', 'Nome', 'Fazione', 'Razza', 'Ruolo IA', 'Costo unità (punti squadra)', 'Punti dotazione base', 'Punti totali con dotazione base',
       'Riparazione se cade (energia)', 'Revisione se sopravvive (energia)', 'Massimo per squadra', 'Aggregati'] + R_H + [lab(s) for s in STATS] + ['Resistenze della razza', 'Dotazione base', 'Descrizione']
urows = []
for e in units:
    raw = raw_units.get(e['id'], {})
    aggr = ', '.join(f"{uname.get(k, k)} fino a {v}" for k, v in (e.get('aggregates') or {}).items()) or None
    res = ', '.join(f"{DTN.get(k, k)} {v:+d}%" for k, v in (e.get('_res') or {}).items()) or None
    base = '; '.join(f"{a}: {b}" for a, b in e.get('_base', [])) or None
    urows.append([e['id'], e['displayName'], fac_of(e), e.get('_race'), val('ai_role', e.get('ai_role')), e.get('point_cost'), None, None, None, None,
                  raw.get('max_per_squad', 5), aggr] + research_cols(e) + [e.get(s) for s in STATS] + [res, base, e.get('comment')])

# ================================================================== ARMI / MISCHIA / EQUIPAGGIAMENTO
def weapon_sheet_rows(cat):
    es = sorted(byk[cat], key=lambda e: (fac_of(e), e['displayName']))
    skip = {'id', 'displayName', 'faction', 'comment', 'allowed_units', 'unit_restriction', 'damage_types', 'point_cost', 'weight_kg',
            'manufacturer', 'slot_type', 'hand_type', 'is_melee', 'projectile_length', 'projectile_width', 'look_type', 'unassigned',
            'shake_intensity', 'fov_kick', 'loadout_version'}
    cnt = collections.Counter(k for e in es for k, v in e.items() if not k.startswith('_') and k not in skip and not isinstance(v, dict))
    fields = [k for k, n in cnt.most_common() if n >= max(1, len(es) * 0.04)]
    # prima i campi con l'etichetta del Codex (nel suo ordine), poi gli altri
    order = list(LBL.keys())
    fields.sort(key=lambda k: order.index(k) if k in order else 999)
    H = ['ID', 'Nome', 'Fazione', 'Produttore', 'Tipo', 'Posto', 'Mani', 'Peso (kg)', 'Costo (punti squadra)', 'Tipi di danno'] + R_H + \
        ['Dotazione base di', 'Possono usarla anche'] + [lab(k) for k in fields] + ['Descrizione']
    rows = []
    for e in es:
        dmg = ', '.join(f"{DTN.get(k, k)} {v}%" for k, v in (e.get('damage_types') or {}).items()) or None
        rows.append([e['id'], e['displayName'], fac_of(e), MANU.get(e.get('manufacturer'), e.get('manufacturer')), val('look_type', e.get('look_type')),
                     {'primary': 'Primaria', 'secondary': 'Secondaria', 'melee': 'Mischia', 'equipment': 'Equipaggiamento'}.get(e.get('slot_type'), e.get('slot_type')),
                     {'OneHanded': 'Una mano', 'TwoHanded': 'Due mani'}.get(e.get('hand_type'), e.get('hand_type')),
                     e.get('weight_kg'), e.get('point_cost'), dmg] + research_cols(e) + [who(e, True), who(e, False)] +
                    [val(k, e.get(k)) for k in fields] + [e.get('comment')])
    fmts = {lab(k): '0%' for k in fields if k in PCT}
    return H, rows, fmts

# ================================================================== ARMATURE
arm = sorted(byk['armor'], key=lambda e: (fac_of(e), e.get('location', ''), e['displayName']))
rc = res_cols(arm)
LOC = VALS.get('location', {})
A_H = ['ID', 'Nome', 'Fazione', 'Posto', 'Valore armatura', 'Copertura', 'Durabilità massima', 'Peso (kg)', 'Costo (punti squadra)'] + \
      [f"Difesa {DTN.get(c, c)} (%)" for c in rc] + ['Bonus'] + R_H + ['Dotazione base di', 'Possono usarla anche', 'Descrizione']
arows = []
for e in arm:
    bonus = []
    if e.get('blocks_headshot_bonus'): bonus.append('blocca il bonus dei colpi alla testa')
    if e.get('morale_start_bonus'): bonus.append(f"morale iniziale +{e['morale_start_bonus']}")
    if e.get('morale_cap_bonus'): bonus.append(f"morale massimo +{e['morale_cap_bonus']}")
    if e.get('aim_bonus'): bonus.append(f"mira +{round(e['aim_bonus'] * 100)}%")
    if e.get('resist_pure'): bonus.append('difese pure')
    arows.append([e['id'], e['displayName'], fac_of(e), LOC.get(e.get('location'), e.get('location')), e.get('armor_rating'), e.get('coverage'),
                  e.get('max_durability'), e.get('weight'), e.get('point_cost')] +
                 [(e.get('resistances') or {}).get(c) for c in rc] + ['; '.join(bonus) or None] + research_cols(e) +
                 [who(e, True), who(e, False), e.get('comment')])

# ================================================================== DOTAZIONI BASE (riga per pezzo, con i punti)
SLOTN = {'primary': 'Primaria', 'secondary': 'Secondaria', 'melee': 'Mischia', 'equipment': 'Equipaggiamento',
         'head': 'Testa', 'torso': 'Torso', 'arm_l': 'Braccio sinistro', 'arm_r': 'Braccio destro', 'leg_l': 'Gamba sinistra', 'leg_r': 'Gamba destra',
         'waist': 'Bacino', 'back': 'Schiena', 'back_deco': 'Sopra lo zaino', 'head_deco': 'Testa (decorazione)', 'face': 'Volto'}
drows = []
for e in units:
    dl = raw_units.get(e['id'], {}).get('default_loadout') or {}
    if isinstance(dl, str): continue
    items = []
    for k in ('primary', 'secondary', 'melee'):
        if dl.get(k): items.append((k, dl[k], 'weapon'))
    for x in (dl.get('equipment') or []):
        if x: items.append(('equipment', x, 'weapon'))
    for k, x in (dl.get('armor') or {}).items():
        if x and x != 'none': items.append((k, x, 'armor'))
    for k, x, kind in items:
        src = ids_weapon if kind == 'weapon' else ids_armor
        it = src.get(x)
        counts = bool(it and it.get('allowed_units'))   # come CalculateBattlePoints: conta solo se l'oggetto ha "allowed_units"
        drows.append([e['id'], e['displayName'], SLOTN.get(k, k), x, it['displayName'] if it else '(non nel Codex)', 'Sì' if counts else 'No', None])

# ================================================================== RICERCA
rrows = []
for fa in tree['factions']:
    nodes = {n['id']: n for n in fa['nodes']}
    for n in sorted(fa['nodes'], key=lambda n: (n.get('tier', 0), n.get('col', 0), n.get('row', 0))):
        if n.get('unit'): kind, what = 'Unità', uname.get(n['unit'], n['unit'] + (' (non ancora in gioco)' if n['unit'] not in raw_units else ''))
        else:
            its = ([n['item']] if isinstance(n.get('item'), str) else list(n.get('item') or [])) + list(n.get('items') or [])
            kind = 'Oggetto' if its else 'Altro'
            what = ', '.join((ids_weapon.get(i) or ids_armor.get(i) or {}).get('displayName', i) for i in its)
        par = nodes.get(n.get('parent') or '')
        hidden = bool(n.get('unit')) and n['unit'] not in raw_units
        rrows.append([TREE_FAC.get(fa['id'], fa['name'].title()), n.get('tier'), n['id'], n.get('name'), kind, what, par.get('name') if par else None,
                      n.get('research_cost', 0), n.get('purchase_cost', 0), 'Sì' if n.get('premium') else 'No',
                      n.get('premium_cost') if n.get('premium') else None, 'Nascosto (idea)' if hidden else 'In gioco'])

# ================================================================== RAZZE
races_rc = [t['code'] for t in DT if any(t['code'] in r.get('resistances', {}) for r in RACES.values())]
race_rows = [[k, r['name']] + [r.get('resistances', {}).get(c) for c in races_rc] +
             [', '.join(u['displayName'] for u in units if u.get('_race') == r['name']) or None] for k, r in RACES.items()]

# ================================================================== SCRITTURA
ws0 = wb.active; ws0.title = 'Panoramica'

# Unita'
U_FMT = {}
wsU, u0 = sheet("Unità", U_H, urows, numfmt=U_FMT, note="Statistiche base delle unità (senza rarità né tratti). I punti della dotazione base li calcola il foglio Dotazioni base.",
                widths={'Dotazione base': 60, 'Descrizione': 60, 'Resistenze della razza': 30})
# Armi
sheets_w = {}
for cat, title in (('ranged', 'Armi da fuoco'), ('melee', 'Armi bianche'), ('equipment', 'Equipaggiamento')):
    H, rows, fmts = weapon_sheet_rows(cat)
    wsx, r0 = sheet(title, H, rows, numfmt=fmts, widths={'Descrizione': 60, 'Dotazione base di': 26, 'Possono usarla anche': 30, 'Tipi di danno': 26},
                    note="Valori base (rarità Comune). Le rarità più alte moltiplicano le statistiche (foglio Rarità).")
    sheets_w[title] = (wsx, r0, len(rows), H)
wsA, a0 = sheet('Armature', A_H, arows, numfmt={'Copertura': '0%'}, widths={'Descrizione': 60, 'Dotazione base di': 26, 'Possono usarla anche': 30, 'Bonus': 30},
                note="Difese in percentuale contro ogni tipo di danno (negativo = debolezza). Valori base, rarità Comune.")
# Dotazioni base
D_H = ['ID unità', 'Unità', 'Posto', 'ID oggetto', 'Oggetto', 'Conta nei punti', 'Punti']
wsD, d0 = sheet('Dotazioni base', D_H, drows, note="Un pezzo per riga. Gli oggetti senza elenco di unità ammesse (dotazioni comuni) non costano punti, come nel gioco.",
                comments={'Conta nei punti': "Come nel gioco (CalculateBattlePoints): un oggetto costa punti solo se ha un elenco di unità ammesse."})
# formule dei punti per pezzo
refs = []
for title in ('Armi da fuoco', 'Armi bianche', 'Equipaggiamento'):
    wsx, r0, n, H = sheets_w[title]
    refs.append((title, r0, n, H.index('Costo (punti squadra)') + 1))
refs.append(('Armature', a0, len(arows), A_H.index('Costo (punti squadra)') + 1))
for i in range(len(drows)):
    r = d0 + 1 + i
    look = "0"
    for title, r0, n, col in reversed(refs):
        cl = get_column_letter(col)
        rng_id = f"'{title}'!$A${r0 + 1}:$A${r0 + n}"; rng_pc = f"'{title}'!${cl}${r0 + 1}:${cl}${r0 + n}"
        look = f"IFERROR(INDEX({rng_pc},MATCH($D{r},{rng_id},0)),{look})"
    wsD.cell(r, 7, f'=IF($F{r}="Sì",{look},0)').font = BFONT
# Unita': punti dotazione e totali
cP = get_column_letter(U_H.index('Costo unità (punti squadra)') + 1)
cD = get_column_letter(U_H.index('Punti dotazione base') + 1)
cT = get_column_letter(U_H.index('Punti totali con dotazione base') + 1)
cR = get_column_letter(U_H.index('Riparazione se cade (energia)') + 1)
cV = get_column_letter(U_H.index('Revisione se sopravvive (energia)') + 1)
up_base = len(urows) + u0 + 3   # riga del parametro sotto la tabella delle unita'
wsU.cell(up_base, 1, 'Base riparazione').font = Font(name=FONT, bold=True, size=10)
x = wsU.cell(up_base, 2, 25); x.font = Font(name=FONT, size=10, color='0000FF'); x.fill = PatternFill('solid', fgColor='FFFF00')
wsU.cell(up_base, 3, "Mantenimento del Vs Bot: riparazione = punti x (base + punti/2); chi sopravvive paga un quarto; i personaggi premium la metà. Base nel gioco: 25 (cambiala qui per provare).").font = SFONT
dn = len(drows)
for i in range(len(urows)):
    r = u0 + 1 + i
    if urows[i][0] == 'sfera':
        wsU[f'{cD}{r}'] = 0; wsU[f'{cT}{r}'] = 0
        wsU[f'{cT}{r}'].comment = Comment("Personaggio di prova: nel gioco non costa nulla, armi comprese.", 'SunCollector')
    else:
        wsU[f'{cD}{r}'] = f"=SUMIFS('Dotazioni base'!$G${d0 + 1}:$G${d0 + dn},'Dotazioni base'!$A${d0 + 1}:$A${d0 + dn},$A{r})"
        wsU[f'{cT}{r}'] = f"={cP}{r}+{cD}{r}"
    wsU[f'{cD}{r}'].font = BFONT; wsU[f'{cT}{r}'].font = Font(name=FONT, size=10, bold=True)
    # mantenimento del Vs Bot (GameLayerUpkeep.cpp): punti x (25 + punti/2), sopravvissuto un quarto, premium la meta'
    prem = 2 if (urows[i][U_H.index("Élite (premium)")] or 'No') != 'No' else 1
    wsU[f'{cR}{r}'] = f"=IF($A{r}=\"sfera\",0,INT({cT}{r}*($B${up_base}+INT({cT}{r}/2))/{prem}))"
    wsU[f'{cV}{r}'] = f"=INT(INT({cT}{r}*($B${up_base}+INT({cT}{r}/2))/4)/{prem})"
    for c_ in (cR, cV): wsU[f'{c_}{r}'].font = BFONT; wsU[f'{c_}{r}'].number_format = '#,##0'
# Ricerca
RH = ['Albero (fazione)', 'Grado (tier)', 'ID nodo', 'Nome', 'Tipo', 'Sblocca', 'Si sblocca da', 'Costo ricerca (punti studio)', 'Costo acquisto (energia)', 'Élite (premium)', 'Costo élite (Pietra Nera)', 'Stato']
wsR, r0R = sheet('Ricerca', RH, rrows, numfmt={'Costo ricerca (punti studio)': '#,##0', 'Costo acquisto (energia)': '#,##0'},
                 note="Albero di ricerca completo: prima i punti studio per sbloccare, poi l'energia per comprare. Le unità nascoste sono idee non ancora in gioco.",
                 widths={'Sblocca': 40})
for title in ('Unità',):
    pass
for ws_, hdrs, r0_ in ((wsU, U_H, u0), (wsA, A_H, a0)):
    for h in ('Costo ricerca (punti studio)', 'Costo acquisto (energia)'):
        c = hdrs.index(h) + 1
        for r in range(r0_ + 1, ws_.max_row + 1): ws_.cell(r, c).number_format = '#,##0'
for title, (wsx, r0, n, H) in sheets_w.items():
    for h in ('Costo ricerca (punti studio)', 'Costo acquisto (energia)'):
        c = H.index(h) + 1
        for r in range(r0 + 1, r0 + n + 1): wsx.cell(r, c).number_format = '#,##0'
# Razze
RZ_H = ['ID', 'Razza'] + [f"{DTN.get(c, c)} (%)" for c in races_rc] + ['Unità']
sheet('Razze', RZ_H, race_rows, note="Difese della razza su tutto il corpo, oltre all'armatura (+ difesa, − debolezza).", widths={'Unità': 50})
# Tipi di danno
TD_H = ['Codice', 'Nome', 'Gruppo', 'Cosa lo fa', 'Tratto arma: divide', 'Tratto arma: rinforza', 'Tratto armatura: nuova difesa', 'Tratto armatura: rinforza']
sheet('Tipi di danno', TD_H, [[t['code'], t['name'], t.get('group'), t.get('desc'), t.get('split'), t.get('boost'), t.get('armor_new'), t.get('armor_boost')] for t in DT],
      note='; '.join(L['damage'].get('rules', [])) if isinstance(L['damage'].get('rules'), list) else None, widths={'Cosa lo fa': 46})
# Rarita'
RL = L['rarity']['levels']
wsRa, ra0 = sheet('Rarità', ['Livello', 'Rarità', 'Moltiplicatore statistiche', 'Tratti casuali'], [[i + 1, x['name'], x.get('stat'), x.get('traits')] for i, x in enumerate(RL)],
                  numfmt={'Moltiplicatore statistiche': '0.00"×"'}, note="Dal più basso al più alto. Divino (arancione) solo per le armi di Solano.", tname='Rarita')
TR = L['rarity'].get('traits') or []
if TR:
    rr = ra0 + len(RL) + 3
    wsRa.cell(rr, 1, 'Tratti').font = Font(name=FONT, bold=True, size=12)
    for c, h in enumerate(['Codice', 'Tratto', 'Effetto', 'Su'], 1):
        x = wsRa.cell(rr + 1, c, h); x.font = HFONT; x.fill = HFILL
    for i, t in enumerate(TR):
        for c, v in enumerate([t.get('code'), t.get('name'), t.get('effect'), {'Ranged': 'Armi da fuoco', 'Melee': 'Armi bianche', 'Armor': 'Armature'}.get(t.get('kind'), t.get('kind'))], 1):
            wsRa.cell(rr + 2 + i, c, v).font = BFONT
    wsRa.column_dimensions['C'].width = 30
# Produttori
sheet('Produttori', ['ID', 'Nome', 'Popolo', 'Fascia', 'Descrizione'], [[m['id'], m['name'], m.get('people'), m.get('tier'), m.get('desc')] for m in L['manufacturers']],
      widths={'Descrizione': 90})

# ------------------------------------------------------------------ PANORAMICA (con formule)
ws0['A1'] = 'Project SunCollector — tutto il gioco'; ws0['A1'].font = TFONT
ws0['A2'] = f"Dati del repo SunEngine (GameData), aggiornati al {d.get('updated', '')}. Valori base: rarità Comune, senza tratti."; ws0['A2'].font = SFONT
facs = sorted({r[2] for r in urows if r[2]} | {r[2] for t in sheets_w.values() for r in [] } )
allfac = sorted({fac_of(e) for e in E if e['_kind'] in ('unit', 'weapon', 'armor') and fac_of(e)})
hdr = ['Fazione', 'Unità', 'Armi da fuoco', 'Armi bianche', 'Equipaggiamento', 'Armature', 'Costo medio unità (punti)', 'Punti studio per tutta la ricerca', 'Energia per comprare tutto']
for c, h in enumerate(hdr, 1):
    x = ws0.cell(4, c, h); x.font = HFONT; x.fill = HFILL; x.alignment = Alignment(wrap_text=True, vertical='center')
ws0.row_dimensions[4].height = 42
def rng(title, r0, n, col): cl = get_column_letter(col); return f"'{title}'!${cl}${r0 + 1}:${cl}${r0 + n}"
uF = rng('Unità', u0, len(urows), 3); uC = rng('Unità', u0, len(urows), U_H.index('Costo unità (punti squadra)') + 1)
treeF = {TREE_FAC.get(fa['id'], fa['name'].title()) for fa in tree['factions']}
rF = rng('Ricerca', r0R, len(rrows), 1); rS = rng('Ricerca', r0R, len(rrows), 8); rE = rng('Ricerca', r0R, len(rrows), 9); rSt = rng('Ricerca', r0R, len(rrows), 12)
for i, f in enumerate(allfac):
    r = 5 + i
    ws0.cell(r, 1, f)
    ws0.cell(r, 2, f'=COUNTIF({uF},$A{r})')
    for j, title in enumerate(('Armi da fuoco', 'Armi bianche', 'Equipaggiamento')):
        wsx, r0, n, H = sheets_w[title]
        ws0.cell(r, 3 + j, f"=COUNTIF({rng(title, r0, n, 3)},$A{r})")
    ws0.cell(r, 6, f"=COUNTIF({rng('Armature', a0, len(arows), 3)},$A{r})")
    ws0.cell(r, 7, f'=IFERROR(AVERAGEIF({uF},$A{r},{uC}),0)').number_format = '0.0'
    if f in treeF:
        ws0.cell(r, 8, f'=SUMIFS({rS},{rF},$A{r},{rSt},"In gioco")').number_format = '#,##0'
        ws0.cell(r, 9, f'=SUMIFS({rE},{rF},$A{r},{rSt},"In gioco")').number_format = '#,##0'
    for c in range(1, 10): ws0.cell(r, c).font = BFONT
tr = 5 + len(allfac)
ws0.cell(tr, 1, 'Totale').font = Font(name=FONT, bold=True, size=10)
for c in range(2, 10):
    if c == 7: continue
    cl = get_column_letter(c)
    x = ws0.cell(tr, c, f'=SUM({cl}5:{cl}{tr - 1})'); x.font = Font(name=FONT, bold=True, size=10)
    if c >= 8: x.number_format = '#,##0'
ws0.cell(tr + 1, 1, "Ordo Domus Humilitatis: caste e Serventi, con le armi e le armature usate solo da loro. Le colonne della ricerca contano solo i nodi in gioco (non le idee nascoste). Debug: la Sfera.").font = SFONT
ws0.cell(tr + 3, 1, 'Fogli').font = Font(name=FONT, bold=True, size=12)
guide = [('Unità', 'statistiche, costi in punti (anche con la dotazione base), ricerca, aggregati'),
         ('Armi da fuoco / Armi bianche / Equipaggiamento', 'statistiche, tipi di danno, costi, chi le usa'),
         ('Armature', 'difese per tipo di danno, copertura, durabilità, costi'),
         ('Dotazioni base', 'ogni pezzo della dotazione di ogni unità, con i punti (formula)'),
         ('Ricerca', "l'albero completo: punti studio ed energia per nodo"),
         ('Razze / Tipi di danno / Rarità / Produttori', 'le regole di base')]
for i, (a, b) in enumerate(guide):
    ws0.cell(tr + 4 + i, 1, a).font = Font(name=FONT, bold=True, size=10); ws0.cell(tr + 4 + i, 2, b).font = BFONT
ws0.column_dimensions['A'].width = 30
for c in range(2, 10): ws0.column_dimensions[get_column_letter(c)].width = 15

os.makedirs(os.path.dirname(OUT), exist_ok=True)
wb.save(OUT)
print('scritto', OUT, len(urows), 'unita',
      {t: n for t, (_, _, n, _) in sheets_w.items()}, len(arows), 'armature', len(drows), 'pezzi di dotazione', len(rrows), 'nodi')
