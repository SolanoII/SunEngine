#pragma once

#include "Components.h"
#include "../Scene/Scene.h"
#include "../AssetManager/BlueprintManager.h"
#include "../Core/Logger/Log.h"
#include "../Core/Random.h"
#include "VfxEvents.h"
#include <algorithm>
#include <cstdlib>
#include <cmath>
#include <glm/glm.hpp>

namespace SunEngine {

    class DamageResolver {
    public:
        // Tempo per uccidere: tutto il danno alla salute delle unita' e' diviso per questo valore (1,2 = +20% di colpi
        // per abbattere un bersaglio, per ogni arma, mischia ed esplosione). Non tocca le strutture ne' l'armatura.
        static constexpr float kTimeToKillScale = 1.2f;
        // split = tipi di danno del colpo (DamageTypes.h): la parte di ogni tipo e' ridotta dalla difesa del pezzo di
        // armatura colpito per quel tipo (se il pezzo copre e regge). nullptr = colpo senza tipo (nessuna difesa).
        inline static void ResolveHit(float rawDamage, int weaponAP, HitboxLocation location, UnitStatsComponent& stats, HealthComponent& health,
                                      const DamageSplit* split = nullptr) {
            ArmorPiece* armor = stats.armorSet.GetPiece(location);
            float finalHpDamage = rawDamage;

            bool helmetHeld = false;
            float typeMult = 1.0f;   // effetto del tipo di danno (difese dell'armatura e della razza)   // elmetto che ha retto il colpo: niente moltiplicatore della testa
            if (armor && armor->currentDurability > 0.0f && armor->armorRating > 0) {
                if (Random::Chance(armor->coverage)) {
                    helmetHeld = armor->blocksHeadshotBonus;
                    int effectiveArmor = std::max(0, armor->armorRating - weaponAP);
                    float mitigation = 100.0f / (100.0f + static_cast<float>(effectiveArmor));
                    finalHpDamage = rawDamage * mitigation;
                    if (split) { const float k = split->Through(armor->resist); finalHpDamage *= k; typeMult *= k; }

                    armor->currentDurability -= rawDamage * 0.2f;
                    if (armor->currentDurability < 0.0f) {
                        armor->currentDurability = 0.0f;
                    }
                }
            }

            if (split) { const float k = split->Through(stats.raceResist); finalHpDamage *= k; typeMult *= k; }   // difese di razza: sempre, anche senza armatura
            stats.lastTypeMult = typeMult;

            float toughnessMitigation = 100.0f / (100.0f + stats.toughness);
            finalHpDamage *= toughnessMitigation;

            if (location == HitboxLocation::Head && !helmetHeld) {
                finalHpDamage *= 1.75f;
            }
            else if (location == HitboxLocation::LeftLeg || location == HitboxLocation::RightLeg ||
                location == HitboxLocation::LeftArm || location == HitboxLocation::RightArm) {
                finalHpDamage *= 0.8f;
            }

            finalHpDamage /= kTimeToKillScale;
            finalHpDamage *= stats.damageTakenMult;   // es. ordine "Take Cover"
            finalHpDamage *= stats.swarmDamageTakenMult;   // Istinto dello Sciame (piu' resistente senza nodo)
            finalHpDamage *= stats.runDamageTakenMult;   // Incursione Profonda: armature della corsa
            if (!health.invulnerable) health.currentHealth -= finalHpDamage;
            if (health.currentHealth < 0.0f) health.currentHealth = 0.0f;
        }

        inline static void InterruptUnit(MeleeStateComponent& melee) {
            melee.currentPhase = MeleePhase::Recovery;
            melee.stateTimer = 0.0f;
            melee.hasHyperArmor = false;
            melee.hasHitInThisAttack = true;
        }

