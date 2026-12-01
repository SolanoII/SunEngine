#include "MapLoader.h"
#include "../ECS/Components.h"
#include "../ECS/Tags.h"
#include "../Core/Logger/Log.h"
#include "../Navigation/NavMeshBuilder.h"
#include "../Renderer/SurfaceMaterials.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <nlohmann/json.hpp>
#include <glm/gtc/quaternion.hpp>

namespace SunEngine {

    entt::entity MapLoader::CreateBlock(Scene& scene, const glm::vec3& pos, const glm::vec3& scale, const glm::vec4& color, const glm::vec3& rotEuler) {
        auto entity = scene.CreateEntity();
        auto& trans = scene.GetRegistry().emplace<TransformComponent>(entity);
        trans.Position = pos;
        trans.Scale = scale; // Scala reale 3D
        trans.Rotation = rotEuler;

        scene.GetRegistry().emplace<MeshComponent>(entity, 0u);
        // FIX DOUBLE SCALING: halfExtents unitario (0.5f), la dimensione finale e' gestita da trans.Scale
        auto& col = scene.GetRegistry().emplace<ColliderComponent>(entity, glm::vec3(0.5f));
        // FIX #1: Position e' gia' il CENTRO del cubo (mesh unitario centrato, navmesh e raycast
        // AABB lo trattano cosi'). L'offset (0,0.5,0) spostava SOLO il corpo Jolt di 0.5*Scale.y
        // verso l'alto rispetto alla geometria visibile -> ragdoll/proiettili fisici sfasati.
        col.localCenterOffset = glm::vec3(0.0f);
        scene.GetRegistry().emplace<RigidBodyComponent>(entity, glm::vec3(0.0f), 0.0f, false);

        auto& cComp = scene.GetRegistry().emplace<ColorComponent>(entity);
        cComp.Color = color;
        cComp.BaseColor = color;
        // materiale procedurale dedotto da colore e forma (il chiamante puo' cambiarlo, es. terreno o "material" nel JSON)
        scene.GetRegistry().emplace<SurfaceMaterialComponent>(entity, SurfaceMaterialComponent{ GuessSurfaceMaterial(color, scale, false) });

        return entity;
    }

