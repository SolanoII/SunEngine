#pragma once

#include <string>
#include <vector>
#include <unordered_map>
#include <utility>
#include <functional>
#include <memory>
#include <nlohmann/json.hpp>
#include "../Renderer/GarmentShell.h"
#include "DamageTypes.h"
#include <glm/glm.hpp>

namespace SunEngine {

    enum class HitboxLocation {
        Head,
        Torso,
        LeftArm,
        RightArm,
        LeftLeg,
        RightLeg
    };

    // Posti dell'armatura. I primi 6 sono le zone colpibili (stesso ordine di HitboxLocation); gli altri sono pezzi in
    // piu': tre decorazioni che non si sovrappongono (bacino, sopra lo zaino, testa: cappucci e dettagli), la schiena
    // (zaini, cappe) e il volto. Le statistiche dei pezzi in piu' si sommano alla zona su cui stanno (ArmorSlotHitbox).
    constexpr int kArmorSlotCount = 11;
    enum ArmorSlot { kSlotHead = 0, kSlotTorso, kSlotArmL, kSlotArmR, kSlotLegL, kSlotLegR, kSlotWaist, kSlotBack, kSlotBackDeco, kSlotHeadDeco, kSlotFace };
    inline const char* ArmorSlotKey(int i) {          // chiave nei JSON ("default_loadout.armor") e nel profilo
        static const char* k[kArmorSlotCount] = { "head", "torso", "arm_l", "arm_r", "leg_l", "leg_r", "waist", "back", "back_deco", "head_deco", "face" };
        return (i >= 0 && i < kArmorSlotCount) ? k[i] : "torso";
    }
    inline const char* ArmorSlotLabel(int i) {        // nome nell'interfaccia
        static const char* k[kArmorSlotCount] = { "TESTA", "TORSO", "BRACCIO SX", "BRACCIO DX", "GAMBA SX", "GAMBA DX",
                                                  "BACINO (decorazione)", "SCHIENA", "SOPRA LO ZAINO (decorazione)", "TESTA (decorazione)", "VOLTO" };
        return (i >= 0 && i < kArmorSlotCount) ? k[i] : "";
    }
    inline int ArmorSlotFromLocation(const std::string& s) {   // "location" nel JSON del pezzo
        static const char* k[kArmorSlotCount] = { "Head", "Torso", "LeftArm", "RightArm", "LeftLeg", "RightLeg", "Waist", "Back", "BackDeco", "HeadDeco", "Face" };
        for (int i = 0; i < kArmorSlotCount; ++i) if (s == k[i]) return i;
        return kSlotTorso;
    }
    inline HitboxLocation ArmorSlotHitbox(int i) {    // zona colpibile su cui contano le statistiche del pezzo
        static const HitboxLocation k[kArmorSlotCount] = { HitboxLocation::Head, HitboxLocation::Torso, HitboxLocation::LeftArm, HitboxLocation::RightArm,
            HitboxLocation::LeftLeg, HitboxLocation::RightLeg, HitboxLocation::Torso, HitboxLocation::Torso, HitboxLocation::Torso, HitboxLocation::Head, HitboxLocation::Head };
        return (i >= 0 && i < kArmorSlotCount) ? k[i] : HitboxLocation::Torso;
    }

    enum class ProjectileType {
        Laser,
        Ballistic,
        Plasma,
        Explosive,
        Flamer,
        ContinuousBeam,
        Gravity,
        Psychic,
        HeavyRound            // armi heavy_round: cartucce enormi a razzo che esplodono nel bersaglio (scia e scoppio piu' grossi)
    };

    enum class WeaponSlotType {
        Primary,
        Secondary,
        Melee,
        Equipment   // dotazione tattica (scatola di munizioni, ...): slot equipaggiamento, tasti 4-5-6
    };

    enum class HandType {
        OneHanded,
        TwoHanded
    };

    struct MeleeTiming {
        float windup = 0.10f;
        float active = 0.15f;
        float recovery = 0.20f;
    };

    struct ComboWindow {
        float start = 0.10f;
        float end = 0.35f;
    };

