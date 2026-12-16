#pragma once

#include "MoraleSystem.h"
#include <algorithm>
#include <cmath>
#include <vector>
#include <string>
#include <cstdlib>
#include <filesystem>
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>
#define GLFW_INCLUDE_NONE
#include <GLFW/glfw3.h>
#include <miniaudio.h>

#include "../Scene/Scene.h"
#include "../Core/Input.h"
#include "../Core/MathUtils.h"
#include "../AssetManager/BlueprintManager.h"
#include "../Core/Logger/Log.h"
#include <memory>
#include "Components.h"
#include "VfxEvents.h"
#include "SunPhysicsSystem.h"
#include "FeralCharge.h"

namespace SunEngine {
    
    struct FootstepSoundPoolItem {
        ma_sound sound{};
        bool loaded = false;
    };
    class MovementSystem {
    public:
        // Rilascia tutti i sound del pool dei passi. Chiamare PRIMA di
        // ma_sound_group_uninit / ma_engine_uninit. Idempotente.
        void ShutdownAudio() {
            for (auto& [surface, pool] : m_FootstepPools) {
                for (auto& item : pool) {
                    if (item && item->loaded) {
                        ma_sound_uninit(&item->sound);
                        item->loaded = false;
                    }
                }
                pool.clear();
            }
            m_FootstepPools.clear();
        }

        ~MovementSystem() {
            // Difensivo: se GameLayer non ha chiamato ShutdownAudio esplicitamente,
            // almeno proviamo a liberare qui. Nota: se m_SFXGroup è già stato
            // distrutto, questo può generare warning di miniaudio — per questo
            // GameLayer DEVE chiamare ShutdownAudio PRIMA di ma_sound_group_uninit.
            ShutdownAudio();
        }

    private:
        float m_WalkAnimTimer = 0.0f;

        // Pool di istanze concorrenti per ciascun tipo di superficie.
        // Ownership: questa classe. Vita: legata a MovementSystem.
        // FIX crash audio: unique_ptr perche' un ma_sound inizializzato NON puo' essere copiato ne'
        // spostato (il grafo audio ne conserva l'indirizzo). Prima: pool.push_back(item) copiava il
        // sound inizializzato da una variabile locale -> il thread audio leggeva memoria gia' riusata.
        std::unordered_map<SurfaceType, std::vector<std::unique_ptr<FootstepSoundPoolItem>>> m_FootstepPools;

        void PlayFootstep(ma_engine* engine, ma_sound_group* sfxGroup, SurfaceType surface,
            const glm::vec3& position, bool isPlayer, float volume) {
            if (!engine || volume <= 0.001f) return;

            // Scegli il path in base alla superficie (come già fai)
            std::string soundPath = "GameData/Audio/Footsteps/";
            switch (surface) {
            case SurfaceType::Concrete: default: soundPath += "step_concrete.wav"; break;
            case SurfaceType::Dirt:     soundPath += "step_dirt.wav";     break;
            case SurfaceType::Metal:    soundPath += "step_metal.wav";    break;
            case SurfaceType::Wood:     soundPath += "step_wood.wav";     break;
            }
            if (!std::filesystem::exists(soundPath)) return;

            // Recupera (o crea) il pool per questa superficie
            auto& pool = m_FootstepPools[surface];
            if (pool.empty()) {
                // Inizializza il pool alla prima chiamata (o fallo in Init)
                for (int i = 0; i < 4; ++i) {   // 4 istanze concorrenti max
                    auto item = std::make_unique<FootstepSoundPoolItem>();   // indirizzo stabile
                    ma_sound_config config = ma_sound_config_init();
                    config.pFilePath = soundPath.c_str();
                    config.flags = MA_SOUND_FLAG_DECODE;   // file breve → decode in RAM
                    config.pInitialAttachment = sfxGroup;  // attacca al gruppo SFX
                    if (ma_sound_init_ex(engine, &config, &item->sound) == MA_SUCCESS) {
                        item->loaded = true;
                        pool.push_back(std::move(item));
                    }
                }
            }

            // Trova un'istanza libera e riproduci
            for (auto& item : pool) {
                if (!item || !item->loaded) continue;
                if (!ma_sound_is_playing(&item->sound)) {
                    ma_sound_set_volume(&item->sound, volume);          // volume individuale
                    ma_sound_set_position(&item->sound, position.x, position.y, position.z);
                    // FIX #7: volume gia' attenuato a mano; qui solo panning rispetto al listener
                    ma_sound_set_attenuation_model(&item->sound, ma_attenuation_model_none);
                    ma_sound_seek_to_pcm_frame(&item->sound, 0);
                    ma_sound_start(&item->sound);
                    return;
                }
            }
        }
        bool RaycastScene(Scene& scene, const glm::vec3& rayOrigin, const glm::vec3& rayDir, float maxDist, glm::vec3& outHitPoint, entt::entity ignoreEntity) {
            float minTHit = maxDist;
            bool hasHit = false;

            auto view = scene.GetRegistry().view<ColliderComponent, TransformComponent>(
                entt::exclude<PlayerTag, HealthComponent, CorpseComponent>   // <-- AGGIUNTO
            );

            for (auto entity : view) {
                if (entity == ignoreEntity) continue;

                const auto& col = view.get<ColliderComponent>(entity);
                const auto& trans = view.get<TransformComponent>(entity);

                // FIX #1: centro = Position + localCenterOffset
                glm::vec3 half = col.halfExtents * trans.Scale;
                glm::vec3 center = GetColliderWorldCenter(trans, col);
                glm::vec3 minBox = center - half;
                glm::vec3 maxBox = center + half;

                float tMin = 0.0f, tMax = maxDist;
                bool hit = true;

                for (int i = 0; i < 3; ++i) {
                    if (std::abs(rayDir[i]) < 0.0001f) {
                        if (rayOrigin[i] < minBox[i] || rayOrigin[i] > maxBox[i]) { hit = false; break; }
                    }
                    else {
                        float invD = 1.0f / rayDir[i];
                        float t0 = (minBox[i] - rayOrigin[i]) * invD;
                        float t1 = (maxBox[i] - rayOrigin[i]) * invD;
                        if (invD < 0.0f) std::swap(t0, t1);
                        tMin = std::max(tMin, t0);
                        tMax = std::min(tMax, t1);
                        if (tMax < tMin) { hit = false; break; }
                    }
                }

                if (hit && tMin < minTHit && tMin > 0.0f) {
                    minTHit = tMin;
                    hasHit = true;
                }
            }

            if (hasHit) {
                outHitPoint = rayOrigin + rayDir * minTHit;
                return true;
            }
            return false;
        }