    // Detriti sparsi: macerie e assi ai piedi di muri, bunker e trincee, sassi, lamiere e casse sul terreno.
    // Solo da vedere: niente collisioni, niente navmesh. Sempre gli stessi per la stessa mappa (seme dal nome).
    void MapLoader::ScatterDecor(Scene& scene, const std::string& mapId, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks) {
        uint32_t seed = 2166136261u;
        for (char c : mapId) { seed ^= static_cast<uint8_t>(c); seed *= 16777619u; }
        auto rnd = [&]() { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return (seed & 0xFFFFFF) / 16777215.0f; };
        auto insideBlock = [&](const glm::vec3& p, float margin) {
            for (const auto& b : blocks) {
                const glm::vec3 d = glm::abs(p - b.center) - (b.scale * 0.5f + glm::vec3(margin));
                if (d.x < 0.0f && d.z < 0.0f && p.y < b.center.y + b.scale.y * 0.5f) return true;
            }
            return false;
        };
        int count = 0;
        const int maxDecor = 260;
        auto spawn = [&](const glm::vec3& footPos, const glm::vec3& size, const glm::vec3& rot, const glm::vec4& color, int material) {
            if (count >= maxDecor) return;
            ++count;
            auto e = scene.CreateEntity();
            auto& t = scene.GetRegistry().emplace<TransformComponent>(e);
            t.Position = footPos + glm::vec3(0.0f, size.y * 0.5f - 0.015f, 0.0f);
            t.Scale = size;
            t.Rotation = rot;
            scene.GetRegistry().emplace<MeshComponent>(e, 0u);
            auto& c = scene.GetRegistry().emplace<ColorComponent>(e);
            c.Color = color; c.BaseColor = color;
            scene.GetRegistry().emplace<SurfaceMaterialComponent>(e, SurfaceMaterialComponent{ material });
            scene.GetRegistry().emplace<MapDecorTag>(e);
        };
        const glm::vec4 grey(0.34f, 0.33f, 0.31f, 1.0f), wood(0.18f, 0.13f, 0.09f, 1.0f), rust(0.22f, 0.13f, 0.08f, 1.0f), sand(0.30f, 0.26f, 0.19f, 1.0f);
        // 1) ai piedi delle strutture
        for (const auto& b : blocks) {
            if (b.scale.y < 0.7f || b.center.y - b.scale.y * 0.5f > 0.3f) continue;   // solo cose appoggiate a terra
            if (b.material != Surface_Concrete && b.material != Surface_Metal && b.material != Surface_Earthworks && b.material != Surface_Sandbags) continue;
            const float perim = 2.0f * (b.scale.x + b.scale.z);
            const int n = std::min(8, static_cast<int>(perim * 0.22f) + 1);
            for (int i = 0; i < n; ++i) {
                // punto sul perimetro, appena fuori
                float u = rnd() * perim;
                glm::vec3 p = b.center; p.y = 0.0f;
                const float hx = b.scale.x * 0.5f, hz = b.scale.z * 0.5f, out = 0.15f + rnd() * 0.5f;
                if (u < b.scale.x) p += glm::vec3(-hx + u, 0.0f, hz + out);
                else if ((u -= b.scale.x) < b.scale.z) p += glm::vec3(hx + out, 0.0f, -hz + u);
                else if ((u -= b.scale.z) < b.scale.x) p += glm::vec3(hx - u, 0.0f, -hz - out);
                else { u -= b.scale.x; p += glm::vec3(-hx - out, 0.0f, hz - u); }
                if (insideBlock(p, 0.05f)) continue;
                const glm::vec3 rot(rnd() * 30.0f - 15.0f, rnd() * 360.0f, rnd() * 30.0f - 15.0f);
                if (b.material == Surface_Sandbags && rnd() < 0.5f) spawn(p, glm::vec3(0.5f, 0.17f, 0.3f), glm::vec3(0.0f, rnd() * 360.0f, rnd() * 10.0f), sand, Surface_Sandbags);   // sacco caduto
                else if (b.material == Surface_Earthworks && rnd() < 0.5f) spawn(p, glm::vec3(0.9f + rnd() * 0.6f, 0.04f, 0.16f), glm::vec3(0.0f, rnd() * 360.0f, 0.0f), wood, Surface_Wood);   // asse
                else { const float s = 0.08f + rnd() * rnd() * 0.32f; spawn(p, glm::vec3(s * (0.8f + rnd() * 0.8f), s * (0.5f + rnd() * 0.6f), s * (0.8f + rnd() * 0.8f)), rot, grey, Surface_Rubble); }
            }
        }
        // 2) sul terreno
        const float area = terrainSize.x * terrainSize.z;
        const int n = std::min(maxDecor - count, static_cast<int>(area / 140.0f));
        for (int i = 0; i < n * 2 && count < maxDecor; ++i) {
            const glm::vec3 p((rnd() - 0.5f) * terrainSize.x * 0.94f, 0.0f, (rnd() - 0.5f) * terrainSize.z * 0.94f);
            if (insideBlock(p, 0.4f)) continue;
            const float k = rnd();
            if (k < 0.5f) { const float s = 0.06f + rnd() * rnd() * 0.3f; spawn(p, glm::vec3(s, s * 0.6f, s * 1.2f), glm::vec3(rnd() * 40.0f - 20.0f, rnd() * 360.0f, rnd() * 40.0f - 20.0f), grey, Surface_Rubble); }   // sassi e macerie
            else if (k < 0.72f) spawn(p, glm::vec3(1.0f + rnd() * 0.8f, 0.035f, 0.15f), glm::vec3(rnd() * 6.0f, rnd() * 360.0f, rnd() * 6.0f), wood, Surface_Wood);   // assi
            else if (k < 0.88f) spawn(p, glm::vec3(0.5f + rnd() * 0.6f, 0.02f, 0.4f + rnd() * 0.5f), glm::vec3(rnd() * 12.0f - 6.0f, rnd() * 360.0f, rnd() * 12.0f - 6.0f), rust, Surface_Metal);   // lamiere
            else spawn(p, glm::vec3(0.6f, 0.36f, 0.4f), glm::vec3(0.0f, rnd() * 360.0f, 0.0f), wood, Surface_Wood);   // cassa di munizioni
        }
    }