    struct MeleeNode {
        float damageMultiplier = 1.0f;
        float staminaCost = 10.0f;
        MeleeTiming timings;
        ComboWindow comboWindow;
        std::unordered_map<std::string, glm::vec3> pose;
        std::unordered_map<std::string, std::string> transitions;
        // Movimento del colpo (PoseLib::Melee): -1 = dal tipo di attacco; 0 affondo, 1 da destra a sinistra,
        // 2 calata dall'alto, 3 da sinistra a destra, 4 spazzata bassa. Nel json: "swing": "thrust" | "right_to_left" |
        // "overhead" | "left_to_right" | "low_sweep".
        int swing = -1;
        // Tempi in fotogrammi (30 al secondo, come For Honor) da "melee_frames" dell'arma o da "frames" del nodo;
        // al caricamento diventano timings (secondi). framesSet = tempi gia' risolti.
        bool framesSet = false;
        int fStartup = 0, fActive = 0, fRecovery = 0;
    };

    // Tempi di una classe di colpi di un'arma, in fotogrammi a 30 al secondo
    struct MeleeFrameData {
        int startup = 18, chained = 15, active = 4, recovery = 21;
    };
    // "melee_frames": { "fast": {...}, "medium": {...}, "heavy": {...} } (veloce = basso, medio = normale)
    struct MeleeFrameSet {
        MeleeFrameData fast{ 12, 12, 3, 21 };
        MeleeFrameData medium{ 18, 15, 4, 21 };
        MeleeFrameData heavy{ 27, 24, 5, 30 };
    };

    struct MeleeMoveset {
        std::string entryNode = "";
        std::unordered_map<std::string, MeleeNode> nodes;
    };

    struct PowerMode {
        int ammo_cost = 1;
        float damage_mult = 1.0f;
        int ap_bonus = 0;
        int heat_generation = 0;
    };

    // Pezzo visivo di un'armatura/veste ("skin"): un cubo agganciato a un blocco dello scheletro a cubi
    // (offset dal centro del blocco, nei suoi assi) e, per il modello animato, a un osso (offset negli assi
    // del corpo: +X destra, +Y su, -Z avanti). Solo estetica: non e' una hitbox.
    struct ArmorSkinPart {
        std::string block;             // es. "Head"
        glm::vec3 offset{ 0.0f };
        std::string bone;              // es. "mixamorig1:Head" (vuoto = niente sul modello animato)
        glm::vec3 boneOffset{ 0.0f };
        glm::vec3 size{ 0.1f };
        glm::vec4 color{ 0.5f, 0.5f, 0.5f, 1.0f };
        float roughness = 0.7f;
        float metallic = 0.0f;
    };

    struct WeaponBlueprint {
        std::string id;
        std::string displayName;
        std::string faction;
        std::string unitRestriction;

        WeaponSlotType slot_type = WeaponSlotType::Primary;
        HandType hand_type = HandType::TwoHanded;
        std::string hand_type_str = "TwoHanded";

        float weight_kg = 0.0f;
        int point_cost = 5;

        bool has_scope = false;
        float scope_zoom_fov = 25.0f;
        bool has_underbarrel = false;
        std::string underbarrel_type = "shotgun";

        bool is_melee = false;
        std::string default_melee_type = "Normal";
        float default_melee_damage = 20.0f;
        std::string special_ability = "none";
        bool parry_blocks_ranged = false;   // la parata con quest'arma ferma anche i colpi a distanza (perfect deflect)
        float melee_reach = 1.85f;          // portata del colpo in mischia (metri, dal centro dell'attaccante)
        float heavy_lunge_distance = 0.0f;  // attacco pesante con scatto in avanti (metri), es. lancia dello feral_pig
        bool hasMoveset = false;
        MeleeMoveset moveset;

        int magazine_size = 0;
        float reload_time_sec = 0.0f;
        std::vector<std::string> fire_modes;
        int burst_count = 3;   // <-- NUOVO: colpi per raffica se fire_modes == ["burst"]
        float rate_of_fire = 0.0f;
        float base_damage = 0.0f;
        int armor_penetration = 0;
        float impact_force = 0.0f;
        float toughness_bypass = 0.0f;
        float range_effective = 0.0f;

