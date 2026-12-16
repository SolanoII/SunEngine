#include "../Core/Random.h"
#include "../Core/Logger/Log.h"
#include "HordeAISystem.h"
#include "CombatVFX.h"
#include "RaycastUtils.h"
#include "MoraleSystem.h"
#include "DamageResolver.h"
#include <algorithm>
#include <cstdlib>
#include <cmath>

namespace SunEngine {

    void HordeAISystem::Update(Scene& scene, NavMeshQuery& navQuery, float deltaTime) {
        auto& reg = scene.GetRegistry();

        // Bersagli dell'orda: il giocatore locale e, in una partita in rete, le unita' degli altri giocatori
        // (sull'host sono copie, ma per l'orda valgono come il giocatore: chi le colpisce colpisce lui).
        struct Target { entt::entity e = entt::null; glm::vec3 pos{ 0.0f }; glm::vec3 vel{ 0.0f }; bool slots[4] = { false, false, false, false }; int attackers = 0; };
        std::vector<Target> targets;
        auto alive = [&](entt::entity e) {
            if (reg.any_of<CorpseComponent>(e)) return false;
            const auto* h = reg.try_get<HealthComponent>(e);
            return !h || h->currentHealth > 0.0f;
        };
        for (auto p : reg.view<PlayerTag, TransformComponent>()) {
            if (!targets.empty()) break;   // un solo giocatore locale
            Target t; t.e = p; t.pos = reg.get<TransformComponent>(p).Position;
            if (const auto* rb = reg.try_get<RigidBodyComponent>(p)) t.vel = rb->velocity;
            // il giocatore locale resta il bersaglio anche a terra se e' l'unico (come prima): niente ricerca a vuoto
            targets.push_back(t);
        }
        if (targets.empty()) return;
        if (!alive(targets[0].e)) targets.clear();
        for (auto r : reg.view<NetRemotePlayerComponent, TransformComponent>()) {
            if (!alive(r)) continue;
            Target t; t.e = r; t.pos = reg.get<TransformComponent>(r).Position;
            targets.push_back(t);
        }
        if (targets.empty()) {   // tutti a terra: come prima, si segue il giocatore locale
            for (auto p : reg.view<PlayerTag, TransformComponent>()) { Target t; t.e = p; t.pos = reg.get<TransformComponent>(p).Position; targets.push_back(t); break; }
        }
        auto indexOf = [&](entt::entity e) { for (size_t i = 0; i < targets.size(); ++i) if (targets[i].e == e) return static_cast<int>(i); return -1; };

        auto hordeView = reg.view<HordeAgentComponent, TransformComponent, HealthComponent>(
            entt::exclude<PlayerTag, CorpseComponent, NetGhostComponent>
        );

        // Bersaglio di ogni vrepigh: il piu' vicino, ma resta sul suo finche' un altro non e' nettamente piu' vicino
        for (auto vrepigh : hordeView) {
            auto& horde = hordeView.get<HordeAgentComponent>(vrepigh);
            const glm::vec3 p = hordeView.get<TransformComponent>(vrepigh).Position;
            int best = 0; float bestD = 1e9f;
            for (size_t i = 0; i < targets.size(); ++i) { const float d = glm::distance(p, targets[i].pos); if (d < bestD) { bestD = d; best = static_cast<int>(i); } }
            const int cur = indexOf(horde.target);
            if (cur >= 0 && cur != best && glm::distance(p, targets[cur].pos) < bestD + 4.0f) best = cur;
            if (horde.target != targets[best].e) {
                // cambio di bersaglio: si ricomincia dall'attesa attorno al nuovo
                if (horde.target != entt::null && (horde.state == HordeState::Approaching || horde.state == HordeState::Attacking)) {
                    horde.state = HordeState::Waiting;
                    horde.currentPath.clear();
                }
                horde.assignedSlotIndex = -1;
                horde.hasEverSeenPlayer = false;
                horde.hasLOS = false;
                horde.losCheckTimer = 0.0f;
                horde.target = targets[best].e;
            }
        }

        for (auto vrepigh : hordeView) {
            auto& horde = hordeView.get<HordeAgentComponent>(vrepigh);
            const int ti = indexOf(horde.target);
            if (ti < 0) continue;
            if (horde.state == HordeState::Approaching || horde.state == HordeState::Attacking) {
                if (horde.assignedSlotIndex >= 0 && horde.assignedSlotIndex < 4) {
                    targets[ti].slots[horde.assignedSlotIndex] = true;
                }
                targets[ti].attackers++;
            }
        }

        int totalVrepighsInHorde = 0;
        for (auto vrepigh : hordeView) { (void)vrepigh; totalVrepighsInHorde++; }

        m_Time += deltaTime;
        if (m_NextClaim.size() > 16) m_NextClaim.clear();   // prede sparite: si riparte

        // posizioni di tutti, per tenersi a distanza l'uno dall'altro (niente file indiane, niente mucchi)
        struct Mate { entt::entity e; glm::vec3 p; };
        std::vector<Mate> mates;
        for (auto v : hordeView) mates.push_back({ v, hordeView.get<TransformComponent>(v).Position });

        auto bearingDeg = [](const glm::vec3& from, const glm::vec3& to) {   // angolo di 'to' visto da 'from', nel piano
            return glm::degrees(std::atan2(to.z - from.z, to.x - from.x));
        };
        auto onCircle = [](const glm::vec3& c, float deg, float r) {
            return c + glm::vec3(std::cos(glm::radians(deg)) * r, 0.0f, std::sin(glm::radians(deg)) * r);
        };

        for (auto vrepigh : hordeView) {
            auto& horde = hordeView.get<HordeAgentComponent>(vrepigh);
            auto& trans = hordeView.get<TransformComponent>(vrepigh);
            auto& melee = reg.get_or_emplace<MeleeStateComponent>(vrepigh);
            const int ti = indexOf(horde.target);
            if (ti < 0) continue;
            Target& tgt = targets[ti];
            bool* activeSlots = tgt.slots;
            int& activeAttackersCount = tgt.attackers;
            const glm::vec3 playerPos = tgt.pos;
            const glm::vec3 playerVelocity = tgt.vel;

            // carattere: ognuno il suo passo, la sua distanza, il suo verso
            if (!horde.personaInit) {
                horde.personaInit = true;
                horde.speedMul = Random::Range(0.86f, 1.14f);
                horde.ringRadius = horde.rangedOnly ? Random::Range(9.0f, 14.0f) : Random::Range(4.3f, 7.6f);
                horde.orbitDir = Random::Chance(0.5f) ? 1.0f : -1.0f;
                horde.orbitSpeed = Random::Range(6.0f, 22.0f);
                horde.boldness = Random::Float01();
                horde.reactTimer = Random::Range(0.0f, 0.6f);
                horde.anchor = playerPos;
                horde.claimTimer = Random::Range(0.6f, 2.8f);
                horde.weavePhase = Random::Range(0.0f, 6.28f);
            }

            float distToPlayer = glm::distance(trans.Position, playerPos);

            // ------------------------------------------------------------------
            // LINE OF SIGHT: raycast periodico dagli occhi al petto del player.
            // Se libero -> aggiorna lastKnownPlayerPos. Se bloccato -> il vrepigh
            // va verso la memoria (l'ultima posizione dove ha VISTO il player).
            // ------------------------------------------------------------------
            horde.losCheckTimer -= deltaTime;
            if (horde.losCheckTimer <= 0.0f) {
                horde.losCheckTimer = horde.losCheckInterval * Random::Range(0.8f, 1.25f);
                glm::vec3 eyePos = trans.Position + glm::vec3(0.0f, 1.20f, 0.0f);
                glm::vec3 targetPos = playerPos + glm::vec3(0.0f, 1.00f, 0.0f);
                horde.hasLOS = HasLineOfSight(scene, eyePos, targetPos, vrepigh);
                if (horde.hasLOS) {
                    horde.lastKnownPlayerPos = playerPos;
                    horde.hasEverSeenPlayer = true;
                }
            }

            glm::vec3 effectivePlayerPos = horde.hasLOS
                ? playerPos
                : (horde.hasEverSeenPlayer ? horde.lastKnownPlayerPos : playerPos);

            // Se non ha LOS e non ha mai visto il player, non deve caricare: aspetta finche' non lo vede.
            if (!horde.hasLOS && !horde.hasEverSeenPlayer) {
                if (horde.state == HordeState::Approaching || horde.state == HordeState::Attacking) {
                    horde.state = HordeState::Waiting;
                    horde.assignedSlotIndex = -1;
                    horde.currentPath.clear();
                    horde.holdValid = false;
                }
            }

            // Reazione in ritardo: ognuno rilegge dove sta la preda ogni tanto, non a ogni fotogramma (cosi' non
            // si muovono tutti a specchio con lei). Chi carica la segue piu' da vicino.
            const bool charging = horde.state == HordeState::Approaching || horde.state == HordeState::Attacking;
            horde.reactTimer -= deltaTime;
            if (horde.reactTimer <= 0.0f) {
                horde.anchor = effectivePlayerPos;
                horde.reactTimer = charging ? Random::Range(0.08f, 0.20f) : Random::Range(0.30f, 0.95f);
            }
            const glm::vec3 ref = horde.anchor;

            // 1. MIRA PREDITTIVA (solo se ha LOS: sparare a un ricordo non ha senso)
            bool facedTarget = false;
            if (horde.hasLOS && distToPlayer <= (horde.rangedOnly ? 22.0f : 8.0f)) {
                float leadTime = 0.28f;
                glm::vec3 predictedPlayerPos = effectivePlayerPos + (playerVelocity * leadTime);
                glm::vec3 dirToP = predictedPlayerPos - trans.Position;
                dirToP.y = 0.0f;
                if (glm::length(dirToP) > 0.001f) {
                    float targetYaw = glm::degrees(std::atan2(-dirToP.x, -dirToP.z));
                    trans.AimYaw = targetYaw;
                    trans.Rotation.y = LerpAngle(trans.Rotation.y, targetYaw, (charging ? 14.0f : 7.0f + 5.0f * horde.boldness) * deltaTime);
                    facedTarget = true;
                }
            }
            else if (!horde.hasLOS) {
                glm::vec3 dirToMem = effectivePlayerPos - trans.Position;
                dirToMem.y = 0.0f;
                if (glm::length(dirToMem) > 0.5f) {
                    float targetYaw = glm::degrees(std::atan2(-dirToMem.x, -dirToMem.z));
                    trans.AimYaw = targetYaw;
                    trans.Rotation.y = LerpAngle(trans.Rotation.y, targetYaw, 6.0f * deltaTime);
                    facedTarget = true;
                }
            }

            // CALCOLO TARGET E VELOCITA' IN BASE ALLO STATO
            glm::vec3 targetPos = trans.Position;
            float moveSpeed = 0.0f;
            bool needsToMove = false;
            const float myBearing = bearingDeg(ref, trans.Position);   // da che parte della preda sta

            if (horde.state == HordeState::Cooldown) {
                horde.cooldownTimer -= deltaTime;
                // arretra una volta, di lato e di quanto gli va, poi resta a guardare
                if (!horde.holdValid && distToPlayer < 4.5f) {
                    const float ang = myBearing + Random::Range(-45.0f, 45.0f);
                    horde.holdPoint = navQuery.GetNearestValidPoint(onCircle(ref, ang, distToPlayer + Random::Range(2.2f, 4.2f)));
                    horde.holdValid = true;
                    horde.currentPath.clear();
                }
                if (horde.holdValid && glm::distance(trans.Position, horde.holdPoint) > 0.6f) {
                    targetPos = horde.holdPoint;
                    moveSpeed = 2.7f * horde.speedMul;
                    needsToMove = true;
                }
                if (horde.cooldownTimer <= 0.0f) {
                    horde.state = HordeState::Waiting;
                    horde.holdValid = false;
                    horde.repositionTimer = 0.0f;
                    horde.claimTimer = Random::Range(1.0f, 3.2f);
                }
            }
            else if (horde.state == HordeState::Waiting) {
                horde.pauseTimer -= deltaTime;
                horde.repositionTimer -= deltaTime;
                const float distRef = glm::distance(trans.Position, ref);
                const bool far = distRef > horde.ringRadius + 3.5f;
                // nuovo punto attorno alla preda: dal suo lato, girando nel suo verso, a una distanza che cambia
                if (!horde.holdValid || horde.repositionTimer <= 0.0f || glm::distance(horde.holdPoint, ref) > horde.ringRadius + 3.0f) {
                    if (Random::Chance(0.18f)) horde.orbitDir = -horde.orbitDir;
                    const float interval = Random::Range(0.7f, 1.9f);
                    float radius = horde.ringRadius + Random::Range(-0.9f, 0.9f);
                    if (!far && !horde.rangedOnly && Random::Chance(0.10f + 0.25f * horde.boldness)) radius = Random::Range(2.8f, 3.6f);   // finta: un passo avanti
                    const float ang = myBearing + horde.orbitDir * horde.orbitSpeed * interval + Random::Range(-12.0f, 12.0f);
                    horde.holdPoint = navQuery.GetNearestValidPoint(onCircle(ref, ang, radius));
                    horde.holdValid = true;
                    horde.repositionTimer = far ? Random::Range(0.5f, 0.9f) : interval;
                    horde.currentPath.clear();
                    if (!far && Random::Chance(0.20f)) horde.pauseTimer = Random::Range(0.4f, 1.7f);   // si ferma a ringhiare
                }
                horde.circleAngle = myBearing;
                if (horde.pauseTimer <= 0.0f && glm::distance(trans.Position, horde.holdPoint) > 0.8f) {
                    targetPos = horde.holdPoint;
                    moveSpeed = (far ? 4.0f : 2.0f + 0.9f * horde.boldness) * horde.speedMul;
                    needsToMove = true;
                }

                // Turni d'attacco: al massimo 4 per preda, ma non appena si libera un posto. Ognuno ci prova quando
                // gli scade il suo tempo, i piu' vicini e sfrontati piu' volentieri, e fra un ingresso e l'altro passa
                // sempre un po'.
                horde.claimTimer -= deltaTime;
                if (horde.claimTimer <= 0.0f) {
                    horde.claimTimer = Random::Range(0.5f, 1.8f);
                    float& nextClaim = m_NextClaim[tgt.e];
                    const bool canSee = horde.hasLOS || horde.hasEverSeenPlayer;
                    const float p = std::clamp(0.30f + 0.45f * horde.boldness + (distToPlayer < 7.0f ? 0.2f : 0.0f) - (activeAttackersCount >= 2 ? 0.15f : 0.0f), 0.1f, 0.95f);
                    if (!horde.rangedOnly && canSee && activeAttackersCount < 4 && m_Time >= nextClaim && Random::Chance(p)) {
                        int freeSlots[4], nFree = 0;
                        for (int s = 0; s < 4; ++s) if (!activeSlots[s]) freeSlots[nFree++] = s;
                        if (nFree > 0) {
                            const int s = freeSlots[Random::RangeInt(0, nFree - 1)];
                            activeSlots[s] = true;
                            horde.assignedSlotIndex = s;
                            horde.state = HordeState::Approaching;
                            horde.attackDelay = Random::Range(0.25f, 1.0f);
                            horde.attacksToPerform = Random::Chance(0.5f) ? 1 : 2;
                            horde.currentAttackCount = 0;
                            horde.approachAngle = myBearing + Random::Range(-40.0f, 40.0f);
                            horde.approachTime = 0.0f;
                            horde.holdValid = false;
                            horde.currentPath.clear();
                            activeAttackersCount++;
                            nextClaim = m_Time + Random::Range(0.35f, 1.2f);
                        }
                    }
                }
            }
            else if (horde.state == HordeState::Approaching) {
                horde.approachTime += deltaTime;
                // carica dal suo lato, piegando verso dove si trova adesso; da lontano ondeggia un poco
                horde.approachAngle = LerpAngle(horde.approachAngle, myBearing, std::min(1.0f, 0.8f * deltaTime));
                targetPos = onCircle(ref, horde.approachAngle, 1.45f);
                if (distToPlayer > 3.0f) {
                    const glm::vec3 side = glm::normalize(glm::vec3(-std::sin(glm::radians(horde.approachAngle)), 0.0f, std::cos(glm::radians(horde.approachAngle))));
                    targetPos += side * std::sin(m_Time * (1.6f + horde.boldness) + horde.weavePhase) * 0.6f;
                }
                moveSpeed = 4.2f * horde.speedMul;
                needsToMove = true;
                if (distToPlayer <= 1.65f && horde.hasLOS) {
                    horde.state = HordeState::Attacking;
                    horde.attackTimer = 0.0f;
                }
                else if (horde.approachTime > 7.0f) {   // incastrato o la preda scappa: rinuncia e lascia il turno
                    if (horde.assignedSlotIndex >= 0 && horde.assignedSlotIndex < 4) activeSlots[horde.assignedSlotIndex] = false;
                    horde.assignedSlotIndex = -1;
                    activeAttackersCount = std::max(0, activeAttackersCount - 1);
                    horde.state = HordeState::Cooldown;
                    horde.cooldownTimer = Random::Range(0.8f, 1.6f);
                    horde.holdValid = true; horde.holdPoint = trans.Position;
                }
            }

            // spinta di separazione dai compagni vicini
            glm::vec3 push(0.0f);
            for (const auto& m : mates) {
                if (m.e == vrepigh) continue;
                glm::vec3 d = trans.Position - m.p; d.y = 0.0f;
                const float l = glm::length(d);
                if (l < 1.4f && l > 0.001f) push += d / l * (1.4f - l) / 1.4f;
            }

            // ESECUZIONE NAVMESH PATHFINDING E MOVIMENTO
            glm::vec3 wantDir(0.0f);
            if (needsToMove && scene.GetRegistry().all_of<VaultComponent>(vrepigh)) {
                // sta scavalcando un ostacolo: lo muove MovementSystem, il percorso si ricalcola all'atterraggio
                horde.currentPath.clear();
                horde.pathUpdateTimer = 0.0f;
                horde.curSpeed = 0.0f;
                continue;
            }
            else if (needsToMove) {
                horde.pathUpdateTimer -= deltaTime;
                if (horde.pathUpdateTimer <= 0.0f || horde.currentPath.empty()) {
                    horde.currentPath = navQuery.FindPath(trans.Position, targetPos);
                    horde.pathUpdateTimer = horde.state == HordeState::Approaching ? Random::Range(0.25f, 0.45f) : Random::Range(0.5f, 0.9f);
                    static int s_EmptyPathLogs = 0;
                    if (horde.currentPath.empty() && s_EmptyPathLogs < 6) {
                        ++s_EmptyPathLogs;
                        SUN_CORE_WARN("Horde: percorso VUOTO da ({0:.1f},{1:.1f},{2:.1f}) a ({3:.1f},{4:.1f},{5:.1f}), stato {6}",
                            trans.Position.x, trans.Position.y, trans.Position.z,
                            targetPos.x, targetPos.y, targetPos.z, static_cast<int>(horde.state));
                    }
                }
                while (!horde.currentPath.empty()) {
                    glm::vec3 d = horde.currentPath.front() - trans.Position; d.y = 0.0f;
                    if (glm::length(d) < 0.3f) { horde.currentPath.erase(horde.currentPath.begin()); continue; }
                    wantDir = glm::normalize(d);
                    break;
                }
                if (glm::length(wantDir) < 0.001f) moveSpeed = 0.0f;
            }
            else {
                horde.currentPath.clear();
            }

            // passo che accelera e frena; la separazione piega la direzione (e da fermi li fa scostare)
            if (horde.state != HordeState::Attacking) {
                if (moveSpeed > 0.0f) {
                    glm::vec3 dir = wantDir + push * 0.9f; dir.y = 0.0f;
                    if (glm::length(dir) > 0.001f) horde.moveDir = glm::normalize(dir);
                }
                const float accel = moveSpeed > horde.curSpeed ? 6.0f : 9.0f;
                if (horde.curSpeed < moveSpeed) horde.curSpeed = std::min(moveSpeed, horde.curSpeed + accel * deltaTime);
                else horde.curSpeed = std::max(moveSpeed, horde.curSpeed - accel * deltaTime);
                if (horde.curSpeed > 0.01f && glm::length(horde.moveDir) > 0.001f) {
                    trans.Position += horde.moveDir * horde.curSpeed * Morale::MoveMult(reg, vrepigh, horde.moveDir) * deltaTime *
                        (reg.all_of<SlowComponent>(vrepigh) ? reg.get<SlowComponent>(vrepigh).mult : 1.0f);   // soppressione; tagliola, filo spinato
                    if (!facedTarget) {   // da lontano guarda dove va
                        const float yaw = glm::degrees(std::atan2(-horde.moveDir.x, -horde.moveDir.z));
                        trans.AimYaw = yaw;
                        trans.Rotation.y = LerpAngle(trans.Rotation.y, yaw, 8.0f * deltaTime);
                    }
                }
                else if (glm::length(push) > 0.25f) {
                    glm::vec3 p = push; p.y = 0.0f;
                    trans.Position += glm::normalize(p) * 0.8f * deltaTime;
                }
            }
            else horde.curSpeed = 0.0f;

            if (horde.state == HordeState::Attacking) {
                horde.attackTimer += deltaTime;

                if (horde.attackTimer >= horde.attackDelay && DamageResolver::CanStartAttack(melee) && horde.currentAttackCount == 0) {
                    melee.currentPhase = MeleePhase::Windup;
                    melee.currentAttack = MeleeAttackType::Normal;
                    melee.currentAttackNode = "normal_1";
                    melee.stateTimer = 0.0f;
                    melee.hasHitInThisAttack = false;
                    horde.currentAttackCount = 1;
                }

                if (melee.currentPhase == MeleePhase::Windup) {
                    glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(trans.AimYaw), glm::vec3(0.0f, 1.0f, 0.0f));
                    glm::vec3 fwd = glm::normalize(glm::vec3(rot * glm::vec4(0.0f, 0.0f, -1.0f, 0.0f)));
                    trans.Position += fwd * 2.0f * deltaTime;   // ~1,2 m di slancio sulla partenza da 600 ms
                }
                else if (melee.currentPhase == MeleePhase::None && glm::length(push) > 0.3f) {
                    glm::vec3 p = push; p.y = 0.0f;   // fra un colpo e l'altro non si sovrappone ai compagni
                    trans.Position += glm::normalize(p) * 0.6f * deltaTime;
                }

                if (horde.attacksToPerform == 2 && horde.currentAttackCount == 1) {
                    if (melee.currentAttackNode == "normal_1" && melee.currentPhase == MeleePhase::Active) {
                        melee.bufferedInput = "F_CLICK";
                        horde.currentAttackCount = 2;
                    }
                }

                if (horde.currentAttackCount >= horde.attacksToPerform && melee.currentPhase == MeleePhase::None) {
                    horde.state = HordeState::Cooldown;
                    float baseCooldown = Random::Range(2.0f, 4.4f);
                    float hordeReductionFactor = std::clamp(1.0f - ((totalVrepighsInHorde - 1) * 0.08f), 0.40f, 1.0f);
                    horde.cooldownTimer = std::max(0.7f, baseCooldown * hordeReductionFactor);
                    horde.holdValid = false;   // arretra di lato
                    if (horde.assignedSlotIndex >= 0 && horde.assignedSlotIndex < 4) {
                        activeSlots[horde.assignedSlotIndex] = false;
                    }
                    horde.assignedSlotIndex = -1;
                }
            }
        }
    }

}
