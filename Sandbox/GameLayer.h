#pragma once

#include "Engine/Core/Layer/Layer.h"
#include "Engine/Scene/Scene.h"
#include "Engine/Renderer/Camera.h"
#include "Engine/ECS/SunPhysicsSystem.h"
#include "Engine/ECS/MovementSystem.h"
#include "Engine/ECS/WeightSystem.h"
#include "Engine/ECS/HealthRegenSystem.h"
#include "Engine/ECS/MoraleSystem.h"
#include "Engine/Renderer/BodyFit.h"
#include "Engine/Renderer/ExtraBones.h"
#include "Engine/Renderer/RaceMotion.h"
#include "Engine/Renderer/MuscleTone.h"
#include "Engine/Renderer/AuthoredModel.h"
#include "Engine/Renderer/BodyGear.h"
#include "Engine/Renderer/SurfaceMaterials.h"
#include "Engine/Renderer/GrugnModel.h"
#include "Engine/Renderer/CreatureRig.h"
#include "Engine/ECS/HordeAISystem.h"
#include "Engine/ECS/MeleeCombatSystem.h"
#include "Engine/ECS/BotAISystem.h"
#include "VsBotMatchmaker.h"
#include "Engine/ECS/ParticleSystem.h"
#include "Engine/ECS/CorpseSystem.h"
#include "PlayerProfile.h"
#include "GameFeel.h"
#include "Ambience.h"
#include "UiTheme.h"
#include "Engine/Net/NetParty.h"
#include "ResearchTree.h"
#include "Engine/ECS/BlockModel.h"
#include "Engine/ECS/WeaponHold.h"
#include "Engine/ECS/RenderSystem.h"
#include "Engine/ECS/WeaponSystem.h"
#include "Engine/ECS/AmmoSystem.h"
#include "Engine/ECS/GrugnSystem.h"
#include "Engine/ECS/RepairSystem.h"
#include "Engine/ECS/ActionPose.h"
#include "Engine/ECS/TurretSystem.h"
#include "Engine/Scene/MapLoader.h"
#include "Engine/Navigation/NavMeshQuery.h"
#include "Engine/AssetManager/BlueprintManager.h"
#include "ItemRarity.h"

#include "Engine/Renderer/Pipeline/DeferredRenderer.h"
#include "Engine/Renderer/Model.h"
#include "Engine/Renderer/StaticModelShader.h"
#include "Engine/Renderer/SkinnedModel.h"
#include "Engine/Renderer/GarmentLibrary.h"
#include "Engine/Renderer/SkinnedModelShader.h"
#include "Engine/Renderer/RifleAnimationController.h"

#include <glm/glm.hpp>
#include <miniaudio.h>
#include <array>
#include <map>
#include <cstdio>
#include <optional>
#include <set>
#include <functional>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <memory>
#include "Engine/Renderer/BodySculpt.h"
#include "Engine/Renderer/BoneHitboxes.h"

namespace SunEngine {

    enum class GameState {
        MainMenu,
        Gameplay,
        MapEditor,
        GameOver
    };

    enum class MenuTab {
        StasisVault,
        Deployment,
        Research,   // albero di ricerca delle unita'
        Shop,       // negozio (Pietra Nera): per ora WIP
        Showcase,   // vetrina: razze affiancate (o un'unita' dall'albero di ricerca) con le loro animazioni
        Servers,    // lobby aperte in rete locale e sul server d'incontro, apertura della propria
        Story,      // PVE-STORY: le storie del mondo da rigiocare, fuori dal sistema delle squadre
        Storehouse, // magazzino: gli esemplari degli oggetti con rarita', condizione e tratti
        Codex,      // tutto quello che c'e' nel gioco: unita', nemici, armi, equipaggiamento, armature, con le statistiche
        Home        // ingresso: titolo, GIOCA grande e le sezioni del gioco con la loro spiegazione (GameLayerHome.cpp)
    };

    enum class EditorGizmoMode {
        Translate,
        Rotate,
        Scale
    };

    // Carnagione dei Vrepighs, come in "Primo Incontro": dal grigio sporco al viola scurissimo (prima erano verdi).
    // I Pighcib sono un grigio piu' chiaro. Indici: 0 grigio sporco ... 5 viola quasi nero.
    inline const glm::vec3 kVrepighSkin[6] = { { 0.36f, 0.34f, 0.35f }, { 0.31f, 0.28f, 0.32f }, { 0.27f, 0.22f, 0.29f },
                                               { 0.22f, 0.17f, 0.25f }, { 0.17f, 0.12f, 0.20f }, { 0.12f, 0.08f, 0.15f } };
    inline const glm::vec3 kPighcibSkin{ 0.40f, 0.37f, 0.39f };

    struct TrainedUnit {
        std::string customName;
        std::string blueprintId;
        glm::vec4 armorColor{ 1.0f };
        int facePreset = 0;
        uint64_t uid = 0;   // identita' stabile (le squadre salvate la usano: gli indici del roster cambiano)
        uint64_t aggregateOf = 0;   // aggregato di quest'unita' del garage (uid del capo, 0 = nessuno): entra con lui

        std::string primaryWeaponId = "auto_rifle_mg";
        std::string secondaryWeaponId = "footman_impulse_pistol";
        std::string meleeWeaponId = "";
        std::string equipmentSlots[3] = { "", "", "" };
        std::vector<std::string> ownedItems;   // oggetti ricercabili comprati per questa unita' (chiave inglese, trombone...)
        bool OwnsItem(const std::string& id) const {
            for (const auto& o : ownedItems) if (o == id) return true;
            return false;
        }

        std::string armorHeadId = "head_footman_recruit";
        std::string armorTorsoId = "torso_footman_recruit";
        std::string armorLeftArmId = "arm_l_footman_recruit";
        std::string armorRightArmId = "arm_r_footman_recruit";
        std::string armorLeftLegId = "leg_l_footman_recruit";
        std::string armorRightLegId = "leg_r_footman_recruit";
        // Posti in piu' dell'armatura (ArmorSlot 6..10): bacino, schiena, sopra lo zaino, testa (decorazioni), volto
        std::string armorExtraIds[kArmorSlotCount - 6] = { "none", "none", "none", "none", "none" };
        std::string* ArmorSlotRef(int slot) {   // pezzo nel posto dell'armatura (ArmorSlot)
            switch (slot) {
            case kSlotHead: return &armorHeadId; case kSlotTorso: return &armorTorsoId;
            case kSlotArmL: return &armorLeftArmId; case kSlotArmR: return &armorRightArmId;
            case kSlotLegL: return &armorLeftLegId; case kSlotLegR: return &armorRightLegId;
            default: return (slot >= 6 && slot < kArmorSlotCount) ? &armorExtraIds[slot - 6] : &armorTorsoId;
            }
        }
        const std::string& ArmorSlotId(int slot) const { return *const_cast<TrainedUnit*>(this)->ArmorSlotRef(slot); }

        // Aspetto (trasmogrificazione): per ogni slot (stesso ordine di Slots()) l'id dell'oggetto di cui mostrare
        // l'aspetto, "" = il suo. Le statistiche restano quelle dell'oggetto vero. Gli aspetti si sbloccano comprando
        // l'oggetto (PlayerProfile::looksOwned) e sono gratis.
        static constexpr int kSlotCount = 6 + kArmorSlotCount;
        std::string looks[kSlotCount];

        int exp = 0;   // esperienza accumulata da questa unita' (1 per ogni vrepigh ucciso)
        // Personaggi speciali (unita' d'elite): caduti in partita restano in ricostruzione fino a quest'ora
        // (secondi unix, 0 = pronto). Si puo' accorciare pagando energia (vedi GameLayerRebuild.cpp)
        int64_t rebuildUntil = 0;

        // Dotazione base del blueprint ("default_loadout"): armi ed equipaggiamento con cui arriva l'unita'.
        // Le unita' senza dotazione base (da definire) tengono le armi di sempre.
        void ApplyDefaultLoadout() {
            const auto* bp = BlueprintManager::Get().GetUnit(blueprintId);
            if (!bp || !bp->has_default_loadout) return;
            primaryWeaponId = bp->default_primary;
            secondaryWeaponId = bp->default_secondary;
            meleeWeaponId = bp->default_melee;
            for (int i = 0; i < 3; ++i) equipmentSlots[i] = bp->default_equipment[i];
            ApplyDefaultArmor();
        }

        // Toglie l'equipaggiamento che l'unita' non puo' piu' usare (es. vrepighs: armi generiche o cleaver vecchia),
        // rimettendo al suo posto quello della dotazione base. Ritorna true se ha cambiato qualcosa.
        // Gli slot (primaria, secondaria, mischia, 3 equipaggiamenti, poi i posti dell'armatura nell'ordine di ArmorSlot): un
        // esemplare del magazzino ci sta come "id#u<numero>..." (vedi ItemRarity.h); default_ = cosa ci va se si rompe o si perde
        std::array<std::string*, kSlotCount> Slots() {
            return { &primaryWeaponId, &secondaryWeaponId, &meleeWeaponId, &equipmentSlots[0], &equipmentSlots[1], &equipmentSlots[2],
                     &armorHeadId, &armorTorsoId, &armorLeftArmId, &armorRightArmId, &armorLeftLegId, &armorRightLegId,
                     &armorExtraIds[0], &armorExtraIds[1], &armorExtraIds[2], &armorExtraIds[3], &armorExtraIds[4] };
        }
        std::string DefaultForSlot(int i) const {
            const auto* bp = BlueprintManager::Get().GetUnit(blueprintId);
            if (!bp) return "";
            if (i == 0) return bp->default_primary;
            if (i == 1) return bp->default_secondary;
            if (i == 2) return bp->no_melee ? std::string() : bp->default_melee;
            if (i < 6) return bp->default_equipment[i - 3];
            return bp->default_armor[i - 6].empty() ? std::string("none") : bp->default_armor[i - 6];
        }
        bool SanitizeLoadout() {
            const auto& bpm = BlueprintManager::Get();
            const auto* bp = bpm.GetUnit(blueprintId);
            if (!bp) return false;
            bool changed = false;
            auto fixWeapon = [&](std::string& slot, const std::string& def) {
                if (slot.empty() || slot == "none") return;
                const auto* w = bpm.GetWeapon(slot);
                if (w && bpm.CanEquip(*w, blueprintId)) return;
                slot = def; changed = true;
            };
            fixWeapon(primaryWeaponId, bp->default_primary);
            fixWeapon(secondaryWeaponId, bp->default_secondary);
            fixWeapon(meleeWeaponId, bp->no_melee ? std::string() : bp->default_melee);
            for (int i = 0; i < 3; ++i) fixWeapon(equipmentSlots[i], bp->default_equipment[i]);
            for (int i = 0; i < kArmorSlotCount; ++i) {
                std::string& slot = *ArmorSlotRef(i);
                if (slot.empty() || slot == "none") continue;
                const auto* a = bpm.GetArmorPiece(slot);
                if (a && a->slot == i && bpm.CanEquip(*a, blueprintId)) continue;
                slot = bp->default_armor[i].empty() ? std::string("none") : bp->default_armor[i];
                changed = true;
            }
            return changed;
        }

        // Armatura / vesti base del blueprint (es. pighcib: vesti di stracci, testa scoperta)
        void ApplyDefaultArmor() {
            const auto* bp = BlueprintManager::Get().GetUnit(blueprintId);
            if (!bp || !bp->has_default_armor) return;
            for (int i = 0; i < kArmorSlotCount; ++i) *ArmorSlotRef(i) = bp->default_armor[i].empty() ? std::string("none") : bp->default_armor[i];
        }

        // Punti battaglia (code Vs Bot e limite della squadra): costo dell'unita' + costo di ogni equipaggiamento
        // gia' rivisto, cioe' con "allowed_units" (armi, dotazione, armature: es. tutto il kit di pighcib e feral_pig).
        // Le armi e armature vecchie (senza "allowed_units") non contano finche' non vengono rifatte, cosi' le
        // unita' non ancora rivedute restano nelle loro code.
        // Esemplari (rarita', tratti, ItemRarity.h): il loro costo cresce con la potenza; per gli oggetti vecchi la sola
        // differenza rispetto alla versione base conta comunque (niente passa inosservato).
        int CalculateBattlePoints() const {
            auto& bpm = BlueprintManager::Get();
            int points = 0;
            if (const auto* unitBp = bpm.GetUnit(blueprintId)) {
                if (unitBp->debug_unit) return 0;   // personaggio di prova (la Sfera): non costa nulla, armi comprese
                points += unitBp->point_cost;
            }
            for (const std::string* wId : { &primaryWeaponId, &secondaryWeaponId, &meleeWeaponId,
                                            &equipmentSlots[0], &equipmentSlots[1], &equipmentSlots[2] }) {
                const auto* wBp = bpm.GetWeapon(*wId);
                if (!wBp) continue;
                if (!wBp->allowed_units.empty()) points += wBp->point_cost;
                else if (wId->find('#') != std::string::npos) if (const auto* b = bpm.GetWeapon(BlueprintManager::BaseId(*wId))) points += std::max(0, wBp->point_cost - b->point_cost);
            }
            for (int s = 0; s < kArmorSlotCount; ++s) {
                const std::string* aId = &ArmorSlotId(s);
                const auto* aBp = bpm.GetArmorPiece(*aId);
                if (!aBp) continue;
                if (!aBp->allowed_units.empty()) points += aBp->pointCost;
                else if (aId->find('#') != std::string::npos) if (const auto* b = bpm.GetArmorPiece(BlueprintManager::BaseId(*aId))) points += std::max(0, aBp->pointCost - b->pointCost);
            }
            return points;
        }

