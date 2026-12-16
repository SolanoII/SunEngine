// Prop delle mappe (Tools/ModelForge/props, Models/Props/<id>.glb).
//
// Le mappe sono fatte di blocchi (collisioni, navmesh, materiali procedurali). Qui i blocchi di certi materiali
// vengono "vestiti" con mesh vere fatte in Blender, che si disegnano al posto del cubo (il cubo resta per le
// collisioni e la navmesh, solo nascosto):
//   - sacchi di sabbia       -> sandbag_wall (pezzi da 2 m, adattati al blocco)
//   - terrapieni di trincea  -> trench_berm  (pezzi da 3 m)
//   - tronchi (+ chiome)     -> dead_tree    (albero morto spezzato; la chioma a cubo sparisce)
//   - mucchi di macerie      -> concrete_rubble (lastre spezzate e ferri, stirate sul blocco)
// Filo spinato, cavalli di frisia e croci sparsi sul terreno libero li mette MapLoader (con un blocco nascosto per la
// collisione): qui arrivano come prop della mappa. Tutto cio' che ha una figura solida ha anche la sua collisione.
#include "GameLayer.h"
#include "Engine/Renderer/AuthoredModel.h"
#include "Engine/Renderer/SurfaceMaterials.h"
#include <glm/gtc/matrix_transform.hpp>
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <limits>
#include "Engine/Scene/TerrainShape.h"

extern std::string FindValidDir(const std::string& targetDirName);

namespace SunEngine {

    namespace {
        struct MapPropTag {};   // pezzi che vestono i blocchi: si rifanno a ogni caricamento della mappa

        // Misure dei prop come escono da Blender (lungo X, alto Y, profondo Z), per adattarli ai blocchi
        struct PropFit { const char* id; glm::vec3 size; };
        constexpr PropFit kSandbag{ "sandbag_wall", { 2.0f, 1.0f, 0.8f } };
        constexpr PropFit kBerm{ "trench_berm", { 3.0f, 1.3f, 1.0f } };
        constexpr PropFit kRubble{ "concrete_rubble", { 3.0f, 1.25f, 2.5f } };   // un po' meno del suo ingombro: copre il blocco
        constexpr float kTreeHeight = 7.4f;
    }

    void GameLayer::LoadProps() {
        m_PropsLoaded = true;
        const std::string dir = FindValidDir("Models") + "Props/";
        std::error_code ec;
        if (!std::filesystem::is_directory(dir, ec)) { SUN_CORE_WARN("Prop delle mappe: cartella {0} assente", dir); return; }
        for (const auto& f : std::filesystem::directory_iterator(dir, ec)) {
            if (f.path().extension() != ".glb") continue;
            const std::string id = f.path().stem().string();
            auto mesh = std::make_unique<SkinnedModel>();
            if (!LoadAuthoredProp(f.path().string(), *mesh) || mesh->meshes.empty()) { SUN_CORE_WARN("Prop {0} non caricato", id); continue; }
            auto bm = std::make_unique<BlockModel>();
            bm->id = id;
            bm->mesh = mesh.get();
            glm::vec3 lo(1e9f), hi(-1e9f);
            for (const auto& m : mesh->meshes) for (const auto& v : m.vertices) { lo = glm::min(lo, v.Position); hi = glm::max(hi, v.Position); }
            bm->boundsMin = lo; bm->boundsMax = hi;
            m_PropModels[id] = std::move(bm);
            m_PropMeshes[id] = std::move(mesh);
        }
        SUN_CORE_INFO("Prop delle mappe caricati: {0}", m_PropModels.size());
    }

