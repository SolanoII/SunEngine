# Rapporto del banco dei duelli (SUN_DUEL, Sandbox/GameLayerDuel.cpp).
#
#   python3 Tools/Balance/report.py duel_0.jsonl duel_1.jsonl ... [--out summary.json]
#
# Le unita' costano da 2 a 100 punti, quindi "chi vince di piu'" dice poco: Konrad batte la Recluta, com'e' giusto.
# Il rapporto misura invece la FORZA di ogni unita' (modello di Bradley-Terry: come l'Elo, ma stimato su tutti i duelli
# insieme; i pari valgono mezzo punto) e la confronta col COSTO: una retta forza ~ log(costo) fa da tendenza, chi sta
# molto sopra e' forte per quel che costa, chi sta sotto e' debole. Dalla retta si ricava un costo "coerente".
import json, math, os, sys, glob
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
DASH = sys.argv[sys.argv.index('--dash') + 1] if '--dash' in sys.argv else None   # cartella: units.json e pairs.json per la pagina
for x in (OUT, DASH):
    if x in args: args.remove(x)

duels = []
for f in args:
    for line in open(f):
        line = line.strip()
        if line: duels.append(json.loads(line))

# Costo in battaglia: unita' + dotazione di base, contato come TrainedUnit::CalculateBattlePoints (un oggetto vale
# punti solo se e' riservato a certe unita'). E' il costo con cui l'unita' entra davvero in squadra.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit
_U, _I, _A, _R = audit.load_all()
def battle_cost(uid):
    u = _U[uid]; lo = u.get('default_loadout', {}) or {}
    pts = u.get('point_cost', 0)
    for iid in [lo.get('primary', ''), lo.get('secondary', ''), lo.get('melee', '')] + list(lo.get('equipment') or []):
        it = _I.get((iid or '').split('#')[0])
        if it and it.get('allowed_units'): pts += it.get('point_cost', 0)
    for aid in (lo.get('armor') or {}).values():
        a = _A.get((aid or '').split('#')[0])
        if a and a.get('allowed_units'): pts += a.get('point_cost', 0)
    return pts
units = {}
for uid, d in _U.items():
    units[uid] = dict(name=d.get('displayName', uid), cost=max(1, battle_cost(uid)), base_cost=d.get('point_cost', 0), role=d.get('ai_role', ''),
                      faction=uid.split('_')[0], health=d.get('health', 0))
ids = sorted({d['a'] for d in duels} | {d['b'] for d in duels})

# ---------------------------------------------------------------- tabella vittorie
W = defaultdict(float); N = defaultdict(int); T = defaultdict(list); HP = defaultdict(list); stuck = defaultdict(int)
for d in duels:
    a, b, w = d['a'], d['b'], d['winner']
    N[(a, b)] += 1; N[(b, a)] += 1
    sa = 1.0 if w == 0 else (0.0 if w == 1 else 0.5)
    W[(a, b)] += sa; W[(b, a)] += 1 - sa
    if not d['timeout']: T[(a, b)].append(d['time']); T[(b, a)].append(d['time'])
    if w == 0: HP[a].append(d['hpA'])
    if w == 1: HP[b].append(d['hpB'])
    if d['timeout'] and d['hpA'] > 0.99 and d['hpB'] > 0.99: stuck[(a, b)] += 1

# ---------------------------------------------------------------- Bradley-Terry (MM, con un poco di regolarizzazione)
s = {u: 1.0 for u in ids}
for _ in range(500):
    new = {}
    for i in ids:
        wins = sum(W[(i, j)] for j in ids if j != i) + 0.5
        den = sum(N[(i, j)] / (s[i] + s[j]) for j in ids if j != i and N[(i, j)]) + 1.0 / (s[i] + 1.0)
        new[i] = wins / den
    g = math.exp(sum(math.log(v) for v in new.values()) / len(new))
    s = {k: v / g for k, v in new.items()}
rating = {u: 400 * math.log10(s[u]) + 1000 for u in ids}   # scala tipo Elo, media 1000

# ---------------------------------------------------------------- tendenza forza ~ log(costo)
xs = [math.log(units[u]['cost']) for u in ids]; ys = [rating[u] for u in ids]
mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1e-9, sum((x - mx) ** 2 for x in xs))
icpt = my - slope * mx
rows = []
for u in ids:
    c = units[u]['cost']
    expected = icpt + slope * math.log(c)
    resid = rating[u] - expected
    fair = math.exp((rating[u] - icpt) / slope) if slope > 1e-6 else c
    games = sum(N[(u, j)] for j in ids if j != u)
    wr = sum(W[(u, j)] for j in ids if j != u) / max(1, games)
    rows.append(dict(id=u, name=units[u]['name'], faction=units[u]['faction'], role=units[u]['role'], cost=c, base_cost=units[u]['base_cost'],
                     rating=round(rating[u]), expected=round(expected), residual=round(resid), fair_cost=round(fair, 1),
                     winrate=round(wr, 3), games=games,
                     hp_left=round(sum(HP[u]) / len(HP[u]), 2) if HP[u] else None))