        // Costo in punti squadra: unita' + armi (primaria, secondaria, mischia) + dotazione + pezzi di armatura
        int CalculateTotalPoints() const {
            int points = 0;
            const auto* unitBp = BlueprintManager::Get().GetUnit(blueprintId);
            if (unitBp) points += unitBp->point_cost;
            for (const std::string* wId : { &primaryWeaponId, &secondaryWeaponId, &meleeWeaponId,
                                            &equipmentSlots[0], &equipmentSlots[1], &equipmentSlots[2] }) {
                if (const auto* wBp = BlueprintManager::Get().GetWeapon(*wId)) points += wBp->point_cost;
            }

            for (int s = 0; s < kArmorSlotCount; ++s) {
                const auto* aBp = BlueprintManager::Get().GetArmorPiece(ArmorSlotId(s));
                if (aBp) points += aBp->pointCost;
            }
            return points;
        }

        float CalculateTotalWeight() const {
            float weight = 0.0f;
            const auto* w1 = BlueprintManager::Get().GetWeapon(primaryWeaponId);
            if (w1) weight += w1->weight_kg;

            const auto* w2 = BlueprintManager::Get().GetWeapon(secondaryWeaponId);
            if (w2) weight += w2->weight_kg;

            const auto* w3 = BlueprintManager::Get().GetWeapon(meleeWeaponId);
            if (w3) weight += w3->weight_kg;

            for (const auto& eId : equipmentSlots)
                if (const auto* eq = BlueprintManager::Get().GetWeapon(eId)) weight += eq->weight_kg;

            for (int s = 0; s < kArmorSlotCount; ++s) {
                const auto* aBp = BlueprintManager::Get().GetArmorPiece(ArmorSlotId(s));
                if (aBp) weight += aBp->weight;
            }
            return weight;
        }
    };

    // Statistiche dell'armatura indossata: i 6 pezzi delle zone colpibili, poi i posti in piu' (bacino, schiena,
    // decorazioni, volto) sommati alla zona su cui stanno (ArmorSlotHitbox). Gli aspetti non contano: solo i pezzi veri.
    inline void FillArmorSet(const TrainedUnit& unit, ArmorSet& set) {
        const auto& bpm = BlueprintManager::Get();
        auto applyPiece = [&](const std::string& pieceId, ArmorPiece& piece) {
            if (const auto* abp = bpm.GetArmorPiece(pieceId)) {
                piece.id = abp->id; piece.name = abp->displayName; piece.armorRating = abp->armorRating;
                piece.coverage = abp->coverage; piece.maxDurability = abp->maxDurability;
                piece.currentDurability = abp->maxDurability; piece.weight = abp->weight; piece.pointCost = abp->pointCost;
                piece.blocksHeadshotBonus = abp->blocks_headshot_bonus;
                piece.resist = abp->resist;
            }
            else piece = {};
        };
        applyPiece(unit.armorHeadId, set.head);
        applyPiece(unit.armorTorsoId, set.torso);
        applyPiece(unit.armorLeftArmId, set.leftArm);
        applyPiece(unit.armorRightArmId, set.rightArm);
        applyPiece(unit.armorLeftLegId, set.leftLeg);
        applyPiece(unit.armorRightLegId, set.rightLeg);
        set.extraIds.clear();
        for (int s = 6; s < kArmorSlotCount; ++s) {
            const auto* a = bpm.GetArmorPiece(unit.ArmorSlotId(s));
            if (!a) continue;
            set.extraIds.push_back(a->id);
            ArmorPiece* p = set.GetPiece(a->location);
            p->armorRating += a->armorRating;
            p->weight += a->weight;
            for (int t = 0; t < kDamageTypeCount; ++t) p->resist[t] = std::clamp(p->resist[t] + a->resist[t], -1.0f, 0.9f);
        }
    }

    // Aspetti visibili di un'unita' in campo (trasmogrificazione): id dell'oggetto vero (anche esemplare "id#u...") -> id
    // dell'oggetto di cui mostrare l'aspetto. C'e' solo se l'opzione "aspetti trasmogrificati" li mostra per quell'unita'.
    struct LookComponent {
        std::unordered_map<std::string, std::string> map;
    };

    struct ActiveSquadMember {
        int rosterIndex = -1;
        bool isAlive = true;
        float currentHealth = 100.0f;
    };

    // PVE-STORY: un capitolo di una storia, giocato con un personaggio fisso (non con le unita' del garage).
    // Primo Incontro: 0 = Martus Kell (fuga da A a B), 1 = sergente Ordan (stanza chiusa, ondate fino alla fine),
    // 2 = Konrad von Eber (ondate, dopo 5 minuti arriva il capo).
    struct StoryState {
        bool active = false;
        int story = 0;                       // 0 Primo Incontro, 1 Il peso delle pietre
        int chapter = 0;
        int result = 0;                      // 0 in corso, 1 obiettivo raggiunto, 2 caduto, 3 fine della linea (Ordan)
        float time = 0.0f;                   // secondi dall'inizio del capitolo
        float spawnTimer = 0.0f;
        int waveSize = 1;
        int kills0 = 0;                      // uccisioni all'inizio (m_KillCount)
        entt::entity boss = entt::null;
        bool bossSpawned = false, bossDown = false;
        bool newRecord = false;
        // Il peso delle pietre
        bool bossPhase = false;              // Gorvakh chiama a se' la pietra (sotto il 70%)
        float pointProgress[3] = { 0.0f, 0.0f, 0.0f };   // sbarco: punti di raccolta dei glatt
        bool pointDone[3] = { false, false, false };
        int pointsDone = 0;
        std::vector<entt::entity> belokh;    // ultima difesa: Konrad e i suoi compagni
        bool addedTeam = false;              // il giocatore non aveva squadra: va tolta all'uscita
    };

    // Incursione Profonda (GameLayerIncursion.cpp): corsa di 20 minuti in rovine a stanze generate ogni volta.
    // Le armi colpiscono da sole; l'esperienza raccolta fa salire di livello e a ogni livello si sceglie un'arma
    // nuova, un'arma piu' forte o un equipaggiamento. A 20 minuti il sole cade e la corsa finisce.
    struct IncRunWeapon {
        int id = 0;
        int level = 1;
        float timer = 0.0f;          // ricarica
        float phase = 0.0f;          // rotazione (schegge), stato acceso/spento
        bool on = true;
        bool evolved = false;        // arma al livello 8 + il suo equipaggiamento + uno scrigno
        float extraTimer = 0.0f;     // secondo ritmo (nova del rogo, schegge che partono...)
        std::unordered_map<std::uint32_t, float> hitCd;   // nemico -> attesa prima di colpirlo di nuovo
    };
    // Colpi in volo della corsa: mannaie che tornano, grugni che cercano, proiettili dei Vrepighs
    struct IncProj {
        glm::vec3 pos{ 0.0f }, vel{ 0.0f };
        float life = 1.0f, age = 0.0f;
        float dmg = 10.0f, radius = 1.0f;
        int kind = 0;                // 0 mannaia, 1 grugno esplosivo, 2 colpo di un Vrepigh, 3 scheggia della corona
        std::uint32_t target = 0xFFFFFFFFu;
        bool big = false;
        std::unordered_map<std::uint32_t, float> hitCd;
    };
    // Zone a terra: stendardi (e il sole piantato)
    struct IncZone { glm::vec3 pos{ 0.0f }; float radius = 3.0f, life = 4.0f, tick = 0.0f, dmg = 5.0f; bool sun = false; };
    struct IncPickup {
        glm::vec3 pos{ 0.0f };
        float value = 1.0f;
        int kind = 0;                // 0 esperienza, 1 razione, 2 calamita, 3 scrigno
        bool flying = false;
    };
    struct IncMine { glm::vec3 pos{ 0.0f }; float life = 0.0f; float arm = 0.0f; };
    struct IncBlast { glm::vec3 pos{ 0.0f }; float delay = 0.0f; float radius = 2.0f; float dmg = 10.0f; };
    struct IncursionState {
        bool active = false;
        int result = 0;              // 0 in corso, 2 caduto, 3 il sole e' caduto
        std::string charKey, charName;
        float time = 0.0f;
        int level = 1;
        float xp = 0.0f, xpNext = 5.0f;
        int kills = 0;
        int pendingLevels = 0;
        bool choosing = false;       // scelta del livello aperta (il mondo e' fermo)
        std::vector<int> offer;      // 0..99 armi, 100..199 equipaggiamenti, 200+ ripieghi
        std::vector<IncRunWeapon> weapons;
        std::vector<std::pair<int, int>> passives;   // equipaggiamento, livello
        std::vector<IncPickup> pickups;
        std::vector<IncMine> mines;
        std::vector<IncBlast> blasts;
        std::vector<IncProj> projs;
        std::vector<IncZone> zones;
        std::unordered_map<std::uint32_t, float> shooters;   // Vrepighs che sparano -> attesa del prossimo colpo
        std::vector<std::string> evolvedNames;              // evoluzioni ottenute in questa corsa
        float blastFeel = 0.0f;                              // suoni delle esplosioni: non piu' di qualcuno al secondo
        float blastVfx = 0.0f;                               // esplosioni visibili disponibili (folla ed effetti)
        float spawnTimer = 0.0f, eliteTimer = 0.0f;
        int revives = 0;
        float sunT = -1.0f;          // >= 0: il sole sta cadendo (5 s)
        float sunBlastTimer = 0.0f;
        float regenAcc = 0.0f;
        float baseMaxHp = 100.0f;
        bool warned = false;
        int shardsEarned = 0;
        int bossKills = 0;           // capi abbattuti (energia x5)
        int64_t energyEarned = 0;
        bool newRecord = false;
        std::vector<std::string> newAlmanac;   // oggetti visti per la prima volta in questa corsa
        std::vector<std::string> toasts;       // messaggi brevi in alto (scrigni, rialzato...)
        float toastTimer = 0.0f;
        std::set<std::uint32_t> elites;
    };

    // 5v5: ogni giocatore (tu o un'IA) porta la sua squadra; quando l'unita' in campo cade rientra con un'altra.
    enum class VsBotSlotState { Reserve, InField, Fallen };
    struct VsBotSlot {
        TrainedUnit unit;
        int rosterIdx = -1;                      // solo per il giocatore: indice nel roster del garage
        int points = 0;                          // punti battaglia (unita' + equipaggiamento)
        VsBotSlotState state = VsBotSlotState::Reserve;
        entt::entity entity = entt::null;        // bot in campo (il giocatore usa m_PlayerEntity)
        int leader = -1;                         // aggregato: slot del capo nella stessa squadra (-1 = nessuno)
    };
    struct VsBotPlayer {
        std::string name;
        int team = 0;
        bool human = false;
        std::uint64_t owner = 0;                 // giocatore vero: il suo id in rete (0 = io, da solo)
        bool local = false;                      // sono io (su questo computer)
        int style = 0;                           // bot: schema della squadra (VsBotStyleName)
        std::vector<VsBotSlot> squad;
        int active = -1;                         // slot in campo, -1 = in attesa di rientrare
        float respawnTimer = 0.0f;
        int64_t score = 0;                       // punti fatti in partita (danni e uccisioni): decide il bottino della battaglia
        bool departed = false;                   // host: giocatore vero uscito, la sua squadra la guida l'IA (risultato a lui)
        bool seen = false;                       // host: la sua copia e' arrivata almeno una volta (prima non e' "uscito")
        int CountState(VsBotSlotState st) const { int n = 0; for (const auto& s : squad) n += s.state == st ? 1 : 0; return n; }
        int PointsState(VsBotSlotState st) const { int n = 0; for (const auto& s : squad) n += s.state == st ? s.points : 0; return n; }
        int TotalPoints() const { int n = 0; for (const auto& s : squad) n += s.points; return n; }
    };

    struct EditorStructure {
        std::string type = "block";
        std::string shape = "cube";

        glm::vec3 position{ 0.0f };
        glm::vec3 rotation{ 0.0f };
        glm::vec3 scale{ 2.0f, 2.0f, 2.0f };

        float width = 12.0f;
        float depth = 12.0f;
        float floorHeight = 4.0f;
        float wallThickness = 0.4f;
        float doorWidth = 2.5f;
        float doorHeight = 3.0f;
        std::string behavior;   // blocchi: "" (dedotto), solido, scalabile, cavo, attraversabile (MapBlockRuleComponent)

        glm::vec4 color{ 0.5f, 0.5f, 0.5f, 1.0f };
    };

    struct EditorMapData {
        std::string id = "custom_map_01";
        std::string name = "Nuova Mappa Custom";
        glm::vec3 terrainSize{ 150.0f, 1.0f, 150.0f };
        glm::vec4 terrainColor{ 0.22f, 0.22f, 0.25f, 1.0f };
        std::vector<glm::vec3> playerSpawns;
        std::vector<glm::vec3> enemySpawns;
        std::vector<EditorStructure> structures;
    };

    class GameLayer : public Layer {
    public:
        GameLayer();
        virtual ~GameLayer();

        virtual void OnAttach() override;
        virtual void OnDetach() override;
        virtual void OnUpdate(float deltaTime) override;
        virtual void OnRender() override;
        virtual void OnImGuiRender() override;

    private:
        void RenderTopNavBar();
        void RenderStasisVaultUI();
        void RenderDismissModal();                                  // garage: conferma prima di congedare un'unita'
        bool DismissUnit(int rosterIdx);                            // toglie l'unita' dal garage (gli oggetti tornano in magazzino)
        void RenderDeploymentUI();
        void RenderRecruitModal();
        void RenderCustomizeModal();
        void RenderRespawnUI();
        void RenderOptionsMenu();
        void RenderGraphicsOptions();   // scheda GRAFICA del menu Opzioni
        void RenderPerfOverlay();       // F3: FPS e tempi di CPU e GPU
        bool m_ShowPerf = false;
        std::string m_GfxAutoNotice;    // primo avvio: messaggio sulla qualita' scelta in automatico
        std::string m_GfxDetectInfo;    // ultimo "Rileva automaticamente" dalle opzioni
        bool m_F3WasDown = false;
        int  m_AppliedVSync = -1;       // ultimo glfwSwapInterval applicato (-1 = da applicare)
        double m_PerfFrameStart = 0.0, m_PerfUpdateStart = 0.0, m_PerfRenderStart = 0.0;
        float m_PerfFrameMs = 0.0f, m_PerfUpdateMs = 0.0f, m_PerfRenderMs = 0.0f;