    void GameLayer::DressMap(const std::string& mapId) {
        if (!m_PropsLoaded) LoadProps();
        auto& reg = m_Scene.GetRegistry();
        {   // via i pezzi della mappa precedente
            std::vector<entt::entity> old;
            for (auto e : reg.view<MapPropTag>()) old.push_back(e);
            for (auto e : old) m_Scene.DestroyEntity(e);
        }
        auto model = [&](const char* id) -> const BlockModel* { auto it = m_PropModels.find(id); return it != m_PropModels.end() ? it->second.get() : nullptr; };
        // Blocchi "stand_in": la collisione di un prop che puo' mancare (i pezzi Fab, Tools/ModelForge/fab, non sono nel
        // repository). Se il modello non c'e' si torna a vedere il blocco: la mappa resta giocabile, niente muri invisibili.
        int standIns = 0;
        for (const auto& si : m_CurrentMapData.standIns) {
            if (!reg.valid(si.block) || model(si.model.c_str())) continue;
            reg.remove<HideProceduralVisualTag>(si.block);
            reg.remove<MapCollisionOnlyTag>(si.block);
            ++standIns;
        }
        if (standIns > 0) SUN_CORE_WARN("Mappa {0}: {1} prop mancanti, al loro posto i blocchi (Tools/ModelForge/fab)", mapId, standIns);
        if (m_PropModels.empty()) return;

        uint32_t seed = 2166136261u;
        for (char c : mapId) { seed ^= static_cast<uint8_t>(c); seed *= 16777619u; }
        auto rnd = [&]() { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return (seed & 0xFFFFFF) / 16777215.0f; };

        auto spawn = [&](const BlockModel* bm, const glm::vec3& basePos, float yawDeg, const glm::vec3& scale, bool decor) {
            auto e = m_Scene.CreateEntity();
            auto& t = reg.emplace<TransformComponent>(e);
            t.Position = basePos; t.Rotation = glm::vec3(0.0f, yawDeg, 0.0f); t.Scale = scale;
            reg.emplace<MeshComponent>(e, 0u);
            auto& c = reg.emplace<ColorComponent>(e); c.Color = c.BaseColor = glm::vec4(1.0f);
            reg.emplace<BlockModelComponent>(e, BlockModelComponent{ bm });
            if (decor) reg.emplace<MapDecorTag>(e);
            reg.emplace<MapPropTag>(e);   // anche i detriti: si rifanno a ogni caricamento della mappa
        };

        // Blocchi della mappa (quelli con collisione e materiale)
        struct Blk { entt::entity e; glm::vec3 c, s; float yaw; int mat; };
        std::vector<Blk> blocks;
        glm::vec3 terrainC(0.0f), terrainS(0.0f);
        for (auto e : reg.view<TransformComponent, SurfaceMaterialComponent, ColliderComponent, MeshComponent>()) {
            if (reg.any_of<MapDecorTag, BlockModelComponent, MapCollisionOnlyTag>(e)) continue;   // i blocchi nascosti non si vestono
            const auto& t = reg.get<TransformComponent>(e);
            const int mat = reg.get<SurfaceMaterialComponent>(e).id;
            if (mat == Surface_Mud) {   // il terreno: il blocco di fango piu' grande
                if (t.Scale.x * t.Scale.z > terrainS.x * terrainS.z) { terrainC = t.Position; terrainS = t.Scale; }
                continue;
            }
            blocks.push_back({ e, t.Position, t.Scale, t.Rotation.y, mat });
        }

        int dressed = 0;
        // Pezzi uguali messi in fila lungo il lato lungo del blocco, stirati per riempirlo esattamente
        auto dressRow = [&](const Blk& b, const PropFit& fitIn, const BlockModel* bm) {
            // altezza e spessore dalla mesh vera: il pezzo occupa esattamente il blocco (la collisione); in lunghezza i
            // pezzi restano di fit.size.x, cosi' le estremita' irregolari si accavallano senza buchi
            PropFit fit = fitIn;
            fit.size.y = std::max(0.05f, bm->boundsMax.y - std::max(0.0f, bm->boundsMin.y));
            fit.size.z = std::max(0.05f, bm->boundsMax.z - bm->boundsMin.z);
            const bool alongX = b.s.x >= b.s.z;
            const float len = alongX ? b.s.x : b.s.z, depth = alongX ? b.s.z : b.s.x;
            const int n = std::max(1, static_cast<int>(std::lround(len / fit.size.x)));
            const float seg = len / n;
            const float yaw = b.yaw + (alongX ? 0.0f : 90.0f);
            const glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(yaw), glm::vec3(0, 1, 0));
            const glm::vec3 axis = glm::vec3(rot * glm::vec4(1, 0, 0, 0));
            const float baseY = b.c.y - b.s.y * 0.5f;
            for (int i = 0; i < n; ++i) {
                const float off = -len * 0.5f + seg * (i + 0.5f);
                const float flip = (rnd() < 0.5f) ? 180.0f : 0.0f;   // pezzi girati a caso: la fila non si ripete
                spawn(bm, glm::vec3(b.c.x, baseY, b.c.z) + axis * off, yaw + flip,
                    glm::vec3(seg / fit.size.x * 1.01f, b.s.y / fit.size.y, depth / fit.size.z), false);
            }
            reg.emplace_or_replace<HideProceduralVisualTag>(b.e);
            ++dressed;
        };