        int pellet_count = 1;
        float flamer_cone_angle = 30.0f;
        float fusion_range = 4.5f;
        float fusion_multiplier = 2.5f;
        float beam_ammo_per_sec = 0.0f;
        bool reload_single = false;
        std::string back_pack;
        std::string hold_style;           // "hip" = all'anca con le prese dall'alto, "shoulder" = in spalla (lanciarazzi); vuoto = dal tipo            // modello portato sulla schiena con quest'arma (es. zaino di carica del lanciafiamme pesante)       // ricarica colpo per colpo (reload_time_sec = tempo per colpo), interrompibile sparando   // raggio continuo: cariche consumate al secondo (0 = rate_of_fire / 60)
        float damage_falloff_start = 0.0f;
        float damage_falloff_end = 0.0f;

        float spread_base = 0.0f;
        float spread_auto_multiplier = 1.0f;
        float recoil_force = 0.0f;
        float shake_intensity = 0.0f;
        float fov_kick = 0.0f;
        int suppression_value = 0;           // soppressione per colpo (MoraleSystem.h)
        float suppression_slow = 0.0f;       // rallentamento di chi e' soppresso da quest'arma (0.30 = -30% velocita')
        float handling_speed = 0.0f;
        float heat_capacity = 100.0f;
        float heat_recoil_multiplier = 1.0f;

        ProjectileType projectile_type = ProjectileType::Laser;
        // Tipo di munizione ("ammo_type"): chi muore lascia a terra il 10% dei colpi massimi delle sue armi, e li
        // raccoglie solo chi ha un'arma dello stesso tipo. Se manca nel JSON viene dal projectile_type (vedi AmmoTypes).
        std::string ammo_type;
        // Tipo preciso dell'arma ("look_type", es. "auto_rifle", "knife", "frag"): l'aspetto (trasmogrificazione) si
        // scambia solo fra oggetti dello stesso tipo. Vuoto = nessuno scambio.
        std::string look_type;
        std::string manufacturer;   // produttore ("zeughaus", "vanguard", "vrepighs", "solano"...): Codex/labels.json
        bool is_beam = true;
        glm::vec4 primary_color = glm::vec4(1.0f, 0.40f, 0.05f, 0.95f);
        glm::vec4 core_color = glm::vec4(1.0f, 1.0f, 1.0f, 1.0f);
        float projectile_speed = 100.0f;
        float projectile_length = 0.5f;
        float projectile_width = 0.38f;
        float explosion_radius = 0.0f;

        std::unordered_map<std::string, PowerMode> power_modes;

        // --- Munizioni limitate ---
        // Riserva iniziale = magazine_size * spare_magazines * ammo_multiplier dell'unita'.
        // Es. Pighcib Blasta: 6 colpi x 2 caricatori di scorta = 12 di riserva (18 in tutto).
        int spare_magazines = 4;
        // Arma viva (Sciame): colpi rigenerati al secondo dall'organo, senza ricarica e senza riserva (0 = arma normale)
        float living_ammo_per_sec = 0.0f;

        // --- Passive delle armi da mischia ---
        float backstab_multiplier = 1.0f;    // danno se colpisci alle spalle (x2 = doppio)
        MeleeFrameSet meleeFrames;            // tempi dei colpi dell'arma (melee_frames)
        bool cqc = false;                    // "cqc": arma da fuoco adatta anche al corpo a corpo: niente impaccio a distanza ravvicinata
        float wielder_speed_bonus = 0.0f;    // velocita' extra di chi la tiene in mano (0.05 = +5%)
        // Arpione ("harpoon": true): il colpo che prende un'unita' resta infilzato e legato alla cima. Tenendo premuto
        // il grilletto si riavvolge e il bersaglio viene trascinato verso chi spara (harpoon_reel_speed m/s, meno per
        // i bersagli grossi); la cima si strappa oltre harpoon_max_length metri. R o cambiare arma la mollano.
        bool harpoon = false;
        float harpoon_reel_speed = 4.5f;
        float harpoon_max_length = 26.0f;
        // Scudo frontale ("shield_front": true, es. la portiera): in mano ferma i colpi da davanti che non prendono
        // la testa (la feritoia lascia scoperto solo quello)
        bool shield_front = false;
        // Arma non ancora data a nessuno ("unassigned": true): esiste (dati, modello, Codex) ma nessuna unita' la
        // puo' equipaggiare, comprare o trovare come bottino. Si prova con le riprese (primary0=, melee0=).
        bool unassigned = false;