        // VERIFICA OSTACOLI: ALTEZZA GAMBE + CAPACITA' DI SALTO (FORZA FISICA)
        // VERIFICA OSTACOLI CON CALCOLO PROFONDITA' PER EVITARE INCASITRI
        bool CheckVaultObstacle(Scene& scene, entt::entity entity, glm::vec3& outPeakPos, glm::vec3& outTargetPos, bool& outIsClimbing, float& outDuration) {
            const auto& trans = scene.GetRegistry().get<TransformComponent>(entity);
            const auto& stats = scene.GetRegistry().get<UnitStatsComponent>(entity);

            float legHeight = 0.9f;
            if (scene.GetRegistry().all_of<ColliderComponent>(entity)) {
                const auto& col = scene.GetRegistry().get<ColliderComponent>(entity);
                legHeight = col.halfExtents.y * trans.Scale.y;
            }

            float vaultMod = (stats.vaultModifier > 0.01f) ? stats.vaultModifier : 1.0f;
            float jumpReach = (stats.strength * 0.032f) * vaultMod;
            const float vaultHeight = legHeight + jumpReach;            // scavalcamento normale
            // Arrampicata lenta (es. pighcib): puo' salire su muri piu' alti di quanto scavalcherebbe
            float maxClimbHeight = std::max(vaultHeight, stats.climbHeight);

            glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(trans.AimYaw), glm::vec3(0.0f, 1.0f, 0.0f));
            glm::vec3 forwardDir = glm::normalize(glm::vec3(rot * glm::vec4(0.0f, 0.0f, -1.0f, 0.0f)));

            glm::vec3 forwardRayStart = trans.Position + glm::vec3(0.0f, 0.4f, 0.0f);
            glm::vec3 forwardHitPoint;
            float checkDistance = 1.4f;

            if (RaycastScene(scene, forwardRayStart, forwardDir, checkDistance, forwardHitPoint, entity)) {
                float wallDist = glm::distance(glm::vec2(trans.Position.x, trans.Position.z), glm::vec2(forwardHitPoint.x, forwardHitPoint.z));

                // Raycast verso il basso per trovare il bordo superiore dell'ostacolo.
                // FIX vault: prima si provava solo a wallDist+0.35m. Un ostacolo piu' sottile di 0.35m
                // (barricata 0.3m, muretto 0.2m) veniva "saltato" dal raggio, che cadeva sul terreno
                // dietro di lui (altezza 0 -> nessun vault). Per questo funzionava solo guardando di
                // lato: il raggio obliquo penetra meno in profondita'. Ora si provano piu' offset,
                // dal piu' profondo al piu' vicino alla faccia anteriore, e vince il primo che trova
                // una cima valida.
                glm::vec3 downHitPoint(0.0f);
                float obstacleHeight = 0.0f;
                bool foundTop = false;
                const float topProbeOffsets[] = { 0.35f, 0.20f, 0.08f };
                for (float probeOffset : topProbeOffsets) {
                    glm::vec3 downRayStart = trans.Position + forwardDir * (wallDist + probeOffset) + glm::vec3(0.0f, maxClimbHeight + 0.5f, 0.0f);
                    glm::vec3 probeHit;
                    if (RaycastScene(scene, downRayStart, glm::vec3(0.0f, -1.0f, 0.0f), maxClimbHeight + 1.0f, probeHit, entity)) {
                        float h = probeHit.y - trans.Position.y;
                        if (h > 0.25f && h <= maxClimbHeight) {
                            downHitPoint = probeHit;
                            obstacleHeight = h;
                            foundTop = true;
                            break;
                        }
                    }
                }

                {
                    if (foundTop && obstacleHeight > vaultHeight && wallDist > 0.75f) {
                        return false;   // arrampicata: bisogna essere attaccati al muro, non a un metro e mezzo
                    }
                    if (foundTop) {
                        // Muro piu' alto dello scavalcamento: si arrampica lentamente (sale a climbSpeed m/s)
                        const bool slowClimb = obstacleHeight > vaultHeight;
                        const float climbTime = slowClimb ? 0.45f + obstacleHeight / std::max(0.1f, stats.climbSpeed) : 0.0f;

                        // Secondo raycast più avanti (1.3m) per verificare se la cassa è larga o stretta
                        glm::vec3 farDownRayStart = trans.Position + forwardDir * (wallDist + 1.30f) + glm::vec3(0.0f, maxClimbHeight + 0.5f, 0.0f);
                        glm::vec3 farDownHitPoint;
                        bool hasFarHit = RaycastScene(scene, farDownRayStart, glm::vec3(0.0f, -1.0f, 0.0f), maxClimbHeight + 1.0f, farDownHitPoint, entity);

                        if (hasFarHit && (farDownHitPoint.y > trans.Position.y + 0.25f)) {
                            // 1. OSTACOLO LARGO (Tetto / Cassa Grande): Arrampicata e atterraggio SOPRA la cassa
                            outIsClimbing = (obstacleHeight > legHeight);
                            outDuration = slowClimb ? climbTime : (outIsClimbing ? 0.75f : 0.40f);
                            outPeakPos = downHitPoint + glm::vec3(0.0f, 0.35f, 0.0f);
                            outTargetPos = downHitPoint + forwardDir * 0.70f;
                            outTargetPos.y = downHitPoint.y; // Resta sulla superficie superiore della cassa
                        }
                        else {
                            // 2. OSTACOLO STRETTO (Muretto / Cassa Stretta): Scavalcamento OLTRE l'ostacolo
                            outIsClimbing = (obstacleHeight > legHeight);
                            outDuration = slowClimb ? climbTime + 0.3f : (outIsClimbing ? 0.80f : 0.38f);

                            // Peak posizionato in alto e leggermente avanzato
                            outPeakPos = downHitPoint + glm::vec3(0.0f, 0.45f, 0.0f) + forwardDir * 0.25f;

                            // Atterraggio a terra ben oltre la cassa (1.3m avanti)
                            // FIX #21: se non c'e' terreno oltre l'ostacolo atterra alla quota di partenza
                            float targetY = hasFarHit ? farDownHitPoint.y
                                : GetGroundHeightAt(scene, trans.Position + forwardDir * (wallDist + 1.30f), trans.Position.y).value_or(trans.Position.y);
                            outTargetPos = trans.Position + forwardDir * (wallDist + 1.30f);
                            outTargetPos.y = targetY;
                        }

                        // L'atterraggio deve essere libero: prima si poteva finire dentro un muro dietro l'ostacolo (o
                        // dentro un ostacolo piu' spesso di 1,3 m) e da li' ogni passo era bloccato. Se il punto
                        // previsto e' occupato si provano altre distanze; se nessuna e' libera non si scavalca.
                        if (CheckWallCollision(scene, outTargetPos, outTargetPos.y)) {
                            const glm::vec3 base = outTargetPos;
                            const bool onTop = hasFarHit && (farDownHitPoint.y > trans.Position.y + 0.25f);
                            const float tries[] = { 0.35f, -0.35f, 0.7f, -0.6f, 1.0f };
                            bool found = false;
                            for (float d : tries) {
                                glm::vec3 p = base + forwardDir * d;
                                if (!onTop) p.y = GetGroundHeightAt(scene, p, base.y).value_or(base.y);
                                if (glm::dot(p - trans.Position, forwardDir) < wallDist + 0.3f) continue;   // non tornare davanti al muro
                                if (!CheckWallCollision(scene, p, p.y)) { outTargetPos = p; found = true; break; }
                            }
                            if (!found) return false;
                        }
                        return true;
                    }
                }
            }
            return false;
        }
        // Posa accovacciata: il blocco radice (Torso) scende del 40% della sua altezza e le gambe (blocco unico,
        // senza ginocchio) si aprono una avanti e una indietro quanto basta per restare a terra. Le hitbox sono gli
        // stessi blocchi, quindi dietro una copertura bassa si e' davvero piu' difficili da colpire.
        static void ApplyCrouchPose(SkeletonComponent& skel, CrouchComponent& crouch) {
            int root = -1;
            for (size_t i = 0; i < skel.data.blocks.size(); ++i) if (skel.data.blocks[i].parentIndex < 0) { root = static_cast<int>(i); break; }
            if (root < 0) return;
            auto& rootBlock = skel.data.blocks[root];
            if (crouch.skeletonId != skel.data.id) {
                // Nuovo scheletro (cambio unita'): altezza di riposo e angolo delle gambe a piena accovacciata.
                // L'angolo si cerca in modo che i piedi non vadano sotto il livello che hanno in piedi (le gambe
                // sono blocchi spessi: col solo calcolo trigonometrico gli spigoli entrerebbero nel terreno).
                crouch.skeletonId = skel.data.id;
                crouch.baseRootY = rootBlock.localOffset.y;
                SkeletonData probe = skel.data;
                for (auto& b : probe.blocks) b.jointRotation = glm::vec3(0.0f);
                auto lowest = [&]() {
                    float mn = 1e9f;
                    const auto mats = probe.ComputeWorldTransforms(glm::vec3(0.0f), glm::vec3(0.0f), 1.0f);
                    for (size_t i = 0; i < mats.size(); ++i) {
                        if (probe.blocks[i].name != "Leg_L" && probe.blocks[i].name != "Leg_R") continue;   // solo i piedi
                        const glm::mat4& m = mats[i];
                        for (int c = 0; c < 8; ++c) {
                            const glm::vec4 p = m * glm::vec4((c & 1) ? 0.5f : -0.5f, (c & 2) ? 0.5f : -0.5f, (c & 4) ? 0.5f : -0.5f, 1.0f);
                            mn = std::min(mn, p.y);
                        }
                    }
                    return mn;
                };
                const float standLow = lowest();
                probe.blocks[root].localOffset.y = crouch.baseRootY * 0.60f;
                crouch.legAngle = 89.0f;
                for (float a = 0.0f; a <= 89.0f; a += 1.0f) {
                    for (auto& b : probe.blocks) {
                        if (b.name == "Leg_L") b.jointRotation.x = a;
                        else if (b.name == "Leg_R") b.jointRotation.x = -a;
                    }
                    if (lowest() >= standLow - 0.01f) { crouch.legAngle = a; break; }
                }
            }
            const float drop = crouch.baseRootY * 0.40f * crouch.amount;
            rootBlock.localOffset.y = crouch.baseRootY - drop;
            if (crouch.amount <= 0.0f) return;
            for (auto& block : skel.data.blocks) {
                if (block.name != "Leg_L" && block.name != "Leg_R") continue;
                const float target = block.name == "Leg_L" ? crouch.legAngle : -crouch.legAngle;   // sinistra avanti, destra indietro
                block.jointRotation.x = glm::mix(block.jointRotation.x, target, crouch.amount);
            }
        }

