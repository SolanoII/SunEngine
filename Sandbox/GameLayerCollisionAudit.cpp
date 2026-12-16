// Banco delle collisioni: durante una partita di prova misura dove stanno davvero i piedi delle unita' rispetto a
// quello che si vede (terreno vero coi crateri, cime dei blocchi) e se qualcuno e' dentro un muro.
//
//   SUN_TEST_COLLISION=<file>   scrive il riepilogo (si aggiorna ogni 5 s); da usare con SUN_TEST_VSBOT
//   SUN_TEST_NORENDER=1         niente grafica (molto piu' veloce)
//   SUN_OLD_COLLISION=1         appoggio e collisioni di prima, per il confronto
//
// Per ogni unita' viva, ogni 0,25 s: "a mezz'aria" se i piedi sono piu' di 25 cm sopra il terreno visibile sotto di
// lei, "sprofondata" se piu' di 25 cm sotto, "nel muro" se il corpo (raggio 25 cm) entra in un blocco che non e' un
// gradino. Alla prima comparsa di un'unita' si guarda anche se e' nata dentro un muro.
#include "GameLayer.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Scene/TerrainShape.h"
#include <GLFW/glfw3.h>
#include <glm/gtc/matrix_transform.hpp>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <unordered_set>

namespace SunEngine {

    namespace {
        struct AuditTotals {
            long samples = 0, floating = 0, sunk = 0, inWall = 0;
            long spawns = 0, spawnInWall = 0, spawnFloating = 0;
            float worstFloat = 0.0f, worstSink = 0.0f;
            glm::vec3 worstFloatAt{ 0.0f }, worstSinkAt{ 0.0f }, wallAt{ 0.0f };
        };
    }