        // --- Dotazione tattica (slot_type "equipment") ---
        bool is_equipment = false;
        std::string equipment_type;          // "ammo_box": click sinistro = rifornisce se', destro = un compagno vicino
        int equipment_uses = 0;              // usi per partita
        float equipment_range = 5.0f;        // portata per rifornire un compagno (metri)
        float equipment_use_time = 1.0f;     // secondi per completare un rifornimento

        // Riparazione (es. chiave inglese): click destro tenuto ripara le entita' con almeno uno di questi tag
        // ("Structure", "Construct", "Mechanical": veicoli, strutture, torrette, semoventi...)
        std::vector<std::string> repair_tags;
        float repair_rate = 0.0f;            // salute riparata al secondo
        float repair_range = 2.2f;           // metri

        // Compagno grugn (equipment_type "grugn" = morso, "grugn_bomb" = carica ed esplode, uno per partita).
        // base_damage / armor_penetration = morso; explosion_radius / explosion_damage = esplosione.
        float companion_speed = 7.0f;
        float companion_attack_interval = 1.0f;
        float explosion_damage = 0.0f;
        // Scrap ("scrap_barricade"): fermo e con il click sinistro tenuto per equipment_use_time secondi costruisce
        // una barricata davanti a se' (copertura che ferma colpi e movimento), grande barricade_size.
        glm::vec3 barricade_size = glm::vec3(2.0f, 1.0f, 0.4f);
        // Zaino di cibo ("food_pack"): click sinistro lo posa a terra; per effect_duration secondi cura
        // heal_per_second ai compagni entro equipment_range metri.
        float heal_per_second = 0.0f;
        // Medikit ("medkit"): cura istantanea di heal_amount punti salute su se stessi dopo equipment_use_time secondi
        float heal_amount = 0.0f;
        // Arma pesante piazzabile ("turret", es. impulse_cannon): colpo caricato tenendo il click charge_time secondi;
        // oltre overcharge_time la torretta perde overcharge_damage salute al secondo. structure_armor = armatura
        // della torretta (riduzione del danno, 0..1); munizioni = magazine_size + magazine_size * spare_magazines.
        float charge_time = 1.5f;
        float overcharge_time = 3.0f;
        float overcharge_damage = 20.0f;
        float structure_armor = 0.0f;
        float effect_duration = 0.0f;
        // Granata ("grenade") e mina ("landmine"): explosion_radius / explosion_damage / armor_penetration.
        // fuse_time = miccia della granata o tempo per armare la mina; throw_speed = velocita' di lancio;
        // trigger_radius = quanto vicino deve passare un nemico per far scattare la mina.
        float fuse_time = 3.0f;
        // Equipaggiamenti di campo (FieldGear.h): effetto della granata a terra "smoke" (nube che copre la vista),
        // "fire" (olio che brucia), "flare" (razzo che illumina e mostra i nemici); raggio, durata e danno al secondo
        std::string grenade_effect;
        float effect_radius = 0.0f;
        float effect_dps = 0.0f;
        bool roll = false;                 // granata che rotola lontano (barile)
        float immobilize_time = 0.0f;      // mina/tagliola: blocca sul posto chi la pesta per tanti secondi
        float slow_mult = 1.0f;            // filo spinato: velocita' di chi ci passa dentro (0.4 = -60%)
        // "aggregate_bonus": aggregati in piu' per chi porta l'oggetto, per tipo di unita' ({"sciame_sciamante": 1})
        std::unordered_map<std::string, int> aggregate_bonus;
        bool explode_on_impact = false;    // granata a impatto (es. nail_grenade): scoppia appena tocca qualcosa
        float ammo_capacity_bonus = 0.0f;  // zaino munizioni ("ammo_backpack"): +50% di riserva = 0.5
        // Danno delle esplosioni a strutture e mezzi (barricate, muri, veicoli, torrette): x structure_damage_multiplier.
        // Es. granata anti-struttura del raider = 5.
        float structure_damage_multiplier = 1.0f;
        float structure_health = 250.0f;   // salute di barricate e muri costruiti con questo oggetto
        // Skin della dotazione sul corpo (es. zaino sulla schiena), come "skin_parts" delle armature
        std::vector<ArmorSkinPart> skinParts;
        std::vector<GarmentDef> garments;   // strati sul modello animato ("garments")
        float throw_speed = 14.0f;
        float trigger_radius = 0.9f;
        // Lanciagranate ("launches_grenade": true): ogni colpo e' una granata (fuse_time, explode_on_impact,
        // explosion_radius / explosion_damage) sparata a projectile_speed m/s dalla canna, con la gravita'.
        bool launches_grenade = false;
        // Fusion a colpo singolo ("fusion_shot": true): entro fusion_range danno x fusion_multiplier e +20 penetrazione
        bool fusion_shot = false;
        // Radio caster ("field_radio"): dopo equipment_use_time secondi di chiamata, summon_delay secondi dopo arriva
        // un'unita' summon_unit che segue chi l'ha chiamata e combatte con lui (cerchio verde sotto i piedi).
        std::string summon_unit;
        float summon_delay = 5.0f;
        // Colpi consumati da ogni sparo (es. ad alta potenza: 2). Con meno colpi di questi nel caricatore si ricarica.
        int ammo_per_shot = 1;
        // Cassa di munizioni ("ammo_crate"): posata a terra, E vicino = un caricatore dell'arma in mano, crate_charges volte
        int crate_charges = 3;
        // Dotazione a ricarica ("power_pack"): click = effetto per effect_duration secondi, poi equipment_cooldown secondi
        // di ricarica; move_speed_bonus = +velocita' (0.1 = +10%)
        float equipment_cooldown = 0.0f;
        float move_speed_bonus = 0.0f;
        // Insegna ("insignia"): passiva, morale +morale_bonus a chi della squadra e' entro equipment_range metri (anche chi la porta)
        float morale_bonus = 0.0f;
        // Morale (MoraleSystem.h), punti flat finche' l'oggetto e' nella dotazione: tetto in piu' e valore di partenza in piu'
        float morale_cap_bonus = 0.0f;
        float morale_start_bonus = 0.0f;
        float companion_health = 30.0f;      // il grugn si puo' uccidere: poca salute...
        float companion_evasion = 0.30f;     // ...ma schiva il 30% dei colpi

