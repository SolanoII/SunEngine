# Catalogo in Excel di unita', armi, equipaggiamento e armature (Sandbox/GameData), con le dotazioni di base, la
# verifica (audit.py) e, se c'e', il rapporto dei duelli (report.py --out).
#
#   python3 Tools/Balance/catalog_xlsx.py catalogo.xlsx [--duels summary.json]
#
# Le colonne calcolate sono formule (danno al secondo, danno per caricatore, costo conteggiato, costo in battaglia):
# cambiando un numero nel foglio si aggiornano.
import json, os, sys, datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit

OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else 'catalogo.xlsx'
DUELS = sys.argv[sys.argv.index('--duels') + 1] if '--duels' in sys.argv else None

P, units, items, armors, research = audit.audit()
FACTION = {'kingship': 'Kingship', 'vanguard': 'Vanguard', 'vrepighs': 'Vrepighs', 'sciame': 'The Infestation', 'league': "Courier's League"}
F = 'Arial'
HEAD = Font(name=F, bold=True, color='FFFFFF')
HEAD_FILL = PatternFill('solid', start_color='3A3530')
CALC_FILL = PatternFill('solid', start_color='5B4A2E')
BODY = Font(name=F)
TITLE = Font(name=F, bold=True, size=14)


def fac(x, d=None):
    f = (d or {}).get('faction') or x.split('_')[0]
    return FACTION.get(str(f).lower(), str(f))


def sheet(wb, name, cols, rows, calc=(), widths=None):
    """cols: [(intestazione, chiave)]; calc: [(intestazione, formula con {r} per la riga)]"""
    ws = wb.create_sheet(name)
    heads = [c[0] for c in cols] + [c[0] for c in calc]
    ws.append(heads)
    for r, row in enumerate(rows, start=2):
        vals = [row.get(k, '') if not callable(k) else k(row) for _, k in cols]
        vals = ['' if v is None else (', '.join(v) if isinstance(v, list) else v) for v in vals]
        vals += [f.format(r=r) for _, f in calc]
        ws.append(vals)
    for i, h in enumerate(heads, start=1):
        c = ws.cell(row=1, column=i)
        c.font = HEAD; c.fill = CALC_FILL if i > len(cols) else HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical='center')
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font = BODY
    ws.freeze_panes = 'C2'
    ws.row_dimensions[1].height = 32
    for i, h in enumerate(heads, start=1):
        w = (widths or {}).get(h)
        if w is None:
            longest = max([len(str(h))] + [len(str(ws.cell(row=r, column=i).value or '')) for r in range(2, min(ws.max_row, 60) + 1)])
            w = min(42, max(9, longest * 0.9 + 2)) if i <= len(cols) else 14
        ws.column_dimensions[get_column_letter(i)].width = w
    if rows:
        ref = f"A1:{get_column_letter(len(heads))}{len(rows) + 1}"
        t = Table(displayName=name.replace(' ', '_').replace("'", ''), ref=ref)
        t.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True)
        ws.add_table(t)
    return ws


def col(ws, header):
    for c in ws[1]:
        if c.value == header: return get_column_letter(c.column)
    raise KeyError(header)


wb = Workbook()
readme = wb.active; readme.title = 'Leggimi'

# ------------------------------------------------------------------ unita'
U = []
for uid, u in sorted(units.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[1].get('point_cost', 0))):
    lo = u.get('default_loadout', {}) or {}
    U.append(dict(id=uid, nome=u.get('displayName'), fazione=fac(uid, u), ruolo=u.get('ai_role'), costo=u.get('point_cost'),
                  salute=u.get('health'), velocita=u.get('base_speed'), stamina=u.get('stamina'), robustezza=u.get('toughness'),
                  armatura=u.get('armor_rating'), forza=u.get('strength'), mira=u.get('accuracy_skill'), mischia=u.get('melee_skill'),
                  morale=u.get('morale'), visione=u.get('vision_range'), fov=u.get('fov_degrees'), max_squadra=u.get('max_per_squad', ''),
                  creatura='si' if u.get('creature') else '', descrizione=u.get('comment', '')))
