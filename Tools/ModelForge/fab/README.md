# Pezzi presi da Fab

Asset gratuiti o gia' nella libreria Fab di Leonardo, convertiti per il motore. **I `.glb` che escono da qui non vanno
nel repository** (e' pubblico e la licenza di Fab non permette di ridistribuire gli asset da soli): sono in
`Sandbox/GameData/Models/Props/.gitignore` e si rifanno sul proprio PC con lo script. Nel gioco finito (la demo) ci
possono stare, dentro il pacchetto del gioco.

| script | pacchetto Fab | licenza | cosa esce |
|---|---|---|---|
| `subway.py` | Modular Subway Tunnels (Abandoned World), formato FBX (`modular_subway_tunnels_meshes.zip`) | Standard, Personal, preso gratis il 15/12/2026 | `metro_*.glb` per lo Scalo di Tiefenbahn (`vsbot_metro`) |

```
pip install bpy                                   # Blender come modulo Python (una volta)
python Tools/ModelForge/fab/subway.py --zip "%USERPROFILE%\Downloads\modular_subway_tunnels_meshes.zip"
python Tools/ModelForge/fab/subway.py --zip ... --only metro_tubing,metro_portal
```

Lo zip FBX contiene solo le mesh: le texture originali sono nel `.unitypackage` (1.28 GB). Ogni materiale del pacchetto
diventa una famiglia di TSDH (cemento, pavimento, ghisa arrugginita, vernice verde scrostata, legno, gomma) con foto di
Poly Haven (CC0) scaricate in `_photo/`, scurite e spente secondo `../ART_DIRECTION.md`, ripetute a cubo in metri.

| id | pezzo | misure (x, alto, z) |
|---|---|---|
| `metro_tubing` | anello di galleria a tubbing di ghisa, il pavimento e' a y 0 | 11 x 6.8 x 8.3 |
| `metro_floor` | soletta del pavimento della galleria | 11 x 0.6 x 7.1 |
| `metro_rail` | binario con traversine | 6 x 0.36 x 2.7 |
| `metro_portal` | portale stagno di cemento alla bocca (varco 4.8 x 4.3, spostato di 0.3 m nel modello) | 8 x 6.6 x 0.55 |
| `metro_pillar`, `metro_beam` | pilastro con la fascia gialla e nera, trave | 0.63 x 8.3; 4.5 x 1.5 x 0.4 |
| `metro_wagon`, `metro_wagon_b`, `metro_flatcar` | carrozze e carro pianale | 6.3 x 3.4 x 2.3 |
| `metro_generator`, `metro_pump`, `metro_cistern`, `metro_fan` | macchine dell'officina | |
| `metro_panel`, `metro_control` | quadri elettrici e banchi di comando | |
| `metro_crate`, `metro_crate_long`, `metro_shelving` | casse e scaffali | |

Nelle mappe ogni pezzo solido ha sotto un blocco con `"stand_in": "<id>"`: se il `.glb` manca (per esempio su un clone
nuovo del repository) il gioco disegna il blocco al suo posto e scrive un avviso, cosi' non ci sono muri invisibili.