        // Unita' che possono equipaggiarla ("allowed_units"); vuoto = tutte (armi esistenti, da rivedere)
        std::vector<std::string> allowed_units;
        bool AllowedFor(const std::string& unitId) const {
            if (unassigned) return false;
            if (allowed_units.empty()) return true;
            for (const auto& u : allowed_units) if (u == unitId) return true;
            return false;
        }

        // Tipi di danno (DamageTypes.h): "damage_types" {"pierce": 60, "blast": 40}; se manca si deduce dal tipo di arma.
        // "damage_pure": un tipo solo, i tratti possono solo rinforzarlo. "damage_fx": dove si vede il tipo sul modello
        // ([{"type": "holy", "at": "muzzle"}]); se manca, ogni tipo non fisico si vede alla bocca (o lungo la lama).
        DamageSplit damage = DamageSplit::Pure(DamageType::Pierce);
        bool damage_pure = false;
        bool damage_types_set = false;      // scritti nel JSON (non dedotti)
        std::vector<DamageFxDef> damage_fx;
        bool damage_fx_set = false;

        glm::vec3 weapon_scale = glm::vec3(0.2f, 0.2f, 0.8f);
        glm::vec3 hold_offset = glm::vec3(0.6f, 0.0f, -0.2f);
        glm::vec3 barrel_offset = glm::vec3(0.0f, 0.0f, -0.4f);
    };

