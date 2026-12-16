#pragma once

#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>
#include <string>
#include <vector>
#include <utility>
#include <algorithm>

#include <entt/entt.hpp>
#include "XpEvents.h"
#include <Jolt/Jolt.h>
#include <Jolt/Physics/Body/BodyID.h>
#include <Jolt/Physics/Constraints/Constraint.h>

#include "Tags.h"
#include "../Physics/HitboxBlock.h"
#include "../AssetManager/BlueprintManager.h"
#include "../Renderer/SkinnedModel.h"
namespace SunEngine {

    enum class HordeState {
        Waiting,      // In attesa nell'anello esterno (5.5m)
        Approaching,  // In avanzamento verso uno dei 4 slot attivi
        Attacking,    // In ingaggio melee (Attacco Normale)
        Cooldown      // Arretra temporaneamente dopo un attacco
    };
    struct HordeAgentComponent {
        HordeState state = HordeState::Waiting;
        int assignedSlotIndex = -1;
        float attackTimer = 0.0f;
        float attackDelay = 1.5f;
        float cooldownTimer = 0.0f;
        float circleAngle = 0.0f;

        entt::entity weaponEntity = entt::null;
        int attacksToPerform = 1;
        int currentAttackCount = 0;

        std::vector<glm::vec3> currentPath;
        float pathUpdateTimer = 0.0f;

        bool hasLOS = false;
        glm::vec3 lastKnownPlayerPos{ 0.0f };
        bool hasEverSeenPlayer = false;   // <-- AGGIUNGI QUESTA RIGA
        float losCheckTimer = 0.0f;
        float losCheckInterval = 0.30f;

        // Giocatore inseguito (partita in rete: il piu' vicino fra quelli in campo, con un po' di fedelta')
        entt::entity target = entt::null;

        // Carattere e ritmo di ognuno (HordeAISystem), perche' l'orda non si muova come un solo corpo
        bool personaInit = false;
        bool rangedOnly = false;        // spara da lontano (Incursione Profonda): resta largo e non chiede il turno di mischia
        float speedMul = 1.0f;          // chi e' piu' svelto e chi piu' pesante
        float ringRadius = 5.5f;        // a che distanza preferisce girare attorno alla preda
        float orbitDir = 1.0f;          // verso in cui gira (+1 / -1), a volte lo cambia
        float orbitSpeed = 14.0f;       // gradi al secondo attorno alla preda
        float boldness = 0.5f;          // 0 prudente .. 1 sfrontato: finte, quanto spesso si butta all'attacco
        float reactTimer = 0.0f;        // fra quanto rilegge dove sta la preda (reazione in ritardo, diversa per ognuno)
        glm::vec3 anchor{ 0.0f };       // dove crede che sia la preda
        float repositionTimer = 0.0f;   // fra quanto sceglie un nuovo punto attorno alla preda
        glm::vec3 holdPoint{ 0.0f };    // punto verso cui va mentre aspetta (o in cui arretra)
        bool holdValid = false;
        float pauseTimer = 0.0f;        // fermo a ringhiare
        float claimTimer = 0.0f;        // fra quanto prova a prendersi un turno d'attacco
        float approachAngle = 0.0f;     // da che lato carica (gradi attorno alla preda)
        float approachTime = 0.0f;      // da quanto sta caricando (se resta incastrato, rinuncia)
        float curSpeed = 0.0f;          // velocita' attuale (accelera e frena, non scatta)
        glm::vec3 moveDir{ 0.0f };
        float weavePhase = 0.0f;        // ondeggiamento laterale mentre carica
    };

    enum class SurfaceType {
        Concrete,
        Dirt,
        Metal,
        Wood
    };

    enum class EquipStance {
        RangedTwoHanded,
        DualRangedOneHanded,
        HybridRangedMelee,
        MeleePure
    };

    enum class MeleeAttackType {
        None,
        Light,
        Normal,
        Heavy,
        Parry,
        Guard
    };

    enum class MeleePhase {
        None,
        Windup,
        Active,
        Recovery,
        Stunned
    };

    // Corpo a corpo con un nemico addosso (entro kEngageRange, MeleeCombatSystem): chi ha in mano un'arma da fuoco a
    // due mani non adatta alla mischia e' impacciato (DamageResolver::IsEncumbered)
    struct MeleeEngagedComponent {
        bool engaged = false;
        entt::entity by = entt::null;   // il nemico piu' vicino che lo ingaggia
    };

    struct MeleeStateComponent {
        std::string currentAttackNode = "";
        MeleeAttackType currentAttack = MeleeAttackType::None;
        MeleePhase currentPhase = MeleePhase::None;

        float stateTimer = 0.0f;
        float parryWindowTimer = 0.0f;
        bool hasHyperArmor = false;
        bool isShieldEquipped = false;      // scudo: la parata (Q) ferma anche i colpi a distanza
        bool parryBlocksRanged = false;     // abilita'/effetti ("perfect deflect"): come sopra, senza scudo
        float parrySuccessTimer = 0.0f;     // >0 subito dopo una parata riuscita (lampo dell'anello di parata)
        bool hasHitInThisAttack = false;

        float stunTimer = 0.0f;

        float fKeyHoldTimer = 0.0f;
        bool fKeyWasPressed = false;

        // Scatto dell'attacco pesante (armi con "heavy_lunge_distance", es. lancia dello feral_pig)
        float lungeTimer = 0.0f;
        glm::vec3 lungeVelocity{ 0.0f };

        std::string bufferedInput = "";
        float inputBufferTimer = 0.0f;

        // Ritmo "carta-sasso-forbice": un colpo a vuoto lascia scoperti piu' a lungo, una parata a vuoto anche
        float whiffPenalty = 0.0f;          // secondi di recupero in piu' (colpo andato a vuoto)
        float attackDelay = 0.0f;           // pausa neutra dopo il recupero: nessun colpo nuovo prima (niente colpi a raffica)
        bool parrySucceeded = false;        // la parata in corso ha fermato un colpo: si torna in guardia prima
        float hitStop = 0.0f;               // colpo a segno: attaccante e colpito si fermano un istante (peso del colpo)
    };

    struct ArmorPiece {
        std::string id = "none";
        std::string name = "Nessuna Protezione";
        int armorRating = 0;
        float coverage = 0.85f;
        float currentDurability = 0.0f;
        float maxDurability = 0.0f;
        float weight = 0.0f;
        int pointCost = 0;
        bool blocksHeadshotBonus = false;   // elmetto: finche' regge, niente moltiplicatore del colpo in testa
        DamageResist resist{};              // difese per tipo di danno (DamageTypes.h)
    };

    struct ArmorSet {
        ArmorPiece head;
        ArmorPiece torso;
        ArmorPiece leftArm;
        ArmorPiece rightArm;
        ArmorPiece leftLeg;
        ArmorPiece rightLeg;
        // Pezzi in piu' (bacino, schiena, decorazioni, volto): le statistiche sono gia' sommate alla zona su cui stanno,
        // qui restano gli id per chi deve sapere cosa e' indossato (morale)
        std::vector<std::string> extraIds;

        ArmorPiece* GetPiece(HitboxLocation location) {
            switch (location) {
            case HitboxLocation::Head:     return &head;
            case HitboxLocation::Torso:    return &torso;
            case HitboxLocation::LeftArm:  return &leftArm;
            case HitboxLocation::RightArm: return &rightArm;
            case HitboxLocation::LeftLeg:  return &leftLeg;
            case HitboxLocation::RightLeg: return &rightLeg;
            default:                       return &torso;
            }
        }