ws_u = sheet(wb, 'Unita', [('Id', 'id'), ('Nome', 'nome'), ('Fazione', 'fazione'), ('Ruolo IA', 'ruolo'), ('Costo (pti)', 'costo'),
                          ('Salute', 'salute'), ('Velocita\'', 'velocita'), ('Stamina', 'stamina'), ('Robustezza', 'robustezza'),
                          ('Armatura base', 'armatura'), ('Forza', 'forza'), ('Mira', 'mira'), ('Mischia', 'mischia'), ('Morale', 'morale'),
                          ('Visione (m)', 'visione'), ('Campo visivo (gradi)', 'fov'), ('Max per squadra', 'max_squadra'),
                          ('Creatura (Sciame)', 'creatura'), ('Descrizione', 'descrizione')], U,
             widths={'Descrizione': 70})

# ------------------------------------------------------------------ armi a distanza
R = []
for iid, it in sorted(items.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[1].get('slot_type', ''), kv[0])):
    if it.get('slot_type') not in ('primary', 'secondary'): continue
    R.append(dict(id=iid, nome=it.get('displayName'), fazione=fac(iid, it), produttore=it.get('manufacturer', ''),
                  slot='primaria' if it['slot_type'] == 'primary' else 'secondaria', mani=it.get('hand_type', ''),
                  ammesse=it.get('allowed_units') or [], costo=it.get('point_cost', 0), peso=it.get('weight_kg', 0),
                  tipo=it.get('projectile_type', ''), modi=it.get('fire_modes') or [], cadenza=it.get('rate_of_fire', 0),
                  danno=it.get('base_damage', 0), pallettoni=it.get('pellet_count') or 1, perforazione=it.get('armor_penetration', 0),
                  gittata=it.get('range_effective', 0), calo_da=it.get('damage_falloff_start', ''), calo_a=it.get('damage_falloff_end', ''),
                  caricatore=it.get('magazine_size', 0), scorta=it.get('spare_magazines', ''), ricarica=it.get('reload_time_sec', ''),
                  esp_raggio=it.get('explosion_radius', ''), esp_danno=it.get('explosion_damage', ''), soppressione=it.get('suppression_value', ''),
                  velocita=it.get('projectile_speed', ''), arma_viva=it.get('living_ammo_per_sec', ''), file=it['_file']))
ranged_cols = [('Id', 'id'), ('Nome', 'nome'), ('Fazione', 'fazione'), ('Produttore', 'produttore'), ('Slot', 'slot'), ('Mani', 'mani'),
               ('Unita\' ammesse', 'ammesse'), ('Costo (pti)', 'costo'), ('Peso (kg)', 'peso'), ('Tipo di colpo', 'tipo'), ('Modi di fuoco', 'modi'),
               ('Cadenza (colpi/min)', 'cadenza'), ('Danno per colpo', 'danno'), ('Pallettoni', 'pallettoni'), ('Perforazione', 'perforazione'),
               ('Gittata efficace (m)', 'gittata'), ('Calo da (m)', 'calo_da'), ('Calo fino a (m)', 'calo_a'), ('Caricatore', 'caricatore'),
               ('Caricatori di scorta', 'scorta'), ('Ricarica (s)', 'ricarica'), ('Esplosione raggio (m)', 'esp_raggio'),
               ('Esplosione danno', 'esp_danno'), ('Soppressione', 'soppressione'), ('Velocita\' colpo (m/s)', 'velocita'),
               ('Arma viva (colpi/s)', 'arma_viva'), ('File', 'file')]
