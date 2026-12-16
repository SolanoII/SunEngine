# MapForge: mappe generate da script

`battlefield.py` scrive `Sandbox/GameData/Maps/vsbot_trincee.json` ("Trincee di Solemnace", Vs Bot 5 contro 5):

```
python3 Tools/MapForge/battlefield.py            # stessa mappa ogni volta (seme 7)
python3 Tools/MapForge/battlefield.py --seed 12  # crateri e detriti in altri punti
```

La mappa e' simmetrica (rotazione di 180 gradi): si disegna la meta' della squadra 0 e si ruota per la squadra 1.

- prima linea a denti con traverse, muri di terra (vestiti da `trench_berm`), gradino di tiro, sacchi sul
  parapetto, varchi per uscire e passerelle (`duckboard`) sul fondo; fuori dal muro un argine di terra (`earth_bank`)
- due camminamenti con gomito dalla base alla prima linea
- casamatta di cemento su un rialzo con feritoia, porta e tetto; nido di mitragliatrice di sacchi
- terra di nessuno: due file di reticolati con varchi, cavalli di frisia, crateri (`crater`), alberi morti, croci,
  rovina della fattoria al centro
- bordi: muri invisibili (`"hidden": true`) coperti da terrapieni; oltre il bordo il terreno continua (`skirt`) con due
  file di colline di terra sempre piu' grandi verso la nebbia, cosi' non si vede mai il vuoto

`metro.py` scrive `vsbot_metro.json` ("Scalo di Tiefenbahn"): trincea ferroviaria fra muri alti 8 m, una galleria a
tubbing su un fianco (pezzi Fab, vedi `Tools/ModelForge/fab`), binari con le carrozze deragliate al centro, l'officina
sull'altro fianco. `arenas.py` mette anche massi (`rock_cluster`), tronchi bruciati (`burnt_log`) e il ceppo con
l'ascia (`axe_stump`) nella Piana.

## Formato

| voce | cosa fa |
|---|---|
| `{"type": "block", ...}` | collisione + navmesh; `material` sceglie la superficie, `"hidden": true` la nasconde |
| `{"type": "prop", "model": "crater", "position": [x, y, z], "yaw": 90, "scale": 1.2}` | solo da vedere: `Models/Props/<model>.glb`, base nel punto dato; `scale` numero o `[x, y, z]` |
| `"terrain": {..., "skirt": 60}` | anello di terreno fuori dai bordi, solo da vedere (niente navmesh) |
| `"terrain": {..., "holes": [[x, z, mezzo lato, profondita'], ...]}` | buche dei crateri: il terreno si spezza in rettangoli attorno ai quadrati, sotto si mettono i gradini della conca |
| `"scatter_props": false` | niente reticolati/croci sparsi a caso (la mappa li mette gia' a mano) |
| `{"type": "block", ..., "stand_in": "metro_wagon"}` | collisione di un prop che puo' mancare: nascosta se `Models/Props/<id>.glb` c'e', disegnata al suo posto se manca |

I blocchi di sacchi, terrapieni bassi, tronchi e mucchi di macerie (`rubble` bassi e tozzi -> `concrete_rubble`) vengono comunque vestiti dai prop (`Sandbox/GameLayerProps.cpp`), che
prendono altezza e spessore esatti del blocco (misurati sulla mesh): quello che si vede e' quello che ferma.

## Collisioni: cio' che si vede, ferma

I prop non hanno collisione da soli: per ogni cosa solida lo script mette sotto un blocco `"hidden": true` (collisione,
colpi e navmesh, senza figura; il gioco non lo veste e non ci sparge detriti attorno):

| prop | collisione |
|---|---|
| `barbed_wire` | blocco basso 2.9 x 0.85 x 0.7: ferma il passo e i colpi bassi, si passa dai varchi |
| `czech_hedgehog` | 1.1 x 1.15 x 1.1 (per la scala del prop) |
| `grave_cross` | palo 0.2 x 1.55 x 0.2 |
| `earth_bank` davanti alle trincee | gradini nascosti sotto la scarpata (`slope_steps`, 4 per argine, meno di 0.6 m l'uno): ci si sale camminando, i colpi si fermano nella terra |
| `earth_bank` ai bordi | i muri invisibili cominciano a meta' del pendio: ci si ferma sulla terra, non ci si affonda dentro |
| `crater` | buca vera: il terreno si taglia sotto (`terrain.holes`), la mesh scende fino a 0.8 m per la scala y e il suo orlo copre il bordo del taglio; nella conca 5 anelli di gradini nascosti (salto < 0.45 m): si scende e si risale camminando |
| `duckboard` | nessuna: a filo del terreno |

Le mappe con `"scatter_props"` (filo, cavalli di frisia e croci sparsi a caso) li ricevono da `MapLoader::ScatterSolidProps`,
ognuno con il suo blocco nascosto e nella navmesh.