rows.sort(key=lambda r: -r['residual'])

# ---------------------------------------------------------------- sorprese: chi costa meno della meta' e vince spesso
upsets = []
for a in ids:
    for b in ids:
        if a == b or not N[(a, b)]: continue
        ca, cb = units[a]['cost'], units[b]['cost']
        if ca * 2 <= cb and W[(a, b)] / N[(a, b)] >= 0.5:
            upsets.append(dict(cheap=a, expensive=b, cost_cheap=ca, cost_exp=cb, score=round(W[(a, b)] / N[(a, b)], 2), games=N[(a, b)]))
upsets.sort(key=lambda u: (-u['score'], u['cost_cheap'] / u['cost_exp']))

matrix = {a: {b: (round(W[(a, b)] / N[(a, b)], 2) if N[(a, b)] else None) for b in ids} for a in ids}
ttk = {a: {b: (round(sum(T[(a, b)]) / len(T[(a, b)]), 1) if T[(a, b)] else None) for b in ids} for a in ids}
fac = defaultdict(list)
for r in rows: fac[r['faction']].append(r['residual'])
summary = dict(duels=len(duels), units=ids, slope=round(slope, 1), intercept=round(icpt, 1), rows=rows, upsets=upsets,
               matrix=matrix, ttk=ttk, stuck=[dict(a=a, b=b, n=n) for (a, b), n in sorted(stuck.items(), key=lambda x: -x[1]) if a < b],
               factions={k: round(sum(v) / len(v)) for k, v in fac.items()},
               draws=sum(1 for d in duels if d['winner'] == -1), timeouts=sum(1 for d in duels if d['timeout']))
if OUT: json.dump(summary, open(OUT, 'w'), indent=1, ensure_ascii=False)

print(f"{len(duels)} duelli, {len(ids)} unita', pari {summary['draws']}, a tempo {summary['timeouts']}")
print(f"forza = {icpt:.0f} + {slope:.0f} * ln(costo)")
print(f"{'unita':28s} {'pti':>4s} {'forza':>6s} {'attesa':>6s} {'scarto':>6s} {'costo coerente':>14s} {'vitt%':>6s}")
for r in rows:
    print(f"{r['name'][:28]:28s} {r['cost']:4d} {r['rating']:6d} {r['expected']:6d} {r['residual']:+6d} {r['fair_cost']:14.1f} {r['winrate']*100:6.0f}")
print('sorprese (costa meno della meta\' e vince almeno meta\' dei duelli):')
for u in upsets[:15]: print(f"  {units[u['cheap']]['name']} ({u['cost_cheap']}) contro {units[u['expensive']]['name']} ({u['cost_exp']}): {u['score']*100:.0f}% su {u['games']}")
print('fazioni (scarto medio):', summary['factions'])

if DASH:
    os.makedirs(DASH, exist_ok=True)
    me = open(os.path.abspath(__file__)).read()
    meta = [dict(label='report.py', value=me, type='code', lang='python'),
            dict(label='Input', value=', '.join(os.path.basename(a) for a in args)),
            dict(label='Duelli', value=str(len(duels)))]
    draws_u = defaultdict(int); still_u = defaultdict(int)
    for d in duels:
        if d['winner'] == -1: draws_u[d['a']] += 1; draws_u[d['b']] += 1
        if d['timeout'] and d['hpA'] > 0.99 and d['hpB'] > 0.99: still_u[d['a']] += 1; still_u[d['b']] += 1
    urows = [dict(r, draws=draws_u[r['id']], nocontact=still_u[r['id']]) for r in rows]
    json.dump(dict(rows=urows, meta=meta), open(os.path.join(DASH, 'units.json'), 'w'), ensure_ascii=False)
    prows = []
    for a in ids:
        for b in ids:
            if a == b or not N[(a, b)]: continue
            prows.append(dict(a=a, b=b, name_a=units[a]['name'], name_b=units[b]['name'], cost_a=units[a]['cost'], cost_b=units[b]['cost'],
                              score=round(W[(a, b)] / N[(a, b)], 3), games=N[(a, b)], ttk=ttk[a][b], nocontact=stuck[(a, b)] + stuck[(b, a)]))
    json.dump(dict(rows=prows, meta=meta), open(os.path.join(DASH, 'pairs.json'), 'w'), ensure_ascii=False)