    void GameLayer::UpdateCollisionAudit(float dt) {
        static const char* out = std::getenv("SUN_TEST_COLLISION");
        if (!out || !*out || m_GameState != GameState::Gameplay) return;
        static AuditTotals T;
        static std::unordered_set<entt::entity> seen;
        static float tick = 0.0f, t = 0.0f, nextWrite = 5.0f;
        t += dt; tick += dt;
        if (tick < 0.25f) return;
        tick = 0.0f;
        auto& reg = m_Scene.GetRegistry();
        const TerrainShape* ts = reg.ctx().find<TerrainShape>();

        auto visibleGround = [&](const glm::vec3& p, float feet) {
            float g = -1e9f;
            if (ts && ts->Contains(p.x, p.z)) g = ts->HeightAt(p.x, p.z);
            for (auto b : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                if (ts && reg.all_of<TerrainPieceTag>(b)) continue;
                const auto& col = reg.get<ColliderComponent>(b); const auto& bt = reg.get<TransformComponent>(b);
                const glm::vec3 half = col.halfExtents * bt.Scale, c = GetColliderWorldCenter(bt, col);
                const glm::vec3 mn = c - half, mx = c + half;
                if (p.x + 0.15f < mn.x || p.x - 0.15f > mx.x || p.z + 0.15f < mn.z || p.z - 0.15f > mx.z) continue;
                if (mx.y <= feet + 0.6f) g = std::max(g, mx.y);
            }
            return g;
        };
        auto inWall = [&](const glm::vec3& p, float feet) {
            for (auto b : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                if (ts && reg.all_of<TerrainPieceTag>(b)) continue;
                const auto& col = reg.get<ColliderComponent>(b); const auto& bt = reg.get<TransformComponent>(b);
                const glm::vec3 half = col.halfExtents * bt.Scale, c = GetColliderWorldCenter(bt, col);
                const glm::vec3 mn = c - half, mx = c + half;
                if (mx.y <= feet + 0.6f || mn.y >= feet + 1.6f) continue;
                const float r = 0.25f;
                if (p.x + r > mn.x && p.x - r < mx.x && p.z + r > mn.z && p.z - r < mx.z) return true;
            }
            return false;
        };

        for (auto e : reg.view<TransformComponent, HealthComponent, UnitStatsComponent>(entt::exclude<CorpseComponent, NetGhostComponent, TrainingDummyComponent, PlayerTag>)) {   // il giocatore di prova lo muove il banco, non il gioco
            if (reg.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
            const auto& tr = reg.get<TransformComponent>(e);
            float feet = tr.Position.y;
            if (const auto* col = reg.try_get<ColliderComponent>(e)) feet += (col->localCenterOffset.y - col->halfExtents.y) * tr.Scale.y;
            if (reg.all_of<VaultComponent>(e)) continue;   // in volo per uno scavalcamento: e' giusto
            const float g = visibleGround(tr.Position, feet);
            if (g < -1e8f) continue;
            const float gap = feet - g;
            const bool wall = inWall(tr.Position, feet);
            ++T.samples;
            if (gap > 0.25f) { ++T.floating; if (gap > T.worstFloat) { T.worstFloat = gap; T.worstFloatAt = tr.Position; } }
            static int dbg = 0;
            if ((gap > 0.25f || gap < -0.25f || wall) && dbg < 60 && std::getenv("SUN_TEST_COLLISION_DBG")) {
                ++dbg;
                const auto gq = GetGroundHeightAt(m_Scene, glm::vec3(tr.Position.x, feet, tr.Position.z), feet, 0.15f);
                const auto* uid = reg.try_get<UnitBlueprintId>(e);
                const auto* fc = reg.try_get<FallComponent>(e);
                SUN_CORE_INFO("[audit] {0} pos ({1:.2f},{2:.2f},{3:.2f}) piedi {4:.2f} vero {5:.2f} query {6:.2f} muro {7} player {8} bot {9} orda {10} vy {11:.2f}",
                    uid ? uid->id : std::string("?"), tr.Position.x, tr.Position.y, tr.Position.z, feet, g, gq ? *gq : -99.0f, wall,
                    reg.all_of<PlayerTag>(e), reg.all_of<BotBrainComponent>(e), reg.all_of<HordeAgentComponent>(e), fc ? fc->vy : -1.0f);
            }
            if (gap < -0.25f) { ++T.sunk; if (-gap > T.worstSink) { T.worstSink = -gap; T.worstSinkAt = tr.Position; } }
            if (wall) { ++T.inWall; T.wallAt = tr.Position; }
            if (seen.insert(e).second) {
                ++T.spawns;
                if (wall) ++T.spawnInWall;
                if (gap > 0.25f || gap < -0.25f) ++T.spawnFloating;
            }
        }
        if (t >= nextWrite) {
            nextWrite += 5.0f;
            if (FILE* f = std::fopen(out, "w")) {
                const double n = std::max(1L, T.samples);
                std::fprintf(f, "mappa %s  t=%.0fs  collisioni %s\n", (m_VsBotActive ? m_VsBotMap : m_SelectedMapId).c_str(), t, CollisionLegacy() ? "VECCHIE" : "NUOVE");
                std::fprintf(f, "campioni %ld\n", T.samples);
                std::fprintf(f, "a mezz'aria (>25 cm) %ld  %.1f%%   peggiore %.2f m a (%.1f, %.1f, %.1f)\n", T.floating, 100.0 * T.floating / n, T.worstFloat, T.worstFloatAt.x, T.worstFloatAt.y, T.worstFloatAt.z);
                std::fprintf(f, "sprofondate (>25 cm) %ld  %.1f%%   peggiore %.2f m a (%.1f, %.1f, %.1f)\n", T.sunk, 100.0 * T.sunk / n, T.worstSink, T.worstSinkAt.x, T.worstSinkAt.y, T.worstSinkAt.z);
                std::fprintf(f, "dentro un muro %ld  %.1f%%   ultimo a (%.1f, %.1f, %.1f)\n", T.inWall, 100.0 * T.inWall / n, T.wallAt.x, T.wallAt.y, T.wallAt.z);
                std::fprintf(f, "nascite %ld: dentro un muro %ld, a quota sbagliata %ld\n", T.spawns, T.spawnInWall, T.spawnFloating);
                std::fclose(f);
            }
        }
    }
}

// ------------------------------------------------------------------------------------------ banco dei percorsi
// Camminatori (bot di razze diverse e il giocatore, mosso coi tasti) su percorsi scelti per mettere alla prova il
// terreno: attraverso ogni cratere (giu' nella conca e su per l'orlo), su e giu' per gli argini (dune), lungo le trincee
// sulle passerelle, e a caso. Per ogni percorso: arrivato, bloccato o fuori tempo; per ogni passo: piedi rispetto alla
// superficie che si vede, corpo dentro un muro, scatti di quota. In piu' due prove del terreno: quanto la griglia segue
// le mesh e quanto i raggi (proiettili, linee di vista) colpiscono dove serve.
//
//   SUN_TEST_WALK=<mappa>  SUN_TEST_WALK_OUT=<file>  [SUN_TEST_SECONDS=400]  [SUN_TEST_WALK_VIDEO=<mp4> riprende il camminatore 0]
#include "Engine/Core/Input.h"
#include "Engine/Core/Random.h"
#include <map>
#include <random>

namespace SunEngine {

    namespace {
        struct WalkRoute { glm::vec3 from, to; std::string kind; };
        struct Walker {
            entt::entity e = entt::null;
            bool player = false;
            int route = -1;
            std::vector<glm::vec3> path;
            float t = 0.0f, limit = 0.0f, bestDist = 1e9f, sinceProgress = 0.0f, lastY = 0.0f;
            glm::vec3 anchor{ 0.0f };
            bool repathed = false;
            std::string name = "giocatore";
            glm::vec3 afterMove{ 0.0f };
            glm::vec3 lastPush{ 0.0f };
        };
        struct WalkStats {
            int routes = 0, ok = 0, stuck = 0, timeout = 0, nopath = 0;
            long samples = 0, floating = 0, sunk = 0, wall = 0, jumps = 0;
            float worstFloat = 0.0f, worstSink = 0.0f, maxJump = 0.0f, timeSum = 0.0f;
        };
    }