        const ArmorPiece* GetPiece(HitboxLocation location) const {
            switch (location) {
            case HitboxLocation::Head:     return &head;
            case HitboxLocation::Torso:    return &torso;
            case HitboxLocation::LeftArm:  return &leftArm;
            case HitboxLocation::RightArm: return &rightArm;
            case HitboxLocation::LeftLeg:  return &leftLeg;
            case HitboxLocation::RightLeg: return &rightLeg;
            default:                       return &torso;
            }
        }

        int GetAverageRating() const {
            return (head.armorRating + torso.armorRating + leftArm.armorRating +
                rightArm.armorRating + leftLeg.armorRating + rightLeg.armorRating) / 6;
        }

        float GetTotalWeight() const {
            return head.weight + torso.weight + leftArm.weight +
                rightArm.weight + leftLeg.weight + rightLeg.weight;
        }
    };

    struct TransformComponent {
        glm::vec3 Position = { 0.0f, 0.0f, 0.0f };
        glm::vec3 Rotation = { 0.0f, 0.0f, 0.0f };
        float AimYaw = 0.0f;
        float AimPitch = 0.0f;
        glm::vec3 Scale = { 1.0f, 1.0f, 1.0f };

        glm::mat4 GetTransform() const {
            glm::mat4 transform = glm::translate(glm::mat4(1.0f), Position);
            transform = glm::rotate(transform, glm::radians(Rotation.y), glm::vec3(0.0f, 1.0f, 0.0f));
            transform = glm::rotate(transform, glm::radians(Rotation.x), glm::vec3(1.0f, 0.0f, 0.0f));
            transform = glm::rotate(transform, glm::radians(Rotation.z), glm::vec3(0.0f, 0.0f, 1.0f));
            transform = glm::scale(transform, Scale);
            return transform;
        }
    };

    struct JoltBodyComponent { JPH::BodyID bodyID; };

    struct RagdollComponent {
        std::vector<JPH::BodyID> bodyIDs;
        // FIX crash Jolt: i vincoli (giunti) del ragdoll vanno ricordati per poterli RIMUOVERE dal
        // PhysicsSystem prima di distruggere i body. Prima restavano registrati con puntatori a body
        // gia' distrutti e Jolt crashava in ConstraintManager::sBuildIslands -> Body::IsActive.
        std::vector<JPH::Ref<JPH::Constraint>> constraints;
        std::vector<glm::mat4> worldTransforms;
    };

    struct MeshComponent { unsigned int MeshID = 0; };

    struct ColorComponent {
        glm::vec4 Color = glm::vec4(1.0f);
        glm::vec4 BaseColor = glm::vec4(1.0f);
        float FlashTimer = 0.0f;
    };

    struct HealthComponent {
        float currentHealth = 100.0f;
        float maxHealth = 100.0f;
        bool invulnerable = false;   // personaggio di debug (la Sfera): nessun colpo la scalfisce
    };

    // Ultimo colpo subito (chi e con cosa): alla morte dice a chi va l'uccisione nell'elenco delle uccisioni.
    // weaponId vuoto = arma in mano all'attaccante; "@esplosione" = onda d'urto (granata, razzo, mina...)
    struct LastHitComponent {
        entt::entity by = entt::null;
        std::string weaponId;
        bool melee = false;
    };

    // Blocco di mappa con "hidden": true: solo collisione e navmesh (bordi, pendii di terra, reticolati...), la figura e' di un prop
    struct MapCollisionOnlyTag {};

    // Comportamento di un blocco di mappa ("behavior" nel JSON). Regole:
    //   Solid       (solido)          non si attraversa, nessuno ci nasce dentro; chi ci finisce dentro esce di lato
    //   Climbable   (scalabile)       come solido, ma si scavalca/ci si sale: chi ci finisce dentro esce sopra
    //   Hollow      (cavo)            edificio: la mappa lo apre in muri con le porte (e il tetto), dentro si entra;
    //                                 i pezzi sono solidi
    //   Passable    (attraversabile)  solo da vedere: niente collisione, niente navmesh (tende, erba, fumo...)
    // Senza "behavior": nascosti e alti piu' di 1,3 m solidi, gli altri scalabili.
    enum class MapBlockKind : std::uint8_t { Solid = 0, Climbable = 1, Hollow = 2, Passable = 3 };
    struct MapBlockRuleComponent { MapBlockKind kind = MapBlockKind::Solid; };

    // velocita' di caduta delle unita' mosse dall'IA (MovementSystem::GroundCharacters)
    struct FallComponent { float vy = 0.0f; glm::vec3 last{ 0.0f }; bool hasLast = false; };   // last = posizione dopo l'appoggio del fotogramma prima (per scivolare attorno agli spigoli)

    struct ColliderComponent {
        glm::vec3 halfExtents = glm::vec3(0.5f);
        // Offset dal TransformComponent.Position al CENTRO del box, in spazio
        // locale (pre-scala, pre-rotazione). Viene moltiplicato per transform.Scale
        // e ruotato dalla rotazione dell'entita'.
        //
        // Convenzione "box con la base a Position": (0, halfExtents.y, 0).
        // Convenzione "box centrato su Position":   (0, 0, 0).
        // Convenzione "skeleton-based":             (0, (minY+maxY)/2, 0).
        glm::vec3 localCenterOffset = glm::vec3(0.0f);
    };