        void ProcessVaulting(Scene& scene, PhysicsSystem& physicsSystem, entt::entity entity, float deltaTime) {
            auto& vault = scene.GetRegistry().get<VaultComponent>(entity);
            auto& trans = scene.GetRegistry().get<TransformComponent>(entity);

            vault.vaultTimer += deltaTime;
            float progress = std::clamp(vault.vaultTimer / vault.vaultDuration, 0.0f, 1.0f);

            glm::vec3 currentPos;
            if (progress < 0.5f) {
                // Prima metà: Salita fluida dal punto di partenza al picco
                float t = progress * 2.0f;
                currentPos = glm::mix(vault.startPos, vault.peakPos, t);
            }
            else {
                // Seconda metà: Discesa parabolica (t^2) per scavalcare lo spigolo posteriore senza compenetrare
                float t = (progress - 0.5f) * 2.0f;
                float yFactor = t * t; // Mantiene l'altezza XZ prima di scendere in picchiata a terra

                currentPos.x = glm::mix(vault.peakPos.x, vault.targetPos.x, t);
                currentPos.z = glm::mix(vault.peakPos.z, vault.targetPos.z, t);
                currentPos.y = glm::mix(vault.peakPos.y, vault.targetPos.y, yFactor);
            }

            trans.Position = currentPos;
            physicsSystem.SetBodyPosition(scene, entity, currentPos);

            // ANIMAZIONE PROCEDURALE
            if (scene.GetRegistry().all_of<SkeletonComponent>(entity)) {
                auto& skel = scene.GetRegistry().get<SkeletonComponent>(entity);

                if (vault.isClimbing) {
                    float grabPhase = std::sin(progress * 3.14159f);
                    for (auto& block : skel.data.blocks) {
                        if (block.name == "Arm_R" || block.name == "Arm_L") {
                            block.jointRotation.x = -85.0f + (progress * 60.0f);
                        }
                        if (block.name == "Leg_L" || block.name == "Leg_R") {
                            block.jointRotation.x = grabPhase * 45.0f;
                        }
                        if (block.name == "Torso") {
                            block.jointRotation.x = grabPhase * 25.0f;
                        }
                    }
                }
                else {
                    float legPitch = std::sin(progress * 3.14159f) * 55.0f;
                    for (auto& block : skel.data.blocks) {
                        if (block.name == "Leg_L") block.jointRotation.x = legPitch;
                        if (block.name == "Leg_R") block.jointRotation.x = legPitch * 0.4f;
                        if (block.name == "Arm_R" || block.name == "Arm_L") block.jointRotation.x = -25.0f;
                    }
                }
            }

            if (progress >= 1.0f) {
                // Snap finale preciso per garantire che il corpo Jolt sia pulito fuori dai collider
                trans.Position = vault.targetPos;
                PushOutOfWalls(scene, trans.Position);   // ultima garanzia: mai fermi dentro un muro
                physicsSystem.SetBodyPosition(scene, entity, trans.Position);

                vault.isVaulting = false;
                vault.vaultTimer = 0.0f;
                scene.GetRegistry().remove<VaultComponent>(entity);
            }
        }
        