# lettere delle colonne (fisse dall'ordine sopra)
L = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(ranged_cols)}
ranged_calc = [
    ('Danno effettivo per colpo', f'=IF({L["Danno per colpo"]}{{r}}>0,{L["Danno per colpo"]}{{r}}*MAX(1,{L["Pallettoni"]}{{r}}),N({L["Esplosione danno"]}{{r}}))'),
    ('Danno al secondo (teorico)', f'={get_column_letter(len(ranged_cols) + 1)}{{r}}*{L["Cadenza (colpi/min)"]}{{r}}/60'),
    ('Danno per caricatore', f'={get_column_letter(len(ranged_cols) + 1)}{{r}}*{L["Caricatore"]}{{r}}'),
    ('Secondi a svuotare', f'=IFERROR({L["Caricatore"]}{{r}}/({L["Cadenza (colpi/min)"]}{{r}}/60),"")'),
    ('Costo conteggiato (pti)', f'=IF({L["Unita\' ammesse"]}{{r}}="",0,{L["Costo (pti)"]}{{r}})'),
]
ws_r = sheet(wb, 'Armi a distanza', ranged_cols, R, ranged_calc)

# ------------------------------------------------------------------ armi da mischia
M = []
for iid, it in sorted(items.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[0])):
    if it.get('slot_type') != 'Melee': continue
    ms = it.get('moveset') or {}
    M.append(dict(id=iid, nome=it.get('displayName'), fazione=fac(iid, it), produttore=it.get('manufacturer', ''), mani=it.get('hand_type', ''),
                  ammesse=it.get('allowed_units') or [], costo=it.get('point_cost', 0), peso=it.get('weight_kg', 0), danno=it.get('base_damage', 0),
                  perforazione=it.get('armor_penetration', ''), portata=it.get('melee_reach', ''), alle_spalle=it.get('backstab_multiplier', ''),
                  colpo_base=it.get('default_melee_type', ''), mosse=len(ms.get('nodes', {})) if isinstance(ms, dict) else '',
                  tipi=', '.join(f'{k} {v}%' for k, v in (it.get('damage_types') or {}).items()), file=it['_file']))
mel_cols = [('Id', 'id'), ('Nome', 'nome'), ('Fazione', 'fazione'), ('Produttore', 'produttore'), ('Mani', 'mani'), ('Unita\' ammesse', 'ammesse'),
            ('Costo (pti)', 'costo'), ('Peso (kg)', 'peso'), ('Danno base', 'danno'), ('Perforazione', 'perforazione'), ('Portata (m)', 'portata'),
            ('Moltiplicatore alle spalle', 'alle_spalle'), ('Colpo di base', 'colpo_base'), ('Mosse nella sequenza', 'mosse'),
            ('Tipi di danno', 'tipi'), ('File', 'file')]
LM = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(mel_cols)}
ws_m = sheet(wb, 'Armi da mischia', mel_cols, M, [('Costo conteggiato (pti)', f'=IF({LM["Unita\' ammesse"]}{{r}}="",0,{LM["Costo (pti)"]}{{r}})')])

# ------------------------------------------------------------------ equipaggiamento
E = []
for iid, it in sorted(items.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[0])):
    if it.get('slot_type') != 'equipment': continue
    E.append(dict(id=iid, nome=it.get('displayName'), fazione=fac(iid, it), tipo=it.get('equipment_type', ''), ammesse=it.get('allowed_units') or [],
                  costo=it.get('point_cost', 0), peso=it.get('weight_kg', 0), usi=it.get('equipment_uses', ''), bonus=it.get('ammo_capacity_bonus', ''),
                  esp_raggio=it.get('explosion_radius', ''), esp_danno=it.get('explosion_damage', ''), cura=it.get('heal_amount', ''),
                  durata=it.get('effect_duration', ''), struttura=it.get('structure_health', ''), evoca=it.get('summon_unit', ''),
                  descrizione=it.get('comment', ''), file=it['_file']))