        void RenderMapEditorUI();
        void CreateNewMap();
        void SaveMapToJSON();
        void ExportMapToExternal();
        void LoadMapIntoPreview();
        void SyncEditorEntitiesWithScene();
        void HandleEditor3DInteraction(float deltaTime);
        void RenderEditorGizmos3D();

        void ApplyDisplaySettings(int width, int height, bool fullscreen);
        void UpdateWindowSize();               // ← AGGIUNGI QUESTA DICHIARAZIONE
        void OnWindowResize(int width, int height) override;   // FIX #6
        void ApplyUnitVisuals(const TrainedUnit& unit);
        int CalculateSquadPoints() const;
        // Ricostruzione dei personaggi speciali (GameLayerRebuild.cpp)
        int SpecialTierOf(const TrainedUnit& u) const;              // grado del personaggio speciale, 0 = unita' normale
        int64_t RebuildSecondsLeft(const TrainedUnit& u) const;     // 0 = pronto
        int64_t RebuildEnergyCost(const TrainedUnit& u) const;      // energia per ricostruirlo subito
        void MarkSpecialFallen(int rosterIdx);                      // caduto in partita: parte la ricostruzione
        bool RebuildNow(int rosterIdx);                             // paga l'energia e lo rimette in servizio
        int PruneRebuildingFromSquad();                             // toglie dalla squadra chi e' in ricostruzione
        void RenderRebuildPanel(int rosterIdx);                     // garage: tempo che manca e "ricostruisci ora"
        void CheckUnitDeaths();
        void UpdateHitFeedback(float deltaTime);

        // --- Modalita' Vs Bot: 5 contro 5 contro l'IA, tre code a punteggio ---
        void RenderVsBotQueues();                          // passo 3 dello schieramento: le 3 code con l'idoneita' della squadra
        bool StartVsBotMatch(int tierIdx);
        // Squadre salvate (GameLayerSquads.cpp)
        void EnsureUnitUids();                                       // da' un uid a chi non lo ha ancora
        int RosterIndexOfUid(uint64_t uid) const;
        std::vector<uint64_t> CurrentSquadUids() const;
        bool PresetMatchesCurrent(int preset) const;
        void SaveSquadPreset(int preset);                            // -1 = nuova
        void LoadSquadPreset(int preset);
        void ForgetUnitInPresets(uint64_t uid);
        void RenderSquadPresets(float x, float y, float w, float h);
        void RenderSquadOrder(float w);                              // ordine d'ingresso con frecce su/giu' e togli
        int m_RenamePreset = -1;
        char m_RenameBuf[48] = {};
        bool m_RenameFocus = false;
        int m_DeletePreset = -1;                                     // primo clic su ELIMINA: chiede conferma
        std::string SquadTypeCapProblem() const;          // "" se la squadra rispetta il massimo per tipo
        TrainedUnit MakeBotUnit(const std::string& unitId, int number) const;
        void AddBotExtras(TrainedUnit& u, int& budget) const;   // oggetti ricercabili a caso, entro il budget della coda
        // lookOwner: di chi sono gli aspetti (LookOwner); -1 = alleato o avversario secondo la squadra
        entt::entity SpawnBot(const TrainedUnit& unit, int team, const glm::vec3& spawnPos, float yawDeg, int rosterIndex, int lookOwner = -1);
        void UpdateVsBot(float deltaTime);                 // fine partita (eliminazione o tempo scaduto)
        // Rinforzi del radio: arrivano dopo il ritardo, seguono chi li ha chiamati, cerchio verde sotto i piedi
        void UpdateSummons(float deltaTime);
        entt::entity SpawnSummon(entt::entity owner, const std::string& unitId);
        void ClearSummons();
        void RenderSummonRings(bool deferred);
        bool HasSummons();
        void UpdateBotVisuals();                           // arma in mano e posa delle braccia dei bot
        void RenderVsBotHUD();
        void RenderVsBotDeathUI();                         // giocatore caduto: sceglie con quale unita' della squadra rientrare
        void RenderVsBotScoreboard();                      // TAB: giocatori, squadre alleate e caduti avversari
        void VsBotSpawnAi(VsBotPlayer& p, int slot, const glm::vec3& pos);
        std::vector<VsBotPlayer> VsBotMakeRoster(int tierIdx, const std::vector<std::pair<std::uint64_t, std::string>>& humans);   // giocatori veri + bot misti
        bool VsBotLaunch(int tierIdx, std::vector<VsBotPlayer> players);
        std::string VsBotPickMap() const;
        std::string m_VsBotMapChoice;              // mappa scelta nello schieramento (vuota = a caso); in squadra vale quella del capo
        std::string m_VsBotMap;                    // mappa della battaglia in corso   // scena, la mia squadra, i bot (se li simulo io)
        int VsBotMeIndex() const;                          // la mia riga nel roster (-1 = nessuna)
        void VsBotFinish(int winnerTeam, int why);         // fine partita: vincitore (-1 pari) e motivo (0 eliminazione, 1 punti, 2 parita')
        void VsBotApplySpawnZones();                       // muri invisibili delle basi
        // Regole contro le partite ferme (GameLayerVsBotRules.cpp): raggi X dopo 60 s senza scontri, 10 s al massimo in base
        void UpdateVsBotRules(float dt);
        void UpdatePartyTest(float dt);   // SUN_TEST_PARTY: prova in squadra con due copie del gioco (GameLayerParty.cpp)
        void UpdateCollisionAudit(float dt);   // SUN_TEST_COLLISION: banco delle collisioni (GameLayerCollisionAudit.cpp)
        void UpdateWalkTest(float dt);         // SUN_TEST_WALK: banco dei percorsi (GameLayerCollisionAudit.cpp)
        bool m_WalkTestActive = false;         // i camminatori del banco: bot visibili, senza IA
        void RenderVsBotRules();
        void VsBotRulesReset();
        bool VsBotInOwnBase(entt::entity e, int team) const;
        float m_VsBotNoFight = 0.0f;
        bool m_VsBotXray = false;
        float m_VsBotXrayTick = 0.0f;
        std::unordered_map<entt::entity, float> m_VsBotBaseTime;
        std::unordered_map<entt::entity, float> m_VsBotPrevHp;
        void VsBotSwitchTeam(int playerIdx);               // un giocatore vero passa all'altra squadra al posto di un bot
        void VsBotPlaceMe(bool respawn);                   // mi mette al punto di schieramento della mia squadra
        void RenderVsBotZones();                           // bordo delle basi a terra
        void VsBotRespawnHuman(int slot);
        // il giocatore entra in campo con lo slot: dal punto di schieramento, o (at) dove stava l'aggregato che prende
        void VsBotEnterHuman(int slot, const glm::vec3* at = nullptr, float yaw = 0.0f, float hpFrac = 1.0f);
        // Aggregati (GameLayerAggregates.cpp)
        std::map<std::string, int> AggregateCaps(const TrainedUnit& leader) const;   // tipo -> quanti (blueprint + oggetti)
        void VsBotAssignAggregates(VsBotPlayer& p, bool fromRoster);
        std::vector<int> ResolveAggregates(const std::vector<const TrainedUnit*>& units) const;   // posto del capo, -1 = nessuno
        bool VsBotSlotWaitsLeader(const VsBotPlayer& p, int slot) const;
        void VsBotSpawnAggregates(VsBotPlayer& p, int leaderSlot, entt::entity leaderEntity);
        void VsBotReleaseAggregates(VsBotPlayer& p, int leaderSlot);
        void VsBotTrackField(VsBotPlayer& p);
        void VsBotClearAggregatesInField(VsBotPlayer& p);
        void VsBotTakeOver(int slot);
        // host: aggregati dei compagni in rete (le loro squadre arrivano da loro, i loro aggregati li muove l'IA dell'host)
        struct VsBotRemoteAggr {
            int leader = -1;                     // slot del capo per cui sono in campo (-1 = nessuno)
            int team = -1;
            std::map<int, std::pair<entt::entity, VsBotSlotState>> held;   // slot -> bot e stato (quelli che tengo io)
        };
        std::unordered_map<std::uint64_t, VsBotRemoteAggr> m_VsBotRemoteAggr;
        void VsBotApplyRemoteAggregates(VsBotPlayer& p);
        void VsBotUpdateRemoteAggregates(VsBotPlayer& p);
        void VsBotRemoteAggregateTaken(VsBotPlayer& p, int slot);
        void NetAggregateTaken(int slot, entt::entity ghost);
        void RenderSquadAggregates(float w);
        void RenderAggregateHud();   // in partita: i miei aggregati (vita, distanza, ordine)
        std::string SquadAggregateLeaderName(int rosterIdx) const;
        glm::vec3 VsBotSpawnPoint(int team, int i, bool jitter) const;
        void UpdateVsBotWorld(float deltaTime);           // il mondo continua mentre sei a terra / osservi
        void UpdateVsBotSpectator();                       // camera sugli alleati mentre sei a terra
        void AnimateUnits(float deltaTime, const glm::vec3& playerPos, bool pushFromPlayer);
        void RenderVsBotResults();
        void EndVsBotMatch(int result, const char* reason);
        void LeaveVsBotMatch();                            // torna al garage e pulisce la scena
        void RenderAmmoHUD();
        void RenderPlayerStatusHUD();
        // Danni subiti: bordi dello schermo che sanguinano (vignetta rossa, gocce che colano, macchie), battito a vita bassa
        void RenderDamageVignette();
        void RenderVfxTexts();   // scritte della mischia che salgono
        struct BloodSplat { float x = 0.0f, y = 0.0f, radius = 0.0f, life = 0.0f, maxLife = 1.0f; uint32_t seed = 0; bool drip = false; };
        std::vector<BloodSplat> m_BloodSplats;
        float m_DamageFlash = 0.0f;
        float m_LastPlayerHp = -1.0f;
        float m_DamagePulseTime = 0.0f;
        void RenderTurretHUD();
        void BuildPlayerPose(float deltaTime, RifleAnimationController& controller);   // animazioni procedurali                      // in alto a sinistra: salute, stamina, buff di fazione
        void UpdateFactionBuff(float deltaTime);           // HUNGRY! dei vrepighs, Follow Orders della Guardia
        void ResetFactionBuff();
        void ApplyOrderBuff();                             // effetti dell'ordine attivo sul giocatore
        void ScanFactionEnemies();                         // nemici in vista davanti / alle spalle (per i buff)
        void RenderOrdersRadial();
        void SyncCloakVisuals();                           // mimetismo copiato su arma in mano e modello animato
        void RenderScanner();                               // sonar dell'scanner (scout) quando e' in mano                         // selettore radiale degli ordini (tasto V tenuto)

        // --- Esperienza di partita (punti studio) e riepilogo di fine partita ---
        struct MatchXpLine { int count = 0; int64_t xp = 0; };
        std::map<std::string, std::array<MatchXpLine, static_cast<size_t>(XpCategory::Count)>> m_MatchXp;   // per tipo di unita'
        std::set<uint32_t> m_MatchXpDamaged;     // nemici gia' danneggiati (i danni contano una volta per nemico)
        float m_MatchSurvivalAccum = 0.0f;
        bool m_MatchXpApplied = false;
        std::map<std::string, int64_t> m_MatchPsBefore;   // punti studio prima della partita (per le barre)
        int64_t m_MatchXpTotal = 0;
        int64_t m_MatchEnergy = 0;
        // Mantenimento della squadra nel Vs Bot (GameLayerUpkeep.cpp): riparazioni, munizioni, dotazione
        struct UpkeepLife {
            bool open = false, seen = false;
            int waitFrames = 0;
            std::string weapons[2], equip[3];
            int ammo[2] = { 0, 0 }, shots[2] = { 0, 0 }, uses[3] = { 0, 0, 0 }, used[3] = { 0, 0, 0 };
        };
        struct UpkeepLine { std::string name; bool fell = false; int64_t cost = 0; };
        struct UpkeepState {
            UpkeepLife life;
            bool applied = false;
            int shots = 0, uses = 0;
            int64_t ammoCost = 0, repairCost = 0, before = 0;
            std::vector<UpkeepLine> lines;
        } m_Upkeep;
        int64_t UnitServiceCost(const TrainedUnit& u, bool fell) const;   // riparazione (caduto) o revisione (sopravvissuto)
        int64_t SquadServiceMax() const;                                   // squadra scelta: se cadessero tutti
        void UpkeepReset();
        void UpkeepBeginLife(const TrainedUnit& u);
        void UpkeepTick();
        void UpkeepEndLife();
        void ApplyVsBotUpkeep();
        void UpkeepSettleSquad(const std::vector<VsBotSlot>& squad);
        void SettleSquadItems(const std::vector<VsBotSlot>& squad, bool lost, bool pvp);
        void RenderUpkeepRecap();
        float m_MatchRevealTimer = 0.0f;
        bool m_MatchPlayerDied = false;          // il giocatore e' morto almeno una volta (5v5: ricompensa ridotta)
        int64_t m_MatchRawXp = 0;                // esperienza prima dei moltiplicatori
        float m_MatchOutcomeMult = 1.0f;         // esito della 5v5 (100% / 75% / 50%)
        std::string m_MatchOutcomeLabel;
        bool m_MatchVip = false;
        std::map<std::string, int64_t> m_MatchUnitGain;   // punti studio dati a ogni unita' (dopo i moltiplicatori)
        void ResetMatchXp();
        void CollectMatchXp(float deltaTime, bool countSurvival);
        void ApplyMatchXp(float outcomeMult = 1.0f, const std::string& outcomeLabel = "");
        void RenderMatchRecap();
        void RenderHealZones(bool deferred);       // cerchio di cura dello zaino di cibo
        void ApplyArmorSkin(entt::entity e, const TrainedUnit& unit);   // vesti / elmetto visibili sul campo
        static void ResolveShownParts(const SkinnedModel* model, const SkinComponent* skin, std::vector<std::string>& out);
        void UpdateAnimatedSkin();                                    // pezzi della skin sul modello animato
        std::vector<entt::entity> m_SkinPartEntities;
        GarmentLibrary m_Garments;   // vestiti/armature sul modello animato (gusci skinnati + texture), in cache
        GrugnModel m_GrugnModel;     // modello skinnato dello grugn (GrugnModel.h)
        std::unordered_map<entt::entity, std::unique_ptr<std::vector<glm::mat4>>> m_GrugnBones;
        void UpdateGrugnVisuals();

