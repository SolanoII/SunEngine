// Creature con modello d'autore e zampe procedurali (Sciame): caricamento, animazione, hitbox, bocca dello sputo e
// cadavere. Il rig e l'animazione sono in Engine/Renderer/CreatureRig.h, i modelli li fa Tools/ModelForge/sciame/build.py.
//
// Ogni unita' con "creature" nel suo file ha un'entita' visiva propria (SkinnedModelInstanceComponent) che segue
// l'unita': le ossa le muove AnimateCreature, le hitbox dello scheletro a cubi seguono le ossa (scheletro "guidato",
// come per i corpi umani animati), il ragdoll parte da li'. Il corpo umano animato e i cubi non si disegnano.
#include "GameLayer.h"
#include "Engine/Core/MathUtils.h"
#include "Engine/Core/Logger/Log.h"
#include <filesystem>
#include <cmath>

extern std::string FindValidDir(const std::string& targetDirName);

namespace SunEngine {

    namespace {
        glm::mat4 NoScaleMat(glm::mat4 m) {
            for (int c = 0; c < 3; ++c) { const float l = glm::length(glm::vec3(m[c])); if (l > 1e-6f) m[c] /= l; }
            return m;
        }
        float CreatureFootY(entt::registry& reg, entt::entity e) {
            const auto& t = reg.get<TransformComponent>(e);
            if (const auto* c = reg.try_get<ColliderComponent>(e)) return t.Position.y + (c->localCenterOffset.y - c->halfExtents.y) * t.Scale.y;
            return t.Position.y;
        }
    }

    const std::string& GameLayer::CreatureIdOfUnit(const std::string& unitId) const {
        static const std::string none;
        if (unitId.empty()) return none;
        const auto* bp = BlueprintManager::Get().GetUnit(unitId);
        return bp ? bp->creature : none;
    }