eq_cols = [('Id', 'id'), ('Nome', 'nome'), ('Fazione', 'fazione'), ('Tipo', 'tipo'), ('Unita\' ammesse', 'ammesse'), ('Costo (pti)', 'costo'),
           ('Peso (kg)', 'peso'), ('Usi', 'usi'), ('Bonus munizioni', 'bonus'), ('Esplosione raggio (m)', 'esp_raggio'), ('Esplosione danno', 'esp_danno'),
           ('Cura', 'cura'), ('Durata effetto (s)', 'durata'), ('Salute struttura', 'struttura'), ('Evoca', 'evoca'), ('Descrizione', 'descrizione'), ('File', 'file')]
LE = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(eq_cols)}
ws_e = sheet(wb, 'Equipaggiamento', eq_cols, E, [('Costo conteggiato (pti)', f'=IF({LE["Unita\' ammesse"]}{{r}}="",0,{LE["Costo (pti)"]}{{r}})')],
             widths={'Descrizione': 60})

# ------------------------------------------------------------------ armature
A = []
for aid, a in sorted(armors.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[1].get('location', ''), kv[0])):
    res = a.get('resistances') or {}
    A.append(dict(id=aid, nome=a.get('displayName'), fazione=fac(aid, a), posizione=a.get('location', ''), ammesse=a.get('allowed_units') or [],
                  costo=a.get('point_cost', 0), peso=a.get('weight', 0), armatura=a.get('armor_rating', 0), copertura=a.get('coverage', ''),
                  durata=a.get('max_durability', ''), r_pierce=res.get('pierce', ''), r_slash=res.get('slash', ''), r_blunt=res.get('blunt', ''),
                  r_energy=res.get('energy', ''), file=a['_file']))
ar_cols = [('Id', 'id'), ('Nome', 'nome'), ('Fazione', 'fazione'), ('Posizione', 'posizione'), ('Unita\' ammesse', 'ammesse'), ('Costo (pti)', 'costo'),
           ('Peso (kg)', 'peso'), ('Armatura', 'armatura'), ('Copertura', 'copertura'), ('Durata', 'durata'), ('Resist. perforante', 'r_pierce'),
           ('Resist. taglio', 'r_slash'), ('Resist. contundente', 'r_blunt'), ('Resist. energia', 'r_energy'), ('File', 'file')]
LA = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(ar_cols)}
ws_a = sheet(wb, 'Armature', ar_cols, A, [('Costo conteggiato (pti)', f'=IF({LA["Unita\' ammesse"]}{{r}}="",0,{LA["Costo (pti)"]}{{r}})')])

# ------------------------------------------------------------------ dotazioni di base, col costo in battaglia
D = []
for uid, u in sorted(units.items(), key=lambda kv: (fac(kv[0], kv[1]), kv[1].get('point_cost', 0))):
    lo = u.get('default_loadout', {}) or {}
    eq = (lo.get('equipment') or []) + ['', '', '']
    ar = lo.get('armor') or {}
    D.append(dict(id=uid, nome=u.get('displayName'), primaria=lo.get('primary', ''), secondaria=lo.get('secondary', ''), mischia=lo.get('melee', ''),
                  eq1=eq[0], eq2=eq[1], eq3=eq[2], head=ar.get('head', ''), torso=ar.get('torso', ''), arm_l=ar.get('arm_l', ''),
                  arm_r=ar.get('arm_r', ''), leg_l=ar.get('leg_l', ''), leg_r=ar.get('leg_r', '')))
do_cols = [('Id', 'id'), ('Unita\'', 'nome'), ('Primaria', 'primaria'), ('Secondaria', 'secondaria'), ('Mischia', 'mischia'),
           ('Equip. 1', 'eq1'), ('Equip. 2', 'eq2'), ('Equip. 3', 'eq3'), ('Testa', 'head'), ('Torso', 'torso'), ('Braccio sx', 'arm_l'),
           ('Braccio dx', 'arm_r'), ('Gamba sx', 'leg_l'), ('Gamba dx', 'leg_r')]