        // Creature con modello d'autore e zampe procedurali (Sciame, GameLayerCreatures.cpp, CreatureRig.h)
        struct CreatureAsset {
            CreatureRigData rig;
            SkinnedModel model;
            std::vector<int> rigOfModelBone;   // osso del modello (id) -> osso del rig
            int boneCount = 0;
            bool ok = false;
            SkinnedModel lod;                  // versione semplificata per la distanza (model_lod.glb, facoltativa)
            std::vector<int> lodRigOfModelBone;
            int lodBoneCount = 0;
            bool hasLod = false;
            float height = 1.0f;               // altezza del modello (m): taglia delle voci
        };
        struct CreatureInstance {
            CreatureAsset* asset = nullptr;
            entt::entity visual = entt::null;
            CreatureAnimState st;
            std::vector<glm::mat4> bones;
            std::vector<int> hitOfBlock;        // blocco dello scheletro -> hitbox del rig (-1 = nessuna)
            std::vector<int> blockOfBone;       // osso del rig -> blocco che segue da morto
            bool dead = false;
            bool lod = false;                   // disegnata con la versione semplificata
            // voci (GameFeel::PlayCreature)
            std::vector<char> stepping;         // zampa in volo nel fotogramma prima: quando si posa, passo
            float idleVoice = 3.0f, hurtCd = 0.0f, screechCd = 0.0f, lastHealth = -1.0f;
            int lastMelee = 0;
            bool lastFiring = false;
        };
        std::unordered_map<std::string, std::unique_ptr<CreatureAsset>> m_CreatureAssets;
        std::unordered_map<entt::entity, CreatureInstance> m_Creatures;
        CreatureAsset* CreatureAssetFor(const std::string& creatureId);
        void CreatureVoices(entt::entity e, CreatureInstance& ci, const CreatureAsset& asset, const CreatureInput& in, float dt);
        const std::string& CreatureIdOfUnit(const std::string& unitId) const;
        bool IsCreatureEntity(entt::entity e) const;
        void UpdateCreatures(float deltaTime);
        void ClearCreatures();

        // Sciame: catena di comando, Coeso/Istinto, bandiere, bonus di Sciame, rinascita sul nodo (GameLayerSwarm.cpp)
        struct SwarmFlag { entt::entity owner = entt::null; int kind = 0; glm::vec3 pos{ 0.0f }; float radius = 7.0f; float age = 0.0f; };
        struct SwarmState {
            entt::entity node = entt::null, lastNode = entt::null, orderFrom = entt::null;
            float cooldown = 0.0f, think = 0.0f, flagThink = 0.0f;
            int followers = 0, swarmCount = 0, orderKind = -1;
            bool coeso = false, istinto = true, zoneBoost = false, guardAdded = false, hasLast = false;
            glm::vec3 orderPos{ 0.0f }, lastPos{ 0.0f };
        };
        std::vector<SwarmFlag> m_SwarmFlags;
        std::unordered_map<entt::entity, SwarmState> m_Swarm;
        std::unordered_map<int, entt::entity> m_SwarmNodeOfPlayer;   // 5 contro 5: nodo dell'ultima unita' di ogni giocatore
        bool m_SwarmKeyDown[5]{};
        std::string m_SwarmToast;
        float m_SwarmToastTime = 0.0f;
        int SwarmRank(entt::entity e) const;
        bool SwarmAlive(entt::entity e) const;
        std::string SwarmName(entt::entity e) const;
        entt::entity SwarmBestNode(entt::entity e) const;
        entt::entity SwarmNodeOf(entt::entity e) const;
        void SwarmPlaceFlag(entt::entity owner, int kind, const glm::vec3& pos);
        const SwarmFlag* SwarmFlagOf(entt::entity owner) const;
        const SwarmFlag* SwarmOrderFor(entt::entity e, entt::entity* from) const;
        glm::vec3 SwarmAimGround() const;
        glm::vec3 SwarmRespawnPoint(entt::entity lastNode, const std::string& unitId, const glm::vec3& fallback) const;
        void UpdateSwarm(float dt);
        void RenderSwarmHud();
        // Elenco delle uccisioni (GameLayerKillFeed.cpp)
        struct KillFeedEntry {
            std::string killer, victim, weapon;
            int killerTeam = -1, victimTeam = -1;
            bool melee = false, mine = false, minesDeath = false;
            float age = 0.0f;
        };
        std::vector<KillFeedEntry> m_KillFeed;
        std::unordered_set<entt::entity> m_KillFeedDead;   // gia' segnate come morte
        std::string KillFeedName(entt::entity e, int* team) const;
        void UpdateKillFeed(float dt);
        void RenderKillFeed();
        // Banco dei duelli (GameLayerDuel.cpp, SUN_DUEL)
        struct DuelBenchState {
            bool active = false, fighting = false, inner = false;
            int stage = 0, frames = 0, reps = 10, rep = 0, steps = 6, done = 0;
            size_t pair = 0;
            float t = 0.0f, timeout = 60.0f, hpA0 = 1.0f, hpB0 = 1.0f, firstHit = -1.0f;
            entt::entity a = entt::null, b = entt::null;
            std::vector<std::pair<std::string, std::string>> pairs;
            std::string out;
        } m_Duel;
        bool DuelBenchActive() const;
        void UpdateDuelBench(float dt);
        void DuelClearField();
        void UpdateSwarmTest(float dt);   // SUN_TEST_VSBOT: partita di prova con foto
        void CaptureSwarmTestShot();
        bool m_SwarmTestShot = false;
        // Riprese per i video di presentazione (SUN_CAPTURE=<copione>): GameLayerCapture.cpp
        struct CaptureState {
            bool active = false, recording = false;
            int stage = 0, frames = 0, written = 0;
            float t = 0.0f, warmup = 3.0f, seconds = 6.0f, slowmo = 1.0f;
            std::map<std::string, std::string> kv;      // chiave=valore del copione
            std::vector<entt::entity> team[2];
            std::FILE* pipe = nullptr;
            glm::vec3 focus{ 0.0f }; bool focusInit = false;
            float camYaw = 0.0f; bool camYawInit = false;
            int w = 0, h = 0;
        } m_Capture;
        void UpdateCapture(float dt);
        void CaptureCamera(float dt);
        void CaptureFrame();
        void CaptureStop();
        std::string CaptureKey(const char* key, const char* def = "") const;
        float CaptureNum(const char* key, float def) const;
        // Pelle della razza sul modello animato
        static const char* BodyLabelOf(int kind);
        void ApplySkinStyle(SkinnedModelInstanceComponent& sk, int kind);
        // Schermata di personalizzazione (anteprima a tutto schermo)
        TrainedUnit m_CustomizeBackup;          // com'era l'unita' quando si e' aperta (ANNULLA)
        bool m_CustomizeHasBackup = false;
        int m_CustomizePreviewAnim = 0;         // 0 fermo, 1 mira, 2 cammina, 3 corre
        bool m_CustomizeAutoRotate = false;
        float m_CustomizeYaw = 200.0f;
        float m_CustomizeZoom = 1.0f;
        bool m_CustomizeCamInit = false;
        glm::vec3 m_CustomizeCamTarget{ 0.0f };
        float m_CustomizeCamDist = 3.0f;
        bool DrawItemOption(TrainedUnit& unit, std::string& slotRef, const std::string& wId, const WeaponBlueprint& wBP);                      // caricatore / riserva in basso a destra, dotazione in mano
        void RenderParryRings(bool deferred);      // anello giallo sotto i piedi durante la parata (Q)   // invecchia marcatori di colpo e flash dei blocchi
        void RenderHitMarkers();                   // cerchi sul punto colpito (HUD)
        // Aggancio in mischia (ALT) con la lettura del colpo, e ritocchi del mirino: GameLayerLockOn.cpp
        struct LockOnState {
            entt::entity target = entt::null, owner = entt::null;
            float lostTimer = 0.0f, noTargetTimer = 0.0f;
            bool keyWas = false;
        };
        LockOnState m_Lock;
        bool UpdateLockOn(float dt, TransformComponent& t, const glm::vec2& mouseDelta);   // true = agganciato: la visuale segue il bersaglio
        entt::entity FindLockTarget(float maxDist, float maxAngleDeg, entt::entity exclude);
        void ReleaseLock();
        void RenderHomeUI();                       // ingresso del menu (GameLayerHome.cpp)
        void RenderWelcome();                      // benvenuto del primo avvio: come si gioca, comandi, colori dei pulsanti (GameLayerWelcome.cpp)
        void RenderLockOnHUD();                    // tipo del colpo in arrivo dal bersaglio agganciato e risposta che lo batte
        void RenderShotPreview();                  // colpo bloccato dal riparo, spunta dei colpi a segno
        void UpdateLockTest(float dt);             // SUN_TEST_LOCK: banco dell'aggancio
        bool m_LockTestActive = false;

        // --- Campo da tiro (Testing Lobby): manichini in T-pose con tutti gli scheletri ---
        void SpawnTrainingDummies();               // dai "training_dummies" della mappa caricata
        void UpdateTrainingDummies(float deltaTime);
        void RenderAmmoDropLabels();
        void RenderRoutMarkers();                  // triangolo giallo sopra le unita' in rotta               // tipo e colpi sopra le munizioni lasciate dai caduti
        void RenderTrainingDummyLabels();          // nome, salute e danno sopra ogni manichino

        // --- Profilo locale (impostazioni, valute, exp, roster) ---
        void LoadProfile();                    // legge il file e applica le impostazioni
        void LoadRosterFromProfile();          // sostituisce il roster di default se il profilo ne ha uno
        void SaveProfileIfChanged(bool waitWrite = false);   // waitWrite: scrive subito (uscita dal gioco)           // scrive su disco solo se qualcosa e' cambiato
        void AwardKill();                      // +1 kill, +1 energia, +1 exp unita' e arma
        std::string WeaponLabel(const std::string& name, const std::string& weaponId) const;
        void SyncWeaponAttachment();    // FIX #8/#10: arma del player agganciata allo scheletro

        // --- Ricerca unita' (punti studio -> sblocco, energia -> acquisto) e negozio ---
        void LoadResearchTree();
        void BuildStarterRoster();   // profilo nuovo: un'unita' iniziale per ramo dell'albero di ricerca
        void RenderResearchUI();
        void DrawResearchFactionTree(const ResearchFaction& faction);
        bool DrawResearchSection(const ResearchSection& section);   // gerarchia di sola consultazione; true = torna all'albero
        void RenderShopUI();
        bool PurchaseResearchedUnit(const ResearchNode& node);

        // --- Personaggio animato (selettore cuboni / FBX) ---
        RifleAnimInput BuildPlayerAnimInput(bool isAiming, float deltaTime);
        void UpdateAnimatedPlayer(float deltaTime, const RifleAnimInput& input);
        bool IsAnimatedPlayerActive();
        // Corpo animato da usare per l'unita' del giocatore (umano, vrepigh, ogre) e relativi accessori
        enum class AnimatedBodyKind { Human = 0, Vrepigh, Ogre, Candidate, Vanguard, Pighcib, Count };
        AnimatedBodyKind CurrentAnimatedBodyKind();
        AnimatedBodyKind BodyKindForUnit(const std::string& unitId) const;   // corpo animato di un tipo di unita'