        const BlockModel* sandbag = model(kSandbag.id);
        const BlockModel* berm = model(kBerm.id);
        const BlockModel* tree = model("dead_tree");
        const BlockModel* rubble = model(kRubble.id);
        std::vector<glm::vec3> trunks;
        bool treeBodies = false;
        for (const auto& b : blocks) {
            if (b.mat == Surface_Sandbags && sandbag && b.s.y <= 2.0f) dressRow(b, kSandbag, sandbag);
            else if (b.mat == Surface_Earthworks && berm && b.s.y <= 2.2f && std::min(b.s.x, b.s.z) <= 2.5f) dressRow(b, kBerm, berm);
            else if (b.mat == Surface_Rubble && rubble && b.s.y <= 1.8f && std::min(b.s.x, b.s.z) >= 0.8f
                && std::max(b.s.x, b.s.z) <= 3.5f * std::min(b.s.x, b.s.z)) {
                // mucchio di macerie: un concrete_rubble stirato sul blocco (i muri di macerie lunghi e sottili restano cubi)
                const float flip = (rnd() < 0.5f) ? 180.0f : 0.0f;
                spawn(rubble, glm::vec3(b.c.x, b.c.y - b.s.y * 0.5f, b.c.z), b.yaw + flip,
                    glm::vec3(b.s.x / kRubble.size.x, b.s.y / kRubble.size.y, b.s.z / kRubble.size.z), false);
                reg.emplace_or_replace<HideProceduralVisualTag>(b.e);
                ++dressed;
            }
            else if (b.mat == Surface_Wood && tree && b.s.x < 1.2f && b.s.z < 1.2f && b.s.y > 1.8f) {
                const float h = b.s.y + 2.5f;   // il tronco della mappa + la chioma che c'era sopra
                const float k = std::clamp(h / kTreeHeight, 0.6f, 1.6f);
                const float yaw = rnd() * 360.0f;
                const glm::vec3 base(b.c.x, b.c.y - b.s.y * 0.5f, b.c.z);
                spawn(tree, base, yaw, glm::vec3(k), false);
                reg.emplace_or_replace<HideProceduralVisualTag>(b.e);
                trunks.push_back(b.c);
                ++dressed;
                // Collisione che segue il tronco storto: il blocco dritto della mappa resta solo alla base, sopra una
                // fila di scatole lungo l'asse del tronco (punti del modello, Tools/ModelForge/props/build.py)
                static const glm::vec3 kTrunk[] = {
                    { 0.000f, -0.300f, 0.000f }, { 0.030f, 0.449f, -0.021f }, { 0.041f, 1.199f, -0.023f }, { 0.001f, 1.946f, -0.060f },
                    { -0.073f, 2.688f, -0.136f }, { -0.209f, 3.424f, -0.185f }, { -0.335f, 4.161f, -0.243f }, { -0.390f, 4.902f, -0.341f },
                    { -0.461f, 5.646f, -0.403f }, { -0.505f, 6.381f, -0.542f }, { -0.507f, 7.112f, -0.709f } };
                constexpr int kTrunkN = static_cast<int>(sizeof(kTrunk) / sizeof(kTrunk[0]));
                const glm::mat4 rot = glm::rotate(glm::mat4(1.0f), glm::radians(yaw), glm::vec3(0.0f, 1.0f, 0.0f));
                auto world = [&](const glm::vec3& p) { return base + glm::vec3(rot * glm::vec4(p * k, 0.0f)); };
                {   // il blocco della mappa: solo fino a 1,5 m
                    auto& bt = reg.get<TransformComponent>(b.e);
                    const float lowH = 1.5f * k;
                    bt.Scale = glm::vec3(0.5f * k, lowH, 0.5f * k);
                    bt.Position = glm::vec3(b.c.x, base.y + lowH * 0.5f, b.c.z);
                    m_PhysicsSystem.DestroyJoltBody(m_Scene, b.e);   // si rifa' con la misura nuova (RefreshBodies piu' sotto)
                }
                for (int i = 2; i + 1 < kTrunkN; ++i) {
                    const glm::vec3 a = world(kTrunk[i]), c = world(kTrunk[i + 1]);
                    const float t = static_cast<float>(i) / (kTrunkN - 1);
                    const float w = 2.0f * (0.42f * (1.0f - t) + 0.14f * t) * 0.85f * k;
                    const entt::entity seg = m_Scene.CreateEntity();
                    auto& st = reg.emplace<TransformComponent>(seg);
                    st.Position = (a + c) * 0.5f;
                    st.Scale = glm::vec3(std::abs(c.x - a.x) + w, std::abs(c.y - a.y) + 0.05f, std::abs(c.z - a.z) + w);
                    reg.emplace<MeshComponent>(seg, 0u);
                    reg.emplace<ColliderComponent>(seg, glm::vec3(0.5f)).localCenterOffset = glm::vec3(0.0f);
                    reg.emplace<RigidBodyComponent>(seg, glm::vec3(0.0f), 0.0f, false);
                    reg.emplace<ColorComponent>(seg);
                    reg.emplace<SurfaceMaterialComponent>(seg, SurfaceMaterialComponent{ Surface_Wood });
                    reg.emplace<HideProceduralVisualTag>(seg);
                    reg.emplace<MapCollisionOnlyTag>(seg);
                }
                treeBodies = true;
            }
        }
        if (treeBodies) m_PhysicsSystem.RefreshBodies(m_Scene);   // collisioni nuove dei tronchi
        // chiome a cubo sopra i tronchi: spariscono (l'albero morto ha i rami al loro posto)
        for (const auto& b : blocks) {
            if (b.mat != Surface_Foliage || b.c.y - b.s.y * 0.5f < 1.5f) continue;
            for (const auto& t : trunks)
                if (std::abs(t.x - b.c.x) < b.s.x * 0.5f + 0.5f && std::abs(t.z - b.c.z) < b.s.z * 0.5f + 0.5f) { reg.emplace_or_replace<HideProceduralVisualTag>(b.e); break; }
        }