LD = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(do_cols)}


def lookup(sheetname, ws, idcell):
    idc, cc = col(ws, 'Id'), col(ws, 'Costo conteggiato (pti)')
    n = ws.max_row
    return f"IFERROR(INDEX('{sheetname}'!${cc}$2:${cc}${n},MATCH({idcell},'{sheetname}'!${idc}$2:${idc}${n},0)),0)"


calc = []
for h in ('Primaria', 'Secondaria'):
    calc.append((f'Pti {h.lower()}', '=' + lookup('Armi a distanza', ws_r, f'{LD[h]}{{r}}')))
calc.append(('Pti mischia', '=' + lookup('Armi da mischia', ws_m, f'{LD["Mischia"]}{{r}}')))
for h in ('Equip. 1', 'Equip. 2', 'Equip. 3'):
    calc.append((f'Pti {h.lower()}', '=' + lookup('Equipaggiamento', ws_e, f'{LD[h]}{{r}}')))
calc.append(('Pti armatura', '=' + '+'.join(lookup('Armature', ws_a, f'{LD[h]}{{r}}') for h in ('Testa', 'Torso', 'Braccio sx', 'Braccio dx', 'Gamba sx', 'Gamba dx'))))
ucost = f"IFERROR(INDEX('Unita'!${col(ws_u, 'Costo (pti)')}$2:${col(ws_u, 'Costo (pti)')}${ws_u.max_row},MATCH(A{{r}},'Unita'!$A$2:$A${ws_u.max_row},0)),0)"
c0 = len(do_cols) + 1
calc.append(('Pti unita\'', '=' + ucost))
calc.append(('Costo in battaglia (pti)', f'=SUM({get_column_letter(c0)}{{r}}:{get_column_letter(c0 + len(calc) - 1)}{{r}})'))
ws_d = sheet(wb, 'Dotazioni', do_cols, D, calc)
# formule dentro sheet(): {r} gia' sostituito riga per riga
# costo in battaglia anche nel foglio delle unita'
cb = col(ws_d, 'Costo in battaglia (pti)'); n_d = ws_d.max_row
cu = ws_u.max_column + 1
ws_u.cell(row=1, column=cu, value='Costo in battaglia con la dotazione (pti)').font = HEAD
ws_u.cell(row=1, column=cu).fill = CALC_FILL
ws_u.cell(row=1, column=cu).alignment = Alignment(wrap_text=True)
for r in range(2, ws_u.max_row + 1):
    c = ws_u.cell(row=r, column=cu, value=f"=IFERROR(INDEX('Dotazioni'!${cb}$2:${cb}${n_d},MATCH(A{r},'Dotazioni'!$A$2:$A${n_d},0)),\"\")")
    c.font = BODY
ws_u.column_dimensions[get_column_letter(cu)].width = 16
ws_u.tables[list(ws_u.tables.keys())[0]].ref = f"A1:{get_column_letter(cu)}{ws_u.max_row}"