        // Corpi animati di tutte le unita' (bot, orda, manichini): ognuna ha il suo controller (clip condivise col
        // corpo), la sua entita' visiva e i pezzi della skin sulle ossa; i cubi restano come hitbox, nascosti.
        // Oggetti appesi al corpo e sfoderare (GameLayerGear.cpp, BodyGear.h)
        struct GearRack { std::vector<entt::entity> ents; };
        struct DrawState { std::string held; float t = 0.0f, total = 0.0f; bool init = false; };
        struct GearItem { std::string id; GearMount mount = GearMount::Count; };
        struct UnitAnimInstance {
            std::unique_ptr<RifleAnimationController> ctrl;
            ProceduralPose pose;
            float poseTime = 0.0f, climb = 0.0f;
            entt::entity visual = entt::null;
            AnimatedBodyKind kind = AnimatedBodyKind::Human;
            const SkinnedModel* model = nullptr;   // modello disegnato (il corpo o la sua variante per l'unita')
            glm::vec3 lastPos{ 0.0f };
            bool hasLast = false;
            int lastAmmo = -1;
            bool bindPose = false;                 // manichini del campo da tiro: posa in T come le hitbox
            bool poseFresh = false;                // posa ricostruita in questo frame: l'IK delle mani va ancora aggiunta
            // Leggi dell'impugnatura (WeaponHold.h): stato dell'arma in mano e comandi dell'ultimo fotogramma
            WeaponHoldState hold;
            bool holdAiming = false, holdSprinting = false, holdShot = false;
            float holdSpeed = 0.0f, holdDt = 0.0f;
            glm::vec3 smoothVel{ 0.0f };           // velocita' lisciata: niente scatti fra una clip e l'altra
            bool moving = false;
            int moveDir = 0;                       // 0 avanti, 1 indietro, 2 destra, 3 sinistra
            std::vector<entt::entity> skinParts;   // pezzi della skin agganciati alle ossa
            GearRack rack;                         // armi e attrezzi appesi al corpo
            DrawState draw;                        // sfoderare l'arma in mano
            float animAcc = 0.0f;                  // tempo accumulato fra un aggiornamento e l'altro (unita' lontane)
            bool farLod = false;                   // lontano con folla ed effetti bassi: senza vestiti
            unsigned frame = 0;
        };
        std::unordered_map<entt::entity, UnitAnimInstance> m_UnitAnims;
        // Morti: il corpo con le ossa resta e segue il ragdoll (i cubi fanno solo la fisica, nascosti). Ogni osso
        // e' legato al blocco del ragdoll della sua parte del corpo e ne copia lo spostamento dalla posa di morte.
        struct SkinnedCorpse {
            entt::entity visual = entt::null;
            std::vector<glm::mat4> bones;         // matrici correnti (il disegno punta qui)
            std::vector<glm::mat4> frozenWorld;   // posa al momento della morte, in coordinate mondo
            std::vector<int> boneBlock;           // blocco del ragdoll che muove ogni osso
            std::vector<glm::mat4> invStart;      // inversa dei blocchi al primo fotogramma del ragdoll
            glm::vec3 basePos{ 0.0f }, startTorso{ 0.0f };
            int torso = 0;
            bool started = false;
        };
        std::unordered_map<entt::entity, std::unique_ptr<SkinnedCorpse>> m_SkinnedCorpses;
        bool MakeSkinnedCorpse(entt::entity unit, entt::entity visual);
        void UpdateSkinnedCorpses();
        void ClearSkinnedCorpses();
        bool m_FitBodiesFromHuman = true;   // corpi delle altre razze ricavati dal corpo umano base (BodyFit.h)
        // Modo di muoversi della razza (RaceMotion.h): stato per unita' (fase del passo, sguardo, molle)
        struct RaceMotionSlot { RaceMotionState state; glm::vec3 lastPos{ 0.0f }; bool has = false; };
        std::unordered_map<entt::entity, RaceMotionSlot> m_RaceMotion;
        bool m_PlayerAimingNow = false;
        // Leggi dell'impugnatura per il giocatore: una memoria per mano e i comandi dell'ultimo fotogramma
        WeaponHoldState m_HoldRight, m_HoldLeft;
        RifleAnimInput m_HoldInput;
        float m_HoldDt = 0.0f;

        // --- Vetrina (GameLayerShowcase.cpp) ---
        enum class ShowcaseAnim { Idle = 0, Aim, Walk, Run, Fire, MeleeNormal, MeleeLow, MeleeHeavy, Parry, Stunned, Roar, Count };
        struct ShowcaseActor {
            std::string unitId, weaponId, meleeId;
            std::string gearIds[7];                // primaria, secondaria, mischia, granata, 3 attrezzi (si vedono addosso)
            GearRack rack;
            WeaponHoldState hold;
            AnimatedBodyKind kind = AnimatedBodyKind::Human;
            std::unique_ptr<RifleAnimationController> ctrl;
            ProceduralPose pose;
            RaceMotionState motion;
            entt::entity visual = entt::null, weapon = entt::null;
            glm::vec3 pos{ 0.0f };
            float facing = 0.0f, scale = 1.0f, legLen = 0.0f, time = 0.0f, shotTimer = 0.0f;
            int lastMeleePhase = -1;
            // creatura a zampe procedurali (Sciame): niente corpo umano, ne' arma in mano
            CreatureAsset* creature = nullptr;
            CreatureAnimState cst;
            std::vector<glm::mat4> cbones;
            float creatureHeight = 1.0f;
        };
        void UpdateShowcaseCreature(ShowcaseActor& a, float dt);
        std::vector<ShowcaseActor> m_ShowcaseActors;
        void SpawnShowcaseActor(ShowcaseActor& a, const std::string& id, const glm::vec3& pos, float facing, unsigned int seed);

        // --- Squadra, lobby, peer to peer (GameLayerParty.cpp; la rete e' in Engine/Net/NetParty) ---
        Net::Party m_Party;
        struct PartyActor { Net::PeerId id = 0; std::string name; ShowcaseActor actor; };
        std::vector<PartyActor> m_PartyActors;      // unita' dei compagni in piedi accanto alla mia nel garage
        struct PartyToast { std::string text; float time = 0.0f; };
        std::vector<PartyToast> m_PartyToasts;      // avvisi ("X e' entrato", "Nuovo host: Y")
        bool m_PartyPanelOpen = false;
        int m_PartyNewPrivacy = 2;                  // tipo della squadra che sto per creare (privata)
        char m_PartyNameBuf[25] = "";
        char m_PartyCodeBuf[64] = "";
        void InitParty();
        void UpdateParty(float realDeltaTime);
        void ClearPartyActors();
        void RenderPartyPanel();
        void RenderPartyOverlay();
        void RenderServerBrowserUI();               // schermata SERVER
        char m_ServerAddrBuf[96] = "";
        char m_LobbyNameBuf[41] = "";
        bool m_ServerShowFull = true;               // elenco: anche le lobby piene / in partita

        // --- Partita in rete (GameLayerNetMatch.cpp): la partita vera giocata con la squadra ---
        // Ognuno muove la sua unita' e decide i danni dei suoi colpi; l'host (chi ha la connessione migliore fra
        // quelli in partita) muove i nemici e le loro ondate, e passa il ruolo se esce o cade.
        struct NetRemote {
            Net::PeerId id = 0;
            std::string name;
            TrainedUnit unit;                       // la sua unita' in campo (per ricrearla uguale)
            bool hasUnit = false;
            std::uint32_t unitVer = 0, puppetVer = 0, stateUnitVer = 0;
            entt::entity puppet = entt::null;       // la sua copia qui
            float sinceHeard = 99.0f;               // secondi dall'ultimo stato ricevuto
            bool hasState = false, alive = false, aiming = false, crouch = false, sprint = false, rout = false;
            glm::vec3 pos{ 0.0f };
            float yaw = 0.0f, aimYaw = 0.0f, aimPitch = 0.0f, health = 100.0f;
            int slot = 0, team = 0;
            std::uint16_t seq = 0;
            std::uint8_t meleeSeq = 0;
            float hostSetHealth = -1.0f;            // host: salute messa sulla copia (cosi' si vedono i colpi dell'orda)
        };
        struct NetEnemyInfo {                       // nemico in rete (dalla parte dell'host o della copia)
            entt::entity e = entt::null;
            Net::PeerId lastHitBy = 0;              // host: chi l'ha colpito per ultimo (per il merito dell'uccisione)
            float prevHp = 0.0f;                    // host: salute a inizio fotogramma, dopo i danni arrivati dagli altri
            float baseHp = 0.0f;                    // copia: salute dopo l'ultimo invio dei miei danni
            glm::vec3 pos{ 0.0f };                  // copia: posizione ricevuta (ci si va in modo morbido)
            float yaw = 0.0f, sinceSeen = 0.0f;
            std::uint8_t meleeSeq = 0;              // gesti di mischia: cresce a ogni attacco iniziato
            int lastPhase = 0; std::string lastNode;
            std::uint8_t kind = 0, player = 0, slot = 0;   // 0 vrepigh dell'ondata, 1 bot del Vs Bot (riga e unita' del roster)
            bool aiming = false; int weaponSlot = 0;
        };
        struct NetMatchState {
            bool active = false;                    // sono in una partita in rete
            bool authority = false;                 // simulo io i nemici (host)
            std::uint32_t matchId = 0;              // numero della partita (lo sceglie il capo all'avvio)
            std::unordered_map<Net::PeerId, float> heard;   // compagni che mandano il loro stato (= sono in partita): secondi dall'ultimo
            std::string mapId; int eventIdx = 0;
            std::string startMap; int startEvent = -1; bool startPending = false;   // avvio ricevuto dal capo
            float stateTimer = 0.0f, enemyTimer = 0.0f, snapTimer = 0.0f, unitTimer = 0.0f, candTimer = 0.0f;
            std::uint32_t nextNetId = 1, unitVer = 0;
            std::string unitKey;
            std::uint16_t seq = 0;
            std::uint8_t meleeSeq = 0; int lastMeleePhase = 0; std::string lastMeleeNode;
            std::unordered_map<Net::PeerId, NetRemote> remotes;
            std::unordered_map<std::uint32_t, NetEnemyInfo> enemies;   // netId -> nemico
            std::vector<std::pair<std::uint32_t, float>> outDamage;    // copia: danni da mandare all'host
            // Vs Bot in squadra
            int vsTier = 0;
            std::vector<std::uint8_t> vsRoster;     // roster deciso dal capo all'avvio (giocatori veri e bot con le loro squadre)
            float rosterTimer = 0.0f, squadTimer = 0.0f;
            std::string squadKey;                   // stato della mia squadra gia' mandato
            std::uint32_t vsRosterMatch = 0;        // partita a cui appartiene vsRoster
            std::uint32_t joinRequestMatch = 0;     // Vs Bot gia' avviato: ho chiesto all'host di entrare in questa partita
            std::uint32_t aidSerial = 0;            // numera le casse di munizioni che poso (identificativo in rete)
        } m_Net;
        void NetLeaderStartVsBot(int tierIdx);      // il capo avvia il Vs Bot per tutta la squadra
        void NetVsBotTick(float realDt);            // roster (host) e la mia squadra (tutti)
        void NetRequestTeamSwitch();
        void NetRequestVsBotJoin(std::uint32_t matchId);   // entrare in un Vs Bot gia' avviato (durante il riscaldamento)
        bool VsBotAdmitHuman(std::uint64_t owner, const std::string& name);   // host: il nuovo arrivato prende il posto di un bot non ancora in campo
        void NetDespawnEnemy(entt::entity e);       // host: un nemico sparisce senza morire (es. bot che cambia base)
        void InitNetMatch();
        void UpdateNetMatch(float realDt);          // ogni fotogramma, subito dopo la rete
        bool NetSquadMatchAvailable();              // in squadra con almeno un compagno collegato
        void NetLeaderStartMatch();                 // il capo avvia per tutti
        void NetJoinRunningMatch();                 // entra nella partita gia' iniziata della squadra
        void NetEnterMatch(const std::string& mapId, int eventIdx);
        void NetLeaveMatch();
        bool NetIsAuthority() const;                // simulo io i nemici (da solo: sempre)
        bool NetDeathBlocked(entt::entity e) const; // copia che non deve ancora morire
        bool NetOnUnitKilled(entt::entity e);       // morte di un'unita': true = l'uccisione conta per me qui
        void UpdateNetWorld(float deltaTime);       // il mondo va avanti mentre sono a terra o in pausa
        void NetOnData(Net::PeerId from, const std::uint8_t* data, std::size_t size);
        void NetPromote();                          // divento host: le copie dei nemici diventano vere
        void NetDemote();                           // non sono piu' host: i miei nemici diventano copie
        void NetUpdatePuppets(float realDt);
        void NetSendState(float realDt);
        void NetHostTick(float realDt);
        void NetGhostTick(float realDt);
        entt::entity NetSpawnPuppet(NetRemote& r);
        void NetDestroyPuppet(NetRemote& r);
        void NetFlushPuppetDamage(NetRemote& r);
        void RenderNetMatchOverlay();               // nomi dei compagni sopra le loro unita' in partita
        void StartDeployment(int spawnSlot);        // ingresso in partita (GameLayer.cpp)
        void UpdateHungryWaves(float deltaTime, const glm::vec3& center);
        void GetWaveState(bool& active, float& timer, int& count) const;
        void SetWaveState(bool active, float timer, int count);
        entt::entity SpawnNetVrepigh(const glm::vec3& pos);
        // Incursione Profonda (GameLayerIncursion.cpp)
        IncursionState m_Inc;
        std::vector<TrainedUnit> m_IncBackupRoster;
        std::vector<int> m_IncBackupSquad;
        std::string m_IncBackupMap;
        int m_IncBackupEvent = 2;
        bool m_IncAlmanacOpen = false;
        void RenderIncursionCharacters(float x0, float y0, float W, float H);   // schieramento, passo 2: personaggio
        void RenderIncursionStart(float x0, float y0, float W, float H);        // schieramento, passo 3: almanacco e avvio
        bool IncursionCharacterReady() const;      // il personaggio scelto e' sbloccato
        std::string IncursionCharacterName() const;
        int IncursionAlmanacCount() const;
        bool StartIncursion();
        void UpdateIncursion(float deltaTime, const glm::vec3& playerPos);
        bool IncursionTryRevive();                 // il giocatore e' a terra: Frammento di Solano o fine della corsa
        void IncursionFinish(int result);
        void IncursionHit(entt::entity e, float dmg, const glm::vec3& from, bool feel);
        void IncursionGain(int choice);
        void IncursionOffer();
        void IncursionApplyStats();
        void RenderIncursionHUD();
        void RenderIncursionLevelUp();
        void RenderIncursionEnd();
        void IncursionLeaveToMenu();
        void EndIncursion();
        std::string IncursionMapPath() const;
        // PVE-STORY (GameLayerStory.cpp)
        StoryState m_Story;
        std::vector<TrainedUnit> m_StoryBackupRoster;   // il garage, messo da parte durante il capitolo
        std::vector<int> m_StoryBackupSquad;
        std::string m_StoryBackupMap;
        int m_StoryBackupEvent = 3;
        void RenderStoryUI();                       // scheda PVE-STORY del menu
        void RenderStoryReader();   // galleria: il racconto completo da leggere (GameData/Stories)
        bool StoryIntroActive() const;   // prologo del capitolo in corso (la partita aspetta)
        void RenderStoryIntro();         // prologo: le righe del personaggio sullo schermo scuro
        void StoryVoice(const char* key);   // battuta del personaggio (una volta per capitolo), in basso sullo schermo
        void RenderEliteXpTransfer(const ResearchFaction& faction, const ResearchNode& elite, float width);   // punti speciali delle unita' d'elite
        void StartStoryChapter(int chapter);
        // Il peso delle pietre: personaggi guidati dall'IA, preparazione e obiettivi dei capitoli
        entt::entity SpawnStoryBot(const std::string& unitId, const std::string& name, int team, const glm::vec3& pos, float yaw,
                                   const glm::vec3* guardPost = nullptr, float leash = 16.0f);
        void SetupStoryChapter();
        void UpdateStoryStones(float deltaTime, const glm::vec3& playerPos);
        void StoryFinishWin();
        bool StoryUsesBots() const;   // capitoli con bot (squadre, IA dei bot)
        void UpdateStory(float deltaTime, const glm::vec3& playerPos);
        void RenderStoryHUD();
        void RenderStoryEnd();
        void StoryOnPlayerDeath();
        void StoryLeaveToMenu();
        void EndStory();                            // rimette a posto il garage (all'uscita, per qualunque strada)
        std::string m_ShowcaseFocusUnit;            // vuoto = tutte le razze in fila; altrimenti anteprima di un'unita'
        std::string m_ShowcaseBuiltFor = "#";       // per cosa sono stati creati gli attori
        bool m_ShowcaseFromResearch = false;
        bool m_ShowcaseFromCodex = false;           // aperta dal Codex: c'e' il pulsante per tornarci
        bool m_ShowcaseStyle = true;                // stile di movimento della razza acceso/spento (per confrontare)
        bool m_ShowcaseAutoRotate = true;
        bool m_ShowcaseCycle = false;               // tutte le animazioni in sequenza
        int m_ShowcaseAnim = 0;
        float m_ShowcaseCycleTimer = 0.0f, m_ShowcaseYaw = 0.0f, m_ShowcasePitch = -8.0f, m_ShowcaseZoom = 1.0f;
        glm::vec3 m_ShowcaseCenter{ 0.0f };
        float m_ShowcaseExtent = 4.0f;
        void UpdateShowcase(float deltaTime);
        void BuildShowcase();
        void ClearShowcase();
        void RenderShowcaseUI();
        void OpenShowcasePreview(const std::string& unitId);
        void UpdateShowcaseActor(ShowcaseActor& a, float deltaTime);