        // ---------- Ritmo della mischia: carta-sasso-forbice fra i tre colpi ----------
        // Conta quando un colpo arriva su chi sta caricando (o vibrando) il suo:
        //   basso    batte  pesante  : il pesante (lento a partire) viene sbilanciato e barcolla
        //   pesante  batte  normale  : il normale non lo ferma (danno dimezzato, il pesante va avanti), e quando il
        //                              pesante arriva il normale viene travolto e barcolla
        //   normale  batte  basso    : il basso (veloce) viene travolto e barcolla; il basso sul normale fa meta' danno
        // Stesso tipo contro stesso tipo: chi carica viene interrotto. In piu' la parata (Q) ferma normali e bassi
        // (attaccante stordito) ma si rompe sotto un pesante (guardia rotta).
        // Nessuna direzione: si legge solo il TIPO del colpo (anello e colore sull'aggancio).
        // Perche' si possa leggere e rispondere, ogni tipo di colpo ha una carica minima visibile (con l'anello che
        // si stringe fino al momento del colpo) e un recupero minimo; un colpo a vuoto lascia scoperti di piu'.
        // Colpire chi sta recuperando fa piu' danno (punizione).
        static constexpr float kPunishDamage = 1.25f;      // colpo su chi e' in recupero
        static constexpr float kHeavyStagger = 0.55f;      // pesante interrotto: barcolla
        static constexpr float kRpsStagger = 0.75f;        // colpo battuto dal suo contrario: barcolla
        static constexpr float kAbsorbDamage = 0.5f;       // colpo assorbito da quello che lo batte

        enum class AttackKind { None, Normal, Heavy, Low };
        inline static AttackKind KindOf(const MeleeStateComponent& m) {
            if (m.currentAttack == MeleeAttackType::Parry || m.currentAttack == MeleeAttackType::None || m.currentAttack == MeleeAttackType::Guard) return AttackKind::None;
            if (m.currentAttack == MeleeAttackType::Light || m.currentAttackNode.find("low") != std::string::npos) return AttackKind::Low;
            if (m.currentAttack == MeleeAttackType::Heavy || m.currentAttackNode.find("heavy") != std::string::npos) return AttackKind::Heavy;
            return AttackKind::Normal;
        }
        inline static bool Beats(AttackKind a, AttackKind b) {
            return (a == AttackKind::Heavy && b == AttackKind::Normal) || (a == AttackKind::Normal && b == AttackKind::Low) ||
                   (a == AttackKind::Low && b == AttackKind::Heavy);
        }
        // Il colpo che batte quello indicato
        inline static AttackKind CounterOf(AttackKind k) {
            return k == AttackKind::Heavy ? AttackKind::Low : (k == AttackKind::Normal ? AttackKind::Heavy : (k == AttackKind::Low ? AttackKind::Normal : AttackKind::None));
        }
        static constexpr float kGuardBreakStun = 1.0f;     // parata rotta da un pesante
        static constexpr float kWhiffNormal = 0.2f, kWhiffHeavy = 0.3f;

        // ---------- Tempi alla For Honor ----------
        // In fotogrammi a 30 al secondo (la base dei dati di For Honor: 1 fotogramma = 33 ms). Partenza (fino al colpo),
        // fotogrammi attivi, recupero. I colpi concatenati partono un po' prima. Ogni arma ha i suoi ("melee_frames" nel
        // json, o "frames" su un singolo colpo); questi sono quelli di un'arma media, usati se l'arma non li dice.
        // L'abilita' in mischia scala la velocita' di tutto il gesto: 0 = -20%, 100 = +20% (MeleeSpeed).
        //               partenza   (concatenato)   attivi   recupero
        //   veloce  (basso)   12 = 400 ms   12 = 400 ms     3 = 100 ms   21 = 700 ms
        //   medio   (normale) 18 = 600 ms   15 = 500 ms     4 = 133 ms   21 = 700 ms
        //   pesante           27 = 900 ms   24 = 800 ms     5 = 166 ms   30 = 1000 ms
        // Il colpo dopo nella combinazione si innesta solo nel recupero, da 9 fotogrammi (300 ms) in poi; finita una
        // sequenza c'e' una pausa neutra di 6 fotogrammi (200 ms) prima di un colpo nuovo. A vuoto il recupero si allunga.
        static constexpr float kFrame = 1.0f / 30.0f;
        struct FrameData { int startup, startupChained, active, recovery; };
        static constexpr FrameData kFastFrames   { 12, 12, 3, 21 };
        static constexpr FrameData kMediumFrames { 18, 15, 4, 21 };
        static constexpr FrameData kHeavyFrames  { 27, 24, 5, 30 };
        static constexpr float kChainBranch = 9 * kFrame;    // dal recupero: da qui parte il colpo concatenato
        static constexpr float kNeutralDelay = 6 * kFrame;   // dopo il recupero: pausa prima di un colpo nuovo

