// Creature con modello d'autore e zampe procedurali (Sciame): caricamento, animazione, hitbox, bocca dello sputo e
// cadavere. Il rig e l'animazione sono in Engine/Renderer/CreatureRig.h, i modelli li fa Tools/ModelForge/sciame/build.py.
//
// Ogni unita' con "creature" nel suo file ha un'entita' visiva propria (SkinnedModelInstanceComponent) che segue
// l'unita': le ossa le muove AnimateCreature, le hitbox dello scheletro a cubi seguono le ossa (scheletro "guidato",
// come per i corpi umani animati), il ragdoll parte da li'. Il corpo umano animato e i cubi non si disegnano.
#include "GameLayer.h"
#include "Engine/Core/MathUtils.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Core/Random.h"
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
            // osso del modello (id) -> osso del rig; il caricatore porta alcuni nomi a quelli Mixamo ("Pelvis" -> "...:Hips")
            auto mapBones = [&](const SkinnedModel& m, std::vector<int>& map, int& count) {
                int maxId = -1;
                for (const auto& [name, bi] : m.boneInfoMap) maxId = std::max(maxId, bi.id);
                count = maxId + 1;
                map.assign(std::max(0, count), a->rig.root);
                int missing = 0;
                for (const auto& [name, bi] : m.boneInfoMap) {
                    int r = a->rig.Find(name);
                    if (r < 0)
                        for (size_t k = 0; k < a->rig.bones.size() && r < 0; ++k) if (CanonicalBoneName(a->rig.bones[k].name) == name) r = static_cast<int>(k);
                    if (r < 0) { ++missing; SUN_CORE_WARN("[Creature] {0}: l'osso '{1}' del modello non e' nel rig", creatureId, name); continue; }
                    if (bi.id >= 0) map[bi.id] = r;
                }
                return missing;
            };
            const int missing = mapBones(a->model, a->rigOfModelBone, a->boneCount);
            a->ok = a->boneCount > 0 && missing == 0;
            if (a->ok && std::filesystem::exists(dir + "model_lod.glb") && LoadAuthoredProp(dir + "model_lod.glb", a->lod))
                a->hasLod = mapBones(a->lod, a->lodRigOfModelBone, a->lodBoneCount) == 0 && a->lodBoneCount > 0;
            float lo, hi; SkinnedBindBounds(a->model, lo, hi);
            a->height = std::max(0.3f, hi);
            SUN_CORE_INFO("[Creature] {0}: {1} ossa nel modello ({2} senza nome nel rig), {3} zampe, altezza {4:.2f} m{5}", creatureId, a->boneCount, missing, a->rig.legs.size(), hi, a->hasLod ? ", versione per la distanza" : "");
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

    // Voci e passi della creatura: zampe che si posano, chiacchiericcio a riposo, strillo alla carica, scatto delle
    // mandibole, dolore, mortaio. I file li fa Tools/AudioForge/swarm.py, li suona GameFeel.
    void GameLayer::CreatureVoices(entt::entity e, CreatureInstance& ci, const CreatureAsset& asset, const CreatureInput& in, float dt) {
        auto& reg = m_Scene.GetRegistry();
        const float size = asset.height;
        const glm::vec3 head = in.position + glm::vec3(0.0f, size * 0.7f, 0.0f);
        using C = GameFeel::Creature;
        // passi: una zampa che finisce il passo si e' posata
        if (ci.stepping.size() != ci.st.legs.size()) ci.stepping.assign(ci.st.legs.size(), 0);
        const bool heavy = size > 1.25f || asset.rig.legs.size() <= 2;
        for (size_t k = 0; k < ci.st.legs.size(); ++k) {
            const bool now = ci.st.legs[k].stepping;
            if (ci.stepping[k] && !now) m_Feel.PlayCreature(heavy ? C::StepHeavy : C::Step, ci.st.legs[k].planted, size);
            ci.stepping[k] = now ? 1 : 0;
        }
        ci.hurtCd = std::max(0.0f, ci.hurtCd - dt); ci.screechCd = std::max(0.0f, ci.screechCd - dt);
        // mischia: strillo quando carica (non sempre), scatto delle mandibole quando colpisce
        if (in.meleePhase != ci.lastMelee) {
            if (in.meleePhase == 1 && ci.screechCd <= 0.0f && Random::Chance(in.heavy ? 0.9f : 0.45f)) { m_Feel.PlayCreature(C::Screech, head, size); ci.screechCd = 2.5f; }
            if (in.meleePhase == 2) m_Feel.PlayCreature(C::Bite, head, size);
            ci.lastMelee = in.meleePhase;
        }
        // mortaio dello Sputacido (e ogni arma viva a distanza): tonfo di pressione alla bocca
        if (in.firing && !ci.lastFiring) {
            glm::vec3 at = head;
            if (const auto* mz = reg.try_get<MuzzleComponent>(e); mz && mz->hasRight) at = mz->right;
            m_Feel.PlayCreature(C::Spit, at, size);
        }
        ci.lastFiring = in.firing;
        // dolore
        if (const auto* h = reg.try_get<HealthComponent>(e)) {
            if (ci.lastHealth > 0.0f && h->currentHealth < ci.lastHealth - h->maxHealth * 0.04f && h->currentHealth > 0.0f && ci.hurtCd <= 0.0f) {
                m_Feel.PlayCreature(C::Hurt, head, size); ci.hurtCd = 0.7f;
            }
            ci.lastHealth = h->currentHealth;
        }
        // a riposo: chiacchiericcio delle mandibole o soffio degli spiracoli, ogni tanto
        ci.idleVoice -= dt;
        if (ci.idleVoice <= 0.0f) {
            m_Feel.PlayCreature(Random::Chance(0.65f) ? C::Chitter : C::Hiss, head, size);
            ci.idleVoice = Random::Range(4.0f, 9.0f);
        }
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
        // da lontano (prima con effetti bassi) la versione semplificata del modello
        const int fxLevel = m_DeferredRenderer.GetQuality().effectsLevel;
        const float lodDist = fxLevel <= 0 ? 12.0f : fxLevel == 1 ? 18.0f : 26.0f;
        glm::vec3 viewPos(0.0f);
        if (const auto* pt = reg.try_get<TransformComponent>(m_PlayerEntity)) viewPos = pt->Position;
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
                ci.bones.assign(std::max(asset->boneCount, asset->lodBoneCount), glm::mat4(1.0f));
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
            {   // isteresi di un metro per non saltare avanti e indietro sul bordo
                const float d = glm::distance(glm::vec2(t.Position.x, t.Position.z), glm::vec2(viewPos.x, viewPos.z));
                const bool showcase = m_GameState == GameState::MainMenu;
                ci.lod = asset->hasLod && !showcase && e != m_PlayerEntity && d > lodDist + (ci.lod ? -1.0f : 1.0f);
            }
            SkinnedModel& model = ci.lod ? asset->lod : asset->model;
            const std::vector<int>& rigOfBone = ci.lod ? asset->lodRigOfModelBone : asset->rigOfModelBone;
            sk.sourceModel = &model;
            sk.boneMatrices = &ci.bones;
            const float scale = 1.0f;

            const bool dead = reg.any_of<CorpseComponent, RagdollComponent>(e);
            const bool voices = m_GameState == GameState::Gameplay;
            if (dead) {
                if (!ci.dead && voices) m_Feel.PlayCreature(GameFeel::Creature::Death, t.Position + glm::vec3(0.0f, asset->height * 0.5f, 0.0f), asset->height);
                ci.dead = true;
                const auto* rd = reg.try_get<RagdollComponent>(e);
                if (!rd || rd->worldTransforms.size() != skel.data.blocks.size()) continue;   // resta l'ultima posa
                const glm::mat4 invV = glm::inverse(vt.GetTransform());
                bool valid = true;
                for (const auto& m : rd->worldTransforms) if (std::isnan(m[3].x) || std::abs(glm::determinant(glm::mat3(m))) < 1e-12f) { valid = false; break; }
                if (!valid) continue;
                for (const auto& [name, bi] : model.boneInfoMap) {
                    if (bi.id < 0 || bi.id >= static_cast<int>(ci.bones.size())) continue;
                    const int r = rigOfBone[bi.id];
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
            if (voices) CreatureVoices(e, ci, *asset, in, deltaTime);

            vt.Position = in.position;
            vt.Rotation = glm::vec3(0.0f, ci.st.bodyYaw, 0.0f);
            vt.Scale = glm::vec3(1.0f);
            const glm::mat4 invV = glm::inverse(vt.GetTransform());
            for (const auto& [name, bi] : model.boneInfoMap) {
                if (bi.id < 0 || bi.id >= static_cast<int>(ci.bones.size())) continue;
                ci.bones[bi.id] = invV * CreatureSkinMatrix(rig, ci.st, rigOfBone[bi.id], scale);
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