        // --- Rarita' e magazzino (GameLayerItems.cpp, regole in ItemRarity.h) ---
        std::vector<ItemInstance> m_Inventory;     // tutti gli oggetti creati, trovati o presi (salvati nel profilo)
        uint64_t m_NextItemUid = 1;
        uint64_t m_SelectedItemUid = 0;            // magazzino: esemplare selezionato
        int m_StoreFilter = 0;                     // magazzino: tutto / armi / armi bianche / equipaggiamento / armature
        std::string m_StoreMessage;
        float m_StoreMessageTimer = 0.0f;
        uint64_t m_LastLootUid = 0;                // bottino dell'ultima missione (riepilogo)
        void InitItemRarity();
        void InventoryFromProfile();
        void InventoryToProfile();
        void MigrateOwnedItems();
        ItemInstance* FindItem(uint64_t uid);
        int ItemHolder(uint64_t uid) const;        // indice nel roster di chi lo ha addosso, -1 = nel magazzino
        int64_t ItemValue(const std::string& itemId) const;
        ItemInstance& CreateItem(const std::string& itemId, int rarity);
        void RefreshItemRefs(uint64_t uid);
        void RemoveItem(uint64_t uid);
        void ApplyDeathToItems(int rosterIndex, DeathRule rule);
        // Consumo con l'uso: colpi sparati, colpi in mischia a segno, danni presi dalle armature (applicato a ogni
        // morte e a fine partita)
        std::unordered_map<uint64_t, float> m_WearPending;   // condizione da togliere, per esemplare
        std::unordered_map<uint64_t, float> m_ArmorWorn;     // armature: quanta piastra se n'e' andata in questa vita (0-1)
        std::string m_WearLastWeapon;
        int m_WearLastAmmo = -1;
        void TrackItemWear();
        void FlushItemWear();
        uint64_t GrantMissionLoot(const std::string& faction, int minRarity);
        bool DrawSlotChoices(TrainedUnit& unit, std::string& slotRef, const std::string& itemId, const std::string& name, bool isArmor);
        // Personalizzazione (GameLayerCustomize.cpp): schede degli slot e arsenale con il confronto
    public:
        struct SlotChoice {
            enum Kind { Base, Owned, Create, Locked } kind = Base;
            std::string itemId;      // oggetto
            std::string ref;         // da mettere nello slot (id o riferimento all'esemplare)
            std::string name;
            int rarity = 0;
            float condition = 100.0f;
            bool broken = false;
            bool inUse = false;
            int64_t cost = 0;        // Create: energia
            uint64_t uid = 0;
        };
    private:
        void GatherSlotChoices(const TrainedUnit& unit, const std::string& slotRef, const std::string& itemId, const std::string& name, bool isArmor, std::vector<SlotChoice>& out) const;
        bool ApplySlotChoice(TrainedUnit& unit, std::string& slotRef, const SlotChoice& c);
        void DrawCustomizeEquipment(TrainedUnit& unit, float width);
        void DrawCustomizeArmor(TrainedUnit& unit, float width);
        void DrawCustomizeAppearance(TrainedUnit& unit, float width);
        int m_CustomizeSlot = 0;        // slot scelto nella scheda Equipaggiamento (0 primaria .. 5 terzo oggetto)
        int m_CustomizeArmorSlot = 1;   // posto scelto nella scheda Armatura (ArmorSlot)
        bool m_CustomizeShowLocked = true;
        // Trasmogrificazione (GameLayerLooks.cpp): aspetti sbloccati, scelta per slot, chi li vede in campo
        enum LookOwner { kLookMine = 0, kLookAlly = 1, kLookEnemy = 2 };
        void CollectLooks();                                                   // dotazioni e oggetti avuti -> aspetti sbloccati
        bool LooksVisible(int owner) const;                                     // secondo l'opzione m_Profile.lookMode
        void AttachLooks(entt::entity e, const TrainedUnit& unit, int owner);   // LookComponent sull'unita' in campo
        std::string LookOf(entt::entity e, const std::string& itemId) const;   // id da disegnare al posto di itemId
        std::vector<std::string> LookChoices(const TrainedUnit& unit, int slot) const;
        bool SanitizeLooks(TrainedUnit& unit) const;                            // toglie gli aspetti non piu' validi
        bool DrawLookCombo(TrainedUnit& unit, int slot);                        // "Aspetto" sotto lo slot nel garage
        void RefreshLooksInField();                                             // opzione cambiata: riapplica a chi e' in campo
        TrainedUnit m_PlayerLookUnit;                                           // ultima unita' applicata al giocatore
        std::string ItemLabel(const std::string& slotId, const std::string& baseName) const;
        void RenderStorehouseUI();
        // Icone (GameData/Icons, disegnate da Tools/Icons/icons.py): "Items/<id>" e "Factions/<fazione>". 0 = manca
        struct IconCacheImpl;
        std::shared_ptr<IconCacheImpl> m_Icons;
        unsigned int IconTexture(const std::string& rel);
        bool DrawItemTile(const ItemInstance& it, float size, bool selected);   // tessera del magazzino; true = cliccata
        // Bottino della battaglia (PvP: Vs Bot con giocatori veri in entrambe le squadre). Chi perde perde gli oggetti
        // addosso alle sue unita' cadute (non quelli assicurati); l'host li divide fra i giocatori veri della squadra
        // vincitrice in proporzione ai punti fatti. Vedi GameLayerItems.cpp.
        struct BattleLootLine { std::string ref; int kind = 0; std::string other; };   // kind: 0 preso, 1 perso, 2 salvato (assicurato), 3 rotto (contro l'IA)
        std::vector<BattleLootLine> m_BattleLoot;
        std::set<std::string> m_BattleLootSeen;    // voci del bottino gia' ricevute (l'host le manda a pezzi)
        bool m_BattleLootSettled = false;          // perdite e assicurazioni di questa partita gia' applicate
        // Partite lasciate in corso (GameLayerVsBotAway.cpp)
        static constexpr int kVsBotFastForward = 10;   // restano solo bot: x10
        bool m_VsBotAway = false;                  // sono uscito ma la partita continua qui (ultimo giocatore vero)
        bool m_VsBotFFInner = false;
        struct VsBotPending {
            bool active = false, settled = false, show = false, pvp = false;
            std::uint32_t matchId = 0;
            std::uint64_t self = 0;
            int team = 0;
            double since = 0.0;
            std::map<std::string, std::array<MatchXpLine, static_cast<size_t>(XpCategory::Count)>> xp;
            std::vector<VsBotSlot> squad;
            int64_t ammoCost = 0; int shots = 0, uses = 0;
            std::string label;
            int64_t study = 0, energy = 0, upkeep = 0;
            std::vector<UpkeepLine> lines;
            std::vector<BattleLootLine> loot;
        } m_VsBotPending;                          // risultato atteso dall'host per la partita che ho lasciato
        bool VsBotOnlyBots() const;
        bool VsBotOtherHumansIn() const;
        void VsBotAbandon();
        void VsBotGoAway();
        void VsBotDepartedToAi(VsBotPlayer& p);
        void VsBotStorePending();
        void VsBotSettlePending(int winner, const std::vector<std::uint8_t>& states, bool timedOut);
        void UpdateVsBotPending();
        void RenderVsBotAway();
        void RenderVsBotPendingResult();
        void NetSendVsResults();
        bool VsBotIsPvp() const;
        int64_t MatchCombatScore() const;
        void SettleBattleItems(bool lost);         // a fine partita (o abbandono): perdite, assicurazioni consumate
        std::vector<std::pair<std::uint64_t, std::string>> ComputeBattleLoot(int winnerTeam, std::vector<std::uint64_t>* from) const;   // host
        void ReceiveBattleLoot(std::uint64_t fromOwner, const std::string& ref);
        void RenderBattleLoot();
        void NetSendBattleLoot(int winnerTeam);    // host: il bottino a tutti (GameLayerNetMatch.cpp)