    entt::entity MapLoader::CreateRamp(Scene& scene, const glm::vec3& startPos, const glm::vec3& endPos, float width, const glm::vec4& color) {
        glm::vec3 dir = endPos - startPos;
        float length = glm::length(dir);
        glm::vec3 midPoint = (startPos + endPos) * 0.5f;

        float pitch = glm::degrees(std::atan2(dir.y, std::sqrt(dir.x * dir.x + dir.z * dir.z)));
        float yaw = glm::degrees(std::atan2(-dir.x, -dir.z));

        return CreateBlock(scene, midPoint, glm::vec3(width, 0.3f, length), color, glm::vec3(-pitch, yaw, 0.0f));
    }

    void MapLoader::CreateBuilding(Scene& scene, const glm::vec3& centerPos, float width, float depth, float floorHeight, const glm::vec4& color) {
        float wallThick = 0.4f;
        float doorWidth = 3.0f;
        float midH = centerPos.y + (floorHeight * 0.5f);

        CreateBlock(scene, centerPos + glm::vec3(0.0f, midH, -depth * 0.5f), glm::vec3(width, floorHeight, wallThick), color);
        CreateBlock(scene, centerPos + glm::vec3(width * 0.5f, midH, 0.0f), glm::vec3(wallThick, floorHeight, depth), color);
        CreateBlock(scene, centerPos + glm::vec3(-width * 0.5f, midH, 0.0f), glm::vec3(wallThick, floorHeight, depth), color);

        float sideWallW = (width - doorWidth) * 0.5f;
        CreateBlock(scene, centerPos + glm::vec3(-width * 0.5f + sideWallW * 0.5f, midH, depth * 0.5f), glm::vec3(sideWallW, floorHeight, wallThick), color);
        CreateBlock(scene, centerPos + glm::vec3(width * 0.5f - sideWallW * 0.5f, midH, depth * 0.5f), glm::vec3(sideWallW, floorHeight, wallThick), color);
        CreateBlock(scene, centerPos + glm::vec3(0.0f, centerPos.y + floorHeight - 0.4f, depth * 0.5f), glm::vec3(doorWidth, 0.8f, wallThick), color);

        CreateBlock(scene, centerPos + glm::vec3(0.0f, centerPos.y + floorHeight, 0.0f), glm::vec3(width, 0.3f, depth), color * 1.15f);
    }

    // Prop sparsi sul terreno libero: filo spinato, cavalli di frisia, croci di legno. Ognuno ha il suo blocco nascosto
    // (collisione, colpi, navmesh): quello che si vede ferma davvero. Il reticolato resta quasi allineato agli assi
    // (la collisione e' un parallelepipedo dritto). Sempre uguali per la stessa mappa (seme dal nome).
    void MapLoader::ScatterSolidProps(Scene& scene, MapData& data, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks, NavMeshBuilder& nav) {
        uint32_t seed = 2166136261u;
        for (char c : data.id + "#props") { seed ^= static_cast<uint8_t>(c); seed *= 16777619u; }
        auto rnd = [&]() { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return (seed & 0xFFFFFF) / 16777215.0f; };
        std::vector<std::pair<glm::vec2, float>> placed;
        auto freeAt = [&](const glm::vec3& p, float r) {
            for (const auto& b : blocks) {
                const glm::vec2 d = glm::abs(glm::vec2(p.x - b.center.x, p.z - b.center.z)) - glm::vec2(b.scale.x, b.scale.z) * 0.5f;
                if (d.x < r && d.y < r) return false;
            }
            for (const auto& [q, qr] : placed) if (glm::length(glm::vec2(p.x, p.z) - q) < r + qr) return false;
            for (const auto& sp : data.playerSpawnPoints) if (glm::length(glm::vec2(p.x - sp.x, p.z - sp.z)) < 7.0f) return false;
            for (const auto& sp : data.enemySpawnPoints) if (glm::length(glm::vec2(p.x - sp.x, p.z - sp.z)) < 7.0f) return false;
            return true;
        };
        struct Kind { const char* id; int count; float radius; glm::vec3 box; int material; bool axisAligned; };
        const float area = terrainSize.x * terrainSize.z;
        const Kind kinds[] = { { "barbed_wire", static_cast<int>(area / 520.0f), 2.0f, { 2.9f, 0.85f, 0.7f }, Surface_Metal, true },
                               { "czech_hedgehog", static_cast<int>(area / 900.0f), 1.3f, { 1.1f, 1.15f, 1.1f }, Surface_Metal, false },
                               { "grave_cross", static_cast<int>(area / 1300.0f), 1.0f, { 0.2f, 1.55f, 0.2f }, Surface_Wood, false } };
        int n = 0;
        for (const auto& k : kinds) {
            for (int i = 0, tries = 0; i < k.count && tries < k.count * 20; ++tries) {
                const glm::vec3 p((rnd() - 0.5f) * (terrainSize.x - 8.0f), 0.0f, (rnd() - 0.5f) * (terrainSize.z - 8.0f));
                if (!freeAt(p, k.radius)) continue;
                const float s = 0.9f + rnd() * 0.25f;
                const bool turned = rnd() < 0.5f;
                const float yaw = k.axisAligned ? (turned ? 90.0f : 0.0f) + (rnd() - 0.5f) * 10.0f : rnd() * 360.0f;
                data.props.push_back({ k.id, p - glm::vec3(0.0f, 0.03f, 0.0f), yaw, glm::vec3(s) });
                glm::vec3 size = k.box * s;
                if (k.axisAligned && turned) std::swap(size.x, size.z);
                const glm::vec3 center = p + glm::vec3(0.0f, size.y * 0.5f, 0.0f);
                const entt::entity blk = CreateBlock(scene, center, size, glm::vec4(0.3f, 0.3f, 0.3f, 1.0f));
                scene.GetRegistry().get<SurfaceMaterialComponent>(blk).id = k.material;
                scene.GetRegistry().emplace_or_replace<HideProceduralVisualTag>(blk);
                scene.GetRegistry().emplace_or_replace<MapCollisionOnlyTag>(blk);
                nav.AddBox(center, size * 0.5f);
                placed.push_back({ glm::vec2(p.x, p.z), k.radius });
                ++i; ++n;
            }
        }
        SUN_CORE_INFO("Mappa {0}: {1} reticolati, cavalli di frisia e croci sparsi (con collisione)", data.id, n);
    }