    // FIX #1: centro MONDO del collider = Position + R * (localCenterOffset * Scale).
    // Stessa formula usata da PhysicsSystem::RefreshBodies/SetBodyPosition, cosi' raycast,
    // LOS, collisioni muro e corpi Jolt vedono lo STESSO box. Usare questa funzione in
    // OGNI test AABB (mai trans.Position da solo, altrimenti il box e' shiftato di offset).
    // La rotazione (Y, X, Z, come in TransformComponent::GetTransform) e' applicata solo
    // se l'entita' e' ruotata: per i blocchi normali costo nullo.
    inline glm::vec3 GetColliderWorldCenter(const TransformComponent& trans, const ColliderComponent& col) {
        glm::vec3 scaledOffset = col.localCenterOffset * trans.Scale;
        if (trans.Rotation.x != 0.0f || trans.Rotation.y != 0.0f || trans.Rotation.z != 0.0f) {
            glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(trans.Rotation.y), glm::vec3(0.0f, 1.0f, 0.0f));
            rot = glm::rotate(rot, glm::radians(trans.Rotation.x), glm::vec3(1.0f, 0.0f, 0.0f));
            rot = glm::rotate(rot, glm::radians(trans.Rotation.z), glm::vec3(0.0f, 0.0f, 1.0f));
            scaledOffset = glm::vec3(rot * glm::vec4(scaledOffset, 0.0f));
        }
        return trans.Position + scaledOffset;
    }
    struct UnitBlueprintId { std::string id; };
    struct WeaponBlueprintId { std::string id; };

    inline std::pair<std::string, std::string> GetArmorClassification(int rating) {
        if (rating >= 100) return { "Massima", "Corazza al limite delle possibilita' tecnologiche del setting" };
        if (rating >= 95)  return { "Estremamente impenetrabile", "Protezione fuori scala per equipaggiamento normale" };
        if (rating >= 90)  return { "Quasi impenetrabile", "Solo armi estremamente potenti possono superarla" };
        if (rating >= 85)  return { "Eccezionale", "Necessarie armi specializzate per penetrarla" };
        if (rating >= 80)  return { "Fortificata", "Paragonabile a protezioni corazzate di livello eccezionale" };
        if (rating >= 75)  return { "Colossale", "Corazza estremamente spessa e resistente" };
        if (rating >= 70)  return { "Titanica", "Protezione da veicolo corazzato" };
        if (rating >= 65)  return { "Estrema", "Armi convenzionali difficilmente sufficienti" };
        if (rating >= 60)  return { "Super-corazzata", "Protezione paragonabile a corazze pesanti" };
        if (rating >= 55)  return { "Pesantemente corazzata", "Richiede armi potenti per essere efficacemente penetrata" };
        if (rating >= 50)  return { "Corazzata", "Protezione estremamente elevata" };
        if (rating >= 45)  return { "Molto pesante", "Protezione contro armi che normalmente penetrerebbero" };
        if (rating >= 40)  return { "Pesante", "Armatura militare pesante" };
        if (rating >= 35)  return { "Militare rinforzata", "Protezione significativa contro armi convenzionali" };
        if (rating >= 30)  return { "Militare", "Armatura militare leggera" };
        if (rating >= 25)  return { "Rinforzata", "Buona protezione contro armi leggere" };
        if (rating >= 20)  return { "Leggera (Standard)", "Equipaggiamento protettivo efficace contro minacce comuni" };
        if (rating >= 15)  return { "Base", "Protezione contro piccoli traumi e minacce minori" };
        if (rating >= 10)  return { "Leggera", "Protezioni rudimentali, equipaggiamento civile" };
        if (rating >= 5)   return { "Minima", "Vestiti pesanti, protezioni improvvisate" };
        return { "Nessuna", "Corpo completamente esposto" };
    }

    struct UnitStatsComponent {
        float baseSpeed = 5.0f;
        float speedModifier = 1.0f;
        float stamina = 100.0f;
        float maxStamina = 100.0f;
        float staminaRegen = 10.0f;
        float maxHealth = 100.0f;
        float currentHealth = 100.0f;
        float toughness = 50.0f;
        DamageResist raceResist{};   // difese di razza per tipo di danno (UnitBlueprint::resist), su tutto il corpo
        float lastTypeMult = 1.0f;   // ultimo colpo preso: quanto ha contato il tipo di danno (<1 resistito, >1 debolezza)
        float strength = 50.0f;
        float vaultModifier = 1.0f;
        float climbHeight = 0.0f;   // arrampicata lenta oltre lo scavalcamento (m, 0 = no)
        float climbSpeed = 0.6f;    // m/s in salita
        // Slancio e carica (FeralCharge.h, es. Feral Pig): velocita' in piu' a slancio pieno (0 = niente), secondi
        // per arrivarci, soglia di slancio per caricare con le zanne, danno della carica, corsa a quattro zampe
        float momentumBonus = 0.0f;
        float momentumTime = 2.5f;
        float chargeThreshold = 0.7f;
        float chargeDamage = 0.0f;
        bool quadruped = false;
        float accuracySkill = 1.0f;
        float meleeSkill = 1.0f;
        float morale = 100.0f;
        float suppressionThreshold = 50.0f;
        float visionRange = 30.0f;
        float fovDegrees = 90.0f;
        float weightCapacity = 60.0f;
        float currentWeight = 0.0f;
        float damageTakenMult = 1.0f;   // danni subiti (0.85 = -15%, ordine "Take Cover")
        float swarmDamageTakenMult = 1.0f;   // Sciame: danni subiti in Istinto (senza nodo), lo imposta GameLayerSwarm.cpp
        float runDamageTakenMult = 1.0f;   // danni subiti per gli oggetti dell'Incursione Profonda (Piastra di Ferro)
        float moraleCombatMult = 1.0f;  // morale (MoraleSystem.h): tiro, mischia e forza x questo (1 / 0.95 / 0.85 / 0.5)
        // Corsa e fiato: mentre si corre la stamina scende (di piu' con piu' peso addosso) e non si rigenera;
        // a stamina finita si e' senza fiato finche' non torna a 20.
        bool sprinting = false;
        bool staminaExhausted = false;
        // Rigenerazione passiva della vita: secondi passati fuori dal combattimento
        float outOfCombatTime = 0.0f;
        float lastHealthSeen = -1.0f;
        int lastAmmoSeen = -1;

        ArmorSet armorSet;
    };

    // Carico addosso rispetto alla capacita' di trasporto (0 = scarico, 1 = al limite, >1 = sovraccarico)
    inline float CarryRatio(const UnitStatsComponent& s) {
        return s.weightCapacity > 0.01f ? (std::max)(0.0f, s.currentWeight / s.weightCapacity) : 0.0f;
    }
    // Velocita' in base al carico: -50% al limite (mai sotto meta')
    inline float CarrySpeedFactor(const UnitStatsComponent& s) {
        return std::clamp(1.0f - CarryRatio(s) * 0.5f, 0.5f, 1.0f);
    }
    inline constexpr float kSprintSpeedMult = 1.5f;      // corsa: +50%
    inline constexpr float kSprintRecoverStamina = 20.0f; // senza fiato: si torna a correre da qui
    // Stamina al secondo consumata correndo: 8 da scarichi, 30 al limite del carico (fino a 41 in sovraccarico)
    inline float SprintStaminaDrain(const UnitStatsComponent& s) {
        return 8.0f + 22.0f * (std::min)(CarryRatio(s), 1.5f);
    }
    // Un frame di corsa: true se si corre davvero (voglia + fiato). Va chiamata ogni frame per smaltire il fiatone.
    inline bool TickSprint(UnitStatsComponent& s, bool want, float dt) {
        if (s.staminaExhausted && s.stamina >= kSprintRecoverStamina) s.staminaExhausted = false;
        s.sprinting = want && !s.staminaExhausted && s.stamina > 0.0f;
        if (s.sprinting) {
            s.stamina -= SprintStaminaDrain(s) * dt;
            if (s.stamina <= 0.0f) { s.stamina = 0.0f; s.staminaExhausted = true; }
        }
        return s.sprinting;
    }

    struct WeaponStateComponent {
        std::string currentFireMode = "standard";
        int currentAmmo = 19;
        bool isReloading = false;
        float reloadTimer = 0.0f;
        float fireCooldown = 0.0f;
        float currentSpread = 0.0f;
        float currentHeat = 0.0f;
        bool isOverheating = false;
        bool isScopeActive = false;
        float beamAmmoDebt = 0.0f;        // raggio continuo: frazione di carica gia' consumata
        float cycleTime = 0.0f;           // durata dell'ultimo ciclo di sparo (per la pompa che arretra e torna)
        float livingAmmoAcc = 0.0f;       // armi vive (Sciame): frazione di colpo gia' rigenerata

        // --- Trigger tracking per fire modes ---
        // wasFiringLastFrame: stato del grilletto al frame precedente.
        //   Serve a rilevare il fronte di salita (click) per semi-auto.
        // burstRemaining: colpi ancora da sparare nella raffica corrente.
        //   Quando e' 0, serve un nuovo click per ripartire (burst non auto-ripetente).
        bool wasFiringLastFrame = false;
        int  burstRemaining = 0;

        // Preparazione del tiro (vedi Marksmanship.h): 0 = mira scomposta, 1 = assestata (colpo sul mirino)
        float aimSteady = 0.0f;
        float sinceShot = 10.0f;          // secondi dall'ultimo colpo (rinculo che recupera piano durante la raffica)
        glm::vec3 lastPos{ 0.0f };        // per capire se ci si sta muovendo
        bool hasLastPos = false;
    };

    // Munizioni limitate. Il caricatore dell'arma a distanza in mano vive in WeaponStateComponent::currentAmmo;
    // quelli delle altre armi restano qui finche' non le riprendi in mano (indice 0 = primaria, 1 = secondaria).
    // La riserva ("colpi rimasti") si consuma ricaricando e si recupera con la scatola di munizioni.
    struct AmmoComponent {
        int magazine[2] = { 0, 0 };
        int reserve[2] = { 0, 0 };
        int maxReserve[2] = { 0, 0 };
        int activeIndex = -1;          // arma il cui caricatore e' in currentAmmo (-1 = nessuna)
        bool infinite = false;         // campo da tiro: la riserva non cala

        // Dotazione tattica (slot 4-6)
        int equipmentUses[3] = { 0, 0, 0 };
        float equipmentCooldown[3] = { 0.0f, 0.0f, 0.0f };   // dotazione a ricarica (es. zaino energetico): secondi rimasti
        float useTimer = 0.0f;         // >0: rifornimento in corso
        float useDuration = 0.0f;
        int useSlot = -1;              // slot equipaggiamento in uso (4-6)
        entt::entity useTarget = entt::null;   // chi riceve le munizioni (se' stessi o un compagno)
        float feedbackTimer = 0.0f;    // messaggio a schermo dopo l'uso
        std::string feedback;
        glm::vec3 useStartPos{ 0.0f }; // dove e' iniziata la canalizzazione (scrap: bisogna restare fermi)
    };

    // Spinta dello zaino energetico (defender): velocita' x mult per timeLeft secondi
    // Incursione Profonda: velocita' data dagli oggetti della corsa (Stivali da Marcia...)
    struct RunSpeedComponent {
        float mult = 1.0f;
    };

    struct SpeedBoostComponent {
        float timeLeft = 0.0f;
        float mult = 1.0f;
    };
    // Aura dell'insegna del Kingship: chi e' vicino a un'insegna della sua squadra ha il morale alto (+10%), che oggi
    // vuol dire mani piu' ferme: -10% di dispersione. Rinnovata ogni frame da EquipmentSystem.
    struct MoraleAuraComponent {
        float timeLeft = 0.0f;
        float bonus = 0.1f;
    };
    // Morale (vedi MoraleSystem.h). Punti flat confrontati con la statistica dell'unita' ("morale", 0..100).
    enum class MoraleZone : std::uint8_t { High = 0, Medium, Low, Rout };
    // Unita' in rotta (fugge): triangolo giallo con il punto esclamativo sopra la testa. Sulle copie di rete lo mette
    // chi le simula (stato del giocatore, roster dei bot).
    struct RoutIndicatorTag {};
    struct MoraleComponent {
        float base = 0.0f;          // statistica dell'unita' (0..100): la percentuale si calcola su questa
        float cap = 0.0f;           // tetto: base + bonus flat di equipaggiamento e abilita' (mai superato)
        float start = 0.0f;         // valore di partenza: base + bonus flat degli oggetti (mai oltre il tetto)
        float current = 0.0f;       // punti attuali
        MoraleZone zone = MoraleZone::High;
        bool unbreakable = false;   // statistica 100: niente lo scalfisce
        bool amoral = false;        // statistica 0: creatura amorale (per ora: niente la scalfisce)
        bool wasDead = false;
        float prevHp = -1.0f;
        int tier = 1;               // grado dell'unita' (albero di ricerca): pesa sui compagni e sui nemici che la vedono cadere
        float recentDamage = 0.0f;  // salute persa di recente (frazione della massima, si smaltisce in ~2,5 s): ferite pesanti e rapide
        // Soppressione: si accumula coi colpi che passano vicini (suppression_value dell'arma) e cala da sola; oltre la
        // resistenza dell'unita' (suppression_threshold) si e' soppressi: piu' lenti (suppression_slow dell'arma) e il morale cala
        float suppression = 0.0f;
        float pendingSlow = 0.0f, slowTimer = 0.0f;   // rallentamento dell'arma piu' pesante che ti sta sparando addosso
        bool suppressed = false;
        float slow = 0.0f;                            // rallentamento in corso (0.30 = -30% velocita')
        float scanTimer = 0.0f;
        bool enemyInSight = false;  // un nemico vivo in vista (vicino): non si e' fuori dal combattimento
        bool hasThreat = false;     // nemico piu' vicino visto (per la rotta: ci si allontana da li')
        glm::vec3 threatPos{ 0.0f };
        float auraCap = 0.0f;       // tetto in piu' finche' si e' vicini a un'insegna (aiuto)
        // per l'HUD: ultimo motivo e quanto e' cambiato
        std::string lastCause;
        float lastDelta = 0.0f, causeTimer = 0.0f, zoneTimer = 0.0f;
    };

    // Gruuk (urlo del vecchio zhelvar): chi lo sente vicino corre piu' in fretta, velocita' x mult per timeLeft
    // secondi. A parte dagli altri buff, cosi' si somma alla HUNGRY! e allo zaino energetico senza cancellarli.
    // Equipaggiamenti di campo (FieldGear.h)
    struct SlowComponent { float mult = 1.0f; float timeLeft = 0.0f; };            // tagliola (0 = fermo), filo spinato
    struct RevealedComponent { float timeLeft = 0.0f; };                           // illuminato da un razzo: visibile a tutti
    struct SmokeCloudComponent { float radius = 5.0f; float timeLeft = 12.0f; float puff = 0.0f; };   // copre la vista
    struct FireZoneComponent {                                                     // olio che brucia a terra
        entt::entity owner = entt::null; int team = -1;
        float radius = 2.5f, timeLeft = 6.0f, dps = 15.0f, puff = 0.0f;
    };
    struct FlareComponent { float radius = 18.0f; float timeLeft = 10.0f; float puff = 0.0f; };   // razzo illuminante
    struct BarbedWireComponent {                                                   // filo spinato steso
        entt::entity owner = entt::null; int team = -1;
        float radius = 1.3f, dps = 6.0f, slow = 0.4f, timeLeft = 120.0f;
    };
    struct WarCryComponent {
        float timeLeft = 0.0f;
        float mult = 1.0f;
    };
    // Su chi sta urlando il Gruuk: per 'time' secondi petto in fuori, braccia aperte, fauci spalancate
    struct WarCryShoutComponent {
        float time = 0.0f;
        float duration = 1.3f;
    };

    // Mimetismo (camo cloak degli scout): il corpo diventa un liquido trasparente che rifrange cio' che ha dietro.
    // amount 0..1 (transizione morbida). Sulle entita' solo visive (arma in mano, modello animato) lo copia GameLayer.
    struct CloakComponent {
        float amount = 0.0f;
        float timeLeft = 0.0f;         // >0: mimetismo attivo (solo sull'unita')
        bool owner = false;            // true = e' l'unita' che l'ha attivato (non una copia per la grafica)
    };

    // Cassa di munizioni posata a terra (League Security): E vicino = un caricatore dell'arma in mano, 'charges' volte
    struct AmmoCrateComponent {
        entt::entity owner = entt::null;
        int team = -1;                 // squadra di chi l'ha posata (-1 = nessuna: solo il padrone)
        int charges = 3;
        int maxCharges = 3;
        float cooldown = 0.0f;         // fra un prelievo e l'altro dei bot
        std::uint64_t netKey = 0;      // partita in rete: stessa cassa su tutti i computer (0 = solo qui)
    };

    // Munizioni lasciate a terra da chi muore: il 10% dei colpi massimi di ogni sua arma, per tipo di munizione.
    // Le raccoglie passandoci sopra chiunque abbia un'arma dello stesso tipo e la riserva non piena.
    struct AmmoDropComponent {
        std::string ammoType;
        int rounds = 0;
        float timeLeft = 90.0f;   // poi sparisce
    };

    // Rinforzi chiamati col radio: arrivano dopo 'timer' secondi accanto a chi li ha chiamati (li crea GameLayer)
    struct SummonRequestComponent {
        struct Pending { std::string unitId; float timer = 5.0f; };
        std::vector<Pending> pending;
    };
    // Unita' evocata (rinforzo del radio): segue il padrone e combatte con lui. Cerchio verde sotto i piedi.
    struct SummonedComponent {
        entt::entity owner = entt::null;
        float side = 1.0f;             // da che lato del padrone si mette (-1 sinistra, +1 destra)
    };

    // Aggregato: unita' della stessa squadra assegnata a un capo (Sciame: Sciamanti dietro l'Artigliante). Entra in
    // campo con lui, la guida l'IA e non se ne allontana; quando il capo cade il legame si scioglie (componente tolto).
    struct AggregateComponent {
        entt::entity leader = entt::null;
        float side = 1.0f;             // lato della formazione (-1 sinistra, +1 destra)
        float rank = 1.0f;             // fila dietro il capo (1, 2, ...)
        float leash = 12.0f;           // oltre questa distanza dal capo lascia il nemico e torna (tranne in mischia)
        // Ordine del capo (bandiera dello Sciame: 0 muoviti, 1 attacca, 2 difendi; -1 = nessuno, lo segue).
        // Lo scrive l'interfaccia dello Sciame; il punto si usa sempre dentro il guinzaglio dal capo.
        int orderKind = -1;
        glm::vec3 orderPos{ 0.0f };
        float orderRadius = 7.0f;
    };

    // Zaino di cibo posato a terra: cura i compagni nel raggio finche' dura
    struct HealZoneComponent {
        entt::entity owner = entt::null;
        int team = -1;                 // squadra del padrone (-1 = nessuna: cura solo il padrone)
        float radius = 5.0f;
        float healPerSecond = 5.0f;
        float timeLeft = 10.0f;
        float duration = 10.0f;
        float tickTimer = 1.0f;        // la cura arriva a impulsi, uno al secondo
    };

    // Barricata/muro costruito (copertura: collider statico). Non ha HealthComponent (cosi' resta un ostacolo per
    // colpi, linea di vista e movimento) ma una salute da struttura: la rompono le esplosioni, la ripara la chiave.
    struct BarricadeTag {};
    struct StructureHealthComponent {
        float hp = 250.0f;
        float maxHp = 250.0f;
        entt::entity owner = entt::null;   // chi l'ha costruita (prende l'esperienza del danno assorbito)
        float xpGiven = 0.0f;              // esperienza gia' data per il danno assorbito (max = maxHp, anche se riparata)
        float xpPending = 0.0f;            // frazioni di punto non ancora date
        float damageReduction = 0.0f;      // armatura della struttura (0.3 = -30% di danno, es. torretta)
    };

    // Danno a una struttura costruita: il padrone guadagna 1 punto per ogni punto di danno assorbito, ma in tutta
    // la vita della struttura non piu' della sua salute massima. Ritorna true se e' distrutta (la distrugge il chiamante).
    inline bool DamageStructure(entt::registry& reg, entt::entity e, float amount) {
        auto* sh = reg.try_get<StructureHealthComponent>(e);
        if (!sh || amount <= 0.0f) return false;
        amount *= 1.0f - std::clamp(sh->damageReduction, 0.0f, 0.95f);
        const float taken = std::min(amount, std::max(0.0f, sh->hp));
        sh->hp -= amount;
        const float xp = std::min(taken, std::max(0.0f, sh->maxHp - sh->xpGiven));
        if (xp > 0.0f) {
            sh->xpGiven += xp;
            sh->xpPending += xp;
            if (sh->xpPending >= 1.0f) {
                const float whole = std::floor(sh->xpPending);
                sh->xpPending -= whole;
                EmitXp(sh->owner, XpCategory::Absorb, static_cast<int64_t>(whole));
            }
        }
        return sh->hp <= 0.0f;
    }

    // Entita' riparabile con un attrezzo (chiave inglese): veicoli, strutture, torrette, semoventi...
    // Tag tipici: "Structure", "Construct", "Mechanical". La salute e' quella dell'HealthComponent.
    struct RepairableComponent {
        std::vector<std::string> tags;
        bool HasAnyTag(const std::vector<std::string>& wanted) const {
            for (const auto& w : wanted) for (const auto& t : tags) if (w == t) return true;
            return false;
        }
    };

    // Probabilita' di schivare un colpo (a distanza o in mischia): il colpo non fa danno e, se a distanza,
    // prosegue oltre. Es. grugn 0.30 = 30%.
    struct EvasionComponent {
        float chance = 0.0f;
    };

    // Compagno grugn che segue il padrone e attacca quello a cui il padrone spara.
    enum class GrugnKind { Biter, Bomb };
    enum class GrugnState { Follow, Attack, Charge };
    struct GrugnComponent {
        entt::entity owner = entt::null;
        int ownerSlot = 4;                  // slot equipaggiamento del padrone (4-6) da cui viene
        std::string itemId;                 // blueprint dello grugn
        GrugnKind kind = GrugnKind::Biter;
        GrugnState state = GrugnState::Follow;
        entt::entity target = entt::null;
        float targetTimer = 0.0f;           // per quanto insegue ancora l'ordine ricevuto
        float attackCooldown = 0.0f;
        float prevOwnerFireCooldown = 0.0f; // per accorgersi che il padrone ha sparato
        std::vector<glm::vec3> path;
        float pathTimer = 0.0f;
        float hopPhase = 0.0f;              // saltello mentre corre
    };

    struct TrailRequestComponent {
        glm::vec3 start = glm::vec3(0.0f);
        glm::vec3 end = glm::vec3(0.0f);
        glm::vec4 color = glm::vec4(1.0f, 0.2f, 0.0f, 1.0f);
        float currentAge = 0.0f;
        float travelTime = 0.5f;
        float totalLife = 1.0f;

        bool isBeam = true;
        float projectileLength = 0.5f;
        float projectileWidth = 0.05f;
        int style = 0;                 // 0 = scia classica, 1 = proiettile (tracciante sottile), 2 = heavy_round (cartuccia a razzo + scoppio)
        // Aspetto per tipo di arma (WeaponFx in VfxEvents.h, -1 = scia classica) e impatto all'arrivo
        int fx = -1;
        bool hitSomething = false;     // il colpo finisce su qualcosa: all'arrivo parte l'impatto
        bool hitUnit = false;          // ...ed e' un'unita' (sangue invece di polvere)
        bool impactDone = false;
        float impactScale = 1.0f;      // es. raggio dell'esplosione del razzo
    };

    // Colpi sparati dal giocatore locale (le loro scie): la partita in rete li manda agli altri giocatori, che li
    // disegnano sull'unita' che lo rappresenta (solo l'effetto: il danno lo ha gia' deciso chi ha sparato)
    struct NetShotEvent { TrailRequestComponent trail; bool first = false; std::uint32_t shooter = 0; };   // shooter = entita' (entt) che ha sparato
    inline std::vector<NetShotEvent>& NetShotQueue() { static std::vector<NetShotEvent> q; return q; }

    // Raggio del mirino (centro dello schermo) pubblicato ogni frame dalla telecamera di gioco. La telecamera
    // sta sopra la spalla destra: i colpi del giocatore convergono sul punto inquadrato dal mirino invece di
    // partire paralleli alla vista dalla canna (che li faceva finire a sinistra del mirino).
    struct AimRayComponent {
        glm::vec3 origin{ 0.0f };
        glm::vec3 dir{ 0.0f, 0.0f, -1.0f };
        float recoilPitch = 0.0f;   // rinculo verticale gia' compreso nella vista quando il raggio e' stato preso
        bool valid = false;
    };

    struct CameraRecoilComponent {
        float recoilPitch = 0.0f;
        float recoilYaw = 0.0f;
        float recoverySpeed = 10.0f;
        float shakeIntensity = 0.0f;
        float fovOffset = 0.0f;
    };

    struct InventoryComponent {
        std::string primaryWeaponId = "";
        std::string secondaryWeaponId = "";
        std::string meleeWeaponId = "";
        std::string grenadeId = "";
        std::string tool1Id = "";
        std::string tool2Id = "";
        std::string tool3Id = "";

        int currentSlot = 0;

        std::string GetActiveWeaponId() const {
            return GetSlotItemId(currentSlot);
        }

        // Oggetto in uno slot: 0 primaria, 1 secondaria, 2 mischia, 3 granata, 4-6 equipaggiamento (tasti 4, 5, 6)
        std::string GetSlotItemId(int slot) const {
            switch (slot) {
            case 0: return primaryWeaponId;
            case 1: return secondaryWeaponId;
            case 2: return meleeWeaponId;
            case 3: return grenadeId;
            case 4: return tool1Id;
            case 5: return tool2Id;
            case 6: return tool3Id;
            default: return "";
            }
        }

        bool HasSlotItem(int slot) const {
            const std::string id = GetSlotItemId(slot);
            return !id.empty() && id != "none" && BlueprintManager::Get().GetWeapon(id) != nullptr;
        }

        // Si puo' prendere in mano? (grugn e zaino munizioni sono passivi: occupano lo slot ma non si impugnano)
        bool IsSlotSelectable(int slot) const {
            if (!HasSlotItem(slot)) return false;
            const auto* bp = BlueprintManager::Get().GetWeapon(GetSlotItemId(slot));
            return !(bp->is_equipment && (bp->equipment_type.rfind("grugn", 0) == 0 || bp->equipment_type == "ammo_backpack"));
        }

        // Primo slot con qualcosa dentro (es. il pighcib non ha primaria: parte con la Pighcib Blasta)
        int FirstUsableSlot() const {
            for (int s : { 0, 1, 2, 4, 5, 6 }) if (IsSlotSelectable(s)) return s;
            return 0;
        }

        // In mano c'e' un oggetto della dotazione tattica (es. scatola di munizioni)?
        bool IsHoldingEquipment() const {
            const auto* bp = BlueprintManager::Get().GetWeapon(GetActiveWeaponId());
            return bp && bp->is_equipment;
        }

        // Passiva di velocita' dell'arma da mischia tenuta in mano (es. coltello del pighcib +5%)
        float HeldSpeedMultiplier() const {
            const WeaponBlueprint* held = nullptr;
            if (currentSlot == 2 || GetEquipStance() == EquipStance::HybridRangedMelee)
                held = BlueprintManager::Get().GetWeapon(meleeWeaponId);
            return held ? 1.0f + held->wielder_speed_bonus : 1.0f;
        }

        EquipStance GetEquipStance() const {
            const auto* secBP = BlueprintManager::Get().GetWeapon(secondaryWeaponId);
            const auto* melBP = BlueprintManager::Get().GetWeapon(meleeWeaponId);

            bool secIs1H = secBP && (secBP->hand_type == HandType::OneHanded);
            bool melIs1H = melBP && (melBP->hand_type == HandType::OneHanded || melBP->id.find("1h") != std::string::npos);

            if ((currentSlot == 1 || currentSlot == 2) && secIs1H && melIs1H && !secondaryWeaponId.empty() && !meleeWeaponId.empty()) {
                return EquipStance::HybridRangedMelee;
            }

            std::string activeId = GetActiveWeaponId();
            const auto* activeBP = BlueprintManager::Get().GetWeapon(activeId);

            if (!activeBP) return EquipStance::MeleePure;

            if (activeBP->slot_type == WeaponSlotType::Melee || activeBP->is_melee || activeBP->is_equipment) {
                return EquipStance::MeleePure;   // la dotazione tattica si tiene in una mano, come un'arma bianca
            }

            if (activeBP->hand_type == HandType::OneHanded) {
                return EquipStance::DualRangedOneHanded;
            }

            return EquipStance::RangedTwoHanded;
        }
    };

    // Skin dell'armatura/vesti sul campo (vedi ArmorBlueprint: "skin_blocks" e "skin_parts").
    // blockColors: colore per blocco dello scheletro (alpha 0 = colore dell'unita'); parts: cubi aggiunti,
    // agganciati a un blocco (modalita' cuboni) e a un osso (modello animato del giocatore).
    struct SkinPart {
        int block = -1;
        glm::vec3 offset{ 0.0f };
        std::string bone;
        glm::vec3 boneOffset{ 0.0f };
        glm::vec3 size{ 0.1f };
        glm::vec4 color{ 0.5f, 0.5f, 0.5f, 1.0f };
        float roughness = 0.7f;
        float metallic = 0.0f;
    };
    struct SkinComponent {
        std::vector<glm::vec4> blockColors;
        std::vector<SkinPart> parts;
        std::vector<GarmentDef> garments;   // strati (vestiti/armature) sul modello animato
        // Parti del modello d'autore scelte dai pezzi indossati (gruppo -> parte, ArmorBlueprint::modelParts)
        std::vector<std::pair<std::string, std::string>> modelParts;
    };

    struct SkeletonComponent {
        SunEngine::SkeletonData data;
        float scale = 1.0f;
        std::vector<float> blockFlashTimers;        // >0: il blocco e' stato colpito da poco e si illumina
        std::vector<glm::vec3> blockFlashColors;    // colore del flash (verde -> rosso in base al danno)
    };

    struct WeaponComponent {
        std::string name = "Blaster";
        float fireRate = 0.15f;
        float cooldown = 0.0f;
        std::string shootSound = "GameData/Audio/laser.wav";
    };

    struct ParticleEmitterComponent {
        glm::vec3 positionOffset{ 0.0f, 0.0f, -0.5f };
        glm::vec4 color{ 1.0f, 0.8f, 0.2f, 1.0f };
        float particleSize = 0.1f;
        float duration = 0.05f;
        bool isEmitting = false;
    };

    // Posizione MONDO della bocca della canna dell'arma in mano (per mano), aggiornata ogni frame da
    // GameLayer dal modello a blocchi dell'arma. WeaponSystem la usa come origine del colpo/tracciante:
    // cosi' il colpo parte dalla punta dell'arma che si vede, non da un offset fisso calcolato sui cubi.
    // Feedback di colpo per il giocatore: un cerchio sul punto colpito, colorato in base all'efficacia
    // del colpo (verde = poco danno, rosso = colpo pesante / uccisione). Creato da WeaponSystem come
    // entity a parte; GameLayer lo disegna nell'HUD, lo fa invecchiare e lo distrugge.
    struct HitMarkerComponent {
        entt::entity target = entt::null;
        glm::vec3 localOffset{ 0.0f };   // punto colpito relativo a target.Position (segue il bersaglio)
        glm::vec3 worldPoint{ 0.0f };    // ultimo punto mondo noto (se il bersaglio sparisce)
        float damage = 0.0f;             // danno REALE inflitto (dopo armatura/robustezza), sommato per raffica
        float targetMaxHealth = 100.0f;
        bool killed = false;
        bool graze = false;              // ultimo colpo preso di striscio (danno ridotto)
        float typeMult = 1.0f;           // effetto del tipo di danno sui colpi della raffica: <1 resistito (rosso), >1 debolezza (verde)
        int hits = 0;
        float age = 0.0f;
        float sinceHit = 0.0f;           // dall'ultimo colpo della raffica (spunta di conferma al centro del mirino)
    };

    // Colore di efficacia del colpo: verde (danno trascurabile) -> giallo -> rosso (colpo pesante).
    // Pieno rosso quando un colpo (o raffica) toglie kHitRedFraction della salute massima, o uccide.
    inline constexpr float kHitRedFraction = 0.25f;
    inline glm::vec3 HitEffectivenessColor(float damage, float targetMaxHealth, bool killed) {
        float k = killed ? 1.0f : damage / ((targetMaxHealth > 1.0f ? targetMaxHealth : 100.0f) * kHitRedFraction);
        k = k < 0.0f ? 0.0f : (k > 1.0f ? 1.0f : k);
        // verde (0.2,1,0.3) -> giallo (1,0.9,0.2) -> rosso (1,0.15,0.1)
        if (k < 0.5f) {
            const float t = k / 0.5f;
            return glm::vec3(0.2f + 0.8f * t, 1.0f - 0.1f * t, 0.3f - 0.1f * t);
        }
        const float t = (k - 0.5f) / 0.5f;
        return glm::vec3(1.0f, 0.9f - 0.75f * t, 0.2f - 0.1f * t);
    }

    // Manichino del campo da tiro (Testing Lobby): non muore, non attacca, mostra il danno ricevuto.
    // La salute torna piena qualche secondo dopo l'ultimo colpo.
    struct TrainingDummyComponent {
        std::string unitId;
        std::string displayName;
        float prevHealth = 0.0f;
        float lastDamage = 0.0f;       // danno dell'ultimo colpo (o raffica nello stesso frame)
        float totalDamage = 0.0f;      // danno dall'ultimo reset
        int hits = 0;
        float sinceHit = 999.0f;       // secondi dall'ultimo colpo
        bool lethal = false;           // la salute e' arrivata a zero (avrebbe ucciso)
        int lastLocation = -1;         // HitboxLocation dell'ultimo colpo a distanza (-1 = sconosciuta/mischia)
    };

    struct MuzzleComponent {
        glm::vec3 right{ 0.0f };
        glm::vec3 left{ 0.0f };
        bool hasRight = false;
        bool hasLeft = false;
    };

    // Sull'unita' che manovra una torretta: niente movimento, armi, dotazione e mischia finche' resta dentro
    struct TurretMountComponent {
        entt::entity turret = entt::null;
        float exitHold = 0.0f;   // giocatore: secondi di E tenuto per uscire
        float idle = 0.0f;       // bot: secondi senza bersagli
    };

    // Buff di fazione attivo sull'unita' (es. HUNGRY! dei vrepighs): moltiplicatori letti da movimento, armi e mischia
    struct FactionBuffComponent {
        float moveSpeedMult = 1.0f;     // velocita' di movimento
        float reloadSpeedMult = 1.0f;   // velocita' di ricarica (1.4 = ricarica il 40% piu' in fretta)
        float meleeSpeedMult = 1.0f;    // velocita' dei colpi in mischia
        float meleeDamageMult = 1.0f;   // danni in mischia inflitti
        // Ordini della Guardia ("Follow Orders")
        float fireRateMult = 1.0f;      // cadenza delle armi da fuoco (1.3 = +30%)
        float spreadMult = 1.0f;        // dispersione dei colpi (0.7 = -30%)
        float staminaRegenMult = 1.0f;  // recupero della stamina
        bool ignoreSlows = false;       // immune ai rallentamenti (peso, mira)
        float accuracyMult = 1.0f;      // capacita' di tiro (1.15 = +15%: rinculo, mira che si assesta, precisione)
        float stunImmuneTimer = 0.0f;   // >0: non puo' essere stordito
    };

    // Accovacciato (CTRL tenuto): piu' basso dietro le coperture, hitbox comprese, ma piu' lento.
    struct CrouchComponent {
        float amount = 0.0f;          // 0 in piedi, 1 accovacciato (transizione morbida)
        float baseRootY = 0.0f;       // altezza di riposo del blocco radice (Torso) dello scheletro
        std::string skeletonId;       // scheletro su cui e' stata presa baseRootY (cambio unita' = si riprende)
        float legAngle = 0.0f;        // apertura delle gambe a piena accovacciata (calcolata per lo scheletro)
    };

    struct VaultComponent {
        bool isVaulting = false;
        float vaultTimer = 0.0f;
        float vaultDuration = 0.35f;
        glm::vec3 startPos{ 0.0f };
        glm::vec3 peakPos{ 0.0f };
        glm::vec3 targetPos{ 0.0f };
        bool isClimbing = false;
    };
    // Bot e orda: attesa fra un tentativo di scavalcamento e l'altro (MovementSystem)
    struct AiVaultComponent { float timer = 0.0f; };
    struct FootstepComponent {
        SurfaceType currentSurface = SurfaceType::Concrete;
        float stepTimer = 0.0f;
        float stepInterval = 0.42f;
        bool isMoving = false;
        glm::vec3 lastPosition{ 0.0f }; // <--- TRACCIAMENTO POSIZIONE PRECEDENTE
    };

    struct ProjectileComponent {
        glm::vec3 velocity{ 0.0f };
        float damage = 25.0f;
        float lifetime = 4.0f;
        entt::entity owner = entt::null;
        glm::vec4 color{ 1.0f, 0.8f, 0.2f, 1.0f };
        bool isLaser = false;
    };

    struct RigidBodyComponent {
        glm::vec3 velocity = glm::vec3(0.0f);
        float mass = 1.0f;
        bool useGravity = true;
        bool isGrounded = false;
    };

    struct CorpseComponent {
        float timeSinceDeath = 0.0f;
        float maxLifetime = 10.0f;
        glm::vec3 angularVelocity = glm::vec3(0.0f);
        bool isSleeping = false;

        float muscleStiffness = 1.0f;
        std::string hitBlockName = "Torso";
        glm::vec3 hitImpactDir{ 0.0f };

        std::vector<glm::vec3> jointVelocities;
        std::vector<glm::vec3> targetJointRotations;

        glm::vec3 headDeadRot{ 0.0f };
        glm::vec3 armLDeadRot{ 0.0f };
        glm::vec3 armRDeadRot{ 0.0f };
        glm::vec3 legLDeadRot{ 0.0f };
        glm::vec3 legRDeadRot{ 0.0f };
    };

    struct TreeObstacleTag {};

    struct SkinnedPartSet;   // Renderer/SkinnedParts.h

    struct GrugnVisualTag {};

    // Materiale procedurale di un blocco della mappa (Renderer/SurfaceMaterials.h)
    struct SurfaceMaterialComponent { int id = 0; };
    // Detrito decorativo sparso dal caricatore della mappa: solo da vedere (niente collisioni ne' navmesh)
    struct MapDecorTag {};   // il grugn e' disegnato col modello skinnato (GrugnModel.h)

    struct SkinnedModelInstanceComponent {
        SunEngine::SkinnedModel* sourceModel = nullptr;
        const std::vector<glm::mat4>* boneMatrices = nullptr;
        glm::vec4 albedo = glm::vec4(0.65f, 0.50f, 0.35f, 1.0f);
        float roughness = 0.7f;
        float metallic = 0.0f;
        float emissive = 0.0f;
        std::vector<GarmentDraw> garments;   // vestiti e armature disegnati sopra il corpo, con le stesse ossa
        const SkinnedPartSet* extraParts = nullptr;   // parti con materiale proprio (denti e occhi dello grugn)
        glm::vec4 skinStyle{ 0.0f };         // pelle della razza: chiazze, verruche, definizione muscolare, vene
        // Parti accendibili da disegnare (SkinnedMesh::part): quelle di base del modello piu' quelle dei pezzi indossati
        std::vector<std::string> shownParts;
        bool ShowsPart(const std::string& part) const {
            if (part.empty()) return true;
            for (const auto& p : shownParts) if (p == part) return true;
            return false;
        }
        // Modello vuoto di default: non renderizzato finché non setti i puntatori
    };                               // ← aggiungi ; 

    // ===================== MODALITA' VS BOT (5 contro 5) =====================

    // Squadra di appartenenza. 0 = giocatore e alleati, 1 = avversari. Le unita' della stessa squadra non si
    // colpiscono (ne' a distanza ne' in mischia). Le unita' senza squadra (orda, manichini) restano colpibili da tutti.
    // Slancio di chi corre dritto (FeralCharge.h): 0..1, direzione lisciata, attesa fra una carica e l'altra
    struct MomentumComponent {
        float value = 0.0f;
        glm::vec2 dir{ 0.0f };
        float cooldown = 0.0f;
        float sinceGore = 99.0f;   // secondi dall'ultima carica a segno (posa della testata)
        float gallop = 0.0f;       // fase del galoppo (radianti)
    };

    struct TeamComponent {
        int team = 0;
    };

    inline bool SameTeam(const entt::registry& reg, entt::entity a, entt::entity b) {
        const auto* ta = reg.try_get<TeamComponent>(a);
        const auto* tb = reg.try_get<TeamComponent>(b);
        return ta && tb && ta->team == tb->team;
    }

    // --- Partita in rete (Sandbox/GameLayerNetMatch.cpp) ---
    // Entita' che esiste uguale per tutti i giocatori, con lo stesso numero (es. un vrepigh dell'ondata)
    struct NetEntityComponent { std::uint32_t netId = 0; };
    // Copia di un'entita' simulata da un altro computer (l'host per i nemici, il proprietario per i giocatori):
    // qui niente IA e niente danni inflitti; muore solo quando lo dice chi la simula (killConfirmed).
    struct NetGhostComponent { bool killConfirmed = false; };
    // Unita' di un altro giocatore: per l'orda e' un bersaglio come il giocatore locale
    struct NetRemotePlayerComponent { std::uint64_t owner = 0; };

    // Grilletto per le unita' non controllate dal giocatore: lo imposta l'IA, lo legge WeaponSystem al posto
    // del mouse e del tasto R.
    struct WeaponTriggerComponent {
        bool fire = false;
        bool reload = false;
        bool useEquipment = false;              // dotazione in mano: usa su se' stesso (click sinistro)
        bool giveEquipment = false;             // dotazione in mano: dalla a un compagno (click destro)
        entt::entity giveTarget = entt::null;   // compagno scelto dall'IA (null = il piu' vicino)
        bool holdEquipment = false;             // dotazione tenuta premuta (es. costruire la barricata: 3 s fermi)
    };

    // Ruolo di combattimento dell'IA ("ai_role" nel blueprint dell'unita')
    enum class BotRole {
        Ranged,      // tiratore: tiene le distanze, spara ai bersagli facili, si riposiziona se minacciato
        Versatile,   // valuta se puo' vincere il corpo a corpo, altrimenti combatte a distanza
        Melee        // carica sempre per arrivare alle mani, anche prendendo colpi
    };

    enum class BotIntent {
        Advance,     // nessun nemico noto: avanza verso la zona avversaria
        Engage,      // spara da fermo (o quasi) al bersaglio
        Reposition,  // si sposta in una posizione migliore (copertura o distanza giusta)
        Charge,      // corre verso il bersaglio per la mischia
        Melee        // a contatto: colpisce
    };

    // Bot di presidio (PVE-STORY): resta al suo posto; insegue un nemico al massimo per 'leash' metri, poi torna
    struct BotGuardPostComponent {
        glm::vec3 pos{ 0.0f };
        float leash = 16.0f;
    };

    struct BotBrainComponent {
        BotRole role = BotRole::Versatile;
        BotIntent intent = BotIntent::Advance;
        std::string displayName;               // nome mostrato sopra l'unita'
        int rosterIndex = -1;                  // alleati presi dal garage del giocatore (-1 = generato)

        // Percezione
        entt::entity target = entt::null;
        glm::vec3 lastKnownTargetPos{ 0.0f };
        bool targetVisible = false;
        float memoryTimer = 0.0f;              // secondi da cui non vede il bersaglio
        float thinkTimer = 0.0f;               // prossima decisione
        float healthLastThink = 0.0f;
        float recentDamage = 0.0f;             // danno ricevuto negli ultimi secondi (decade nel tempo)
        float threat = 0.0f;                   // ultima valutazione della minaccia

        // Movimento
        glm::vec3 moveGoal{ 0.0f };
        bool hasMoveGoal = false;
        std::vector<glm::vec3> path;
        float pathTimer = 0.0f;
        float moveSpeedFactor = 1.0f;
        bool isMoving = false;
        float stuckTimer = 0.0f;
        glm::vec3 lastPos{ 0.0f };
        float advanceSide = 0.0f;              // spostamento laterale preferito quando avanza (-1..1)
        bool searching = false;                // nessun nemico noto: perlustra i blocchi piu' probabili
        int searchCell = -1;                   // blocco della griglia di ricerca che sta andando a controllare
        float searchRepick = 0.0f;             // tra quanto riconsidera il blocco scelto
        float contactAge = 1e9f;               // secondi dall'ultimo contatto (visto, sentito, colpito)
        glm::vec3 lastContactPos{ 0.0f };      // dove
        float scanPhase = 0.0f;                // guardarsi attorno mentre cerca
        float noPathTimer = 0.0f;              // da quanto vuole muoversi ma non trova un percorso (messo all'angolo)
        float progressTimer = 0.0f;            // controllo dell'avanzamento reale (dopo la fisica): ogni 2 s
        glm::vec3 progressPos{ 0.0f };
        int stuckCount = 0;                    // incastri di fila: al secondo si cambia meta
        float stalemateTimer = 0.0f;           // da quanto ingaggia senza fare danni al bersaglio
        float stalemateTargetHp = -1.0f;
        entt::entity stalemateTarget = entt::null;

        // Fuoco e mischia
        float burstTimer = 0.0f;               // raffica in corso (armi automatiche)
        float pauseTimer = 0.0f;               // pausa fra raffiche / colpi
        bool triggerToggle = false;            // semi-automatiche: alterna premuto/rilasciato
        glm::vec2 aimError{ 0.0f };            // errore di mira corrente (gradi), dipende da accuracy_skill
        float aimErrorTimer = 0.0f;
        float meleeCooldown = 0.0f;
        float parryCooldown = 0.0f;
        bool isAiming = false;

        entt::entity weaponEntity = entt::null; // arma visibile in mano

        // Dotazione tattica (scatola di munizioni): slot in mano mentre rifornisce se' o un compagno (-1 = no)
        int resupplySlot = -1;
        float resupplyCheck = 0.0f;
        float healCheck = 0.0f;                 // prossima valutazione "curare o attaccare"

        // Granate: tempo prima della prossima e lancio in preparazione (granata gia' in mano)
        float grenadeCooldown = 4.0f;
        bool throwingGrenade = false;

        // Mine, barricate di scrap e muri con feritoia: posa in preparazione / costruzione in corso
        float deployCooldown = 6.0f;
        bool deploying = false;
        bool holdStill = false;                 // costruendo: resta fermo (altrimenti la canalizzazione riparte)
        float deployTimer = 0.0f;
        int deployUsesBefore = 0;
        // Dopo il comando "usa" (granata, mina) la dotazione resta in mano ancora un attimo: l'EquipmentSystem la
        // usa al frame successivo e, se l'IA tornasse subito all'arma, non troverebbe piu' niente in mano
        float equipReleaseTimer = 0.0f;
        int equipReleaseSlot = -1;
    };

}                                    // ← aggiungi chiusura namespace