    void GameLayer::UpdateWalkTest(float dt) {
        static const char* map = std::getenv("SUN_TEST_WALK");
        if (!map || !*map) return;
        static int stage = 0, frames = 0;
        static std::vector<WalkRoute> routes;
        static size_t nextRoute = 0;
        static std::vector<Walker> walkers;
        static std::map<std::string, WalkStats> stats;
        static std::vector<std::string> failures;
        static std::string gridReport, rayReport;
        static std::vector<std::string> rayFails;
        static std::vector<float> bankRise;
        static float clock = 0.0f;
        static const float total = std::getenv("SUN_TEST_SECONDS") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_SECONDS"))) : 400.0f;
        auto& reg = m_Scene.GetRegistry();

        if (stage == 0) {
            if (m_GameState != GameState::MainMenu || ++frames < 40) return;
            m_UseAnimatedPlayer = true;
            TrainedUnit me{ "Camminatore", "kingship_recruit", glm::vec4(0.5f) };
            me.ApplyDefaultLoadout();
            m_PlayerRoster.push_back(me);
            m_SelectedSquadIndices = { static_cast<int>(m_PlayerRoster.size()) - 1 };
            m_SelectedVaultIndex = m_SelectedSquadIndices[0];
            m_SelectedMapId = map;
            m_SelectedEventIndex = 1;
            StartDeployment(0);
            stage = 1;
            return;
        }
        if (m_GameState != GameState::Gameplay) return;
        const TerrainShape* ts = reg.ctx().find<TerrainShape>();
        std::mt19937 rng(1234);
        auto rnd = [&](float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); };
        auto snap = [&](glm::vec3 p, bool& ok) {
            p.y = ts && ts->Contains(p.x, p.z) ? ts->HeightAt(p.x, p.z) : p.y;
            const glm::vec3 q = m_NavQuery.GetNearestValidPoint(p + glm::vec3(0.0f, 0.3f, 0.0f));
            ok = glm::length(glm::vec2(q.x - p.x, q.z - p.z)) < 2.0f;
            if (ok) {   // dentro l'arena (raggiungibile dal centro) e non dentro un blocco
                static glm::vec3 hub(1e9f);
                if (hub.x > 1e8f) hub = m_NavQuery.GetNearestValidPoint(reg.valid(m_PlayerEntity) ? reg.get<TransformComponent>(m_PlayerEntity).Position : glm::vec3(0.0f));   // dove nasce il giocatore: di sicuro dentro l'arena
                const auto pth = m_NavQuery.FindPath(hub, q);
                if (pth.empty() || glm::length(glm::vec2(pth.back().x - q.x, pth.back().z - q.z)) > 1.0f) ok = false;
                else if (MovementSystem::OverlapsBlocks(m_Scene, glm::vec3(q.x, ts && ts->Contains(q.x, q.z) ? ts->HeightAt(q.x, q.z) : q.y, q.z), 0.35f, 1.7f)) ok = false;
            }
            return q;
        };