    struct UnitBlueprint {
        std::string id;
        std::string displayName;
        // Corpo: scheletro a cubi (Skeletons/<skeleton_id>.json, vuoto = id dell'unita'), sua scala, modello
        // animato ("human", "vrepigh", "ogre", "pighcib", "candidate", "vanguard"; vuoto = dedotto dall'id) e scala
        // del modello. Es. il feral_pig usa lo scheletro e il modello del tusker, piu' piccoli (0.85).
        std::string skeleton_id;
        float skeleton_scale = 1.0f;
        std::string animated_body;
        float model_scale = 1.0f;
        // Creatura con modello d'autore e zampe procedurali (Models/Creatures/<creature>/, CreatureRig.h): niente corpo
        // umano animato. Sciame: grado nella catena di comando (1..10: comanda chi ha un grado piu' basso) e ruolo
        // ("sciame": bonus di Sciame e rinascita sul nodo; "elite": niente bonus di Sciame).
        std::string creature;
        int swarm_rank = 0;
        std::string swarm_role;
        // Comportamento dei bot: "ranged" (tiratore), "versatile", "melee" (vuoto = versatile)
        std::string ai_role;
        int point_cost = 10;
        int max_per_squad = 5;   // quante unita' di questo tipo puo' avere una squadra ("max_per_squad")
        float base_speed = 0.0f;
        float stamina = 0.0f;
        float stamina_regen = 0.0f;
        float health = 0.0f;
        float toughness = 15.0f;
        int armor_rating = 0;
        float strength = 0.0f;
        // Arrampicata lenta (es. pighcib): muri fino a "climb_height" metri, piu' alti di quanto scavalcherebbe,
        // a "climb_speed" m/s. 0 = solo lo scavalcamento normale.
        float climb_height = 0.0f;
        // Slancio e carica (FeralCharge.h): "momentum_bonus" velocita' in piu' a slancio pieno, "momentum_time"
        // secondi di corsa dritta per arrivarci, "charge_threshold" slancio minimo per caricare, "charge_damage"
        // danno delle zanne, "quadruped_run" corsa a quattro zampe
        float momentum_bonus = 0.0f;
        float momentum_time = 2.5f;
        float charge_threshold = 0.7f;
        float charge_damage = 0.0f;
        bool quadruped_run = false;
        float climb_speed = 0.6f;
        float accuracy_skill = 0.0f;
        float melee_skill = 0.0f;
        float morale = 0.0f;
        int suppression_threshold = 0;
        float vision_range = 0.0f;
        float fov_degrees = 0.0f;
        float weight_capacity = 60.0f;
        float weightCapacity = 60.0f; // Alias di sicurezza per evitare errori di denominazione
        // Vestiti sempre visibili sotto l'armatura ("base_skin": "skin_blocks" + "skin_parts"), es. calzoni dei vrepighs
        std::vector<std::pair<std::string, glm::vec4>> baseSkinBlockColors;
        std::vector<ArmorSkinPart> baseSkinParts;
        std::vector<GarmentDef> baseGarments;   // vestiti base sul modello animato ("base_skin": {"garments": [...]})
        // Niente armi da mischia ("no_melee", es. raider): lo slot resta vuoto e i tasti della mischia usano
        // l'arma di riserva "melee_fallback" (es. botta col heavy_rifle), che non si puo' equipaggiare.
        bool no_melee = false;
        std::string melee_fallback;
        // Solo l'equipaggiamento definito per questa unita' ("strict_loadout", es. tutti gli vrepighs): niente armi e
        // armature generiche (quelle senza "allowed_units")
        bool strict_loadout = false;
        // "equip_all": l'unita' impugna ogni arma del gioco (anche quelle non assegnate), sempre, come dotazione base
        bool equip_all = false;
        // "debug": personaggio di prova (la Sfera): nessun costo in punti, l'IA non lo sceglie mai
        bool debug_unit = false;
        // "aggregates": truppe della stessa squadra che si possono assegnare a quest'unita' come gregari, per tipo,
        // col massimo ({"sciame_sciamante": 2}). Entrano in campo con lei, le segue l'IA e restano vicine; se lei
        // cade, si puo' prendere il controllo di una di loro. Gli oggetti con "aggregate_bonus" ne aggiungono.
        std::unordered_map<std::string, int> aggregates;
        // Munizioni di scorta del personaggio: moltiplica la riserva di ogni arma (1 = standard)
        float ammo_multiplier = 1.0f;
        // Dotazione base ("default_loadout"): armi ed equipaggiamento con cui l'unita' arriva nel garage
        bool has_default_loadout = false;
        std::string default_primary;
        std::string default_secondary;
        std::string default_melee;
        std::string default_equipment[3];
        // Versione della dotazione base: se un'unita' salvata nel profilo ne ha una piu' vecchia, la riceve di nuovo
        // al caricamento (es. feral_pig = 3: gli feral_pig gia' nel garage passano dal fucile laser al kit da feral_pig)
        int loadout_version = 0;
        bool has_default_armor = false;
        std::string default_armor[kArmorSlotCount];   // un pezzo per posto (ArmorSlot), "" = scoperto
        // Razza ("race", GameData/Races/races.json: umano, vrepigh, vanguard_armor) e difese di razza per tipo di danno:
        // quelle della razza piu' le "resistances" dell'unita'. Valgono su tutto il corpo, oltre all'armatura.
        std::string race;
        DamageResist resist{};
    };