# ------------------------------------------------------------------ duelli
if DUELS and os.path.exists(DUELS):
    S = json.load(open(DUELS))
    rows = [dict(id=r['id'], nome=r['name'], fazione=FACTION.get(r['faction'], r['faction']), base=r.get('base_cost', ''), costo=r['cost'], forza=r['rating'], attesa=r['expected'],
                 vittorie=r['winrate'], salute=r['hp_left'], coerente=r['fair_cost']) for r in S['rows']]
    du_cols = [('Id', 'id'), ('Unita\'', 'nome'), ('Fazione', 'fazione'), ('Costo base (pti)', 'base'), ('Costo in battaglia (pti)', 'costo'), ('Forza nei duelli', 'forza'),
               ('Forza attesa per il costo', 'attesa'), ('Quota di vittorie', 'vittorie'), ('Salute rimasta quando vince', 'salute'),
               ('Costo coerente (pti)', 'coerente')]
    LU = {h: get_column_letter(i + 1) for i, (h, _) in enumerate(du_cols)}
    ws_du = sheet(wb, 'Duelli', du_cols, rows, [('Scarto dalla tendenza', f'={LU["Forza nei duelli"]}{{r}}-{LU["Forza attesa per il costo"]}{{r}}'),
                                                ('Rapporto costo coerente / costo', f'=IFERROR({LU["Costo coerente (pti)"]}{{r}}/{LU["Costo in battaglia (pti)"]}{{r}},"")')])
    for r in range(2, ws_du.max_row + 1):
        ws_du[f'{LU["Quota di vittorie"]}{r}'].number_format = '0%'
        ws_du[f'{LU["Salute rimasta quando vince"]}{r}'].number_format = '0%'
        ws_du[f'{get_column_letter(len(du_cols) + 2)}{r}'].number_format = '0.00'

# ------------------------------------------------------------------ verifica
ws_v = sheet(wb, 'Verifica', [('Gravita\'', 'gravita'), ('Oggetto', 'oggetto'), ('Dove', 'dove'), ('Problema', 'problema')], P, widths={'Problema': 80})

# ------------------------------------------------------------------ formati numerici
for ws in (ws_r,):
    for r in range(2, ws.max_row + 1):
        for h in ('Danno effettivo per colpo', 'Danno al secondo (teorico)', 'Danno per caricatore', 'Secondi a svuotare'):
            ws[f'{col(ws, h)}{r}'].number_format = '0.0'

# ------------------------------------------------------------------ leggimi
readme['A1'] = 'Catalogo di unita\', armi, equipaggiamento e armature'; readme['A1'].font = TITLE
lines = [
    f"Generato il {datetime.date.today().isoformat()} da Tools/Balance/catalog_xlsx.py leggendo Sandbox/GameData (Units, Weapons, Armors).",
    "Per rigenerarlo: python3 Tools/Balance/catalog_xlsx.py catalogo.xlsx --duels summary.json",
    '',
    'Fogli',
    'Unita: statistiche di base di ogni unita\' e costo in battaglia con la sua dotazione di base.',
    'Armi a distanza, Armi da mischia, Equipaggiamento, Armature: un oggetto per riga, con le unita\' che possono usarlo.',
    'Dotazioni: cosa porta ogni unita\' di base, e quanti punti vale ogni pezzo.',
    'Duelli: forza misurata nel banco dei duelli (1 contro 1, 10 duelli per coppia) e costo coerente.',
    'Verifica: problemi trovati nei dati (ERRORE, AVVISO, NOTA).',
    '',
    'Colonne',
    'Intestazione scura: dati presi dai file del gioco. Intestazione bruna: formule calcolate nel foglio (si aggiornano se cambi un numero).',
    'Costo conteggiato: come lo conta il gioco (TrainedUnit::CalculateBattlePoints): un oggetto vale punti solo se e\' riservato a certe unita\'; '
    'un oggetto comune a tutti vale 0.',
    'Danno al secondo: teorico, a cadenza piena, senza ricariche, mira, perforazione e calo con la distanza.',
    'Danno effettivo per colpo: danno x pallettoni; per le armi esplosive senza danno diretto, il danno dell\'esplosione.',
    'Costo coerente (Duelli): il costo in battaglia (unita\' + dotazione) per cui la forza misurata starebbe sulla tendenza di tutte le '
    'unita\'. Il duello 1 contro 1 non misura cosa un\'unita\' aggiunge a una squadra.',
]
for i, t in enumerate(lines, start=3):
    c = readme.cell(row=i, column=1, value=t); c.font = Font(name=F, bold=t in ('Fogli', 'Colonne'))
readme.column_dimensions['A'].width = 140
wb.save(OUT)
print('scritto', OUT)