        if (stage == 1) {
            m_WalkTestActive = true;
            // ---- percorsi
            if (ts) for (const auto& c : ts->craters) {
                const float R = TerrainShape::kOuterR * c.s + 1.2f;
                for (int k = 0; k < 2; ++k) {
                    const float a = rnd(0.0f, 6.2832f) + k * 1.5708f;
                    const glm::vec3 d(std::cos(a), 0.0f, std::sin(a)), cc(c.c.x, 0.0f, c.c.y);
                    bool ok1, ok2;
                    const glm::vec3 p0 = snap(cc - d * R, ok1), p1 = snap(cc + d * R, ok2);
                    if (ok1 && ok2) routes.push_back({ p0, p1, "cratere" });
                }
            }
            std::vector<const MapPropSpawn*> banks, boards;
            for (const auto& ps : m_CurrentMapData.props) {
                if (ps.id == "earth_bank") banks.push_back(&ps);
                if (ps.id == "duckboard") boards.push_back(&ps);
            }
            const size_t bankStep = std::max<size_t>(1, banks.size() / 40);
            for (size_t i = 0; i < banks.size(); i += bankStep) {
                const auto& ps = *banks[i];
                const glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(ps.yawDegrees), glm::vec3(0, 1, 0));
                const glm::vec3 n = glm::vec3(rot * glm::vec4(0, 0, 1, 0));
                const float half = 3.5f * ps.scale.z;
                const glm::vec3 c(ps.position.x, 0.0f, ps.position.z);
                const float hA = ts ? ts->HeightAt(c.x + n.x * (half - 0.4f), c.z + n.z * (half - 0.4f)) : 0.0f;
                const float hB = ts ? ts->HeightAt(c.x - n.x * (half - 0.4f), c.z - n.z * (half - 0.4f)) : 0.0f;
                const glm::vec3 crestDir = hA > hB ? n : -n;   // dove la terra e' alta (verso il muro)
                bool ok1, ok2;
                const glm::vec3 foot = snap(c - crestDir * (half + 1.5f), ok1);
                // la cima raggiungibile: dal piede verso il colmo finche' non c'e' un muro (gli argini di bordo poggiano su muri nascosti)
                glm::vec3 reach = c - crestDir * half;
                for (float s2 = -half; s2 <= half - 0.4f; s2 += 0.2f) {
                    glm::vec3 p = c + crestDir * s2;
                    if (!ts || !ts->Contains(p.x, p.z)) break;
                    p.y = ts->HeightAt(p.x, p.z);
                    if (MovementSystem::OverlapsBlocks(m_Scene, p, 0.45f, 1.7f)) {
                        if (std::getenv("SUN_TEST_WALK_BANKDBG") && rayFails.size() < 80) {
                            char b4[300];
                            std::string bl;
                            for (auto bb : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                                if (reg.all_of<TerrainPieceTag>(bb)) continue;
                                const auto& col = reg.get<ColliderComponent>(bb); const auto& bt = reg.get<TransformComponent>(bb);
                                const glm::vec3 hf = col.halfExtents * bt.Scale, cc2 = GetColliderWorldCenter(bt, col);
                                const glm::vec3 mn = cc2 - hf, mx = cc2 + hf;
                                if (mx.y <= p.y + 0.05f || mn.y >= p.y + 1.7f) continue;
                                if (p.x + 0.45f > mn.x && p.x - 0.45f < mx.x && p.z + 0.45f > mn.z && p.z - 0.45f < mx.z) {
                                    char b5[100]; std::snprintf(b5, sizeof(b5), " [%.1f,%.1f,%.1f]-[%.1f,%.1f,%.1f]", mn.x, mn.y, mn.z, mx.x, mx.y, mx.z); bl += b5;
                                }
                            }
                            std::snprintf(b4, sizeof(b4), "argine (%.1f,%.1f) yaw %.0f scala (%.2f,%.2f,%.2f) hA %.2f hB %.2f: fermo a s=%.1f quota %.2f, blocchi:", ps.position.x, ps.position.z, ps.yawDegrees, ps.scale.x, ps.scale.y, ps.scale.z, hA, hB, s2, p.y);
                            rayFails.push_back(std::string(b4) + bl);
                        }
                        break;
                    }
                    reach = p;
                }
                const glm::vec3 crest = snap(reach - crestDir * 0.2f, ok2);
                if (ok2) bankRise.push_back(crest.y - (ts ? ts->top : 0.0f));
                if (ok1 && ok2) { routes.push_back({ foot, crest, "argine" }); routes.push_back({ crest, foot, "argine" }); }
            }
            for (int k = 0; k < 24 && boards.size() > 1; ++k) {
                const auto* a = boards[static_cast<size_t>(rnd(0.0f, 0.999f) * boards.size())];
                const auto* b = boards[static_cast<size_t>(rnd(0.0f, 0.999f) * boards.size())];
                if (glm::distance(a->position, b->position) < 6.0f || glm::distance(a->position, b->position) > 30.0f) continue;
                bool ok1, ok2;
                const glm::vec3 p0 = snap(a->position, ok1), p1 = snap(b->position, ok2);
                if (ok1 && ok2) routes.push_back({ p0, p1, "trincea" });
            }
            const glm::vec2 hs = ts ? ts->halfSize - glm::vec2(4.0f) : glm::vec2(40.0f);
            for (int k = 0, made = 0; k < 400 && made < 40; ++k) {
                bool ok1, ok2;
                const glm::vec3 p0 = snap(glm::vec3(rnd(-hs.x, hs.x), 0.0f, rnd(-hs.y, hs.y)), ok1);
                const glm::vec3 p1 = snap(glm::vec3(rnd(-hs.x, hs.x), 0.0f, rnd(-hs.y, hs.y)), ok2);
                const float d = glm::distance(p0, p1);
                if (!ok1 || !ok2 || d < 10.0f || d > 45.0f) continue;
                routes.push_back({ p0, p1, "a caso" }); ++made;
            }
            std::shuffle(routes.begin(), routes.end(), rng);
            // il camminatore 0 (quello ripreso) parte da un cratere e poi da un argine
            std::stable_partition(routes.begin(), routes.end(), [](const WalkRoute& r) { return r.kind == "cratere"; });
            // ---- camminatori: il giocatore + bot di razze diverse
            static const char* kUnits[] = { "kingship_recruit", "vanguard_defender", "vrepighs_tusker", "sciame_sciamante", "sciame_predone",
                                            "vrepighs_feral_pig", "kingship_footman", "sciame_artigliante", "vanguard_konrad", "vrepighs_pighcib" };
            Walker pw; pw.e = m_PlayerEntity; pw.player = true; walkers.push_back(pw);
            for (int i = 0; i < 10; ++i) {
                if (!BlueprintManager::Get().GetUnit(kUnits[i])) continue;
                TrainedUnit u{ kUnits[i], kUnits[i], glm::vec4(0.5f, 0.48f, 0.44f, 1.0f) };
                u.ApplyDefaultLoadout();
                const glm::vec3 at = routes.empty() ? glm::vec3(0.0f) : routes[(i + 1) % routes.size()].from;
                Walker w; w.name = kUnits[i]; w.e = SpawnBot(u, 0, at, 0.0f, -1);
                if (w.e != entt::null) walkers.push_back(w);
            }
            // ---- precisione della griglia: punti a caso sulle mesh dei prop di terra
            if (ts && ts->grid.Valid()) {
                std::vector<float> errs, arenaErrs;
                int above = 0;
                float worstErr = 0.0f;
                glm::vec3 worstAt(0.0f);
                for (auto e : reg.view<TransformComponent, BlockModelComponent>()) {
                    const BlockModel* bm = reg.get<BlockModelComponent>(e).model;
                    if (!bm || !bm->mesh || (bm->id != "crater" && bm->id != "earth_bank")) continue;
                    const glm::mat4 M = reg.get<TransformComponent>(e).GetTransform();
                    for (const auto& mesh : bm->mesh->meshes) {
                        if (mesh.indices.size() < 3) continue;
                        for (int k = 0; k < 40; ++k) {
                            const size_t tri = static_cast<size_t>(rnd(0.0f, 0.999f) * (mesh.indices.size() / 3)) * 3;
                            const glm::vec3 A = glm::vec3(M * glm::vec4(mesh.vertices[mesh.indices[tri]].Position, 1.0f));
                            const glm::vec3 B = glm::vec3(M * glm::vec4(mesh.vertices[mesh.indices[tri + 1]].Position, 1.0f));
                            const glm::vec3 C = glm::vec3(M * glm::vec4(mesh.vertices[mesh.indices[tri + 2]].Position, 1.0f));
                            const glm::vec3 nn = glm::cross(B - A, C - A);
                            if (glm::length(nn) < 1e-9f || std::abs(nn.y) / glm::length(nn) < 0.2f) continue;
                            float u = rnd(0.0f, 1.0f), v = rnd(0.0f, 1.0f);
                            if (u + v > 1.0f) { u = 1.0f - u; v = 1.0f - v; }
                            const glm::vec3 P = A + (B - A) * u + (C - A) * v;
                            if (!ts->Contains(P.x, P.z)) continue;
                            const float diff = ts->HeightAt(P.x, P.z) - P.y;
                            if (diff > 0.1f) { ++above; continue; }   // sotto un'altra superficie (argini accostati): non conta
                            errs.push_back(std::abs(diff));
                            const bool inArena = std::abs(P.x) <= ts->halfSize.x && std::abs(P.z) <= ts->halfSize.y;
                            if (inArena) arenaErrs.push_back(std::abs(diff));
                            if (std::abs(diff) > worstErr) { worstErr = std::abs(diff); worstAt = P; }
                        }
                    }
                }
                std::sort(errs.begin(), errs.end());
                if (!errs.empty()) {
                    char b[256];
                    std::snprintf(b, sizeof(b), "griglia del terreno contro le mesh: %zu punti, scarto mediano %.3f m, 95%% entro %.3f m, massimo %.3f m (%d punti coperti da un'altra superficie)",
                        errs.size(), errs[errs.size() / 2], errs[errs.size() * 95 / 100], errs.back(), above);
                    gridReport = b;
                    std::sort(arenaErrs.begin(), arenaErrs.end());
                    if (!arenaErrs.empty()) {
                        std::snprintf(b, sizeof(b), "  dentro l'arena: %zu punti, 99%% entro %.3f m, massimo %.3f m; peggiore in assoluto a (%.1f, %.2f, %.1f)",
                            arenaErrs.size(), arenaErrs[arenaErrs.size() * 99 / 100], arenaErrs.back(), worstAt.x, worstAt.y, worstAt.z);
                        gridReport += "\n"; gridReport += b;
                    }
                }
                // ---- raggi: TerrainShape::Raycast contro una marcia fitta (2 cm) sulla stessa superficie
                int tested = 0, agree = 0, wrongHit = 0, missed = 0;
                float worst = 0.0f;
                for (int k = 0; k < 600; ++k) {
                    glm::vec3 c(0.0f);
                    if (!ts->craters.empty() && k % 2 == 0) { const auto& cr = ts->craters[static_cast<size_t>(rnd(0.0f, 0.999f) * ts->craters.size())]; c = glm::vec3(cr.c.x, 0.0f, cr.c.y); }
                    else if (!ts->groundBoxes.empty()) { const auto& gb = ts->groundBoxes[static_cast<size_t>(rnd(0.0f, 0.999f) * ts->groundBoxes.size())]; c = glm::vec3((gb.mn.x + gb.mx.x) * 0.5f, 0.0f, (gb.mn.y + gb.mx.y) * 0.5f); }
                    else continue;
                    const float a = rnd(0.0f, 6.2832f);
                    glm::vec3 o = c - glm::vec3(std::cos(a), 0.0f, std::sin(a)) * rnd(3.0f, 9.0f);
                    if (!ts->Contains(o.x, o.z)) continue;
                    o.y = ts->HeightAt(o.x, o.z) + rnd(0.3f, 2.2f);
                    const glm::vec3 target(c.x + rnd(-2.0f, 2.0f), ts->HeightAt(c.x, c.z) + rnd(-0.6f, 1.2f), c.z + rnd(-2.0f, 2.0f));
                    const glm::vec3 d = glm::normalize(target - o);
                    const float maxD = 25.0f;
                    float tFast = 0.0f;
                    const bool hFast = ts->Raycast(o, d, maxD, tFast);
                    float tRef = -1.0f;
                    for (float t = 0.0f; t < maxD; t += 0.02f) {
                        const glm::vec3 p = o + d * t;
                        if (!ts->Contains(p.x, p.z)) break;
                        if (p.y <= ts->HeightAt(p.x, p.z)) { tRef = t; break; }
                    }
                    ++tested;
                    const bool good = (hFast && tRef >= 0.0f && std::abs(tFast - tRef) <= 0.12f) || (!hFast && tRef < 0.0f);
                    if (hFast && tRef >= 0.0f) { const float e = std::abs(tFast - tRef); worst = std::max(worst, e); if (e <= 0.12f) ++agree; else ++wrongHit; }
                    else if (!hFast && tRef < 0.0f) ++agree;
                    else if (hFast) ++wrongHit; else ++missed;
                    if (!good && rayFails.size() < 12) {
                        char b2[256];
                        const glm::vec3 pf = o + d * (hFast ? tFast : 0.0f), pr = o + d * std::max(tRef, 0.0f);
                        std::snprintf(b2, sizeof(b2), "  raggio da (%.1f,%.2f,%.1f) dir (%.2f,%.2f,%.2f): veloce %s %.2f m (%.1f,%.2f,%.1f) terreno %.2f | fitto %s %.2f m (%.1f,%.2f,%.1f)",
                            o.x, o.y, o.z, d.x, d.y, d.z, hFast ? "colpisce a" : "manca", tFast, pf.x, pf.y, pf.z, ts->HeightAt(pf.x, pf.z), tRef >= 0.0f ? "colpisce a" : "manca", tRef, pr.x, pr.y, pr.z);
                        rayFails.push_back(b2);
                    }
                }
                char b[256];
                std::snprintf(b, sizeof(b), "raggi sul terreno: %d provati, %d giusti (entro 12 cm), %d colpi sbagliati, %d terra mancata, scarto peggiore %.2f m",
                    tested, agree, wrongHit, missed, worst);
                rayReport = b;
            }
            // ---- sonda: SUN_TEST_WALK_PROBE="x,z;x,z" stampa le quote attorno ai punti (passo 0,2 m)
            if (const char* pr = std::getenv("SUN_TEST_WALK_PROBE"); pr && ts && ts->grid.Valid()) {
                std::string all(pr);
                size_t pos = 0;
                while (pos < all.size()) {
                    const size_t e2 = all.find(';', pos);
                    const std::string one = all.substr(pos, e2 == std::string::npos ? std::string::npos : e2 - pos);
                    pos = e2 == std::string::npos ? all.size() : e2 + 1;
                    float px = 0, pz = 0;
                    if (std::sscanf(one.c_str(), "%f,%f", &px, &pz) != 2) continue;
                    std::string out = "sonda " + one + "\n";
                    for (int j = -4; j <= 4; ++j) {
                        for (int i = -4; i <= 4; ++i) {
                            const float x = px + i * 0.2f, z = pz + j * 0.2f;
                            const int cx = static_cast<int>((x - ts->grid.origin.x) / ts->grid.cell), cz = static_cast<int>((z - ts->grid.origin.y) / ts->grid.cell);
                            const size_t ci = static_cast<size_t>(cz) * ts->grid.w + cx;
                            char b3[64];
                            std::snprintf(b3, sizeof(b3), "%5.2f(%5.2f/%5.2f) ", ts->HeightAt(x, z), ts->grid.carve[ci], ts->grid.add[ci]);
                            out += b3;
                        }
                        out += "\n";
                    }
                    rayFails.push_back(out);
                }
            }
            // ---- ripresa del camminatore 0 (facoltativa)
            if (const char* vid = std::getenv("SUN_TEST_WALK_VIDEO"); vid && *vid && walkers.size() > 1) {
                m_Capture.active = true;
                m_Capture.kv = { { "out", vid }, { "cam", "orbit" }, { "focus", "unit:0:0" }, { "lift", "1.0" }, { "dist", "6" }, { "pitch", "-12" },
                                 { "yawspeed", "12" }, { "smooth", "4" }, { "seconds", std::getenv("SUN_TEST_WALK_VIDEO_SECONDS") ? std::getenv("SUN_TEST_WALK_VIDEO_SECONDS") : "14" } };
                m_Capture.team[0] = { walkers[1].e };
                m_Capture.stage = 1;
                m_Capture.t = -0.5f;
                m_Capture.seconds = CaptureNum("seconds", 14.0f);
            }
            stage = 2;
            SUN_CORE_INFO("[percorsi] {0}: {1} percorsi, {2} camminatori", map, routes.size(), walkers.size());
            return;
        }