        // Tipo di colpo di un nodo del moveset (dal nome): low = basso, heavy = pesante, il resto normale
        inline static MeleeAttackType TypeOfNode(const std::string& node) {
            if (node.find("low") != std::string::npos) return MeleeAttackType::Light;
            if (node.find("heavy") != std::string::npos) return MeleeAttackType::Heavy;
            return MeleeAttackType::Normal;
        }
        // Si puo' cominciare un colpo nuovo (fermi e fuori dalla pausa neutra)? La parata non aspetta.
        inline static bool CanStartAttack(const MeleeStateComponent& m) {
            return m.currentPhase == MeleePhase::None && m.attackDelay <= 0.0f;
        }
        // ---------- Velocita' del gesto e impaccio ----------
        static constexpr float kEngageRange = 2.5f;      // nemico entro questa distanza: si e' ingaggiati in mischia
        static constexpr float kEncumberedMult = 0.5f;   // arma da fuoco a due mani in mischia: velocita' e danno dimezzati
        // Abilita' in mischia (0..100, col morale) -> velocita' del gesto da 0,8 a 1,2
        inline static float SkillSpeed(const UnitStatsComponent& s) {
            return 0.8f + 0.4f * std::clamp(s.meleeSkill * s.moraleCombatMult / 100.0f, 0.0f, 1.0f);
        }
        // Ingaggiato in mischia con in mano un'arma da fuoco a due mani che non e' adatta al corpo a corpo ("cqc")
        inline static bool IsEncumbered(entt::registry& reg, entt::entity e) {
            const auto* eng = reg.try_get<MeleeEngagedComponent>(e);
            if (!eng || !eng->engaged) return false;
            const auto* inv = reg.try_get<InventoryComponent>(e);
            if (!inv) return false;
            const auto* bp = BlueprintManager::Get().GetWeapon(inv->GetActiveWeaponId());
            return bp && !bp->is_melee && !bp->is_equipment && bp->hand_type == HandType::TwoHanded && !bp->cqc;
        }
        // Velocita' del gesto in mischia: abilita', buff di fazione (HUNGRY!), impaccio
        inline static float MeleeSpeed(entt::registry& reg, entt::entity e) {
            float m = 1.0f;
            if (const auto* s = reg.try_get<UnitStatsComponent>(e)) m *= SkillSpeed(*s);
            if (const auto* b = reg.try_get<FactionBuffComponent>(e)) m *= b->meleeSpeedMult;
            if (IsEncumbered(reg, e)) m *= kEncumberedMult;
            return m;
        }

        // Punto della fase attiva in cui l'arma tocca il bersaglio (0 = inizio, 1 = fine): li' si applica il colpo
        static constexpr float kMeleeContactPoint = 0.45f;

        inline static bool IsComboFollowUp(const std::string& node) {
            return node.find("_2") != std::string::npos || node.find("_3") != std::string::npos;
        }
        // Tempi di un colpo (in secondi, a velocita' 1): quelli dell'arma (melee_frames / frames del nodo)
        inline static MeleeTiming EffectiveTiming(const MeleeNode& node, MeleeAttackType type, const std::string& nodeKey) {
            if (node.framesSet) return node.timings;
            const bool follow = IsComboFollowUp(nodeKey);
            const FrameData& fd = (type == MeleeAttackType::Heavy || nodeKey.find("heavy") != std::string::npos) ? kHeavyFrames
                : ((type == MeleeAttackType::Light || nodeKey.find("low") != std::string::npos) ? kFastFrames : kMediumFrames);
            MeleeTiming t;
            t.windup = (follow ? fd.startupChained : fd.startup) * kFrame;
            t.active = fd.active * kFrame;
            t.recovery = fd.recovery * kFrame;
            return t;
        }

