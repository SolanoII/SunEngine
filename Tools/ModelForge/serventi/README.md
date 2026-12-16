# Fratelli Serventi dell'Ordo Domus Humilitatis (Blender)

I Dienende Brüder, detti Graumäntler dal mantello grigio: tecnici, ingegneri, artiglieri dell'Ordine. Non hanno passato
la Trascrizione (il DNA riscritto dal Vanguardio dell'Ordine), quindi sono umani: corpo umano del gioco
(`footman/model.glb`, stesse ossa) e armature da umano. Il segno della casta e' la croce a tau (mezza croce) nera sul
mantello grigio.

```
python3 build.py --variant knecht            # -> Sandbox/GameData/Models/Characters/footman/variants/ordo_knecht.glb
python3 build.py --variant halbbruder        # -> Sandbox/GameData/Models/Characters/footman/variants/ordo_halbbruder.glb
python3 build.py --variant buechsenmeister   # -> .../footman/variants/ordo_buechsenmeister.glb
python3 build.py --variant <...> --fast      # senza cottura, per provare le forme
```

Costruito con gli stessi attrezzi della League Security (`../security/build.py`, copiati in `build.py`): pezzi rigidi
sul loro osso, stoffa e cuoio coi pesi della pelle vicina, texture cotte con Cycles sulle scansioni CC0 di Poly Haven.

- **Knecht** (grado I): il servo, manovale per le riparazioni pesanti. Niente mantello (il grigio si guadagna):
  camiciotto di tela, passamontagna e berretto di lana, cinturone degli attrezzi, sacco sulla schiena.
- **Halbbruder** (grado II): tuta da lavoro, giubba di tela, passamontagna con occhialoni a tubo e respiratore col filtro,
  cappuccio di lana grigia, mantelletta col tau, cinturone con le tasche, la chiave inglese e il martello, borsa di
  tela e cavo arrotolato a tracolla, stivali.
- **Büchsenmeister** (grado III): giubba grigia, corazza a piastre col tau, spallacci, elmetto con le cuffie contro lo
  scoppio, mantello grigio lungo fino al polpaccio, schinieri e ginocchiere, zaino delle munizioni coi proiettili.

## Parti accendibili

| Parte | Gruppo | Pezzo d'armatura |
|---|---|---|
| `kn_cap` | head | base del Knecht |
| `kn_hood` | head | `head_knecht_hood` (Cappuccio del Servente) |
| `kn_sack` | back | base del Knecht |
| `kn_basket` | back | `back_knecht_basket` (Gerla dei Mattoni) |
| `kn_apron` | waist | `waist_knecht_apron` (Grembiule di Cuoio) |
| `srv_hood` | head | base dell'Halbbruder |
| `srv_site_helm` | head | `head_halbbruder_site_helm` (Elmetto da Cantiere) |
| `srv_apron` | waist | `waist_halbbruder_apron` (Grembiule di Cuoio) |
| `srv_bracers` | arms | `arm_l/r_halbbruder_bracer` (Bracciali Isolanti) |
| `srv_kneepads` | legs | `leg_l/r_halbbruder_kneepad` (Ginocchiere) |
| `srv_helm` | head | base del Büchsenmeister |
| `srv_helm_heavy` | head | `head_buechsenmeister_heavy_helm` (Elmetto Pesante del Pezzo) |
| `srv_bandolier` | back | `back_buechsenmeister_bandolier` (Bandoliera dei Proiettili) |
| `srv_heavy_arms` | arms | `arm_l/r_buechsenmeister_heavy` (Bracciali Rigidi) |
| `srv_heavy_legs` | legs | `leg_l/r_buechsenmeister_cuisse` (Cosciali) |

`variants/<id unita'>.json` dice che e' un'armatura completa e qual e' la parte di base della testa.
