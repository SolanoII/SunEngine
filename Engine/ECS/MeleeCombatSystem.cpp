#include "MeleeCombatSystem.h"
#include "DamageResolver.h"
#include "CombatVFX.h"
#include "RaycastUtils.h"
#include "HitUtils.h"
#include <cmath>
#include <string>
#include <algorithm>

namespace SunEngine {

    void MeleeCombatSystem::UpdateEngagement(Scene& scene) {
        auto& reg = scene.GetRegistry();
        struct U { entt::entity e; glm::vec3 p; int team; bool horde; };
        std::vector<U> units;
        for (auto e : reg.view<TransformComponent, HealthComponent, MeleeStateComponent>(entt::exclude<CorpseComponent>)) {
            if (reg.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
            const auto* tc = reg.try_get<TeamComponent>(e);
            units.push_back({ e, reg.get<TransformComponent>(e).Position, tc ? tc->team : -1, reg.all_of<HordeAgentComponent>(e) });
        }
        const float r2 = DamageResolver::kEngageRange * DamageResolver::kEngageRange;
        for (const auto& a : units) {
            auto& eng = reg.get_or_emplace<MeleeEngagedComponent>(a.e);
            eng.engaged = false; eng.by = entt::null;
            float best = r2;
            for (const auto& b : units) {
                if (a.e == b.e) continue;
                const bool hostile = (a.team >= 0 && b.team >= 0) ? a.team != b.team : a.horde != b.horde;
                if (!hostile || std::abs(a.p.y - b.p.y) > 2.0f) continue;
                const float dx = a.p.x - b.p.x, dz = a.p.z - b.p.z, d2 = dx * dx + dz * dz;
                if (d2 < best) { best = d2; eng.engaged = true; eng.by = b.e; }
            }
        }
    }

    void MeleeCombatSystem::Update(Scene& scene, float deltaTime) {
        UpdateEngagement(scene);
        auto view = scene.GetRegistry().view<UnitStatsComponent, MeleeStateComponent, TransformComponent>();

        for (auto entity : view) {
            auto& stats = view.get<UnitStatsComponent>(entity);
            auto& melee = view.get<MeleeStateComponent>(entity);
            auto& trans = view.get<TransformComponent>(entity);

            if (melee.parrySuccessTimer > 0.0f) melee.parrySuccessTimer = std::max(0.0f, melee.parrySuccessTimer - deltaTime);
            // Fermo sul colpo: le fasi dell'attacco (e quindi le pose) restano ferme un istante
            if (melee.hitStop > 0.0f) { melee.hitStop = std::max(0.0f, melee.hitStop - deltaTime); continue; }

            // Scatto dell'attacco pesante: le unita' dell'IA si spostano qui, il giocatore in MovementSystem
            // (che controlla i muri)
            if (melee.lungeTimer > 0.0f && !scene.GetRegistry().all_of<PlayerTag>(entity)) {
                trans.Position += melee.lungeVelocity * std::min(deltaTime, melee.lungeTimer);
                melee.lungeTimer -= deltaTime;
            }
            if (melee.currentPhase == MeleePhase::Stunned) melee.lungeTimer = 0.0f;

            // Arma da mischia in uso (stessa regola dell'input e del calcolo del danno)
            const auto* weaponBP = DamageResolver::ResolveMeleeWeapon(scene.GetRegistry(), entity);

            if (melee.attackDelay > 0.0f) melee.attackDelay = std::max(0.0f, melee.attackDelay - deltaTime);
            // il colpo dopo chiesto durante la partenza o la fase attiva resta in attesa fino al recupero
            const bool holdBuffer = melee.currentPhase == MeleePhase::Windup || melee.currentPhase == MeleePhase::Active;
            if (melee.inputBufferTimer > 0.0f && !holdBuffer) {
                melee.inputBufferTimer -= deltaTime;
                if (melee.inputBufferTimer <= 0.0f) {
                    melee.bufferedInput = "";
                }
            }

            if (melee.currentPhase == MeleePhase::None && !stats.sprinting) {   // correndo il fiato non torna
                const auto* regenBuff = scene.GetRegistry().try_get<FactionBuffComponent>(entity);   // es. "Fix Bayonets!"
                stats.stamina = std::min(stats.maxStamina, stats.stamina + stats.staminaRegen * (regenBuff ? regenBuff->staminaRegenMult : 1.0f) * deltaTime);
            }

            if (melee.currentPhase == MeleePhase::Stunned) {
                melee.stunTimer -= deltaTime;
                if (melee.stunTimer <= 0.0f) {
                    melee.stunTimer = 0.0f;
                    melee.currentPhase = MeleePhase::None;
                    melee.currentAttackNode = "";
                    melee.currentAttack = MeleeAttackType::None;
                }
                continue;
            }

            if (melee.currentAttack == MeleeAttackType::Parry) {
                melee.stateTimer += deltaTime;
                if (melee.currentPhase == MeleePhase::Windup && melee.stateTimer >= 0.08f) {
                    melee.currentPhase = MeleePhase::Active;
                }
                else if (melee.currentPhase == MeleePhase::Active && melee.stateTimer >= 0.28f) {
                    melee.currentPhase = MeleePhase::Recovery;
                }
                else if (melee.currentPhase == MeleePhase::Recovery && melee.stateTimer >= DamageResolver::ParryEnd(melee)) {
                    melee.currentPhase = MeleePhase::None;
                    melee.currentAttack = MeleeAttackType::None;
                    melee.stateTimer = 0.0f;
                    melee.parrySucceeded = false;
                }
                continue;
            }

            if (weaponBP && weaponBP->hasMoveset && !melee.currentAttackNode.empty()) {
                auto it = weaponBP->moveset.nodes.find(melee.currentAttackNode);
                if (it != weaponBP->moveset.nodes.end()) {
                    const auto& node = it->second;
                    // Tempi con i minimi del tipo di colpo (cariche leggibili, recuperi punibili)
                    const MeleeTiming tm = DamageResolver::EffectiveTiming(node, melee.currentAttack, melee.currentAttackNode);
                    // Velocita' del gesto: abilita' in mischia (0,8..1,2), buff di fazione (HUNGRY!), impaccio col fucile
                    melee.stateTimer += deltaTime * DamageResolver::MeleeSpeed(scene.GetRegistry(), entity);

                    // Combinazione: il colpo dopo si innesta solo nel recupero, passati kChainBranch (niente colpi a raffica)
                    if (melee.currentPhase == MeleePhase::Recovery && melee.stateTimer >= DamageResolver::kChainBranch) {
                        if (!melee.bufferedInput.empty() && node.transitions.find(melee.bufferedInput) != node.transitions.end()) {
                            std::string nextNodeKey = node.transitions.at(melee.bufferedInput);

                            auto nextIt = weaponBP->moveset.nodes.find(nextNodeKey);
                            if (nextIt != weaponBP->moveset.nodes.end()) {
                                const auto& nextNode = nextIt->second;
                                if (stats.stamina >= nextNode.staminaCost) {
                                    stats.stamina -= nextNode.staminaCost;
                                    melee.currentAttackNode = nextNodeKey;
                                    melee.currentAttack = DamageResolver::TypeOfNode(nextNodeKey);
                                    melee.currentPhase = MeleePhase::Windup;
                                    melee.stateTimer = 0.0f;
                                    melee.bufferedInput = "";
                                    melee.hasHitInThisAttack = false;
                                    melee.whiffPenalty = 0.0f;
                                    continue;
                                }
                            }
                        }
                    }

                    if (melee.currentPhase == MeleePhase::Windup && melee.stateTimer >= tm.windup) {
                        melee.currentPhase = MeleePhase::Active;
                        melee.stateTimer = 0.0f;
                        // Affondo dell'attacco pesante (es. lancia): scatto in avanti durante la fase attiva
                        if (weaponBP->heavy_lunge_distance > 0.0f && melee.currentAttackNode.find("heavy") != std::string::npos) {
                            const float dur = std::max(0.08f, tm.active);
                            const float yaw = glm::radians(trans.AimYaw);
                            melee.lungeVelocity = glm::vec3(-std::sin(yaw), 0.0f, -std::cos(yaw)) * (weaponBP->heavy_lunge_distance / dur);
                            melee.lungeTimer = dur;
                        }
                        CombatVFX::SpawnSlashTrail(scene, entity, trans, melee, &node);
                    }
                    else if (melee.currentPhase == MeleePhase::Active && melee.stateTimer >= tm.active) {
                        // fotogramma lungo: la fase attiva e' finita senza passare dal punto di contatto, il colpo vale lo stesso
                        if (!melee.hasHitInThisAttack) CheckMeleeHits(scene, entity, stats, melee, trans);
                        melee.currentPhase = MeleePhase::Recovery;
                        melee.stateTimer = 0.0f;
                        // A vuoto: si resta scoperti piu' a lungo
                        const bool heavy = melee.currentAttack == MeleeAttackType::Heavy || melee.currentAttackNode.find("heavy") != std::string::npos;
                        melee.whiffPenalty = melee.hasHitInThisAttack ? 0.0f : (heavy ? DamageResolver::kWhiffHeavy : DamageResolver::kWhiffNormal);
                    }
                    else if (melee.currentPhase == MeleePhase::Recovery && melee.stateTimer >= tm.recovery + melee.whiffPenalty) {
                        melee.attackDelay = DamageResolver::kNeutralDelay;
                        melee.currentPhase = MeleePhase::None;
                        melee.currentAttackNode = "";
                        melee.stateTimer = 0.0f;
                        melee.hasHitInThisAttack = false;
                        melee.whiffPenalty = 0.0f;
                    }

                    // Il colpo va a segno quando l'arma ci arriva: a meta' circa della fase attiva (nell'animazione il
                    // braccio parte caricato e passa sul bersaglio a meta' corsa). Prima colpiva al primo istante della
                    // fase attiva, con il braccio ancora indietro: il danno arrivava prima del gesto.
                    if (melee.currentPhase == MeleePhase::Active && !melee.hasHitInThisAttack &&
                        melee.stateTimer >= tm.active * DamageResolver::kMeleeContactPoint) {
                        CheckMeleeHits(scene, entity, stats, melee, trans);
                    }
                }
                else {
                    // Nodo inesistente nel moveset (es. arma cambiata a meta' colpo): annulla l'attacco invece di
                    // restare bloccati in Windup (che impedirebbe anche la parata, possibile solo da fermi).
                    melee.currentPhase = MeleePhase::None;
                    melee.currentAttackNode = "";
                    melee.currentAttack = MeleeAttackType::None;
                    melee.stateTimer = 0.0f;
                }
            }
        }
    }

    // Colpo in mischia: un ventaglio di raggi che parte dalle spalle dell'attaccante e va DOVE GUARDA (direzione
    // e inclinazione della mira: guardando in basso si colpisce ai propri piedi, guardando in alto chi sta sopra),
    // +-50 gradi in orizzontale e qualche inclinazione attorno alla mira, lungo quanto la portata dell'arma, contro
    // i BLOCCHI dello scheletro dei bersagli (le stesse hitbox delle armi a distanza, con la zona colpita).
    // Prima i raggi erano orizzontali ad altezze fisse dell'attaccante: un'unita' alta colpiva sopra la testa di
    // quelle basse (Sciamanti, Pighcib) e nessuno poteva colpire a terra.
    void MeleeCombatSystem::CheckMeleeHits(Scene& scene, entt::entity attacker, UnitStatsComponent& atkStats, MeleeStateComponent& atkMelee, TransformComponent& atkTrans) {
        if (atkMelee.hasHitInThisAttack) return;
        auto& reg = scene.GetRegistry();
        // Copia di un'unita' simulata altrove (partita in rete): il gesto si vede, il colpo lo decide chi la simula
        if (reg.all_of<NetGhostComponent>(attacker)) { atkMelee.hasHitInThisAttack = true; return; }

        const auto* weaponBP = DamageResolver::ResolveMeleeWeapon(reg, attacker);
        const float reach = (weaponBP && weaponBP->melee_reach > 0.3f) ? weaponBP->melee_reach : 1.85f;

        const float yaw = glm::radians(atkTrans.AimYaw);
        const glm::vec3 fwd(-std::sin(yaw), 0.0f, -std::cos(yaw));   // = glm::rotate(AimYaw) * (0,0,-1)
        const glm::vec3 up(0.0f, 1.0f, 0.0f);
        const glm::vec3 side = glm::cross(up, fwd);

        // Piedi e altezza dell'attaccante dal collider (che avvolge lo scheletro: Position non e' ai piedi,
        // per il footman le gambe scendono 35 cm sotto l'origine).
        float footY = atkTrans.Position.y, height = 1.8f;
        if (const auto* col = reg.try_get<ColliderComponent>(attacker)) {
            height = std::max(0.8f, col->halfExtents.y * 2.0f * atkTrans.Scale.y);
            footY = atkTrans.Position.y + (col->localCenterOffset.y - col->halfExtents.y) * atkTrans.Scale.y;
        }
        // Inclinazione: quella della mira, spostata dal tipo di attacco (il basso va giu', il pesante cala dall'alto);
        // attorno a quella si provano altre inclinazioni, la prima che tocca vince (preferita quella centrale).
        std::string nodeKey = atkMelee.currentAttackNode;
        std::transform(nodeKey.begin(), nodeKey.end(), nodeKey.begin(), ::tolower);
        float typeOffset = 0.0f;
        if (nodeKey.find("low") != std::string::npos || atkMelee.currentAttack == MeleeAttackType::Light) typeOffset = -16.0f;
        else if (nodeKey.find("heavy") != std::string::npos || atkMelee.currentAttack == MeleeAttackType::Heavy) typeOffset = 6.0f;
        const float basePitch = std::clamp(atkTrans.AimPitch + typeOffset, -80.0f, 60.0f);
        const float pitches[4] = { basePitch, basePitch - 14.0f, basePitch + 14.0f, basePitch - 30.0f };
        const glm::vec3 origin(atkTrans.Position.x, footY + 0.72f * height, atkTrans.Position.z);   // spalle
        constexpr int kRays = 9;
        constexpr float kHalfFan = 50.0f;

        struct Best { entt::entity e = entt::null; float score = 1e9f; glm::vec3 point{ 0.0f }; HitboxLocation loc = HitboxLocation::Torso; };
        Best best;

        auto targetView = reg.view<TransformComponent, HealthComponent, UnitStatsComponent>(entt::exclude<CorpseComponent>);
        for (auto defender : targetView) {
            if (defender == attacker) continue;
            if (SameTeam(reg, attacker, defender)) continue;   // niente colpi agli alleati
            const auto& defTrans = targetView.get<TransformComponent>(defender);
            const auto& defHealth = targetView.get<HealthComponent>(defender);
            if (defHealth.currentHealth <= 0.0f) continue;

            glm::vec3 flat = defTrans.Position - atkTrans.Position; flat.y = 0.0f;
            if (glm::length(flat) > reach + 2.5f) continue;   // scarto veloce

            if (const auto* skel = reg.try_get<SkeletonComponent>(defender); skel && !skel->data.blocks.empty()) {
                const auto mats = skel->data.ComputeWorldTransforms(defTrans.Position, defTrans.Rotation, skel->scale);
                for (int hi = 0; hi < 4; ++hi) {
                    const float pr = glm::radians(std::clamp(pitches[hi], -85.0f, 70.0f));
                    // la portata conta in orizzontale: verso il basso il raggio si allunga quanto serve ad arrivare a terra
                    const float len = std::min(reach / std::max(0.45f, std::cos(pr)), reach + 0.72f * height + 0.2f);
                    float bestT = len; int bestBlock = -1; glm::vec3 bestDir = fwd;
                    for (int r = 0; r < kRays; ++r) {
                        const float a = glm::radians(-kHalfFan + 2.0f * kHalfFan * r / (kRays - 1));
                        const glm::vec3 flatDir = fwd * std::cos(a) + side * std::sin(a);
                        const glm::vec3 dir = flatDir * std::cos(pr) + up * std::sin(pr);
                        for (size_t b = 0; b < mats.size() && b < skel->data.blocks.size(); ++b) {
                            float t;
                            if (IntersectSkeletonBlock(mats[b], origin, dir, bestT, t) && t < bestT) {
                                bestT = t; bestBlock = static_cast<int>(b); bestDir = dir;
                            }
                        }
                    }
                    if (bestBlock >= 0) {
                        const float score = hi * 100.0f + bestT;   // preferisce l'altezza principale del colpo
                        if (score < best.score) {
                            best.e = defender; best.score = score;
                            best.point = origin + bestDir * bestT;
                            best.loc = LocationFromBlockName(skel->data.blocks[bestBlock].name);
                        }
                        break;
                    }
                }
                continue;
            }

            // Senza scheletro: distanza dal bordo del collider + cono davanti all'attaccante
            float radius = 0.35f;
            if (const auto* col = reg.try_get<ColliderComponent>(defender)) {
                radius = std::max(col->halfExtents.x * defTrans.Scale.x, col->halfExtents.z * defTrans.Scale.z);
            }
            const float dist = glm::length(flat);
            if (dist - radius > reach || dist < 1e-4f) continue;
            if (glm::dot(fwd, flat / dist) < 0.40f) continue;
            const float score = 150.0f + dist;
            if (score < best.score) {
                best.e = defender; best.score = score;
                best.point = glm::vec3(defTrans.Position.x, footY + 0.6f * height, defTrans.Position.z);
                best.loc = HitboxLocation::Torso;
            }
        }

        if (best.e == entt::null) return;

        // LOS: un muro fra attaccante e punto colpito blocca il colpo
        const glm::vec3 atkChest(atkTrans.Position.x, footY + 0.6f * height, atkTrans.Position.z);
        if (!HasLineOfSight(scene, atkChest, best.point, attacker)) return;

        const float healthBefore = reg.get<HealthComponent>(best.e).currentHealth;
        const auto result = DamageResolver::ResolveMeleeClash(scene, attacker, best.e, best.loc);
        if (result == DamageResolver::MeleeClashResult::Hit) {
            EmitHitFeedback(scene, attacker, best.e, best.point, best.loc, healthBefore);
            // Effetto del colpo: sangue, lampo e (spada a catena / shredder) scintille dei denti
            VfxEvent e; e.kind = VfxKind::MeleeHit; e.pos = best.point; e.dir = best.point - atkChest; e.dir.y = 0.0f;
            e.variant = atkMelee.currentAttack == MeleeAttackType::Light ? 0 : (atkMelee.currentAttack == MeleeAttackType::Heavy ? 2 : 1);
            e.flag = weaponBP && weaponBP->id.find("toothsword") != std::string::npos;
            if (const auto* vt = reg.try_get<TransformComponent>(best.e)) {   // piedi del colpito: sangue a terra
                float vy = vt->Position.y;
                if (const auto* vc = reg.try_get<ColliderComponent>(best.e)) vy += (vc->localCenterOffset.y - vc->halfExtents.y) * vt->Scale.y;
                e.pos2 = glm::vec3(vt->Position.x, vy, vt->Position.z);
            }
            EmitVfx(e);
            // Sensazione: tonfo, scossone e fermo-immagine (GameFeel)
            FeelEvent fe; fe.kind = FeelKind::MeleeHit; fe.pos = best.point; fe.dir = e.dir; fe.variant = e.variant; fe.flag = e.flag;
            fe.source = static_cast<std::uint32_t>(attacker); fe.target = static_cast<std::uint32_t>(best.e);
            fe.killed = healthBefore > 0.0f && reg.get<HealthComponent>(best.e).currentHealth <= 0.0f;
            if (const auto* ts = reg.try_get<UnitStatsComponent>(best.e)) fe.armored = ts->armorSet.GetAverageRating() >= 40;
            EmitFeel(fe);
        }
        (void)atkStats;
    }

}