        // Se il corpo e' dentro un muro (atterraggio sbagliato, spinta di un'esplosione, muro costruito addosso) lo
        // porta fuori dalla parte piu' vicina. Senza questo, dentro un muro ogni passo risultava bloccato.
        bool PushOutOfWalls(Scene& scene, glm::vec3& pos, float playerRadius = 0.35f) {
            if (!CollisionLegacy()) return PushOutOfBlocks(scene, pos, 0.0f, playerRadius, 1.8f);
            bool moved = false;
            for (int iter = 0; iter < 4; ++iter) {
                bool any = false;
                auto view = scene.GetRegistry().view<ColliderComponent, TransformComponent>(entt::exclude<PlayerTag, HealthComponent, CorpseComponent>);
                for (auto entity : view) {
                    const auto& col = view.get<ColliderComponent>(entity);
                    const auto& t = view.get<TransformComponent>(entity);
                    const glm::vec3 half = col.halfExtents * t.Scale;
                    const glm::vec3 c = GetColliderWorldCenter(t, col);
                    const glm::vec3 mn = c - half, mx = c + half;
                    if (mx.y <= pos.y + 0.6f) continue;                    // gradino: ci si cammina sopra
                    if (!(pos.y < mx.y && pos.y + 1.8f > mn.y)) continue;
                    const float ox1 = (pos.x + playerRadius) - mn.x, ox2 = mx.x - (pos.x - playerRadius);
                    const float oz1 = (pos.z + playerRadius) - mn.z, oz2 = mx.z - (pos.z - playerRadius);
                    if (ox1 <= 0.0f || ox2 <= 0.0f || oz1 <= 0.0f || oz2 <= 0.0f) continue;
                    const float px = ox1 < ox2 ? -ox1 : ox2, pz = oz1 < oz2 ? -oz1 : oz2;   // uscita piu' corta su ciascun asse
                    if (std::abs(px) < std::abs(pz)) pos.x += px + (px < 0.0f ? -0.01f : 0.01f);
                    else pos.z += pz + (pz < 0.0f ? -0.01f : 0.01f);
                    any = moved = true;
                }
                if (!any) break;
            }
            return moved;
        }

        bool CheckWallCollision(Scene& scene, const glm::vec3& targetPos, float currentY, float playerRadius = 0.35f) {
            auto view = scene.GetRegistry().view<ColliderComponent, TransformComponent>(
                entt::exclude<PlayerTag, HealthComponent, CorpseComponent>   // <-- AGGIUNTO
            );
            const bool skipTerrain = !CollisionLegacy() && scene.GetRegistry().ctx().find<TerrainShape>();   // il terreno e' TerrainShape

            for (auto entity : view) {
                if (skipTerrain && scene.GetRegistry().all_of<TerrainPieceTag>(entity)) continue;
                const auto& col = view.get<ColliderComponent>(entity);
                const auto& trans = view.get<TransformComponent>(entity);

                // FIX #1: centro = Position + localCenterOffset
                glm::vec3 halfExtents = col.halfExtents * trans.Scale;
                glm::vec3 center = GetColliderWorldCenter(trans, col);
                glm::vec3 minBox = center - halfExtents;
                glm::vec3 maxBox = center + halfExtents;

                if (maxBox.y > currentY + 0.6f) {
                    if (targetPos.x + playerRadius > minBox.x && targetPos.x - playerRadius < maxBox.x &&
                        targetPos.z + playerRadius > minBox.z && targetPos.z - playerRadius < maxBox.z &&
                        targetPos.y < maxBox.y && (targetPos.y + 1.8f) > minBox.y) {
                        return true;
                    }
                }
            }
            return false;
        }
public:
        // -------------------------------------------------------------------------
        // REGOLE DEI BLOCCHI (MapBlockRuleComponent)
        // Chi e' dentro un blocco ne esce: dai blocchi scalabili verso l'alto se ha il centro dentro e la cima e' entro
        // 1 m (ci e' nato o atterrato dentro), altrimenti di lato dalla parte piu' corta. I gradini (cima entro 0,6 m
        // dai piedi) non spingono: ci si sale. feetOffset = piedi - Position.y.
        // -------------------------------------------------------------------------
        static MapBlockKind KindOf(const entt::registry& reg, entt::entity e, const glm::vec3& half) {
            if (const auto* r = reg.try_get<MapBlockRuleComponent>(e)) return r->kind;
            return half.y * 2.0f > 1.3f ? MapBlockKind::Solid : MapBlockKind::Climbable;
        }
        static bool PushOutOfBlocks(Scene& scene, glm::vec3& pos, float feetOffset, float radius, float height, const glm::vec3* prev = nullptr) {
            auto& reg = scene.GetRegistry();
            const bool skipTerrain = reg.ctx().find<TerrainShape>() != nullptr;
            bool moved = false;
            auto view = reg.view<ColliderComponent, TransformComponent>(entt::exclude<PlayerTag, HealthComponent, CorpseComponent>);
            for (int iter = 0; iter < 4; ++iter) {
                bool any = false;
                for (auto entity : view) {
                    if (skipTerrain && reg.all_of<TerrainPieceTag>(entity)) continue;
                    const auto& col = view.get<ColliderComponent>(entity);
                    const auto& t = view.get<TransformComponent>(entity);
                    const glm::vec3 half = col.halfExtents * t.Scale;
                    const glm::vec3 c = GetColliderWorldCenter(t, col);
                    const glm::vec3 mn = c - half, mx = c + half;
                    const float feet = pos.y + feetOffset;
                    if (mx.y <= feet + 0.6f) continue;                       // gradino: ci si cammina sopra
                    if (!(feet < mx.y && feet + height > mn.y)) continue;     // sopra o sotto
                    const float ox1 = (pos.x + radius) - mn.x, ox2 = mx.x - (pos.x - radius);
                    const float oz1 = (pos.z + radius) - mn.z, oz2 = mx.z - (pos.z - radius);
                    if (ox1 <= 0.0f || ox2 <= 0.0f || oz1 <= 0.0f || oz2 <= 0.0f) continue;
                    const bool centerInside = pos.x > mn.x && pos.x < mx.x && pos.z > mn.z && pos.z < mx.z;
                    if (centerInside && KindOf(reg, entity, half) == MapBlockKind::Climbable && mx.y - feet <= 1.0f) {
                        pos.y = mx.y - feetOffset;                           // dentro uno scalabile: sopra
                    }
                    else {
                        const float px = ox1 < ox2 ? -ox1 : ox2, pz = oz1 < oz2 ? -oz1 : oz2;   // uscita piu' corta su ciascun asse
                        bool alongX = std::abs(px) < std::abs(pz);
                        if (prev) {   // contro lo spigolo: se l'altra uscita e' corta si scivola di lato invece di tornare indietro
                            const float mx2 = pos.x - prev->x, mz2 = pos.z - prev->z;
                            if (alongX && std::abs(mx2) > std::abs(mz2) && std::abs(pz) < 0.25f) alongX = false;
                            else if (!alongX && std::abs(mz2) > std::abs(mx2) && std::abs(px) < 0.25f) alongX = true;
                        }
                        if (alongX) pos.x += px + (px < 0.0f ? -0.01f : 0.01f);
                        else pos.z += pz + (pz < 0.0f ? -0.01f : 0.01f);
                    }
                    any = moved = true;
                }
                if (!any) break;
            }
            return moved;
        }

