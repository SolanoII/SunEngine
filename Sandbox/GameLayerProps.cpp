// Prop delle mappe (Tools/ModelForge/props, Models/Props/<id>.glb).
//
// Le mappe sono fatte di blocchi (collisioni, navmesh, materiali procedurali). Qui i blocchi di certi materiali
// vengono "vestiti" con mesh vere fatte in Blender, che si disegnano al posto del cubo (il cubo resta per le
// collisioni e la navmesh, solo nascosto):
//   - sacchi di sabbia       -> sandbag_wall (pezzi da 2 m, adattati al blocco)
//   - terrapieni di trincea  -> trench_berm  (pezzi da 3 m)
//   - tronchi (+ chiome)     -> dead_tree    (albero morto spezzato; la chioma a cubo sparisce)
// Filo spinato, cavalli di frisia e croci sparsi sul terreno libero li mette MapLoader (con un blocco nascosto per la
// collisione): qui arrivano come prop della mappa. Tutto cio' che ha una figura solida ha anche la sua collisione.
#include "GameLayer.h"
#include "Engine/Renderer/AuthoredModel.h"
#include "Engine/Renderer/SurfaceMaterials.h"
#include <glm/gtc/matrix_transform.hpp>
#include <algorithm>
#include <cmath>
#include <filesystem>

extern std::string FindValidDir(const std::string& targetDirName);

namespace SunEngine {

    namespace {
        struct MapPropTag {};   // pezzi che vestono i blocchi: si rifanno a ogni caricamento della mappa

        // Misure dei prop come escono da Blender (lungo X, alto Y, profondo Z), per adattarli ai blocchi
        struct PropFit { const char* id; glm::vec3 size; };
        constexpr PropFit kSandbag{ "sandbag_wall", { 2.0f, 1.0f, 0.8f } };
        constexpr PropFit kBerm{ "trench_berm", { 3.0f, 1.3f, 1.0f } };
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
        if (m_PropModels.empty()) return;
        auto model = [&](const char* id) -> const BlockModel* { auto it = m_PropModels.find(id); return it != m_PropModels.end() ? it->second.get() : nullptr; };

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
            if (decor) reg.emplace<MapDecorTag>(e); else reg.emplace<MapPropTag>(e);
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
        std::vector<glm::vec3> trunks;
        bool treeBodies = false;
        for (const auto& b : blocks) {
            if (b.mat == Surface_Sandbags && sandbag && b.s.y <= 2.0f) dressRow(b, kSandbag, sandbag);
            else if (b.mat == Surface_Earthworks && berm && b.s.y <= 2.2f && std::min(b.s.x, b.s.z) <= 2.5f) dressRow(b, kBerm, berm);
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
            spawn(bm, ps.position, ps.yawDegrees, ps.scale, false);
            ++placed;
        }
        // (filo spinato, cavalli di frisia e croci sparsi sul terreno libero arrivano gia' in m_CurrentMapData.props, con la
        //  loro collisione: MapLoader::ScatterSolidProps)
        const int scattered = 0;
        SUN_CORE_INFO("Mappa {0}: {1} blocchi vestiti con i prop, {2} prop della mappa, {3} sparsi", mapId, dressed, placed, scattered);
    }
}