        // ---------- Parata (Q) ----------
        // Finestra in cui la parata ferma un colpo: windup + fase attiva (0 .. 0.28 s dall'inizio).
        static constexpr float kParryWindowEnd = 0.28f;
        // Fine della parata: riuscita si torna in guardia presto (per punire), a vuoto si resta scoperti
        inline static float ParryEnd(const MeleeStateComponent& m) { return m.parrySucceeded ? 0.40f : 0.62f; }

        inline static bool IsParryActive(const MeleeStateComponent& m) {
            return m.currentAttack == MeleeAttackType::Parry
                && m.currentPhase != MeleePhase::None && m.currentPhase != MeleePhase::Stunned
                && m.stateTimer <= kParryWindowEnd;
        }

        // Arma da mischia in uso: quella impugnata se ha un moveset, altrimenti quella dell'inventario,
        // altrimenti la spada a catena (giocatore) o la cleaver (nemici). La stessa regola vale per l'input
        // del giocatore, per il sistema di mischia e per il calcolo del danno.
        inline static const WeaponBlueprint* ResolveMeleeWeapon(entt::registry& reg, entt::entity e) {
            auto& bpm = BlueprintManager::Get();
            if (const auto* wid = reg.try_get<WeaponBlueprintId>(e)) {
                const auto* bp = bpm.GetWeapon(wid->id);
                if (bp && bp->hasMoveset) return bp;
            }
            if (const auto* inv = reg.try_get<InventoryComponent>(e)) {
                if (!inv->meleeWeaponId.empty() && inv->meleeWeaponId != "none") {
                    const auto* bp = bpm.GetWeapon(inv->meleeWeaponId);
                    if (bp && bp->hasMoveset) return bp;
                }
            }
            // Unita' senza armi da mischia (es. raider): la sua arma di riserva
            if (const auto* uid = reg.try_get<UnitBlueprintId>(e)) {
                if (const auto* ubp = bpm.GetUnit(uid->id); ubp && !ubp->melee_fallback.empty()) {
                    const auto* fb = bpm.GetWeapon(ubp->melee_fallback);
                    if (fb && fb->hasMoveset) return fb;
                }
            }
            const auto* fallback = bpm.GetWeapon(reg.all_of<PlayerTag>(e) ? "standard_toothsword_1h" : "vrepigh_cleaver_1h");
            if (fallback && fallback->hasMoveset) return fallback;
            return bpm.GetWeapon("vrepigh_cleaver_1h");
        }

        // La parata del difensore puo' fermare anche i colpi a distanza? Si' con uno scudo, con un'abilita'
        // (parryBlocksRanged) o con un'arma da mischia che lo dichiara ("parry_blocks_ranged": true).
        inline static bool CanParryRanged(entt::registry& reg, entt::entity defender) {
            const auto* melee = reg.try_get<MeleeStateComponent>(defender);
            if (!melee) return false;
            if (melee->isShieldEquipped || melee->parryBlocksRanged) return true;
            const auto* bp = ResolveMeleeWeapon(reg, defender);
            return bp && bp->parry_blocks_ranged;
        }