    MapData MapLoader::LoadFromFile(Scene& scene, const std::string& filepath) {
        MapData data;
        std::ifstream file(filepath);
        if (!file.is_open()) {
            SUN_CORE_ERROR("Impossibile caricare la mappa dal file: {0}", filepath);
            return data;
        }

        nlohmann::json j;
        file >> j;

        data.id = j.value("id", "map_default");
        data.name = j.value("name", "Scenario Ignoto");

        NavMeshBuilder navBuilder;
        glm::vec3 terrainSize(0.0f);
        std::vector<DecorSource> decorBlocks;

        // Terreno Principale
        if (j.contains("terrain")) {
            auto t = j["terrain"];
            glm::vec3 size = { t["size"][0], t["size"][1], t["size"][2] };
            glm::vec4 color = { t["color"][0], t["color"][1], t["color"][2], t["color"][3] };

            // "holes": [[x, z, mezzo lato, profondita'], ...] = buche dei crateri. Il terreno si spezza in rettangoli che
            // lasciano scoperti quei quadrati (la mesh del cratere scende dentro e il suo orlo copre il bordo del taglio);
            // sotto ogni buca, gradini nascosti a anelli quadrati seguono la conca: si scende e si risale camminando.
            std::vector<glm::vec4> holes;
            if (t.contains("holes") && t["holes"].is_array())
                for (const auto& h : t["holes"])
                    if (h.is_array() && h.size() >= 4) holes.push_back({ h[0].get<float>(), h[1].get<float>(), h[2].get<float>(), h[3].get<float>() });
            if (holes.empty()) {
                const entt::entity terrain = CreateBlock(scene, glm::vec3(0.0f, -0.5f, 0.0f), size, color);
                scene.GetRegistry().get<SurfaceMaterialComponent>(terrain).id = Surface_Mud;   // fango, crateri, pozzanghere
            }
            else {
                const float x0 = -size.x * 0.5f, x1 = size.x * 0.5f, z0 = -size.z * 0.5f, z1 = size.z * 0.5f;
                std::vector<float> zs = { z0, z1 };
                for (const auto& h : holes) { zs.push_back(std::clamp(h.y - h.z, z0, z1)); zs.push_back(std::clamp(h.y + h.z, z0, z1)); }
                std::sort(zs.begin(), zs.end());
                zs.erase(std::unique(zs.begin(), zs.end(), [](float a, float b) { return std::abs(a - b) < 1e-4f; }), zs.end());
                struct Open { float xa, xb, za; };
                std::vector<Open> open;
                int tiles = 0;
                auto emit = [&](float xa, float xb, float za, float zb) {
                    const glm::vec3 c((xa + xb) * 0.5f, -0.5f * size.y, (za + zb) * 0.5f), sz(xb - xa, size.y, zb - za);
                    const entt::entity e = CreateBlock(scene, c, sz, color);
                    scene.GetRegistry().get<SurfaceMaterialComponent>(e).id = Surface_Mud;
                    navBuilder.AddBox(c, sz * 0.5f);   // il terreno vero, con le buche: i bot scendono nei crateri invece di camminarci sopra
                    ++tiles;
                };
                for (size_t bi = 0; bi + 1 < zs.size(); ++bi) {
                    const float za = zs[bi], zb = zs[bi + 1];
                    if (zb - za < 1e-4f) continue;
                    std::vector<std::pair<float, float>> cut;
                    for (const auto& h : holes) if (h.y - h.z <= za + 1e-4f && h.y + h.z >= zb - 1e-4f) cut.push_back({ h.x - h.z, h.x + h.z });
                    std::sort(cut.begin(), cut.end());
                    std::vector<std::pair<float, float>> segs;
                    float cur = x0;
                    for (const auto& [ca, cb] : cut) { if (ca > cur + 1e-4f) segs.push_back({ cur, std::min(ca, x1) }); cur = std::max(cur, cb); }
                    if (cur < x1 - 1e-4f) segs.push_back({ cur, x1 });
                    // i rettangoli che continuano con gli stessi x si allungano; gli altri si chiudono
                    std::vector<Open> next;
                    for (const auto& o : open) {
                        bool cont = false;
                        for (const auto& sg : segs) if (std::abs(sg.first - o.xa) < 1e-4f && std::abs(sg.second - o.xb) < 1e-4f) cont = true;
                        if (cont) next.push_back(o); else emit(o.xa, o.xb, o.za, za);
                    }
                    for (const auto& sg : segs) {
                        bool have = false;
                        for (const auto& o : next) if (std::abs(sg.first - o.xa) < 1e-4f && std::abs(sg.second - o.xb) < 1e-4f) have = true;
                        if (!have) next.push_back({ sg.first, sg.second, za });
                    }
                    open = std::move(next);
                }
                for (const auto& o : open) emit(o.xa, o.xb, o.za, z1);
                // gradini nella conca: profilo -d * (1 - (r/a)^2)^1.2, cinque anelli (salto < 0.45 m anche nei crateri piu' fondi)
                int steps = 0;
                for (const auto& h : holes) {
                    const float a = h.z, d = h.w;
                    const int n = 5;
                    for (int k = 0; k < n; ++k) {
                        const float ro = a * (1.0f - static_cast<float>(k) / n), ri = a * (1.0f - static_cast<float>(k + 1) / n);
                        const float rm = (ro + ri) * 0.5f / a;
                        const float top = -d * std::pow(std::max(0.0f, 1.0f - rm * rm), 1.2f);
                        const float bottom = -d - 0.6f, hgt = top - bottom;
                        auto add = [&](float cx, float cz, float sx, float sz) {
                            if (sx < 1e-3f || sz < 1e-3f) return;
                            const glm::vec3 sc(h.x + cx, bottom + hgt * 0.5f, h.y + cz), ss(sx, hgt, sz);
                            const entt::entity e = CreateBlock(scene, sc, ss, color);
                            navBuilder.AddBox(sc, ss * 0.5f);
                            scene.GetRegistry().get<SurfaceMaterialComponent>(e).id = Surface_Mud;
                            scene.GetRegistry().emplace_or_replace<HideProceduralVisualTag>(e);
                            scene.GetRegistry().emplace_or_replace<MapCollisionOnlyTag>(e);
                            ++steps;
                        };
                        if (k == n - 1) { add(0.0f, 0.0f, 2.0f * ro, 2.0f * ro); continue; }
                        const float w = ro - ri;
                        add(0.0f, ri + w * 0.5f, 2.0f * ro, w);          // anello quadrato: davanti, dietro, ai lati
                        add(0.0f, -ri - w * 0.5f, 2.0f * ro, w);
                        add(ri + w * 0.5f, 0.0f, w, 2.0f * ri);
                        add(-ri - w * 0.5f, 0.0f, w, 2.0f * ri);
                    }
                    // niente detriti sparsi dentro la buca
                    decorBlocks.push_back({ glm::vec3(h.x, -0.2f, h.y), glm::vec3(2.0f * a, 0.5f, 2.0f * a), Surface_Mud });
                }
                SUN_CORE_INFO("Terreno: {0} buche di crateri, {1} pezzi di terreno, {2} gradini", holes.size(), tiles, steps);
            }
            if (holes.empty()) navBuilder.AddPlane(glm::vec3(0.0f, 0.0f, 0.0f), size);   // con le buche: tasselli e gradini (sopra)
            terrainSize = size;
            // "skirt": anello di terreno fuori dai bordi (solo da vedere, niente navmesh): oltre i terrapieni del bordo
            // si vede terra che continua fino alla nebbia, non il vuoto. Quattro strisce, ognuna piu' piccola del terreno
            // vero (il gioco riconosce il terreno come il blocco di fango piu' grande).
            const float skirt = t.value("skirt", 0.0f);
            if (skirt > 0.0f) {
                const float W = size.x + 2.0f * skirt;
                const glm::vec3 strips[4][2] = {
                    { { 0.0f, -0.5f, size.z * 0.5f + skirt * 0.5f }, { W, size.y, skirt } },
                    { { 0.0f, -0.5f, -size.z * 0.5f - skirt * 0.5f }, { W, size.y, skirt } },
                    { { size.x * 0.5f + skirt * 0.5f, -0.5f, 0.0f }, { skirt, size.y, size.z } },
                    { { -size.x * 0.5f - skirt * 0.5f, -0.5f, 0.0f }, { skirt, size.y, size.z } } };
                for (const auto& s : strips) {
                    const entt::entity e = CreateBlock(scene, s[0], s[1], color);
                    scene.GetRegistry().get<SurfaceMaterialComponent>(e).id = Surface_Mud;
                }
            }
        }

        // Punti Spawn Giocatore
        if (j.contains("player_spawn_points")) {
            for (const auto& sp : j["player_spawn_points"]) {
                data.playerSpawnPoints.push_back(glm::vec3(sp[0], sp[1], sp[2]));
            }
        }

        // Punti Spawn Nemici
        if (j.contains("enemy_spawn_points")) {
            for (const auto& sp : j["enemy_spawn_points"]) {
                data.enemySpawnPoints.push_back(glm::vec3(sp[0], sp[1], sp[2]));
            }
        }

        // Manichini del campo da tiro (opzionale)
        if (j.contains("training_dummies") && j["training_dummies"].is_array()) {
            for (const auto& d : j["training_dummies"]) {
                TrainingDummySpawn spawn;
                spawn.unitId = d.value("unit", std::string());
                if (d.contains("position") && d["position"].is_array() && d["position"].size() >= 3) {
                    spawn.position = glm::vec3(d["position"][0], d["position"][1], d["position"][2]);
                }
                spawn.yawDegrees = d.value("yaw", 0.0f);
                if (!spawn.unitId.empty()) data.trainingDummies.push_back(spawn);
            }
        }

        // Strutture ed Edifici
        if (j.contains("structures")) {
            for (const auto& s : j["structures"]) {
                std::string type = s.value("type", "block");
                glm::vec4 color(0.5f, 0.5f, 0.5f, 1.0f);   // i prop non hanno colore
                if (s.contains("color") && s["color"].is_array() && s["color"].size() >= 4)
                    color = { s["color"][0].get<float>(), s["color"][1].get<float>(), s["color"][2].get<float>(), s["color"][3].get<float>() };
                const int forcedMaterial = SurfaceMaterialFromName(s.value("material", std::string()));   // facoltativo

                if (type == "building") {
                    glm::vec3 pos = { s["position"][0], s["position"][1], s["position"][2] };
                    float w = s.value("width", 10.0f);
                    float d = s.value("depth", 10.0f);
                    float h = s.value("floor_height", 3.5f);

                    CreateBuilding(scene, pos, w, d, h, color);
                    (void)forcedMaterial;   // gli edifici prendono il materiale dedotto dal colore

                    navBuilder.AddBox(pos + glm::vec3(0.0f, h * 0.5f, -d * 0.5f), glm::vec3(w, h, 0.4f) * 0.5f);
                    navBuilder.AddBox(pos + glm::vec3(w * 0.5f, h * 0.5f, 0.0f), glm::vec3(0.4f, h, d) * 0.5f);
                    navBuilder.AddBox(pos + glm::vec3(-w * 0.5f, h * 0.5f, 0.0f), glm::vec3(0.4f, h, d) * 0.5f);
                    navBuilder.AddBox(pos + glm::vec3(0.0f, h, 0.0f), glm::vec3(w, 0.3f, d) * 0.5f);

                    if (s.value("has_ramp", false)) {
                        glm::vec3 rStart = { s["ramp_start"][0], s["ramp_start"][1], s["ramp_start"][2] };
                        glm::vec3 rEnd = { s["ramp_end"][0], s["ramp_end"][1], s["ramp_end"][2] };
                        float rW = s.value("ramp_width", 3.0f);
                        CreateRamp(scene, rStart, rEnd, rW, color * 1.1f);

                        glm::vec3 dir = rEnd - rStart;
                        float length = glm::length(dir);
                        glm::vec3 mid = (rStart + rEnd) * 0.5f;
                        float pitch = std::atan2(dir.y, std::sqrt(dir.x * dir.x + dir.z * dir.z));
                        float yaw = std::atan2(-dir.x, -dir.z);
                        glm::quat rot = glm::quat(glm::vec3(-pitch, yaw, 0.0f));

                        navBuilder.AddBox(mid, glm::vec3(rW, 0.3f, length) * 0.5f, rot);
                    }
                }
                else if (type == "prop") {
                    // solo da vedere (GameLayerProps.cpp): niente collisioni ne' navmesh
                    MapPropSpawn ps;
                    ps.id = s.value("model", std::string());
                    if (s.contains("position") && s["position"].is_array()) ps.position = { s["position"][0], s["position"][1], s["position"][2] };
                    ps.yawDegrees = s.value("yaw", 0.0f);
                    if (s.contains("scale") && s["scale"].is_array()) ps.scale = { s["scale"][0], s["scale"][1], s["scale"][2] };
                    else if (s.contains("scale") && s["scale"].is_number()) ps.scale = glm::vec3(s["scale"].get<float>());
                    if (!ps.id.empty()) data.props.push_back(ps);
                }
                else if (type == "block") {
                    glm::vec3 pos = { s["position"][0], s["position"][1], s["position"][2] };
                    glm::vec3 scale = { s["scale"][0], s["scale"][1], s["scale"][2] };
                    // FIX #1: nei JSON "block" position.y e' la BASE del blocco (barricata y=0, h=0.4
                    // poggia sul terreno). Le entity (mesh centrata, AABB, navmesh, Jolt) usano invece
                    // Position = CENTRO: l'editor lo fa gia' con localPos.y = scale.y*0.5. Qui mancava la
                    // conversione, quindi i blocchi affondavano di scale.y/2 nel pavimento.
                    // I JSON restano invariati; CreateBlock continua a prendere un CENTRO (come per
                    // terreno, rampe ed edifici).
                    const glm::vec3 center = pos + glm::vec3(0.0f, scale.y * 0.5f, 0.0f);
                    const entt::entity blk = CreateBlock(scene, center, scale, color);
                    auto& surf = scene.GetRegistry().get<SurfaceMaterialComponent>(blk);
                    if (forcedMaterial >= 0) surf.id = forcedMaterial;
                    navBuilder.AddBox(center, scale * 0.5f);
                    if (s.value("hidden", false)) {   // collisione senza figura (bordi, pendii di terra, reticolati: la figura e' di un prop)
                        scene.GetRegistry().emplace_or_replace<HideProceduralVisualTag>(blk);
                        scene.GetRegistry().emplace_or_replace<MapCollisionOnlyTag>(blk);
                    }
                    else decorBlocks.push_back({ center, scale, surf.id });   // detriti ai piedi solo delle cose che si vedono
                }
            }
        }

        data.scatterProps = j.value("scatter_props", true);
        if (data.scatterProps && terrainSize.x > 10.0f && terrainSize.z > 10.0f) ScatterSolidProps(scene, data, terrainSize, decorBlocks, navBuilder);
        if (terrainSize.x > 0.0f && j.value("decor", true)) ScatterDecor(scene, data.id, terrainSize, decorBlocks);   // "decor": false per spegnerli

        data.navMesh = navBuilder.Build();

        SUN_CORE_INFO("Mappa caricata con successo: {0} ({1} Punti Spawn Giocatore)", data.name, data.playerSpawnPoints.size());
        return data;
    }

}