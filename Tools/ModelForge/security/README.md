# Courier's League Security (Blender)

Agente di sicurezza della Courier's League, l'istituzione della Kingship che registra Courier e corporazioni.
Disegno originale: dalle forze di sicurezza in genere prende solo le idee di base (giubba di cuoio sotto la corazza,
maschera antigas con lenti tonde, carapace a piastre, equipaggiamento da servizio), con forme, colori e simboli propri.

- **Elmetto sopra la maschera**: calotta squadrata e bassa con la tesa che si allarga sui fianchi e dietro (bordo
  arrotolato), visiera vera sopra gli occhi imperniata ai lati, paranuca a lame. Sotto, la maschera chiusa con due lenti
  tonde ambrate cerchiate d'ottone e il respiratore a muso con la griglia incassata e due filtri laterali. Il tubo scende
  alla scatola del respiratore sul petto.
- **Giubba** di cuoio cerato nero-bruno col collo alto: busto e maniche presi dalla pelle del corpo (lisciati). Le gambe
  restano libere: tuta balistica, ginocchiere, schinieri e stivali in vista.
- **Corazza a piastre** in lacca blu-inchiostro, saltata sugli spigoli fino all'acciaio: petto con l'emblema della Lega
  (stella a otto punte nel cerchio: le otto regioni della galassia), schiena, tre lame sul ventre.
- **Spallacci** a cupola con due lame; sul sinistro la placca del grado: lamina d'ottone (grado metallico) con la gemma
  (grado gemmologico). Fascia ocra d'identificazione sul braccio sinistro.
- Bracciali, gomitiere, guanti con le nocche corazzate, cinturone con fibbia e tasche, zaino radio con l'antenna,
  stivali alti con punta d'acciaio, ginocchiere e schinieri. Sotto: tuta balistica a trama fitta.

```
python3 build.py              # -> Sandbox/GameData/Models/Characters/footman/variants/league_security.glb
python3 build.py --fast       # senza cottura, per provare le forme
DISPLAY=:99 python3 render.py league_security.blend anteprima.png [--heavy] [--close] [--cycles]
```

Il corpo e' `footman/model.glb` (stesse ossa): il gioco lo carica come variante del corpo umano per l'unita'
`league_security`; `variants/league_security.json` dice che e' un'armatura completa (`complete_armor`).

## Parti accendibili

| Parte | Gruppo | Pezzo d'armatura |
|---|---|---|
| `sec_helm` | head | base |
| `sec_helm_heavy` | head | `head_security_carapace`: cresta, guanciali, paranuca a tre lame |
| `sec_heavy_torso` | torso | `torso_security_carapace`: gorgiera e cosciali appesi al cinturone |
| `sec_heavy_arms` | arms | `arm_l/r_security_carapace`: bracciali rigidi sopra le maniche |
| `sec_heavy_legs` | legs | `leg_l/r_security_carapace`: piastre rigide sulle cosce |

Texture cotte con Cycles (colore, ORM, normali) su scansioni CC0 di Poly Haven (`../photo_lib.py`):
`blue_metal_plate` e `rusty_metal_04` (piastre e vernice saltata), `fabric_leather_02` (giubba), `brown_leather`
(guanti), `metal_plate_02` (acciaio), `hessian_230` (cinghie), `rubberized_track` (tuta).