        // Colpo a distanza contro un'unita' in parata: bloccato se la parata e' nella finestra attiva, se puo'
        // fermare i colpi a distanza e se il colpo arriva da davanti (entro ~80 gradi dalla direzione di mira).
        // Ritorna true se il colpo e' stato parato (niente danno).
        inline static bool TryParryRanged(Scene& scene, entt::entity defender, const glm::vec3& shotDir) {
            auto& reg = scene.GetRegistry();
            auto* melee = reg.try_get<MeleeStateComponent>(defender);
            const auto* trans = reg.try_get<TransformComponent>(defender);
            if (!melee || !trans || !IsParryActive(*melee) || !CanParryRanged(reg, defender)) return false;
            const float yaw = glm::radians(trans->AimYaw);
            const glm::vec3 fwd(-std::sin(yaw), 0.0f, -std::cos(yaw));   // come glm::rotate(AimYaw) * (0,0,-1)
            glm::vec3 incoming(-shotDir.x, 0.0f, -shotDir.z);              // verso il tiratore
            if (glm::length(incoming) < 1e-4f) return false;
            if (glm::dot(fwd, glm::normalize(incoming)) < 0.17f) return false;
            melee->parrySuccessTimer = 0.25f;
            SUN_CORE_INFO("PARATA A DISTANZA: colpo deviato");
            return true;
        }

        // L'attaccante e' alle spalle del difensore? (dietro al busto: fuori dai 240 gradi davanti, cioe' nel
        // cono di 120 gradi alle spalle)
        inline static bool IsBehind(entt::registry& reg, entt::entity attacker, entt::entity defender) {
            const auto* ta = reg.try_get<TransformComponent>(attacker);
            const auto* td = reg.try_get<TransformComponent>(defender);
            if (!ta || !td) return false;
            const float yaw = glm::radians(td->Rotation.y);   // orientamento del corpo
            const glm::vec3 fwd(-std::sin(yaw), 0.0f, -std::cos(yaw));
            glm::vec3 toAttacker = ta->Position - td->Position; toAttacker.y = 0.0f;
            if (glm::length(toAttacker) < 1e-4f) return false;
            return glm::dot(fwd, glm::normalize(toAttacker)) < -0.5f;
        }

        enum class MeleeClashResult { Parried, Countered, Hit };

        // Risolve un colpo in mischia gia' andato a segno sulla zona 'location'. Il difensore puo' non avere
        // stato di mischia (manichini del campo da tiro, unita' senza arma bianca): in quel caso niente
        // parata ne' contrattacco, solo danno.
        inline static MeleeClashResult ResolveMeleeClash(Scene& scene, entt::entity attacker, entt::entity defender, HitboxLocation location) {
            auto& reg = scene.GetRegistry();
            auto& attackerStats = reg.get<UnitStatsComponent>(attacker);
            auto& attackerMelee = reg.get<MeleeStateComponent>(attacker);

            auto& defenderStats = reg.get<UnitStatsComponent>(defender);
            auto& defenderHealth = reg.get<HealthComponent>(defender);
            auto* defenderMelee = reg.try_get<MeleeStateComponent>(defender);

            const auto* defTrans = reg.try_get<TransformComponent>(defender);
            const glm::vec3 fxPos = defTrans ? defTrans->Position + glm::vec3(0.0f, 1.1f, 0.0f) : glm::vec3(0.0f);
            bool guardBroken = false;

            // PESANTE CONTRO PARATA: la parata non regge, guardia rotta (stordito) e il colpo passa
            if (defenderMelee && IsParryActive(*defenderMelee) && attackerMelee.currentAttack == MeleeAttackType::Heavy) {
                defenderMelee->currentPhase = MeleePhase::Stunned;
                defenderMelee->currentAttack = MeleeAttackType::None;
                defenderMelee->currentAttackNode = "";
                defenderMelee->stunTimer = kGuardBreakStun;
                defenderMelee->parrySucceeded = false;
                defenderStats.stamina = std::max(0.0f, defenderStats.stamina - attackerStats.strength * attackerStats.moraleCombatMult * 0.6f);
                guardBroken = true;
                { VfxEvent e; e.kind = VfxKind::GuardBreak; e.pos = fxPos; EmitVfx(e); }
                EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "GUARDIA ROTTA!", glm::vec4(1.0f, 0.35f, 0.2f, 1.0f));
                SUN_CORE_INFO("GUARDIA ROTTA dal colpo pesante!");
            }
            // PARATA PERFETTA CON Q (blocca i colpi normali e bassi)
            else if (defenderMelee && IsParryActive(*defenderMelee)) {
                defenderMelee->parrySucceeded = true;
                { VfxEvent e; e.kind = VfxKind::Parry; e.pos = fxPos; EmitVfx(e); }
                EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "PARATA!", glm::vec4(1.0f, 0.9f, 0.5f, 1.0f));
                float staminaDamage = attackerStats.strength * attackerStats.moraleCombatMult * 0.45f;
                defenderStats.stamina = std::max(0.0f, defenderStats.stamina - staminaDamage);
                defenderMelee->parrySuccessTimer = 0.25f;