    struct RaceInfo {
        std::string id, name;
        DamageResist resist{};
    };

    struct ArmorBlueprint {
        std::string id;
        std::string displayName;
        HitboxLocation location = HitboxLocation::Torso;   // zona colpibile su cui contano le statistiche
        int slot = kSlotTorso;                            // posto dell'armatura (ArmorSlot, da "location")
        // Parti del modello d'autore da mostrare ("model_parts" {"head": "vg_helm_beak"}): sui corpi che sono gia'
        // un'armatura completa (Vanguard) il pezzo accende la sua parte del gruppo al posto di quella di base.
        std::vector<std::pair<std::string, std::string>> modelParts;
        std::unordered_map<std::string, int> aggregateBonus;   // "aggregate_bonus": aggregati in piu' per tipo di unita'
        int armorRating = 0;
        float coverage = 0.85f;
        float maxDurability = 100.0f;
        float weight = 0.0f;
        int pointCost = 0;
        std::string faction;
        std::string unitRestriction;

        // Unita' che possono indossarla ("allowed_units"); vuoto = regola di "unit_restriction"
        std::vector<std::string> allowed_units;
        bool AllowedFor(const std::string& unitId) const {
            if (!allowed_units.empty()) {
                for (const auto& u : allowed_units) if (u == unitId) return true;
                return false;
            }
            return unitRestriction.empty() || unitRestriction == unitId;
        }
        // Elmetto: finche' regge, annulla il moltiplicatore del colpo in testa (es. elmetto di ferraglia del
        // pighcib: un colpo di impulse_rifle in testa non lo uccide piu' al primo colpo)
        bool blocks_headshot_bonus = false;
        float aim_bonus = 0.0f;              // elmetto con visiera: dispersione dei colpi ridotta (0.1 = -10%)

        // Skin sul campo: colore di alcuni blocchi dello scheletro ("skin_blocks": {"Torso": [r,g,b]}) e
        // pezzi aggiunti ("skin_parts"), es. vesti e elmetto del pighcib
        std::vector<std::pair<std::string, glm::vec4>> skinBlockColors;
        std::vector<ArmorSkinPart> skinParts;
        // Strati sul modello animato (texture/mesh sopra il corpo, vedi GarmentShell.h). Se ci sono, i pezzi
        // a cubi agganciati alle ossa ("bone" negli skin_parts) non vengono usati sul modello animato.
        std::vector<GarmentDef> garments;
        // Morale (MoraleSystem.h), punti flat finche' e' indossata: tetto in piu' e valore di partenza in piu'
        float morale_cap_bonus = 0.0f;
        float morale_start_bonus = 0.0f;
        // Difese per tipo di danno ("resistances" {"pierce": 10, ...} in percentuale, DamageTypes.h). "resist_pure": i
        // tratti possono solo rinforzare le difese che ci sono, non aggiungerne di nuove.
        DamageResist resist{};
        bool resist_pure = false;
    };