        // ---- camminata
        clock += dt;
        auto feetOf = [&](entt::entity e, const TransformComponent& t, bool player) {
            if (player) return t.Position.y;
            float f = t.Position.y;
            if (const auto* col = reg.try_get<ColliderComponent>(e)) f += (col->localCenterOffset.y - col->halfExtents.y) * t.Scale.y;
            return f;
        };
        auto visibleGround = [&](const glm::vec3& p, float feet) {
            float g = -1e9f;
            if (ts && ts->Contains(p.x, p.z)) g = ts->HeightAt(p.x, p.z);
            for (auto b : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                if (ts && reg.all_of<TerrainPieceTag>(b)) continue;
                const auto& col = reg.get<ColliderComponent>(b); const auto& bt = reg.get<TransformComponent>(b);
                const glm::vec3 half = col.halfExtents * bt.Scale, c = GetColliderWorldCenter(bt, col);
                const glm::vec3 mn = c - half, mx = c + half;
                if (p.x + 0.15f < mn.x || p.x - 0.15f > mx.x || p.z + 0.15f < mn.z || p.z - 0.15f > mx.z) continue;
                if (mx.y <= feet + 0.6f) g = std::max(g, mx.y);
            }
            return g;
        };
        auto inWall = [&](const glm::vec3& p, float feet) {
            for (auto b : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                if (ts && reg.all_of<TerrainPieceTag>(b)) continue;
                const auto& col = reg.get<ColliderComponent>(b); const auto& bt = reg.get<TransformComponent>(b);
                const glm::vec3 half = col.halfExtents * bt.Scale, c = GetColliderWorldCenter(bt, col);
                const glm::vec3 mn = c - half, mx = c + half;
                if (mx.y <= feet + 0.6f || mn.y >= feet + 1.6f) continue;
                if (p.x + 0.25f > mn.x && p.x - 0.25f < mx.x && p.z + 0.25f > mn.z && p.z - 0.25f < mx.z) return true;
            }
            return false;
        };
        bool anyBusy = false;
        Input::OnKeyReleased(GLFW_KEY_W);
        for (auto& w : walkers) {
            if (!reg.valid(w.e)) continue;
            auto* tr = reg.try_get<TransformComponent>(w.e);
            auto* hp = reg.try_get<HealthComponent>(w.e);
            if (!tr || !hp) continue;
            hp->currentHealth = hp->maxHealth;   // nessuno muore durante la prova
            if (w.route >= 0) w.lastPush = tr->Position - w.afterMove;
            // misure del passo appena fatto
            if (w.route >= 0) {
                auto& S = stats[routes[w.route].kind];
                const float feet = feetOf(w.e, *tr, w.player);
                const float g = visibleGround(tr->Position, feet);
                const float jump = std::abs(tr->Position.y - w.lastY);
                ++S.samples;
                if (g > -1e8f) {
                    const float gap = feet - g;
                    if (gap > 0.15f) {
                        ++S.floating; S.worstFloat = std::max(S.worstFloat, gap);
                        static int floatLogs = 0;
                        if (gap > 0.25f && floatLogs++ < 15) {
                            char b6[200];
                            std::snprintf(b6, sizeof(b6), "  a mezz'aria %.2f m: %s [%s] a (%.2f, %.2f, %.2f) piedi %.2f terreno %.2f griglia %.2f", gap, routes[w.route].kind.c_str(), w.name.c_str(),
                                tr->Position.x, tr->Position.y, tr->Position.z, feet, g, ts ? ts->HeightAt(tr->Position.x, tr->Position.z) : 0.0f);
                            failures.push_back(b6);
                        }
                    }
                    if (gap < -0.15f) { ++S.sunk; S.worstSink = std::max(S.worstSink, -gap); }
                }
                if (inWall(tr->Position, feet)) ++S.wall;
                if (jump > 0.35f) ++S.jumps;
                S.maxJump = std::max(S.maxJump, jump);
            }
            w.lastY = tr->Position.y;
            // fine del percorso?
            if (w.route >= 0) {
                const auto& R = routes[w.route];
                auto& S = stats[R.kind];
                w.t += dt;
                const float dist = glm::length(glm::vec2(tr->Position.x - R.to.x, tr->Position.z - R.to.z));
                if (dist < w.bestDist - 0.3f || glm::length(glm::vec2(tr->Position.x - w.anchor.x, tr->Position.z - w.anchor.z)) > 0.6f) { w.bestDist = std::min(w.bestDist, dist); w.sinceProgress = 0.0f; w.anchor = tr->Position; } else w.sinceProgress += dt;   // fermo = ne' piu' vicino ne' spostato di 60 cm in 3 s
                char where[256];
                std::snprintf(where, sizeof(where), "%s [%s] da (%.1f, %.1f) a (%.1f, %.1f), fermo a (%.1f, %.1f, %.1f)", R.kind.c_str(), w.name.c_str(),
                    R.from.x, R.from.z, R.to.x, R.to.z, tr->Position.x, tr->Position.y, tr->Position.z);
                if (dist < 0.7f) { ++S.ok; S.timeSum += w.t; w.route = -1; }
                else if (w.sinceProgress > 3.0f && w.repathed) {
                    ++S.stuck;
                    std::string why = std::string("bloccato: ") + where;
                    char b2[200];
                    const glm::vec3 nx = w.path.empty() ? R.to : w.path.front();
                    std::snprintf(b2, sizeof(b2), " | prossimo punto (%.1f,%.2f,%.1f), %zu punti, spinta (%.3f,%.3f,%.3f)", nx.x, nx.y, nx.z, w.path.size(), w.lastPush.x, w.lastPush.y, w.lastPush.z);
                    why += b2;
                    const float feet = feetOf(w.e, *tr, w.player);
                    for (auto b : reg.view<ColliderComponent, TransformComponent>(entt::exclude<HealthComponent, CorpseComponent, PlayerTag>)) {
                        const auto& col = reg.get<ColliderComponent>(b); const auto& bt = reg.get<TransformComponent>(b);
                        const glm::vec3 half = col.halfExtents * bt.Scale, c = GetColliderWorldCenter(bt, col);
                        const glm::vec3 mn = c - half, mx = c + half;
                        if (tr->Position.x + 0.9f < mn.x || tr->Position.x - 0.9f > mx.x || tr->Position.z + 0.9f < mn.z || tr->Position.z - 0.9f > mx.z) continue;
                        if (mx.y <= feet + 0.6f || mn.y > feet + 1.7f) continue;
                        std::snprintf(b2, sizeof(b2), " | blocco %s%s [%.1f,%.1f,%.1f]-[%.1f,%.1f,%.1f]", reg.all_of<TerrainPieceTag>(b) ? "terreno " : "",
                            reg.all_of<MapBlockRuleComponent>(b) ? std::to_string(int(reg.get<MapBlockRuleComponent>(b).kind)).c_str() : "-", mn.x, mn.y, mn.z, mx.x, mx.y, mx.z);
                        why += b2;
                    }
                    failures.push_back(why); w.route = -1;
                }
                else if (w.sinceProgress > 3.0f) { w.repathed = true; w.sinceProgress = 0.0f; w.path = m_NavQuery.FindPath(tr->Position, R.to); }
                else if (w.t > w.limit) { ++S.timeout; failures.push_back(std::string("fuori tempo: ") + where); w.route = -1; }
            }
            // nuovo percorso: si parte da dove si e' (il tratto fino all'inizio conta come "a caso")
            if (w.route < 0 && nextRoute < routes.size() && clock < total - 5.0f) {
                w.route = static_cast<int>(nextRoute++);
                const auto& R = routes[w.route];
                ++stats[R.kind].routes;
                // si comincia dall'inizio del percorso: un salto pulito, come una nascita
                glm::vec3 start = MovementSystem::FindSafeSpot(m_Scene, R.from, 0.4f, 1.8f);
                if (!w.player) if (const auto* col = reg.try_get<ColliderComponent>(w.e)) start.y -= (col->localCenterOffset.y - col->halfExtents.y) * tr->Scale.y;
                tr->Position = start;
                m_PhysicsSystem.SetBodyPosition(m_Scene, w.e, start);
                w.lastY = start.y;
                w.path = m_NavQuery.FindPath(start, R.to);
                if (w.path.empty()) { ++stats[R.kind].nopath; w.route = -1; continue; }
                float len = 0.0f; glm::vec3 prev = start;
                for (const auto& p : w.path) { len += glm::distance(prev, p); prev = p; }
                w.anchor = start; w.t = 0.0f; w.limit = len / 3.0f * 2.0f + 6.0f; w.bestDist = 1e9f; w.sinceProgress = 0.0f; w.repathed = false;
            }
            if (w.route < 0) continue;
            anyBusy = true;
            // un passo verso il prossimo punto del percorso
            while (!w.path.empty() && glm::length(glm::vec2(w.path.front().x - tr->Position.x, w.path.front().z - tr->Position.z)) < 0.4f) w.path.erase(w.path.begin());
            const glm::vec3 next = w.path.empty() ? routes[w.route].to : w.path.front();
            glm::vec3 dir = next - tr->Position; dir.y = 0.0f;
            const float len = glm::length(dir);
            if (len < 1e-3f) continue;
            dir /= len;
            const float yaw = glm::degrees(std::atan2(-dir.x, -dir.z));
            if (w.player) {   // il giocatore: W e la mira verso il punto, come chi gioca
                tr->AimYaw = yaw;
                Input::OnKeyPressed(GLFW_KEY_W);
            }
            else {
                tr->Position += dir * std::min(len, 3.5f * dt);
                tr->Rotation.y = yaw;
                m_PhysicsSystem.SetBodyPosition(m_Scene, w.e, tr->Position);
            }
            w.afterMove = tr->Position;
        }