        // --- Codex (GameLayerCodex.cpp): schede di unita', nemici, armi, equipaggiamento e armature lette da GameData ---
        struct CodexEntry;
        struct CodexData;
        std::shared_ptr<CodexData> m_Codex;   // shared_ptr: il tipo e' completo solo in GameLayerCodex.cpp
        int m_CodexCategory = 0;
        std::string m_CodexSelected;
        char m_CodexSearch[64] = {};
        void LoadCodex();
        void RenderCodexUI();
        unsigned int CodexImage(const std::string& id);   // texture della foto (GameData/Codex/img/<id>.jpg), 0 se manca
        // Foto per il Codex (SUN_CODEX_SHOTS=<cartella>): ogni unita' in vetrina, una foto a testa, poi il gioco si chiude
        std::string m_CodexShotDir;
        std::vector<std::string> m_CodexShotQueue;
        int m_CodexShotFrame = 0;
        bool m_CodexShotNow = false;
        void UpdateCodexShots();
        void CaptureCodexShot();
        static RaceMotionKind RaceMotionOf(AnimatedBodyKind k);
        void ApplyRaceStyle(entt::entity e, ProceduralPose& pose, RifleAnimationController& controller, float legLen, float deltaTime);
        void UpdateUnitAnimations(float deltaTime);
        void ClearUnitAnimations();
        void BuildUnitPose(entt::entity e, ProceduralPose& pose, RifleAnimationController& controller, float poseTime, float& climb, float deltaTime);
        void RenderHitboxOverlay();                        // campo da tiro: hitbox trasparenti sopra il corpo 3D
        bool PlaceBotWeaponOnHand(entt::entity bot, TransformComponent& weaponTransform, const BlockModel* model);
        // A quattro zampe (Feral Pig lanciato): mani a terra davanti alle spalle, al passo del galoppo
        void ApplyQuadrupedIK(entt::entity unit, RifleAnimationController& ctrl, ProceduralPose& pose, const TransformComponent& visualT);
        static float QuadrupedAmount(entt::registry& reg, entt::entity unit);   // 0 in piedi, 1 a quattro zampe
        // Animazioni separate per razza (animset.json): stile con i ritocchi del file, azioni con la loro clip
        const RaceMotionProfile& RaceProfileFor(AnimatedBodyKind kind, const std::string& unitId = std::string());
        std::unordered_map<int, RaceMotionProfile> m_RaceProfiles;
        void SetActionClip(entt::entity e, const RifleAnimationController& c, RifleAnimInput& in);
        // Leggi dell'impugnatura (WeaponHold.h) sul corpo animato: posa l'arma rispetto alle spalle. basis = rotazione.
        bool SolveHoldOnBody(RifleAnimationController& ctrl, const TransformComponent& visualT, float bodyYawDeg,
            const BlockModel& model, WeaponHoldInput in, WeaponHoldState& state, TransformComponent& weaponTransform, glm::mat4& basis,
            const SkinnedModel* body = nullptr);
        // --- corpo come ingombro e portaoggetti (GameLayerGear.cpp) ---
        std::unordered_map<const SkinnedModel*, BodyGearInfo> m_BodyGearCache;
        std::unordered_map<const BlockModel*, std::vector<glm::vec3>> m_GearSamples;
        std::vector<BodyGearWorldSeg> m_GearSegsScratch;
        std::vector<glm::vec3> m_GearPtsScratch;
        GearRack m_PlayerRack;
        DrawState m_PlayerDraw;
        const BodyGearInfo& BodyGearOf(const SkinnedModel& model);
        void BodyGearWorldSegs(const SkinnedModel& model, RifleAnimationController& ctrl, const glm::mat4& visual, std::vector<BodyGearWorldSeg>& out);
        const std::vector<glm::vec3>& GearSamplePoints(const BlockModel& m);
        glm::vec3 KeepOutOfBody(const SkinnedModel& body, RifleAnimationController& ctrl, const glm::mat4& visual, const BlockModel& item, const glm::mat4& itemWorld);
        bool GearMountWorld(const SkinnedModel& body, RifleAnimationController& ctrl, const glm::mat4& visual, GearMount mount, const BlockModel& item, glm::mat4& out);
        GearMount DefaultMountOf(const std::string& id, bool& show);
        std::vector<GearItem> GearItemsFor(const std::string* ids, int count, const std::string& heldR, const std::string& heldL);
        void UpdateGearRack(GearRack& rack, const SkinnedModel* body, RifleAnimationController* ctrl, const TransformComponent& visualT,
                            const std::vector<GearItem>& items, bool visible);
        void DestroyGearRack(GearRack& rack);
        float DrawTimeOf(const std::string& id, float strength);
        void BlendFromMount(const SkinnedModel& body, RifleAnimationController& ctrl, const TransformComponent& visualT, const BlockModel& item, float s, TransformComponent& weaponT);
        static WeaponHoldKind HoldKindOf(const WeaponBlueprint* bp, const BlockModel& model, bool otherHandBusy);
        // Bocca della canna nel mondo -> MuzzleComponent dell'unita': il colpo parte da li' (WeaponSystem)
        void PublishMuzzle(entt::entity unit, const TransformComponent& weaponTransform, const BlockModel* model, bool leftHand = false);
        // IK delle braccia: porta i palmi sulle impugnature dell'arma (punti nel mondo, nullptr = mano libera)
        void ApplyHandIK(RifleAnimationController& ctrl, ProceduralPose& pose, const TransformComponent& visualT,
            const glm::vec3* gripRightWorld, const glm::vec3* gripLeftWorld);
        bool AnimatedBodyReady(AnimatedBodyKind kind) const;
        SkinnedModel& AnimatedBodyModel(AnimatedBodyKind kind);
        // Variante del corpo per un'unita' (Characters/<corpo>/variants/<id unita'>.glb): stesse ossa del corpo,
        // carne diversa (es. Kragh e Gorvakh piu' massicci, il Feral Pig magro). Senza variante: il corpo.
        SkinnedModel& UnitBodyModel(AnimatedBodyKind kind, const std::string& unitId);
        void LoadBodyVariants(const SkinnedModel& base, const std::string& folder, const std::string& label);
        std::unordered_map<std::string, std::unique_ptr<SkinnedModel>> m_BodyVariants;   // id unita' -> variante
        // Animazioni proprie di un'unita' (Animations/<razza>/<id unita'>/animset.json): es. il Feral Pig, che non
        // si muove come gli altri Vrepigh. Le clip che mancano vengono da quelle della razza.
        std::unordered_map<std::string, std::unique_ptr<RifleAnimationController>> m_UnitControllers;
        std::unordered_map<std::string, RaceMotionProfile> m_UnitRaceProfiles;
        void LoadUnitAnimations(const SkinnedModel& base, const std::string& modelPath, const std::string& unitId);
        RifleAnimationController& UnitAnimController(AnimatedBodyKind kind, const std::string& unitId);
        const SkinnedModel* m_AnimatedModelInUse = nullptr;   // modello assegnato ora al giocatore animato
        void RegisterGearBody(const SkinnedModel& model, const std::string& folder, const SkinnedPartSet* aux);   // forgia (GearMesh.h)
        // Hitbox misurate sul corpo + scheletro a cubi + parti rigide indossate (BoneHitboxes.h), in cache
        const BoneHitboxTemplate& HitboxTemplateFor(AnimatedBodyKind kind, const SkeletonData& skel, const SkinnedModelInstanceComponent& sk);
        std::unordered_map<size_t, BoneHitboxTemplate> m_HitboxTemplates;
        RifleAnimationController& AnimatedBodyController(AnimatedBodyKind kind);
        RifleAnimationController& ActiveAnimController();   // controller del modello animato in uso
        // La Sfera (GameLayerSphere.cpp): niente mani ne' ossa; l'arma fluttua davanti a lei con le stesse leggi
        // dell'impugnatura (WeaponHold.h), su un corpo finto fatto di due "spalle" ai lati della sfera
        static bool IsSphereUnit(const std::string& unitId);
        bool PlayerIsSphere();
        bool PlaceWeaponOnSphere(bool leftHand, TransformComponent& weaponTransform, const BlockModel* model, const WeaponBlueprint* bp, bool otherHandBusy);
        void GiveSphereOnce();                       // la Sfera arriva nel garage una volta, gratis
        void UpdateDebugUnits();                     // la Sfera: invulnerabile e senza consumi
        bool SphereHold(entt::entity e, bool leftHand, TransformComponent& weaponTransform, const BlockModel* model, const WeaponBlueprint* bp,
                        bool otherHandBusy, WeaponHoldState& state, WeaponHoldInput in, float pitchDeg);
        bool PlaceBotWeaponOnSphere(entt::entity bot, TransformComponent& weaponTransform, const BlockModel* model, const WeaponBlueprint* bp);
        std::unordered_map<entt::entity, WeaponHoldState> m_SphereHolds;   // leggi dell'impugnatura dei bot Sfera
        bool PlaceWeaponOnAnimatedHand(bool leftHand, TransformComponent& weaponTransform, const BlockModel* model = nullptr,
            const WeaponBlueprint* bp = nullptr, bool otherHandBusy = false);

        // --- Modelli a blocchi delle armi (GameData/BlockModels/<id arma>.json) ---
        void LoadBlockModels();
        // Prop delle mappe (Models/Props/*.glb, Tools/ModelForge/props): vestono i blocchi (sacchi, terrapieni, alberi)
        // e spargono filo spinato, cavalli di frisia e croci. GameLayerProps.cpp
        void LoadProps();
        void DressMap(const std::string& mapId);
        void BuildGroundGrid();   // quote del terreno dalle mesh di crateri, argini e passerelle (GameLayerProps.cpp)
        bool m_PropsLoaded = false;
        std::unordered_map<std::string, std::unique_ptr<SkinnedModel>> m_PropMeshes;
        std::unordered_map<std::string, std::unique_ptr<BlockModel>> m_PropModels;
        float ActionOffsetFor(entt::entity shooter, const BlockModel* model) const;   // pompa arretrata adesso (metri)
        void SyncWeaponActions();
        void SetWeaponBlockModel(entt::entity weaponEntity, const std::string& weaponId, const std::string& fxWeaponId = "");   // fxWeaponId: arma vera se weaponId e' un aspetto
        void ClearPlayerDeathState();   // FIX #4: toglie ragdoll + CorpseComponent dal player

    private:
        Scene m_Scene;
        Camera m_Camera;
        MapData m_CurrentMapData;
        NavMeshQuery m_NavQuery;
        bool ReloadMap(const std::string& mapId);
        PhysicsSystem m_PhysicsSystem;
        MovementSystem m_MovementSystem;
        WeightSystem m_WeightSystem;
        HealthRegenSystem m_HealthRegen;   // vita che torna dopo 7 s fuori dal combattimento
        MoraleSystem m_MoraleSystem;       // morale delle unita' (MoraleSystem.h)
        HordeAISystem m_HordeAI;
        BotAISystem m_BotAI;
        MeleeCombatSystem m_MeleeCombat;
        WeaponSystem m_WeaponSystem;
        EquipmentSystem m_EquipmentSystem;   // scatola di munizioni e altra dotazione tattica
        GrugnSystem m_GrugnSystem;           // compagni grugn dei pighcib
        ExplosiveSystem m_ExplosiveSystem;
        FieldGearSystem m_FieldGear;   // fumo, fuoco, razzi, filo spinato, rallentamenti (FieldGear.h)
        TurretSystem m_TurretSystem;        // armi pesanti piazzabili e manovrate (impulse_cannon)   // granate, mine, lampi delle esplosioni
        std::optional<SkeletonData> m_GrugnSkeleton;   // scheletro a cubi dello grugn (Skeletons/grugn.json)
        bool m_GrugnSkeletonLoaded = false;
        RepairSystem m_RepairSystem;         // chiave inglese: ripara veicoli, strutture, torrette
        ParticleSystem m_ParticleSystem;
        GameFeel m_Feel;   // suoni a strati, scossoni, lampi, bossoli, segni dei colpi (vedi GameFeel.h)
        Ambience m_Ambience;   // vento, ronzii, artiglieria lontana: il campo fra un colpo e l'altro (vedi Ambience.h)
        RenderSystem m_RenderSystem;

        Model m_TestModel;
        StaticModelShader m_StaticShader;
        SkinnedModel m_SkinnedTestModel;
        entt::entity m_TestSkinnedEntity = entt::null;
        SkinnedModelShader m_SkinnedShader;
        bool m_SkinnedModelLoaded = false;
        bool m_TestModelLoaded = false;
        RifleAnimationController m_RifleAnimController;
        bool m_RifleAnimLoaded = false;

        // Corpi animati alternativi al footman, con lo stesso rig Mixamo (52 ossa, stessi nomi):
        //   vrepighs    -> Characters/vrepigh_master.fbx      + Animations/Vrepighs/
        //   ogre    -> Characters/ogre_master.fbx    + Animations/Ogre/
        //   candidati  -> Characters/candidate_master.fbx + Animations/Candidate/  (candidato, scout)
        //   vanguard -> Characters/vanguard_master.fbx + Animations/Vanguard/  (difensore e konrad)
        //   pighcib -> Characters/pighcib_master.fbx + Animations/Pighcib/
        // Se manca la cartella delle animazioni si usano quelle Human, adattate dal retarget.
        struct AnimatedBody {
            SkinnedModel model;
            RifleAnimationController controller;
            bool modelLoaded = false;
            bool animLoaded = false;
            BoarHead boar;                  // muso, zanne e occhi del vrepigh (solo corpo vrepigh procedurale)
        };
        AnimatedBody m_AnimatedBodies[static_cast<int>(AnimatedBodyKind::Count)];   // [Human] inutilizzato
        AnimatedBody& Body(AnimatedBodyKind kind) { return m_AnimatedBodies[static_cast<int>(kind)]; }
        // Corpo Vanguard procedurale: nudo (niente cubi della skin ne' vecchi gusci), e' la base per il modello
        // dell'artista. Si vedono solo i pezzi fatti per questo corpo ("sculpted_fit", come l'armatura teutonica
        // di Konrad). Col modello d'autore in Characters/ le skin tornano come prima.
        bool BareSculptedBody(AnimatedBodyKind kind) const {
            return kind == AnimatedBodyKind::Vanguard && !m_AnimatedBodies[static_cast<int>(kind)].model.authored;
        }
        const AnimatedBody& Body(AnimatedBodyKind kind) const { return m_AnimatedBodies[static_cast<int>(kind)]; }
        AnimatedBodyKind m_AnimatedBodyInUse = AnimatedBodyKind::Human;   // modello assegnato ora all'entity animata
        bool m_AnimatedBodyAssigned = false;
        void LoadAnimatedBody(AnimatedBody& body, const std::string& modelsDir, const char* fbxName,
                              const char* animFolder, const char* label);

        ma_engine m_AudioEngine;
        ma_sound_group m_SFXGroup;      // o "m_FootstepGroup"
        bool m_SFXGroupInitialized = false;
        bool m_AudioEngineInitialized = false;   // ← AGGIUNGI QUESTA RIGA
        ma_sound_group m_VoiceGroup;    // voci, schiamazzi e versi
        bool m_VoiceGroupInitialized = false;
        ma_sound_group m_MusicGroup;    // musica di sottofondo
        bool m_MusicGroupInitialized = false;
        ma_sound m_MusicSound;          // brano in riproduzione (in streaming, a ciclo)
        bool m_MusicLoaded = false;
        std::vector<std::string> m_MusicTracks;   // file in GameData/Audio/Music
        int m_MusicTrackIdx = 0;
        void InitMusic();
        void PlayMusicTrack(int idx);
        void UpdateMusic(float deltaTime);
        void ApplyAudioVolumes();       // porta i volumi delle barre su motore e gruppi

        entt::entity m_PlayerEntity = entt::null;
        entt::entity m_WeaponEntity = entt::null;
        entt::entity m_LeftWeaponEntity = entt::null;   // FIX #6: era static in SyncWeaponAttachment

        bool m_IsPaused = false;
        GameState m_GameState = GameState::MainMenu;
        GameState m_PrevGameState = GameState::MainMenu;   // per accorgersi di quando si entra o si esce da una partita
        void ResetMatchState(bool leaving);                            // tutto quello che una partita lascia in giro (vedi GameLayer.cpp)
        void RestoreGarageScene();                                     // ritorno al menu: la scena del garage come all'avvio
        MenuTab m_CurrentTab = MenuTab::Home;   // si parte dall'ingresso
        std::string m_PendingNav;               // scheda chiesta da fuori della barra (riquadri dell'ingresso): la apre RenderTopNavBar

        float m_GarageCameraAngle = 0.0f;
        float m_GarageCameraDistance = 3.2f;
        float m_GarageCamDistSmooth = 3.2f;   // distanza attuale (si allarga coi compagni di squadra)