        // C'e' un blocco (non un gradino) dove starebbe il corpo? (per scegliere i punti di nascita)
        static bool OverlapsBlocks(Scene& scene, const glm::vec3& feetPos, float radius, float height) {
            auto& reg = scene.GetRegistry();
            const bool skipTerrain = reg.ctx().find<TerrainShape>() != nullptr;
            auto view = reg.view<ColliderComponent, TransformComponent>(entt::exclude<PlayerTag, HealthComponent, CorpseComponent>);
            for (auto entity : view) {
                if (skipTerrain && reg.all_of<TerrainPieceTag>(entity)) continue;
                const auto& col = view.get<ColliderComponent>(entity);
                const auto& t = view.get<TransformComponent>(entity);
                const glm::vec3 half = col.halfExtents * t.Scale;
                const glm::vec3 c = GetColliderWorldCenter(t, col);
                const glm::vec3 mn = c - half, mx = c + half;
                if (mx.y <= feetPos.y + 0.05f || mn.y >= feetPos.y + height) continue;
                if (feetPos.x + radius > mn.x && feetPos.x - radius < mx.x && feetPos.z + radius > mn.z && feetPos.z - radius < mx.z) return true;
            }
            return false;
        }

        // Punto di nascita sicuro vicino a feetPos: fuori dai blocchi, coi piedi a terra, alla stessa quota (+-1,5 m).
        // Cerca ad anelli fino a 8 m; se non trova niente lascia il punto com'e'.
        static glm::vec3 FindSafeSpot(Scene& scene, const glm::vec3& feetPos, float radius = 0.4f, float height = 1.8f) {
            auto grounded = [&](glm::vec3 p) {
                if (const auto g = GetGroundHeightAt(scene, p, feetPos.y + 0.6f, 0.15f)) p.y = *g;
                return p;
            };
            const glm::vec3 here = grounded(feetPos);
            if (!OverlapsBlocks(scene, here, radius, height)) return here;
            for (float d = 0.6f; d <= 8.0f; d += 0.6f) {
                const int n = std::max(8, static_cast<int>(d * 6.0f));
                for (int k = 0; k < n; ++k) {
                    const float a = 6.2831853f * (static_cast<float>(k) + 0.5f * (static_cast<int>(d / 0.6f) % 2)) / n;
                    const glm::vec3 p = grounded(feetPos + glm::vec3(std::cos(a) * d, 0.0f, std::sin(a) * d));
                    if (std::abs(p.y - feetPos.y) > 1.5f) continue;
                    if (!OverlapsBlocks(scene, p, radius, height)) return p;
                }
            }
            return here;
        }