    class BlueprintManager {
    public:
        static BlueprintManager& Get();

        bool LoadAll(const std::string& unitsPath, const std::string& weaponsPath, const std::string& armorsPath = "");
        void LoadArmorsFromDirectory(const std::string& folderPath);
        void LoadWeaponsFromDirectory(const std::string& folderPath);
        void LoadUnitsFromDirectory(const std::string& folderPath);

        const UnitBlueprint* GetUnit(const std::string& id) const;
        const RaceInfo* GetRace(const std::string& id) const { auto it = m_Races.find(id); return it == m_Races.end() ? nullptr : &it->second; }
        const std::unordered_map<std::string, RaceInfo>& GetRaces() const { return m_Races; }
        const WeaponBlueprint* GetWeapon(const std::string& id) const;
        const ArmorBlueprint* GetArmorPiece(const std::string& id) const;

        // L'unita' puo' equipaggiare l'oggetto? Con "strict_loadout" solo se l'oggetto la elenca in "allowed_units".
        bool CanEquip(const WeaponBlueprint& w, const std::string& unitId) const {
            const UnitBlueprint* u = GetUnit(unitId);
            if (u && u->equip_all) return true;   // la Sfera: ogni arma, sempre
            if (u && u->strict_loadout) {
                for (const auto& a : w.allowed_units) if (a == unitId) return true;
                return false;
            }
            return w.AllowedFor(unitId);
        }
        bool CanEquip(const ArmorBlueprint& a, const std::string& unitId) const {
            const UnitBlueprint* u = GetUnit(unitId);
            if (u && u->strict_loadout) {
                for (const auto& x : a.allowed_units) if (x == unitId) return true;
                return false;
            }
            return a.AllowedFor(unitId);
        }

        // Esemplari degli oggetti ("id#u<n>#r<rarita'>#c<condizione>#t<tratti>", vedi Sandbox/ItemRarity.h): l'id dopo '#'
        // descrive una copia dell'arma o dell'armatura con le sue modifiche. GetWeapon/GetArmorPiece la costruiscono la
        // prima volta (dal blueprint base, con la funzione registrata qui) e la tengono: il contenuto dipende solo
        // dall'id, quindi resta valida per sempre e ogni computer in rete la ricostruisce uguale.
        using WeaponVariantFn = std::function<void(WeaponBlueprint&, const std::string& suffix)>;
        using ArmorVariantFn = std::function<void(ArmorBlueprint&, const std::string& suffix)>;
        void SetVariantBuilders(WeaponVariantFn w, ArmorVariantFn a) { m_WeaponVariantFn = std::move(w); m_ArmorVariantFn = std::move(a); }
        static std::string BaseId(const std::string& id) { return id.substr(0, id.find('#')); }

        const std::unordered_map<std::string, UnitBlueprint>& GetUnits() const { return m_Units; }
        const std::unordered_map<std::string, WeaponBlueprint>& GetWeapons() const { return m_Weapons; }
        const std::unordered_map<std::string, ArmorBlueprint>& GetArmorPieces() const { return m_Armors; }

    private:
        BlueprintManager() = default;
        std::unordered_map<std::string, UnitBlueprint> m_Units;
        std::unordered_map<std::string, RaceInfo> m_Races;
        std::unordered_map<std::string, WeaponBlueprint> m_Weapons;
        std::unordered_map<std::string, ArmorBlueprint> m_Armors;
        mutable std::unordered_map<std::string, std::unique_ptr<WeaponBlueprint>> m_WeaponVariants;   // mai cancellati: i puntatori restano validi
        mutable std::unordered_map<std::string, std::unique_ptr<ArmorBlueprint>> m_ArmorVariants;
        WeaponVariantFn m_WeaponVariantFn;
        ArmorVariantFn m_ArmorVariantFn;
    };

}