                float baseStunDuration = 2.2f;
                float stunDuration = baseStunDuration * (100.0f / (100.0f + attackerStats.toughness));
                // Immune agli stordimenti (ordine "Take Cover"): il colpo e' parato ma l'attaccante non resta stordito
                if (const auto* buff = reg.try_get<FactionBuffComponent>(attacker); buff && buff->stunImmuneTimer > 0.0f) {
                    attackerMelee.hasHitInThisAttack = true;
                    return MeleeClashResult::Parried;
                }

                attackerMelee.currentPhase = MeleePhase::Stunned;
                attackerMelee.stunTimer = stunDuration;
                attackerMelee.hasHyperArmor = false;
                attackerMelee.hasHitInThisAttack = true;

                SUN_CORE_INFO("PERFECT PARRY! Attaccante Stordito per {0}s", stunDuration);
                return MeleeClashResult::Parried;
            }

            // EVASIONE (es. grugn): il colpo va a vuoto, uno solo per fendente
            if (const auto* ev = reg.try_get<EvasionComponent>(defender); ev && ev->chance > 0.0f && Random::Chance(ev->chance)) {
                attackerMelee.hasHitInThisAttack = true;
                SUN_CORE_INFO("Colpo schivato!");
                return MeleeClashResult::Countered;
            }

            // Stato del difensore al momento del colpo
            MeleeAttackType defType = defenderMelee ? defenderMelee->currentAttack : MeleeAttackType::None;
            const MeleePhase defPhase = defenderMelee ? defenderMelee->currentPhase : MeleePhase::None;
            (void)guardBroken;

            // CALCOLO DANNO REALE (Strength + BaseDamage * Multiplier) con l'arma da mischia vera:
            // prima si usava l'arma impugnata, cioe' il fucile, col suo danno e senza moltiplicatore del nodo.
            const auto* weaponBP = ResolveMeleeWeapon(reg, attacker);

            float weaponBaseDamage = weaponBP ? weaponBP->base_damage : 20.0f;
            float nodeMult = 1.0f;

            if (weaponBP && weaponBP->hasMoveset && !attackerMelee.currentAttackNode.empty()) {
                auto it = weaponBP->moveset.nodes.find(attackerMelee.currentAttackNode);
                if (it != weaponBP->moveset.nodes.end()) {
                    nodeMult = it->second.damageMultiplier;
                }
            }

            float rawDamage = (attackerStats.strength * attackerStats.moraleCombatMult * 0.4f) + (weaponBaseDamage * nodeMult);
            if (IsEncumbered(reg, attacker)) rawDamage *= kEncumberedMult;   // colpi dati col fucile in mano: meta' danno
            if (const auto* buff = reg.try_get<FactionBuffComponent>(attacker)) rawDamage *= buff->meleeDamageMult;   // HUNGRY!
            int ap = weaponBP ? weaponBP->armor_penetration : 10;

            // Colpo alle spalle: armi con "backstab_multiplier" (es. coltello del pighcib x2)
            if (weaponBP && weaponBP->backstab_multiplier != 1.0f && IsBehind(reg, attacker, defender)) {
                rawDamage *= weaponBP->backstab_multiplier;
                SUN_CORE_INFO("COLPO ALLE SPALLE! Danno x{0}", weaponBP->backstab_multiplier);
            }