        // -------------------------------------------------------------------------
        // APPOGGIO DI BOT, ORDA E COMPAGNI
        // Prima le unita' mosse dall'IA restavano alla quota in cui erano nate: oltre il bordo di una buca o di un
        // rialzo camminavano a mezz'aria, contro una salita ci entravano dentro, e nessuno le tirava fuori dai muri.
        // Ora, dopo l'IA: fuori dai blocchi secondo le regole, su per i gradini, giu' con la gravita' quando sotto
        // manca il terreno (piedi sul terreno vero dei crateri). skip(e) = unita' da non toccare (copie in rete...).
        // -------------------------------------------------------------------------
        template <typename Skip>
        void GroundCharacters(Scene& scene, PhysicsSystem& physicsSystem, float deltaTime, Skip&& skip) {
            if (CollisionLegacy() || deltaTime <= 0.0f) return;
            auto& reg = scene.GetRegistry();
            auto view = reg.view<TransformComponent, HealthComponent, UnitStatsComponent>(
                entt::exclude<PlayerTag, CorpseComponent, VaultComponent, TurretMountComponent, NetGhostComponent>);
            for (auto e : view) {
                if (skip(e)) continue;
                auto& t = view.get<TransformComponent>(e);
                if (view.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
                float feetOff = 0.0f, radius = 0.35f;
                if (const auto* col = reg.try_get<ColliderComponent>(e)) {
                    feetOff = (col->localCenterOffset.y - col->halfExtents.y) * t.Scale.y;
                    radius = std::clamp(std::max(col->halfExtents.x * t.Scale.x, col->halfExtents.z * t.Scale.z), 0.25f, 0.35f);   // non oltre il raggio della navmesh (0,4 m): i percorsi passano a 0,4 m dagli spigoli, un corpo piu' largo ci resta impigliato
                }
                const glm::vec3 before = t.Position;
                auto& fall = reg.get_or_emplace<FallComponent>(e);
                const bool usePrev = fall.hasLast && glm::length(glm::vec2(t.Position.x - fall.last.x, t.Position.z - fall.last.z)) < 1.0f;
                PushOutOfBlocks(scene, t.Position, feetOff, radius, 1.7f, usePrev ? &fall.last : nullptr);
                const float feet = t.Position.y + feetOff;
                if (const auto g = GetGroundHeightAt(scene, glm::vec3(t.Position.x, feet, t.Position.z), feet, 0.15f)) {
                    if (*g >= feet - 0.02f) {   // a terra o un gradino sopra: si sale (in fretta, senza scatti)
                        const float up = *g - feet;
                        t.Position.y += up < 0.65f ? up * std::min(1.0f, 25.0f * deltaTime) : up;
                        fall.vy = 0.0f;
                    }
                    else if (fall.vy == 0.0f && feet - *g < 0.3f) {   // discesa (pendio, gradino basso): resta attaccato al terreno
                        t.Position.y = *g - feetOff;
                    }
                    else {                      // sotto manca il terreno: si cade
                        fall.vy -= 18.0f * deltaTime;
                        t.Position.y = std::max(*g - feetOff, t.Position.y + fall.vy * deltaTime);
                        if (t.Position.y <= *g - feetOff + 1e-4f) fall.vy = 0.0f;
                    }
                }
                fall.last = t.Position; fall.hasLast = true;
                if (t.Position != before) physicsSystem.SetBodyPosition(scene, e, t.Position);
            }
        }

public:
    // -------------------------------------------------------------------------
    // SCAVALCAMENTO DI BOT E ORDA
        // Prima solo il giocatore scavalcava: bot e Vrepighs dell'orda giravano attorno a sacchi e muretti seguendo
        // la navmesh. Ora chi ha un ostacolo basso fra se' e dove sta andando lo scavalca (stesse regole e stesse
        // altezze del giocatore: forza, gambe, arrampicata). L'IA non muove l'unita' finche' e' in volo.
    // Si chiama a ogni fotogramma non in pausa (anche con il giocatore a terra).
    // -------------------------------------------------------------------------
    void UpdateAiVaulting(Scene& scene, PhysicsSystem& physicsSystem, float deltaTime) {
        {
            auto& reg = scene.GetRegistry();
            std::vector<entt::entity> flying;
            for (auto e : reg.view<VaultComponent, TransformComponent>(entt::exclude<PlayerTag>)) flying.push_back(e);
            for (auto e : flying) ProcessVaulting(scene, physicsSystem, e, deltaTime);

            auto tryVault = [&](entt::entity e, const glm::vec3& goal, bool detouring) {
                auto& cool = reg.get_or_emplace<AiVaultComponent>(e);
                cool.timer -= deltaTime;
                if (cool.timer > 0.0f || !detouring) return;
                cool.timer = 0.3f;
                auto& t = reg.get<TransformComponent>(e);
                glm::vec3 to = goal - t.Position; to.y = 0.0f;
                const float dist = glm::length(to);
                if (dist < 1.2f || dist > 14.0f) return;
                const float savedYaw = t.AimYaw;
                t.AimYaw = glm::degrees(std::atan2(-to.x, -to.z));   // CheckVaultObstacle guarda lungo la mira
                glm::vec3 peak, target; bool climbing = false; float duration = 0.35f;
                const bool ok = CheckVaultObstacle(scene, e, peak, target, climbing, duration);
                if (!ok) { t.AimYaw = savedYaw; return; }
                // Vale la pena solo se l'atterraggio avvicina alla meta
                if (glm::length(glm::vec2(goal.x - target.x, goal.z - target.z)) > dist - 0.4f) { t.AimYaw = savedYaw; return; }
                auto& vault = reg.emplace<VaultComponent>(e);
                vault.isVaulting = true; vault.vaultTimer = 0.0f; vault.vaultDuration = duration; vault.isClimbing = climbing;
                vault.startPos = t.Position; vault.peakPos = peak; vault.targetPos = target;
                t.Rotation.y = t.AimYaw;
                cool.timer = duration + 0.8f;
            };
            // bot: la meta del movimento; "gira attorno" = il prossimo punto del percorso non e' verso la meta
            for (auto e : reg.view<BotBrainComponent, TransformComponent, UnitStatsComponent, HealthComponent>(entt::exclude<VaultComponent, CorpseComponent, NetGhostComponent, TurretMountComponent>)) {
                const auto& brain = reg.get<BotBrainComponent>(e);
                if (!brain.isMoving || !brain.hasMoveGoal || brain.path.empty()) continue;
                const glm::vec3 p = reg.get<TransformComponent>(e).Position;
                glm::vec3 a = brain.path.front() - p, b = brain.moveGoal - p; a.y = b.y = 0.0f;
                const bool detour = glm::length(a) > 0.05f && glm::length(b) > 0.05f && glm::dot(glm::normalize(a), glm::normalize(b)) < 0.80f;
                tryVault(e, brain.moveGoal, detour || brain.stuckTimer > 0.4f);
            }
            // orda: la meta e' la fine del percorso
            for (auto e : reg.view<HordeAgentComponent, TransformComponent, UnitStatsComponent, HealthComponent>(entt::exclude<VaultComponent, CorpseComponent, NetGhostComponent>)) {
                const auto& horde = reg.get<HordeAgentComponent>(e);
                if (horde.currentPath.size() < 2) continue;
                const glm::vec3 p = reg.get<TransformComponent>(e).Position;
                const glm::vec3 goal = horde.currentPath.back();
                glm::vec3 a = horde.currentPath.front() - p, b = goal - p; a.y = b.y = 0.0f;
                const bool detour = glm::length(a) > 0.05f && glm::length(b) > 0.05f && glm::dot(glm::normalize(a), glm::normalize(b)) < 0.80f;
                tryVault(e, goal, detour);
            }
        }
    }

    void Update(Scene& scene, PhysicsSystem& physicsSystem, ma_engine* audioEngine,
        ma_sound_group* sfxGroup, float deltaTime, float volumeSFX = 1.0f) {
        // -------------------------------------------------------------------------
        // 1. MOVIMENTO GIOCATORE
        // -------------------------------------------------------------------------
        auto view = scene.GetRegistry().view<PlayerTag, TransformComponent, UnitStatsComponent, WeaponBlueprintId>();
        for (auto entity : view) {
            auto& transform = view.get<TransformComponent>(entity);
            auto& stats = view.get<UnitStatsComponent>(entity);
            stats.sprinting = false;   // lo rimette TickSprint piu' sotto se si corre davvero

            if (scene.GetRegistry().all_of<VaultComponent>(entity)) {
                ProcessVaulting(scene, physicsSystem, entity, deltaTime);
                continue;
            }
            if (scene.GetRegistry().all_of<TurretMountComponent>(entity)) continue;   // dentro una torretta: la posizione la tiene TurretSystem
            if (PushOutOfWalls(scene, transform.Position)) physicsSystem.SetBodyPosition(scene, entity, transform.Position);   // dentro un muro: fuori

            // Accovacciamento: CTRL tenuto (transizione di ~0,15 s)
            auto& crouch = scene.GetRegistry().get_or_emplace<CrouchComponent>(entity);
            const bool wantCrouch = Input::IsKeyPressed(GLFW_KEY_LEFT_CONTROL) || Input::IsKeyPressed(GLFW_KEY_RIGHT_CONTROL);
            crouch.amount = std::clamp(crouch.amount + (wantCrouch ? 1.0f : -1.0f) * deltaTime * 7.0f, 0.0f, 1.0f);

            if (Input::IsKeyPressed(GLFW_KEY_SPACE) && Input::IsKeyPressed(GLFW_KEY_W) && crouch.amount < 0.5f) {
                glm::vec3 peakPos, targetPos;
                bool isClimbing = false;
                float duration = 0.35f;

                if (CheckVaultObstacle(scene, entity, peakPos, targetPos, isClimbing, duration)) {
                    auto& vault = scene.GetRegistry().emplace<VaultComponent>(entity);
                    vault.isVaulting = true;
                    vault.vaultTimer = 0.0f;
                    vault.vaultDuration = duration;
                    vault.isClimbing = isClimbing;
                    vault.startPos = transform.Position;
                    vault.peakPos = peakPos;
                    vault.targetPos = targetPos;

                    SUN_CORE_INFO(isClimbing ? "ARRAMPICATA AVVIATA!" : "SCAVALCO RAPIDO AVVIATO!");
                    continue;
                }
            }

            const auto* moveBuff = scene.GetRegistry().try_get<FactionBuffComponent>(entity);
            const bool ignoreSlows = moveBuff && moveBuff->ignoreSlows;   // "MOVE MOVE MOVE!": niente rallentamenti
            const float slow = ignoreSlows ? std::max(1.0f, stats.speedModifier) : stats.speedModifier;   // mira
            float moveSpeed = (stats.baseSpeed > 0.1f) ? (stats.baseSpeed * slow) : 5.0f;
            if (!ignoreSlows) moveSpeed *= CarrySpeedFactor(stats);   // peso addosso rispetto alla capacita' di trasporto
            // Passiva dell'arma bianca in mano (es. coltello del pighcib: +5%)
            if (const auto* inv = scene.GetRegistry().try_get<InventoryComponent>(entity)) moveSpeed *= inv->HeldSpeedMultiplier();
            moveSpeed *= 1.0f - 0.5f * crouch.amount;   // accovacciato: meta' velocita'
            if (const auto* buff = scene.GetRegistry().try_get<FactionBuffComponent>(entity)) moveSpeed *= buff->moveSpeedMult;   // HUNGRY!
            if (const auto* boost = scene.GetRegistry().try_get<SpeedBoostComponent>(entity)) moveSpeed *= boost->mult;          // zaino energetico
            if (const auto* run = scene.GetRegistry().try_get<RunSpeedComponent>(entity)) moveSpeed *= run->mult;               // Incursione Profonda
            if (const auto* cry = scene.GetRegistry().try_get<WarCryComponent>(entity)) moveSpeed *= cry->mult;              // Gruuk

            glm::vec3 moveDir{ 0.0f };
            if (Input::IsKeyPressed(GLFW_KEY_W)) moveDir.z -= 1.0f;
            if (Input::IsKeyPressed(GLFW_KEY_S)) moveDir.z += 1.0f;
            if (Input::IsKeyPressed(GLFW_KEY_A)) moveDir.x -= 1.0f;
            if (Input::IsKeyPressed(GLFW_KEY_D)) moveDir.x += 1.0f;

            bool isMoving = glm::length(moveDir) > 0.001f;
            // Corsa: SHIFT + avanti, non mirando e non accovacciati. Consuma stamina in base al carico.
            const bool wantSprint = isMoving && Input::IsKeyPressed(GLFW_KEY_LEFT_SHIFT) && Input::IsKeyPressed(GLFW_KEY_W)
                && !Input::IsKeyPressed(GLFW_KEY_S) && crouch.amount < 0.3f && !Input::IsMouseButtonPressed(GLFW_MOUSE_BUTTON_RIGHT);
            if (stats.momentumBonus > 0.0f) {
                // Slancio (Feral Pig): niente corsa con SHIFT, la velocita' sale andando dritti in avanti
                TickSprint(stats, false, deltaTime);
                const bool straight = isMoving && Input::IsKeyPressed(GLFW_KEY_W) && !Input::IsKeyPressed(GLFW_KEY_S) && crouch.amount < 0.3f;
                const glm::mat4 yawRot = glm::rotate(glm::mat4(1.0f), glm::radians(transform.AimYaw), glm::vec3(0.0f, 1.0f, 0.0f));
                const glm::vec3 wdir = isMoving ? glm::vec3(yawRot * glm::vec4(glm::normalize(moveDir), 0.0f)) : glm::vec3(0.0f);
                moveSpeed *= FeralCharge::TickMomentum(scene.GetRegistry(), entity, stats, wdir, straight, deltaTime);
                if (const auto* mom = scene.GetRegistry().try_get<MomentumComponent>(entity)) stats.sprinting = mom->value > 0.45f;
            }
            else if (TickSprint(stats, wantSprint, deltaTime)) moveSpeed *= kSprintSpeedMult;
            const glm::vec3 posBeforeMove = transform.Position;   // FIX #21: ultima posizione valida del frame

            transform.Rotation.x = 0.0f;
            transform.Rotation.z = 0.0f;

            if (isMoving) {
                moveDir = glm::normalize(moveDir);

                glm::mat4 rotMat = glm::rotate(glm::mat4(1.0f), glm::radians(transform.AimYaw), glm::vec3(0.0f, 1.0f, 0.0f));
                glm::vec3 worldMove = glm::vec3(rotMat * glm::vec4(moveDir, 0.0f));
                moveSpeed *= Morale::MoveMult(scene.GetRegistry(), entity, worldMove);   // morale: soppresso piu' lento, in rotta +30% allontanandosi dal nemico
                if (const auto* sl = scene.GetRegistry().try_get<SlowComponent>(entity)) moveSpeed *= sl->mult;   // tagliola, filo spinato

                glm::vec3 nextPosX = transform.Position;
                nextPosX.x += worldMove.x * moveSpeed * deltaTime;
                if (!CheckWallCollision(scene, nextPosX, transform.Position.y)) {
                    transform.Position.x = nextPosX.x;
                }

                glm::vec3 nextPosZ = transform.Position;
                nextPosZ.z += worldMove.z * moveSpeed * deltaTime;
                if (!CheckWallCollision(scene, nextPosZ, transform.Position.y)) {
                    transform.Position.z = nextPosZ.z;
                }

                transform.Rotation.y = LerpAngle(transform.Rotation.y, transform.AimYaw, 15.0f * deltaTime);
                m_WalkAnimTimer += deltaTime * moveSpeed * 2.5f;
            }
            else {
                m_WalkAnimTimer = glm::mix(m_WalkAnimTimer, 0.0f, 10.0f * deltaTime);
                transform.Rotation.y = LerpAngle(transform.Rotation.y, transform.AimYaw, 15.0f * deltaTime);
            }

            // Scatto dell'attacco pesante (lancia): spinta in avanti che si ferma contro i muri
            if (auto* melee = scene.GetRegistry().try_get<MeleeStateComponent>(entity); melee && melee->lungeTimer > 0.0f) {
                const float dt = std::min(deltaTime, melee->lungeTimer);
                melee->lungeTimer -= deltaTime;
                glm::vec3 nx = transform.Position; nx.x += melee->lungeVelocity.x * dt;
                if (!CheckWallCollision(scene, nx, transform.Position.y)) transform.Position.x = nx.x;
                glm::vec3 nz = transform.Position; nz.z += melee->lungeVelocity.z * dt;
                if (!CheckWallCollision(scene, nz, transform.Position.y)) transform.Position.z = nz.z;
            }

            // FIX #21: nessun terreno sotto (bordo mappa) -> annulla lo spostamento orizzontale di
            // questo frame e mantieni Y, invece di teletrasportare a y=0.
            // appoggio misurato sotto il baricentro (0.15 m), non su tutto l'ingombro: prima bastava sfiorare un gradino di
            // 45 cm (gradino di tiro, scalini) per restare sospesi alla sua altezza accanto al blocco
            if (auto groundY = GetGroundHeightAt(scene, transform.Position, transform.Position.y, 0.15f)) {
                transform.Position.y = glm::mix(transform.Position.y, *groundY, 20.0f * deltaTime);
            }
            else {
                transform.Position.x = posBeforeMove.x;
                transform.Position.z = posBeforeMove.z;
            }

            physicsSystem.SetBodyPosition(scene, entity, transform.Position);

            // Ostacoli alberi
            auto treeView = scene.GetRegistry().view<TreeObstacleTag, TransformComponent>();
            for (auto treeEntity : treeView) {
                const auto& treeTrans = treeView.get<TransformComponent>(treeEntity);
                glm::vec2 playerXZ(transform.Position.x, transform.Position.z);
                glm::vec2 treeXZ(treeTrans.Position.x, treeTrans.Position.z);

                float minDist = 0.75f;
                float dist = glm::distance(playerXZ, treeXZ);

                if (dist < minDist && dist > 0.0001f) {
                    glm::vec2 pushDir = glm::normalize(playerXZ - treeXZ);
                    glm::vec2 correctedPos = treeXZ + pushDir * minDist;
                    transform.Position.x = correctedPos.x;
                    transform.Position.z = correctedPos.y;
                    physicsSystem.SetBodyPosition(scene, entity, transform.Position);
                }
            }

            // Animazione scheletro
            if (scene.GetRegistry().all_of<SkeletonComponent>(entity)) {
                auto& skel = scene.GetRegistry().get<SkeletonComponent>(entity);
                float legAngle = isMoving ? std::sin(m_WalkAnimTimer) * 30.0f : 0.0f;

                for (auto& block : skel.data.blocks) {
                    if (block.name == "Leg_L") {
                        block.jointRotation.x = legAngle;
                    }
                    else if (block.name == "Leg_R") {
                        block.jointRotation.x = -legAngle;
                    }
                    else if (block.name == "Arm_R" || block.name == "Arm_L") {
                        float armSwing = isMoving ? (block.name == "Arm_R" ? legAngle * 0.3f : -legAngle * 0.3f) : 0.0f;
                        block.jointRotation.x = -transform.AimPitch + armSwing;
                    }
                    else if (block.name == "Head") {
                        block.jointRotation.x = -transform.AimPitch * 0.5f;
                    }
                }
                ApplyCrouchPose(skel, crouch);
            }
        }

        // -------------------------------------------------------------------------
        // 2. GESTORE PASSI GLOBALE CON LIMITATORE DI PROSSIMITA' (MAX 10)
        // -------------------------------------------------------------------------
        struct FootstepCandidate {
            entt::entity entity;
            float distanceToPlayer;
            SurfaceType surface;
            glm::vec3 position;
            bool isPlayer;
        };

        std::vector<FootstepCandidate> candidates;

        glm::vec3 playerPos(0.0f);
        auto playerSearch = scene.GetRegistry().view<PlayerTag, TransformComponent>();
        for (auto pEnt : playerSearch) {
            playerPos = playerSearch.get<TransformComponent>(pEnt).Position;
            break;
        }

        auto footstepView = scene.GetRegistry().view<TransformComponent, FootstepComponent>();
        for (auto entity : footstepView) {
            auto& trans = footstepView.get<TransformComponent>(entity);
            auto& footstep = footstepView.get<FootstepComponent>(entity);
            bool isPlayer = scene.GetRegistry().all_of<PlayerTag>(entity);

            float distMoved = glm::distance(trans.Position, footstep.lastPosition);
            bool isMoving = (distMoved > 0.001f);
            footstep.lastPosition = trans.Position;

            if (isMoving) {
                footstep.stepTimer += deltaTime;
                if (footstep.stepTimer >= footstep.stepInterval) {
                    footstep.stepTimer = 0.0f;
                    float distToPlayer = isPlayer ? 0.0f : glm::distance(trans.Position, playerPos);

                    if (isPlayer || distToPlayer <= 25.0f) {
                        candidates.push_back({ entity, distToPlayer, footstep.currentSurface, trans.Position, isPlayer });
                    }
                }
            }
            else {
                footstep.stepTimer = footstep.stepInterval * 0.8f;
            }
        }

        // Ordina i candidati per vicinanza al giocatore
        std::sort(candidates.begin(), candidates.end(), [](const FootstepCandidate& a, const FootstepCandidate& b) {
            return a.distanceToPlayer < b.distanceToPlayer;
        });

        // Riproduce il suono solo per i primi 10 nemici/giocatore più vicini
        constexpr int MAX_AUDIBLE_FOOTSTEPS = 10;
        int count = std::min(static_cast<int>(candidates.size()), MAX_AUDIBLE_FOOTSTEPS);

        for (int i = 0; i < count; ++i) {
            const auto& cand = candidates[i];
            // Passo come evento di sensazione: il gioco sceglie suono e peso in base al corpo (pighcib, vanguard...)
            { FeelEvent fe; fe.kind = FeelKind::Step; fe.pos = cand.position; fe.source = static_cast<std::uint32_t>(cand.entity);
              fe.variant = static_cast<int>(cand.surface); EmitFeel(fe); }
            if (FeelAudioActive()) continue;
            float volume = 0.0f;

            if (cand.isPlayer) {
                volume = 0.85f * volumeSFX;
            }
            else {
                float attenuation = std::clamp(1.0f - (cand.distanceToPlayer / 25.0f), 0.0f, 1.0f);
                volume = attenuation * 0.65f * volumeSFX;
            }

            PlayFootstep(audioEngine, sfxGroup, cand.surface, cand.position, cand.isPlayer, volume);
        }
    }
    };
}