        // Prop scritti nella mappa (crateri, terrapieni, passerelle, reticolati disegnati a mano)
        int placed = 0;
        for (const auto& ps : m_CurrentMapData.props) {
            const BlockModel* bm = model(ps.id.c_str());
            if (!bm) { SUN_CORE_WARN("Mappa {0}: prop {1} non trovato in Models/Props", mapId, ps.id); continue; }
            spawn(bm, ps.position, ps.yawDegrees, ps.scale, ps.decor);
            ++placed;
        }
        // (filo spinato, cavalli di frisia e croci sparsi sul terreno libero arrivano gia' in m_CurrentMapData.props, con la
        //  loro collisione: MapLoader::ScatterSolidProps)
        const int scattered = 0;
        SUN_CORE_INFO("Mappa {0}: {1} blocchi vestiti con i prop, {2} prop della mappa, {3} sparsi", mapId, dressed, placed, scattered);
        BuildGroundGrid();
    }

    // Il terreno su cui si cammina e' quello che si vede: le mesh dei crateri (conche e orli, con le zolle), degli argini
    // e delle passerelle vengono stese su una griglia di quote (20 cm) nella forma del terreno della mappa. I piedi, i
    // proiettili, le linee di vista e i segni a terra la seguono; i gradini nascosti sotto argini e buche restano solo
    // per la navmesh e per Jolt.
    void GameLayer::BuildGroundGrid() {
        auto& reg = m_Scene.GetRegistry();
        auto* ts = reg.ctx().find<TerrainShape>();
        if (!ts) return;
        GroundGrid g;
        g.cell = 0.2f;
        const glm::vec2 half = ts->halfSize + glm::vec2(ts->skirt + 1.0f);
        g.origin = -half;
        g.w = static_cast<int>(std::ceil(half.x * 2.0f / g.cell));
        g.h = static_cast<int>(std::ceil(half.y * 2.0f / g.cell));
        const float nan = std::numeric_limits<float>::quiet_NaN();
        g.carve.assign(static_cast<size_t>(g.w) * g.h, nan);
        g.add.assign(static_cast<size_t>(g.w) * g.h, nan);
        std::vector<GroundBox> boxes;
        size_t tris = 0;
        int props = 0;
        auto put = [&](std::vector<float>& ch, int cx, int cz, float y) {
            if (cx < 0 || cz < 0 || cx >= g.w || cz >= g.h) return;
            float& v = ch[static_cast<size_t>(cz) * g.w + cx];
            if (std::isnan(v) || y > v) v = y;
        };
        for (auto e : reg.view<MapPropTag, TransformComponent, BlockModelComponent>()) {
            const BlockModel* bm = reg.get<BlockModelComponent>(e).model;
            if (!bm || !bm->mesh) continue;
            const bool carve = bm->id == "crater";
            if (!carve && bm->id != "earth_bank" && bm->id != "duckboard") continue;
            auto& ch = carve ? g.carve : g.add;
            const glm::mat4 M = reg.get<TransformComponent>(e).GetTransform();
            glm::vec2 bmn(1e9f), bmx(-1e9f);
            float btop = -1e9f;
            for (const auto& mesh : bm->mesh->meshes) {
                std::vector<glm::vec3> wv(mesh.vertices.size());
                for (size_t i = 0; i < wv.size(); ++i) {
                    wv[i] = glm::vec3(M * glm::vec4(mesh.vertices[i].Position, 1.0f));
                    bmn = glm::min(bmn, glm::vec2(wv[i].x, wv[i].z)); bmx = glm::max(bmx, glm::vec2(wv[i].x, wv[i].z));
                    btop = std::max(btop, wv[i].y);
                }
                for (size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
                    const glm::vec3 &A = wv[mesh.indices[i]], &B = wv[mesh.indices[i + 1]], &C = wv[mesh.indices[i + 2]];
                    const glm::vec3 n = glm::cross(B - A, C - A);
                    const float len = glm::length(n);
                    if (len < 1e-9f || std::abs(n.y) / len < 0.2f) continue;   // pareti verticali: non ci si cammina
                    ++tris;
                    // celle col centro dentro il triangolo (in pianta), quota interpolata
                    const float x0 = std::min({ A.x, B.x, C.x }), x1 = std::max({ A.x, B.x, C.x });
                    const float z0 = std::min({ A.z, B.z, C.z }), z1 = std::max({ A.z, B.z, C.z });
                    const int cx0 = static_cast<int>(std::floor((x0 - g.origin.x) / g.cell)), cx1 = static_cast<int>(std::floor((x1 - g.origin.x) / g.cell));
                    const int cz0 = static_cast<int>(std::floor((z0 - g.origin.y) / g.cell)), cz1 = static_cast<int>(std::floor((z1 - g.origin.y) / g.cell));
                    const float den = (B.z - C.z) * (A.x - C.x) + (C.x - B.x) * (A.z - C.z);
                    if (std::abs(den) < 1e-10f) continue;
                    for (int cz = cz0; cz <= cz1; ++cz) for (int cx = cx0; cx <= cx1; ++cx) {
                        const float px = g.origin.x + (cx + 0.5f) * g.cell, pz = g.origin.y + (cz + 0.5f) * g.cell;
                        const float l1 = ((B.z - C.z) * (px - C.x) + (C.x - B.x) * (pz - C.z)) / den;
                        const float l2 = ((C.z - A.z) * (px - C.x) + (A.x - C.x) * (pz - C.z)) / den;
                        const float l3 = 1.0f - l1 - l2;
                        if (l1 < -1e-4f || l2 < -1e-4f || l3 < -1e-4f) continue;
                        put(ch, cx, cz, l1 * A.y + l2 * B.y + l3 * C.y);
                    }
                    for (const glm::vec3* v : { &A, &B, &C })   // i triangoli piu' piccoli di una cella lasciano almeno i vertici
                        put(ch, static_cast<int>(std::floor((v->x - g.origin.x) / g.cell)), static_cast<int>(std::floor((v->z - g.origin.y) / g.cell)), v->y);
                }
            }
            if (!carve && btop > ts->top + 0.02f) boxes.push_back({ bmn, bmx, btop });
            ++props;
        }
        // buchi isolati della rasterizzazione: la media dei vicini (almeno 5 su 8)
        for (auto* ch : { &g.carve, &g.add }) {
            std::vector<float> fixed = *ch;
            for (int cz = 1; cz < g.h - 1; ++cz) for (int cx = 1; cx < g.w - 1; ++cx) {
                if (!std::isnan((*ch)[static_cast<size_t>(cz) * g.w + cx])) continue;
                float sum = 0.0f; int n = 0;
                for (int dz = -1; dz <= 1; ++dz) for (int dx = -1; dx <= 1; ++dx) {
                    const float v = (*ch)[static_cast<size_t>(cz + dz) * g.w + cx + dx];
                    if (!std::isnan(v)) { sum += v; ++n; }
                }
                if (n >= 5) fixed[static_cast<size_t>(cz) * g.w + cx] = sum / n;
            }
            *ch = std::move(fixed);
        }
        if (props == 0) return;   // niente prop di terra: resta la forma calcolata
        ts->grid = std::move(g);
        ts->groundBoxes = std::move(boxes);
        ts->grid.BuildTiles(ts->top);
        SUN_CORE_INFO("Terreno vero: {0} prop di terra, {1} triangoli, griglia {2}x{3}, {4} argini/passerelle", props, tris, ts->grid.w, ts->grid.h, ts->groundBoxes.size());
    }
}