            // Carta-sasso-forbice: il colpo arriva su chi sta caricando o vibrando il suo
            const AttackKind atkKind = KindOf(attackerMelee);
            const AttackKind defKind = (defenderMelee && (defPhase == MeleePhase::Windup || defPhase == MeleePhase::Active)) ? KindOf(*defenderMelee) : AttackKind::None;
            const bool absorbed = defKind != AttackKind::None && Beats(defKind, atkKind);   // il suo colpo batte il mio: assorbito
            const bool overpowers = defKind != AttackKind::None && Beats(atkKind, defKind); // il mio batte il suo: barcolla
            if (absorbed) {
                rawDamage *= kAbsorbDamage;
                EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "ASSORBITO", glm::vec4(0.85f, 0.85f, 0.85f, 1.0f));
            }

            // Punizione: chi sta recuperando da un suo colpo prende piu' danno
            if (defenderMelee && defPhase == MeleePhase::Recovery && defType != MeleeAttackType::Parry) {
                rawDamage *= kPunishDamage;
                EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "PUNITO!", glm::vec4(1.0f, 0.6f, 0.2f, 1.0f));
            }

            ResolveHit(rawDamage, ap, location, defenderStats, defenderHealth, weaponBP ? &weaponBP->damage : nullptr);
            attackerMelee.hasHitInThisAttack = true;
            // Fermo sul colpo: un istante di pausa per entrambi (piu' lungo per i pesanti), si sente l'impatto
            const float stop = attackerMelee.currentAttack == MeleeAttackType::Heavy ? 0.12f : 0.06f;
            attackerMelee.hitStop = stop;
            if (defenderMelee && defPhase != MeleePhase::Stunned && !absorbed) defenderMelee->hitStop = stop;   // assorbito: il suo colpo va avanti

            // Interruzione: chi viene colpito mentre carica perde il colpo (il pesante resta anche barcollante).
            // Durante la fase attiva il colpo e' gia' partito: si scambiano i colpi.
            if (defenderMelee && overpowers) {
                defenderMelee->currentPhase = MeleePhase::Stunned;
                defenderMelee->stunTimer = kRpsStagger;
                defenderMelee->currentAttackNode = "";
                defenderMelee->currentAttack = MeleeAttackType::None;
                defenderMelee->lungeTimer = 0.0f;
                EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), defKind == AttackKind::Heavy ? "SBILANCIATO!" : "TRAVOLTO!", glm::vec4(1.0f, 0.75f, 0.25f, 1.0f));
                { VfxEvent e; e.kind = VfxKind::Interrupt; e.pos = fxPos; EmitVfx(e); }
                if (reg.all_of<HordeAgentComponent>(defender)) {
                    auto& horde = reg.get<HordeAgentComponent>(defender);
                    horde.state = HordeState::Cooldown;
                    horde.cooldownTimer = 2.5f;
                    horde.assignedSlotIndex = -1;
                }
            }
            else if (defenderMelee && !absorbed && defPhase == MeleePhase::Windup && defType != MeleeAttackType::Parry) {   // stesso tipo: interrotto
                if (defType == MeleeAttackType::Heavy) {
                    defenderMelee->currentPhase = MeleePhase::Stunned;
                    defenderMelee->stunTimer = kHeavyStagger;
                    defenderMelee->currentAttackNode = "";
                    defenderMelee->currentAttack = MeleeAttackType::None;
                    EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "INTERROTTO!", glm::vec4(0.55f, 0.85f, 1.0f, 1.0f));
                }
                else {
                    InterruptUnit(*defenderMelee);
                    EmitVfxText(fxPos + glm::vec3(0.0f, 0.7f, 0.0f), "INTERROTTO", glm::vec4(0.55f, 0.85f, 1.0f, 0.9f));
                }
                { VfxEvent e; e.kind = VfxKind::Interrupt; e.pos = fxPos; EmitVfx(e); }
                if (reg.all_of<HordeAgentComponent>(defender)) {
                    auto& horde = reg.get<HordeAgentComponent>(defender);
                    horde.state = HordeState::Cooldown;
                    horde.cooldownTimer = 2.5f;
                    horde.assignedSlotIndex = -1;
                }
            }
            return MeleeClashResult::Hit;
        }
    };

}