        static float nextWrite = 5.0f;
        const bool done = (!anyBusy && nextRoute >= routes.size()) || clock >= total;
        if (clock >= nextWrite || done) {
            nextWrite += 5.0f;
            const char* outPath = std::getenv("SUN_TEST_WALK_OUT");
            if (FILE* f = std::fopen(outPath && *outPath ? outPath : "percorsi.txt", "w")) {
                std::fprintf(f, "mappa %s  t=%.0fs  percorsi %zu (%zu iniziati)  collisioni %s\n", map, clock, routes.size(), nextRoute, CollisionLegacy() ? "VECCHIE" : "NUOVE");
                std::fprintf(f, "%s\n%s\n", gridReport.c_str(), rayReport.c_str());
                for (const auto& r : rayFails) std::fprintf(f, "%s\n", r.c_str());
                if (!bankRise.empty()) {
                    std::vector<float> br = bankRise; std::sort(br.begin(), br.end());
                    std::fprintf(f, "argini: cima raggiungibile a %.2f m (mediana), da %.2f a %.2f m sopra il piano, su %zu argini provati\n", br[br.size() / 2], br.front(), br.back(), br.size());
                }
                for (const auto& [kind, S] : stats) {
                    const double n = std::max(1L, S.samples);
                    std::fprintf(f, "%-8s percorsi %3d: arrivati %3d (in media %.1f s), bloccati %d, fuori tempo %d, senza strada %d | passi %ld: a mezz'aria %.2f%% (max %.2f m), sprofondati %.2f%% (max %.2f m), nel muro %.2f%%, scatti >35 cm %ld (max %.2f m)\n",
                        kind.c_str(), S.routes, S.ok, S.ok ? S.timeSum / S.ok : 0.0f, S.stuck, S.timeout, S.nopath, S.samples,
                        100.0 * S.floating / n, S.worstFloat, 100.0 * S.sunk / n, S.worstSink, 100.0 * S.wall / n, S.jumps, S.maxJump);
                }
                for (size_t i = 0; i < failures.size() && i < 60; ++i) std::fprintf(f, "  %s\n", failures[i].c_str());
                std::fclose(f);
            }
        }
        if (done && !m_Capture.recording) {
            Input::OnKeyReleased(GLFW_KEY_W);
            if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1);
        }
    }
}