    bool GameLayer::IsCreatureEntity(entt::entity e) const {
        const auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(e)) return false;
        const auto* uid = reg.try_get<UnitBlueprintId>(e);
        return uid && !CreatureIdOfUnit(uid->id).empty();
    }

    GameLayer::CreatureAsset* GameLayer::CreatureAssetFor(const std::string& creatureId) {
        auto it = m_CreatureAssets.find(creatureId);
        if (it != m_CreatureAssets.end()) return it->second->ok ? it->second.get() : nullptr;
        auto a = std::make_unique<CreatureAsset>();
        const std::string dir = FindValidDir("Models") + "Creatures/" + creatureId + "/";
        if (!a->rig.Load(dir + "rig.json")) SUN_CORE_WARN("[Creature] {0}: rig.json mancante o illeggibile", creatureId);
        else if (!LoadAuthoredProp(dir + "model.glb", a->model)) SUN_CORE_WARN("[Creature] {0}: model.glb non caricato", creatureId);
        else {
            int maxId = -1;
            for (const auto& [name, bi] : a->model.boneInfoMap) maxId = std::max(maxId, bi.id);
            a->boneCount = maxId + 1;
            a->rigOfModelBone.assign(std::max(0, a->boneCount), a->rig.root);
            int missing = 0;
            for (const auto& [name, bi] : a->model.boneInfoMap) {
                int r = a->rig.Find(name);
                if (r < 0)   // il caricatore porta alcuni nomi a quelli Mixamo ("Pelvis" -> "...:Hips", "Head" -> "...:Head")
                    for (size_t k = 0; k < a->rig.bones.size() && r < 0; ++k) if (CanonicalBoneName(a->rig.bones[k].name) == name) r = static_cast<int>(k);
                if (r < 0) { ++missing; SUN_CORE_WARN("[Creature] {0}: l'osso '{1}' del modello non e' nel rig", creatureId, name); continue; }
                if (bi.id >= 0) a->rigOfModelBone[bi.id] = r;
            }
            a->ok = a->boneCount > 0 && missing == 0;
            float lo, hi; SkinnedBindBounds(a->model, lo, hi);
            SUN_CORE_INFO("[Creature] {0}: {1} ossa nel modello ({2} senza nome nel rig), {3} zampe, altezza {4:.2f} m", creatureId, a->boneCount, missing, a->rig.legs.size(), hi);
        }
        CreatureAsset* out = a->ok ? a.get() : nullptr;
        m_CreatureAssets[creatureId] = std::move(a);
        return out;
    }

    void GameLayer::ClearCreatures() {
        auto& reg = m_Scene.GetRegistry();
        for (auto& [e, c] : m_Creatures) if (reg.valid(c.visual)) m_Scene.DestroyEntity(c.visual);
        m_Creatures.clear();
    }

    void GameLayer::UpdateCreatures(float deltaTime) {
        auto& reg = m_Scene.GetRegistry();
        // via le creature sparite (o diventate un'altra unita')
        for (auto it = m_Creatures.begin(); it != m_Creatures.end();) {
            const entt::entity e = it->first;
            const auto* uid = reg.valid(e) ? reg.try_get<UnitBlueprintId>(e) : nullptr;
            const bool keep = uid && reg.all_of<TransformComponent, SkeletonComponent>(e) && it->second.asset
                && CreatureAssetFor(CreatureIdOfUnit(uid->id)) == it->second.asset;
            if (!keep) {
                if (reg.valid(it->second.visual)) m_Scene.DestroyEntity(it->second.visual);
                if (reg.valid(e) && reg.all_of<HideProceduralVisualTag>(e)) reg.remove<HideProceduralVisualTag>(e);
                it = m_Creatures.erase(it);
            }
            else ++it;
        }
        std::vector<entt::entity> units;
        for (auto e : reg.view<UnitBlueprintId, TransformComponent, SkeletonComponent>()) units.push_back(e);
        for (auto e : units) {
            const std::string& cid = CreatureIdOfUnit(reg.get<UnitBlueprintId>(e).id);
            if (cid.empty()) continue;
            CreatureAsset* asset = CreatureAssetFor(cid);
            if (!asset) continue;
            auto it = m_Creatures.find(e);
            if (it == m_Creatures.end()) {
                CreatureInstance ci;
                ci.asset = asset;
                ci.visual = m_Scene.CreateEntity();
                reg.emplace<TransformComponent>(ci.visual);
                reg.emplace<ColorComponent>(ci.visual).Color = glm::vec4(1.0f);
                auto& sk = reg.emplace<SkinnedModelInstanceComponent>(ci.visual);
                sk.sourceModel = &asset->model;
                sk.albedo = glm::vec4(1.0f);
                sk.roughness = 0.4f;
                ci.bones.assign(asset->boneCount, glm::mat4(1.0f));
                it = m_Creatures.emplace(e, std::move(ci)).first;
            }
            CreatureInstance& ci = it->second;
            const CreatureRigData& rig = asset->rig;
            auto& skel = reg.get<SkeletonComponent>(e);
            auto& t = reg.get<TransformComponent>(e);
            // blocchi dello scheletro <-> hitbox del rig (per nome)
            if (ci.hitOfBlock.size() != skel.data.blocks.size()) {
                ci.hitOfBlock.assign(skel.data.blocks.size(), -1);
                for (size_t b = 0; b < skel.data.blocks.size(); ++b)
                    for (size_t h = 0; h < rig.hits.size(); ++h) if (rig.hits[h].name == skel.data.blocks[b].name) ci.hitOfBlock[b] = static_cast<int>(h);
                // da morto ogni osso segue il blocco della sua hitbox o di quella del suo antenato piu' vicino
                int torso = 0;
                for (size_t b = 0; b < skel.data.blocks.size(); ++b) if (skel.data.blocks[b].name == "Torso") torso = static_cast<int>(b);
                ci.blockOfBone.assign(rig.bones.size(), torso);
                for (size_t r = 0; r < rig.bones.size(); ++r) {
                    for (int p = static_cast<int>(r); p >= 0; p = rig.bones[p].parent) {
                        int found = -1;
                        for (size_t b = 0; b < ci.hitOfBlock.size(); ++b) if (ci.hitOfBlock[b] >= 0 && rig.hits[ci.hitOfBlock[b]].bone == p) { found = static_cast<int>(b); break; }
                        if (found >= 0) { ci.blockOfBone[r] = found; break; }
                    }
                }
            }
            if (!reg.all_of<HideProceduralVisualTag>(e)) reg.emplace<HideProceduralVisualTag>(e);
            auto& vt = reg.get<TransformComponent>(ci.visual);
            auto& sk = reg.get<SkinnedModelInstanceComponent>(ci.visual);
            if (e == m_PlayerEntity && m_GameState == GameState::MainMenu && m_CurrentTab == MenuTab::Showcase) { vt.Scale = glm::vec3(0.0f); continue; }   // vetrina: c'e' il suo doppio
            sk.sourceModel = &asset->model;
            sk.boneMatrices = &ci.bones;
            const float scale = 1.0f;

            const bool dead = reg.any_of<CorpseComponent, RagdollComponent>(e);
            if (dead) {
                ci.dead = true;
                const auto* rd = reg.try_get<RagdollComponent>(e);
                if (!rd || rd->worldTransforms.size() != skel.data.blocks.size()) continue;   // resta l'ultima posa
                const glm::mat4 invV = glm::inverse(vt.GetTransform());
                bool valid = true;
                for (const auto& m : rd->worldTransforms) if (std::isnan(m[3].x) || std::abs(glm::determinant(glm::mat3(m))) < 1e-12f) { valid = false; break; }
                if (!valid) continue;
                for (const auto& [name, bi] : asset->model.boneInfoMap) {
                    if (bi.id < 0 || bi.id >= static_cast<int>(ci.bones.size())) continue;
                    const int r = asset->rigOfModelBone[bi.id];
                    const int b = ci.blockOfBone[r];
                    const int h = ci.hitOfBlock[b];
                    const glm::vec3 restC = h >= 0 ? rig.hits[h].center : skel.data.blocks[b].localOffset;
                    ci.bones[bi.id] = invV * NoScaleMat(rd->worldTransforms[b]) * glm::translate(glm::mat4(1.0f), -restC);
                }
                continue;
            }
            if (ci.dead) { ci.dead = false; ci.st = CreatureAnimState{}; }   // rientrata in gioco

            CreatureInput in;
            in.position = glm::vec3(t.Position.x, CreatureFootY(reg, e), t.Position.z);
            in.yaw = t.Rotation.y;
            in.aimYaw = t.AimYaw; in.aimPitch = t.AimPitch;
            in.dt = deltaTime;
            in.scale = scale;
            if (const auto* m = reg.try_get<MeleeStateComponent>(e)) {
                in.meleePhase = static_cast<int>(m->currentPhase);
                in.meleeNode = m->currentAttackNode;
                std::string n = m->currentAttackNode;
                std::transform(n.begin(), n.end(), n.begin(), ::tolower);
                in.heavy = n.find("heavy") != std::string::npos || m->currentAttack == MeleeAttackType::Heavy;
                in.low = n.find("low") != std::string::npos;
            }
            if (const auto* w = reg.try_get<WeaponStateComponent>(e)) in.firing = w->sinceShot < std::max(0.02f, deltaTime * 1.5f);
            in.ground = [this](const glm::vec3& p, float ref) { return GetGroundHeightAt(m_Scene, glm::vec3(p.x, ref, p.z), ref + 0.5f, 0.05f).value_or(ref); };
            AnimateCreature(rig, ci.st, in);

            vt.Position = in.position;
            vt.Rotation = glm::vec3(0.0f, ci.st.bodyYaw, 0.0f);
            vt.Scale = glm::vec3(1.0f);
            const glm::mat4 invV = glm::inverse(vt.GetTransform());
            for (const auto& [name, bi] : asset->model.boneInfoMap) {
                if (bi.id < 0 || bi.id >= static_cast<int>(ci.bones.size())) continue;
                ci.bones[bi.id] = invV * CreatureSkinMatrix(rig, ci.st, asset->rigOfModelBone[bi.id], scale);
            }
            // hitbox guidate dalle ossa (colpi, mischia, ragdoll)
            auto& d = skel.data;
            const size_t nb = d.blocks.size();
            d.drivenWorld.resize(nb); d.drivenJoint.resize(nb); d.drivenSize.resize(nb);
            const glm::mat4 rootSkin = CreatureSkinMatrix(rig, ci.st, rig.root, scale);
            for (size_t b = 0; b < nb; ++b) {
                const int h = ci.hitOfBlock[b];
                glm::mat4 W;
                if (h >= 0) W = CreatureHitboxWorld(rig, ci.st, static_cast<size_t>(h), scale);
                else W = glm::scale(rootSkin * glm::translate(glm::mat4(1.0f), d.blocks[b].localOffset), d.blocks[b].size * scale);
                d.drivenWorld[b] = W;
                d.drivenJoint[b] = glm::vec3(W[3]);
                d.drivenSize[b] = (h >= 0 ? rig.hits[h].size : d.blocks[b].size) * scale;
            }
            d.drivenAt = t.Position;
            d.driven = true;
            // bocca dello sputo (Sputacido): da li' partono i colpi
            if (rig.hasMuzzle && rig.siphon >= 0) {
                auto& mz = reg.get_or_emplace<MuzzleComponent>(e);
                mz.right = glm::vec3(CreatureSkinMatrix(rig, ci.st, rig.siphon, scale) * glm::vec4(rig.muzzle, 1.0f));
                mz.hasRight = true; mz.hasLeft = false;
            }
        }
    }
}