        std::vector<TrainedUnit> m_PlayerRoster;
        // Posti nel garage: 10 di base, +5 per ogni ampliamento comprato nel negozio
        static constexpr int kBaseRosterSize = 10;
        static constexpr int kGarageSlotsPerUpgrade = 5;
        int MaxRosterSize() const { return kBaseRosterSize + kGarageSlotsPerUpgrade * std::max(0, m_Profile.garageUpgrades); }
        // Prezzo in Pietra Nera dell'ampliamento numero n (da 0): 100, 200, 400, 600, 800, poi sempre 1000
        static int64_t GarageUpgradePrice(int n) {
            static constexpr int64_t kPrices[] = { 100, 200, 400, 600, 800 };
            return n < 5 ? kPrices[std::max(0, n)] : 1000;
        }
        int m_SelectedVaultIndex = 0;

        bool m_ShowRecruitModal = false;
        int m_DismissIndex = -1;          // unita' da congedare in attesa di conferma (-1 = nessuna)
        bool m_ShowCustomizeModal = false;
        int m_CustomizeMainTab = 0;
        int m_EquipSubTab = 0;
        int m_WeaponCategoryTab = 0;
        int m_GearCategoryTab = 0;
        int m_RecruitStep = 0;
        std::string m_SelectedFaction = "";

        std::vector<int> m_SelectedSquadIndices;
        // Punti battaglia della squadra = somma dei costi delle UNITA' (l'equipaggiamento non conta, come il tier
        // dei carri in WoT). Massimo 5 unita' e 300 punti, cioe' il cap della coda piu' alta della modalita' Vs Bot.
        const int MAX_SQUAD_POINTS = 300;
        int m_SelectedEventIndex = 3;   // Sandbox: la sopravvivenza ora e' nella PVE-STORY
        int m_DeployStep = 0;           // schieramento: 0 modalita', 1 squadra, 2 coda (Vs Bot) o mappa e avvio
        std::string m_DeployMessage;    // schieramento: perche' un'unita' non entra in squadra
        std::string m_SelectedMapId = "warzone_sector4";

        std::vector<ActiveSquadMember> m_ActiveSquad;
        int m_CurrentSquadMemberIdx = 0;
        bool m_PlayerDeathHandled = false;
        int m_KillCount = 0;

        // Personaggio animato: m_UseAnimatedPlayer e' l'impostazione scelta dal giocatore (salvata nel profilo)
        bool m_UseAnimatedPlayer = false;
        entt::entity m_AnimatedPlayerEntity = entt::null;   // entity solo-visiva col modello skinnato
        float m_AnimatedYawOffset = 180.0f;                 // il modello Mixamo guarda +Z, il motore -Z
        float m_AnimatedModelScale = 0.01f;                 // il modello e' in centimetri
        bool m_F2WasDown = false;
        float m_PrevFireCooldown = 0.0f;                 // per riconoscere il momento in cui parte un colpo
        glm::vec3 m_PrevAnimPlayerPos = glm::vec3(0.0f);
        bool m_HasPrevAnimPlayerPos = false;
        float m_SmoothedGroundSpeed = 0.0f;              // m/s, per adattare la velocita' delle animazioni
        // Aggancio armi (cubi) alle mani del modello animato: tarabili in gioco dalle Opzioni
        glm::vec3 m_HandWeaponOffset = glm::vec3(0.0f, 0.0f, 0.20f);   // (destra, su, avanti) in metri
        glm::vec3 m_HandWeaponRotation = glm::vec3(0.0f);              // correzione in gradi
        float m_WeaponPitchFactor = 1.0f;
        BlockModelLibrary m_BlockModels;
        std::unordered_map<std::string, std::unique_ptr<SkinnedModel>> m_WeaponMeshes;   // mesh vere delle armi (Models/Weapons)
        std::unordered_map<std::string, std::string> m_WeaponMeshPaths;   // armi con la mesh vera, caricata solo quando serve
        void EnsureWeaponMesh(const std::string& id);
        // Folla ed effetti (opzioni grafiche): tetti per livello 0 Basso .. 3 Max
        int FxLevel() const;
        int MaxCorpses() const;        // corpi a terra
        int MaxHordeEnemies() const;   // nemici insieme nelle modalita' a ondate    // carica la mesh di un'arma la prima volta che si vede
        void PreloadWeaponMeshes(const std::vector<std::string>& ids);
        float m_HitMarkerLife = 0.6f;          // durata del cerchio di colpo (s)
        float m_HitMarkerWorldRadius = 0.12f;  // raggio del cerchio sul corpo (m)
        float m_WeaponHandAlign = 0.0f;   // 0 = arma dritta lungo la mira, 1 = segue la linea tra le mani
        glm::vec3 m_WeaponModelGripOffset = glm::vec3(0.0f);   // spostamento dell'arma (spazio arma: dx, su, indietro)
        glm::vec3 m_WeaponModelRotation = glm::vec3(0.0f);     // correzione di rotazione (gradi)
        // Arma dei vrepighs (modello a blocchi): punto di presa sul blocco del braccio (in unita' del blocco,
        // come il vecchio cubo) e rotazione che porta l'asse della lama (-Z del modello) lungo il braccio.
        glm::vec3 m_VrepighWeaponHoldOffset = glm::vec3(0.0f, 0.05f, 0.0f);       // metri, dal fondo del braccio (= la mano)
        glm::vec3 m_VrepighWeaponModelRotation = glm::vec3(-30.0f, 0.0f, 0.0f);   // gradi: 0 = lama in avanti dal pugno
        bool m_WeaponFollowsHand = false;

        PlayerProfile m_Profile;
        ResearchTree m_ResearchTree;
        std::string m_ResearchSelectedNode;      // id del nodo selezionato nell'albero
        std::string m_ResearchFactionTab;        // scheda aperta nella ricerca (fazione o capitolo, es. "ordo")
        std::string m_ResearchMessage;           // esito dell'ultima azione (ricerca/acquisto)
        float m_ResearchMessageTimer = 0.0f;
        std::string m_LastSavedProfile;
        float m_ProfileSaveTimer = 0.0f;

        bool m_ShowOptionsMenu = false;
        bool m_ShowWelcome = false;     // guida rapida riaperta da Opzioni (al primo avvio si apre da sola)
        bool m_IsFullscreen = false;
        int m_SelectedResolutionIdx = 0;
        // Dimensioni correnti della finestra (in pixel framebuffer).
// Aggiornate ad ogni frame da UpdateWindowSize().
        float m_WindowWidth = 1280.0f;
        float m_WindowHeight = 720.0f;
        float m_VolumeSFX = 0.8f;
        float m_VolumeVoice = 0.8f;
        float m_VolumeMusic = 0.8f;
        float m_VolumeMaster = 1.0f;          // volume generale (tutto il motore audio)
        float m_MusicDuck = 1.0f;             // musica piu' bassa in partita (sfuma da sola)

        EditorMapData m_EditorMap;
        int m_SelectedStructureIdx = -1;
        glm::vec3 m_EditorCameraTarget{ 0.0f, 2.0f, 0.0f };
        float m_EditorCameraPitch = -30.0f;
        float m_EditorCameraYaw = 45.0f;
        float m_EditorCameraDistance = 30.0f;
        std::string m_LastExportPathStatus = "";

        EditorGizmoMode m_GizmoMode = EditorGizmoMode::Translate;
        bool m_IsDraggingGizmo = false;

        DeferredRenderer m_DeferredRenderer;

        // Stato della partita Vs Bot
        bool m_VsBotActive = false;
        int m_VsBotMyTeam = 0;                     // la mia squadra (0 o 1: si puo' cambiare durante il riscaldamento)
        float m_VsBotWarmup = 0.0f;                // secondi all'inizio vero della partita
        static constexpr float kVsBotWarmupTime = 20.0f;
        struct VsBotZone { glm::vec2 min{ 0.0f }, max{ 0.0f }; bool valid = false; };
        VsBotZone m_VsBotZones[2];                 // basi: la squadra avversaria non ci entra
        int m_VsBotWinner = -2;                    // -2 in corso, -1 pari, 0/1 squadra vincitrice
        int m_VsBotWhy = 0;
        bool m_VsBotTWasDown = false;
        int m_VsBotTier = 0;
        float m_VsBotTime = 0.0f;
        float m_VsBotTimeLimit = 600.0f;           // 10 minuti (le prove automatiche lo accorciano)
        int m_VsBotResult = 0;                     // 0 in corso, 1 vittoria, 2 sconfitta, 3 pareggio
        std::string m_VsBotEndReason;
        int m_VsBotReward = 0;
        int m_VsBotEnemyKills = 0;
        std::string m_VsBotMessage;                // esito dell'ultimo tentativo di avvio (es. squadra nemica impossibile)
        std::unordered_map<entt::entity, TrainedUnit> m_VsBotUnits;   // unita' dei bot in campo
        std::vector<VsBotPlayer> m_VsBotPlayers;
        // Animazioni procedurali del modello animato del giocatore
        ProceduralPose m_PlayerPose;
        bool m_PlayerPoseFresh = false;   // posa del giocatore ricostruita in questo frame (IK delle mani da aggiungere)
        float m_PoseTime = 0.0f;
        float m_PoseClimb = 0.0f;                    // peso dell'arrampicata (le altre azioni: ActionPoseComponent)
        // Buff di fazione (vrepighs: HUNGRY!)
        std::string m_FactionBuffFaction;          // fazione dell'unita' con cui si sta caricando
        float m_HungryPoints = 0.0f;               // 0..350 (7 caratteri di "Hungry!" da 50 punti)
        float m_HungryTimer = 0.0f;                // >0: HUNGRY! attiva, secondi rimasti
        float m_HungryPrevHp = -1.0f;              // per misurare i danni subiti
        static constexpr float kHungryMax = 350.0f;
        static constexpr float kHungryDuration = 20.0f;
        // Tasto del buff di fazione (V): vrepighs = scatena la HUNGRY! carica; Guardia = selettore radiale degli ordini
        bool m_FactionKeyWasDown = true;
        float m_FactionFightIdle = 0.0f;           // vrepighs: secondi senza combattere (oltre 5 la barra si svuota)
        int m_FactionPrevAmmo = -1, m_FactionPrevSlot = -1;
        bool m_FactionPrevWindup = false;
        bool m_FactionWasAlive = false;
        float m_FactionScanTimer = 0.0f;
        bool m_FactionEnemyFront = false;          // nemico in vista davanti (entro la portata dell'arma)
        bool m_FactionEnemyBehind = false;         // nemico in vista alle spalle (la Guardia perde punti)
        float m_FactionNearestEnemy = 1e9f;
        // Guardia del Kingship: "Follow Orders"
        float m_OrdersAssistAccum = 0.0f;          // aiuti ai compagni dall'ultimo frame (munizioni, cure, strutture)
        float m_CohesionDelay = 10.0f;             // dopo ogni schieramento la coesione non carica per 10 s
        // Giuramento di Sangue di Konrad (Vanguard, tasto V)
        bool m_OathActive = false;
        float m_OathTime = 0.0f;        // secondi da quando e' acceso
        float m_OathAutoOff = 0.0f;     // >0: messaggio "si e' spento da solo"
        float m_OathDrainPending = 0.0f;   // vita spesa dal giuramento dall'ultimo fotogramma (non fa sanguinare lo schermo)
        static constexpr float kOathDrain = 0.02f;   // vita massima al secondo
        static constexpr float kOathLock = 3.0f;     // secondi prima di poterlo togliere
        void UpdateBloodOath(float deltaTime, bool alive, bool keyPressed);
        // Gruuk del vecchio zhelvar (Vrepigh, tasto G): urlo che da' +20% di velocita' per 6 s a chi gli e' vicino
        bool m_GruukKeyWasDown = true;
        float m_GruukCooldown = 0.0f;   // secondi prima di poter urlare di nuovo
        int m_GruukHeard = 0;           // alleati raggiunti dall'ultimo urlo (per l'HUD)
        float m_GruukMsg = 0.0f;        // >0: mostra quanti l'hanno sentito
        static constexpr float kGruukSpeed = 0.20f;      // +20% velocita' di movimento
        static constexpr float kGruukDuration = 6.0f;    // secondi
        static constexpr float kGruukRadius = 15.0f;     // metri
        static constexpr float kGruukCooldown = 30.0f;   // secondi
        static constexpr const char* kGruukUnit = "vrepighs_zhelvar";
        void UpdateGruuk(float deltaTime, bool canInput);
        int ApplyWarCry(const glm::vec3& pos, int team, float radius, float duration, float mult);   // a cio' che simulo io
        void PlayGruukVoice(const glm::vec3& pos);
        void NetSendWarCry(const glm::vec3& pos, int team, float radius, float duration, float mult);
        void NetSendAids();                         // aiuti dati qui (zaino, cassa, munizioni a un compagno) agli altri computer
        void RenderGruukHud(float x, float y);
        int m_OrderActive = -1;                    // 0 Take AIM!, 1 Take Cover, 2 MOVE MOVE MOVE!, 3 Fix Bayonets!
        float m_OrderTimer = 0.0f;
        bool m_RadialOpen = false;
        glm::vec2 m_RadialVec{ 0.0f };
        static constexpr float kOrdersMax = 300.0f;
        static constexpr float kOrderDuration = 10.0f;   // 0 = tu, poi alleati IA, poi avversari IA
        std::vector<glm::vec3> m_VsBotSpawns[2];
        float m_VsBotYaw[2] = { 0.0f, 180.0f };
        float m_VsBotDeadTime = 0.0f;              // secondi da quando la tua unita' e' caduta
        int m_VsBotSpectate = 0;                   // alleato osservato
        static constexpr float kVsBotAiRespawn = 5.0f;      // l'IA rientra dopo 5 s
        static constexpr float kVsBotHumanRespawn = 3.0f;   // tu puoi scegliere dopo 3 s
        static constexpr float kVsBotBotsEnterAt = 3.0f;    // i bot entrano negli ultimi 3 s del riscaldamento: prima i posti restano liberi per chi arriva
    };

}