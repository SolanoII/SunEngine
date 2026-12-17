#pragma once

#include "../Scene/Scene.h"
#include "../Renderer/Renderer.h"
#include "../Renderer/Pipeline/DeferredRenderer.h"
#include "Components.h"
#include "Tags.h"
#include "BlockModel.h"
#include "../Renderer/SkinnedParts.h"
#include "../Renderer/SkinnedMesh.h"
#include "../AssetManager/BlueprintManager.h"
#include <memory>
#include <cmath>
#include <unordered_map>
#include <algorithm>

namespace SunEngine {

    // Sfera (unita' di prova "sfera", animated_body "sphere"): corpo disegnato come una sfera di ferro con un occhio
    // acceso davanti, invece dei cubi dello scheletro (che restano le hitbox). Mesh fatta una volta sola.
    inline const SkinnedMesh& UnitSphereMesh() {
        static std::unique_ptr<SkinnedMesh> s_Mesh;
        if (!s_Mesh) {
            const int rings = 24, segs = 40;
            std::vector<SkinnedVertex> v; std::vector<unsigned int> idx;
            for (int r = 0; r <= rings; ++r) {
                const float th = 3.14159265f * r / rings;
                for (int sg = 0; sg <= segs; ++sg) {
                    const float ph = 6.2831853f * sg / segs;
                    SkinnedVertex x;
                    x.Normal = glm::vec3(std::sin(th) * std::cos(ph), std::cos(th), std::sin(th) * std::sin(ph));
                    x.Position = x.Normal * 0.5f;   // diametro 1: si scala col blocco
                    x.TexCoords = glm::vec2(static_cast<float>(sg) / segs, static_cast<float>(r) / rings);
                    x.Tangent = glm::vec4(-std::sin(ph), 0.0f, std::cos(ph), 1.0f);
                    x.BoneIDs[0] = 0; x.Weights[0] = 1.0f;
                    v.push_back(x);
                }
            }
            for (int r = 0; r < rings; ++r)
                for (int sg = 0; sg < segs; ++sg) {
                    const unsigned a0 = r * (segs + 1) + sg, b0 = a0 + segs + 1;
                    idx.insert(idx.end(), { a0, a0 + 1, b0, a0 + 1, b0 + 1, b0 });   // antiorario visto da fuori (le facce dietro si scartano)
                }
            s_Mesh = std::make_unique<SkinnedMesh>(std::move(v), std::move(idx));
        }
        return *s_Mesh;
    }
    inline bool IsSphereBody(entt::registry& reg, entt::entity e) {
        const auto* uid = reg.try_get<UnitBlueprintId>(e);
        if (!uid) return false;
        const auto* bp = BlueprintManager::Get().GetUnit(uid->id);
        return bp && bp->animated_body == "sphere";
    }
    // La Sfera e' Solano: una sfera gialla luminosa, sempre la stessa (la tinta dell'unita' non conta)
    inline void DrawSphereBody(DeferredRenderer& deferred, const glm::mat4& torsoWorld, const glm::vec4& /*color*/, float flash) {
        static const std::vector<glm::mat4> s_Id(1, glm::mat4(1.0f));
        const glm::vec3 c = glm::vec3(torsoWorld[3]);
        const float d = glm::length(glm::vec3(torsoWorld[0]));
        const glm::mat4 at = glm::translate(glm::mat4(1.0f), c);
        const glm::vec4 sun(1.0f, 0.68f, 0.14f, 1.0f);   // giallo pieno: con piu' luce il bagliore lo sbianca
        deferred.DrawSkinnedMesh(UnitSphereMesh(), at * glm::scale(glm::mat4(1.0f), glm::vec3(d)), s_Id,
                                 flash > 0.0f ? glm::mix(sun, glm::vec4(1.0f), 0.5f * flash) : sun, 0.3f, 0.0f, 0.42f);
    }

    class RenderSystem {
    public:
        // Vecchio renderer forward (fallback se DeferredRenderer non init).
        void Render(Scene& scene) {
            auto view = scene.GetRegistry().view<TransformComponent, MeshComponent, ColorComponent>();
            for (auto entity : view) {
                auto& transform = view.get<TransformComponent>(entity);
                auto& color = view.get<ColorComponent>(entity);

                if (scene.GetRegistry().all_of<RagdollComponent>(entity)) {
                    auto& ragdoll = scene.GetRegistry().get<RagdollComponent>(entity);
                    for (const auto& mat : ragdoll.worldTransforms) {
                        Renderer::DrawCube(mat, color.Color);
                    }
                }
                else if (scene.GetRegistry().all_of<SkeletonComponent>(entity)) {
                    auto& skel = scene.GetRegistry().get<SkeletonComponent>(entity);
                    auto worldTransforms = skel.data.ComputeWorldTransforms(
                        transform.Position, transform.Rotation, skel.scale);
                    for (size_t i = 0; i < skel.data.blocks.size(); ++i) {
                        Renderer::DrawCube(worldTransforms[i], color.Color);
                    }
                }
                else {
                    Renderer::DrawCube(transform.GetTransform(), color.Color);
                }
            }
        }

        // NUOVO: rendering PBR deferred. Da chiamare tra BeginGeometryPass()
        // ed EndGeometryPassAndPresent().
        void RenderDeferred(Scene& scene, DeferredRenderer& deferred) {
            auto view = scene.GetRegistry().view<TransformComponent, ColorComponent>();

            // Mimetismo: per tutta l'entita' i disegni vanno nella coda del liquido trasparente
            struct CloakScope {
                DeferredRenderer& d; bool on;
                CloakScope(DeferredRenderer& r, float amount) : d(r), on(amount > 0.001f) { if (on) d.BeginCloak(amount); }
                ~CloakScope() { if (on) d.EndCloak(); }
            };
            const bool showDecor = deferred.GetQuality().mapDecor;   // opzioni grafiche: detriti sparsi
            for (auto entity : view) {
                if (!showDecor && scene.GetRegistry().all_of<MapDecorTag>(entity)) continue;
                auto& transform = view.get<TransformComponent>(entity);
                auto& color = view.get<ColorComponent>(entity);
                const glm::vec4 baseColor = color.Color;
                const auto* cloak = scene.GetRegistry().try_get<CloakComponent>(entity);
                const bool cloakable = cloak && !scene.GetRegistry().all_of<RagdollComponent>(entity);
                CloakScope cloakScope(deferred, cloakable ? cloak->amount : 0.0f);

                // 0. MODELLO SKINNATO FBX (nuova priorità più alta)
                if (auto* skinnedInst = scene.GetRegistry().try_get<SkinnedModelInstanceComponent>(entity)) {
                    struct UnitScope { DeferredRenderer& d; UnitScope(DeferredRenderer& r) : d(r) { d.BeginUnit(); } ~UnitScope() { d.EndUnit(); } } unitScope(deferred);
                    if (skinnedInst->sourceModel && skinnedInst->boneMatrices) {
                        // fuori dalla vista (personaggio alle spalle della camera): niente da disegnare
                        if (!deferred.IsSphereVisible(transform.Position + glm::vec3(0.0f, 1.2f, 0.0f), 2.2f)) continue;
                        const glm::mat4 modelMat = transform.GetTransform();
                        const auto& bones = *skinnedInst->boneMatrices;

                        // Altezza del corpo in posa T (una volta per modello): scala dei dettagli della pelle
                        static std::unordered_map<const SunEngine::SkinnedModel*, float> s_BodyInvHeight;
                        auto hIt = s_BodyInvHeight.find(skinnedInst->sourceModel);
                        if (hIt == s_BodyInvHeight.end()) {
                            float lo = 1e9f, hi = -1e9f;
                            for (const auto& m : skinnedInst->sourceModel->meshes) for (const auto& v : m.vertices) { lo = std::min(lo, v.Position.y); hi = std::max(hi, v.Position.y); }
                            hIt = s_BodyInvHeight.emplace(skinnedInst->sourceModel, hi > lo ? 1.0f / (hi - lo) : 0.0f).first;
                        }
                        // Corpo: pelle con muscoli preparati (MuscleTone) e stile della razza
                        DeferredRenderer::SkinnedDrawExtra bodyEx;
                        bodyEx.baked = skinnedInst->sourceModel->bakedSkin ? 1 : 0;
                        bodyEx.skinStyle = skinnedInst->skinStyle;
                        const SunEngine::SkinnedModel& srcModel = *skinnedInst->sourceModel;
                        for (const auto& submesh : srcModel.meshes) {
                            if (!skinnedInst->ShowsPart(submesh.part)) continue;   // parte accendibile spenta (es. elmo diverso)
                            // Modello d'autore: ogni sotto-mesh col suo materiale (texture dell'artista)
                            if (srcModel.authored) {
                                DeferredRenderer::SkinnedDrawExtra authEx;
                                if (submesh.materialIndex >= 0 && submesh.materialIndex < static_cast<int>(srcModel.materials.size()))
                                    authEx.material = &srcModel.materials[submesh.materialIndex];
                                static const SunEngine::SkinnedMaterial s_Plain;   // sotto-mesh senza materiale: grigio neutro
                                if (!authEx.material) authEx.material = &s_Plain;
                                deferred.DrawSkinnedMesh(submesh, modelMat, bones, skinnedInst->albedo, 0.6f, 0.0f, 0.0f,
                                    nullptr, 1.0f, 0.0f, 0, hIt->second, &authEx);
                                continue;
                            }
                            deferred.DrawSkinnedMesh(
                                submesh,
                                modelMat,
                                bones,
                                skinnedInst->albedo,
                                skinnedInst->roughness,
                                skinnedInst->metallic,
                                skinnedInst->emissive,
                                nullptr, 1.0f, 0.0f,
                                1, hIt->second, &bodyEx);   // pelle
                        }
                        // Parti con materiale proprio (denti e occhi dello grugn)
                        if (const SkinnedPartSet* extra = skinnedInst->extraParts) {
                            for (const auto& g : extra->parts) {
                                if (!g.mesh) continue;
                                DeferredRenderer::SkinnedDrawExtra ex;
                                ex.baked = g.baked; ex.skinStyle = skinnedInst->skinStyle; ex.color2 = g.color2;
                                deferred.DrawSkinnedMesh(*g.mesh, modelMat, bones, g.colorSource == 1 ? skinnedInst->albedo : g.color, g.roughness, g.metallic, g.emissive,
                                    nullptr, 1.0f, 0.0f, g.detail, g.invHeight, &ex);
                            }
                        }
                        // Vestiti e armature: stesse ossa del corpo, quindi seguono ogni animazione. Dettagli: stoffa
                        // (pieghe, orli, cuciture) o armatura (spigoli consumati, ammaccature) secondo il metallo.
                        for (const auto& g : skinnedInst->garments) {
                            if (!g.mesh) continue;
                            DeferredRenderer::SkinnedDrawExtra ex;
                            ex.baked = g.baked; ex.color2 = g.color2;
                            const glm::vec4 col = g.colorSource == 1 ? skinnedInst->albedo : g.color;
                            deferred.DrawSkinnedMesh(*g.mesh, modelMat, bones, col, g.roughness, g.metallic, g.emissive,
                                g.texture, g.texScale, g.alphaCut, g.detail >= 0 ? g.detail : (g.metallic >= 0.35f ? 3 : 2), g.invHeight, &ex);
                        }
                        continue;   // non disegnare i cubi procedurali per questa entità
                    }
                }

                // 1. RAGDOLL (se il morto ha il corpo con le ossa, i cubi restano nascosti: lo muovono soltanto)
                if (scene.GetRegistry().all_of<RagdollComponent>(entity)) {
                    auto& ragdoll = scene.GetRegistry().get<RagdollComponent>(entity);
                    if (scene.GetRegistry().all_of<HideProceduralVisualTag>(entity)) continue;
                    if (IsSphereBody(scene.GetRegistry(), entity) && !ragdoll.worldTransforms.empty()) {   // la Sfera rotola via intera
                        DrawSphereBody(deferred, ragdoll.worldTransforms[0], baseColor, 0.0f);
                        continue;
                    }
                    for (const auto& mat : ragdoll.worldTransforms) {
                        deferred.DrawCube(mat, baseColor, 0.85f, 0.0f, 0.0f);
                    }
                }
                // 2. SKELETON PROCEDURALE (cubi corpo)
                else if (scene.GetRegistry().all_of<SkeletonComponent>(entity)) {
                    // Con HideProceduralVisualTag i cubi restano come hitbox ma non vengono disegnati
                    // (il giocatore e' mostrato col modello animato).
                    if (!scene.GetRegistry().all_of<HideProceduralVisualTag>(entity)) {
                        auto& skel = scene.GetRegistry().get<SkeletonComponent>(entity);
                        const auto* skin = scene.GetRegistry().try_get<SkinComponent>(entity);   // vesti / armatura sul campo
                        auto worldTransforms = skel.data.ComputeWorldTransforms(
                            transform.Position, transform.Rotation, skel.scale);
                        if (IsSphereBody(scene.GetRegistry(), entity) && !worldTransforms.empty()) {   // la Sfera: niente cubi
                            const float flash = skel.blockFlashTimers.empty() ? 0.0f : std::clamp(*std::max_element(skel.blockFlashTimers.begin(), skel.blockFlashTimers.end()) / 0.18f, 0.0f, 1.0f);
                            DrawSphereBody(deferred, worldTransforms[0], baseColor, flash);
                            continue;
                        }
                        for (size_t i = 0; i < worldTransforms.size() && i < skel.data.blocks.size(); ++i) {
                            // Colore del blocco: quello della skin (es. vesti marroni sul torso) o quello dell'unita'
                            glm::vec4 blockColor = baseColor;
                            if (skin && i < skin->blockColors.size() && skin->blockColors[i].a > 0.0f) blockColor = skin->blockColors[i];
                            // Blocco colpito da poco: si illumina col colore di efficacia del colpo
                            float flash = (i < skel.blockFlashTimers.size()) ? skel.blockFlashTimers[i] : 0.0f;
                            if (flash > 0.0f && i < skel.blockFlashColors.size()) {
                                const float k = flash / 0.18f;   // 1 appena colpito -> 0
                                const glm::vec4 col = glm::mix(blockColor, glm::vec4(skel.blockFlashColors[i], blockColor.a), 0.75f * k);
                                deferred.DrawCube(worldTransforms[i], col, 0.7f, 0.1f, k);   // emissivo: canale 0..1 del GBuffer
                            }
                            else {
                                deferred.DrawCube(worldTransforms[i], blockColor, 0.7f, 0.1f, 0.0f);
                            }
                        }
                        // Pezzi aggiunti dalla skin (es. elmetto): cubi agganciati al loro blocco
                        if (skin) {
                            for (const auto& part : skin->parts) {
                                if (part.block < 0 || part.block >= static_cast<int>(worldTransforms.size())) continue;
                                glm::mat4 m = worldTransforms[part.block];
                                for (int c = 0; c < 3; ++c) {   // tolgo la scala del blocco, tengo posizione e rotazione
                                    const float len = glm::length(glm::vec3(m[c]));
                                    if (len > 1e-6f) m[c] /= len;
                                }
                                m = glm::translate(m, part.offset * skel.scale);
                                m = glm::scale(m, part.size * skel.scale);
                                deferred.DrawCube(m, part.color, part.roughness, part.metallic, 0.0f);
                            }
                        }
                    }
                }
                // 3. MESH/CUBO STANDARD
                else if (scene.GetRegistry().all_of<MeshComponent>(entity)) {
                    if (scene.GetRegistry().all_of<HideProceduralVisualTag>(entity)) continue;   // blocco vestito da un prop: resta solo la collisione
                    // Modello a blocchi (es. arma): disegna i singoli blocchi coi loro materiali
                    const auto* blockModel = scene.GetRegistry().try_get<BlockModelComponent>(entity);
                    if (blockModel && blockModel->model && blockModel->model->mesh) {
                        // Mesh vera dell'arma (forgia delle armi): materiali e texture propri, senza ossa
                        static const std::vector<glm::mat4> s_NoBones(1, glm::mat4(1.0f));
                        static const SunEngine::SkinnedMaterial s_Plain;
                        const SunEngine::SkinnedModel& wm = *blockModel->model->mesh;
                        {   // fuori dalla vista: niente (raggio dall'ingombro del modello)
                            const BlockModel& bm = *blockModel->model;
                            const float r = std::max(0.6f, glm::length(bm.boundsMax - bm.boundsMin) * 0.5f * std::max({ transform.Scale.x, transform.Scale.y, transform.Scale.z }));
                            const glm::vec3 c = glm::vec3(transform.GetTransform() * glm::vec4((bm.boundsMin + bm.boundsMax) * 0.5f, 1.0f));
                            if (!deferred.IsSphereVisible(c, r)) continue;
                        }
                        const glm::mat4 entityMat = transform.GetTransform();
                        for (const auto& submesh : wm.meshes) {
                            DeferredRenderer::SkinnedDrawExtra ex;
                            ex.material = (submesh.materialIndex >= 0 && submesh.materialIndex < static_cast<int>(wm.materials.size()))
                                ? &wm.materials[submesh.materialIndex] : &s_Plain;
                            deferred.DrawSkinnedMesh(submesh, entityMat, s_NoBones, glm::vec4(1.0f), 0.6f, 0.0f, 0.0f,
                                nullptr, 1.0f, 0.0f, 0, 1.0f, &ex);
                        }
                        if (const SunEngine::SkinnedModel* mm = blockModel->model->ammo; mm && !blockModel->ammoHidden) {   // munizioni a vista
                            const glm::mat4 amMat = glm::translate(entityMat, blockModel->model->ammoAxis * blockModel->ammoOffset);
                            for (const auto& submesh : mm->meshes) {
                                DeferredRenderer::SkinnedDrawExtra ex;
                                ex.material = (submesh.materialIndex >= 0 && submesh.materialIndex < static_cast<int>(mm->materials.size()))
                                    ? &mm->materials[submesh.materialIndex] : &s_Plain;
                                deferred.DrawSkinnedMesh(submesh, amMat, s_NoBones, glm::vec4(1.0f), 0.6f, 0.0f, 0.0f,
                                    nullptr, 1.0f, 0.0f, 0, 1.0f, &ex);
                            }
                        }
                        if (const SunEngine::SkinnedModel* am = blockModel->model->action) {   // pompa: arretrata di actionOffset
                            const glm::mat4 actMat = glm::translate(entityMat, blockModel->model->actionAxis * blockModel->actionOffset);
                            for (const auto& submesh : am->meshes) {
                                DeferredRenderer::SkinnedDrawExtra ex;
                                ex.material = (submesh.materialIndex >= 0 && submesh.materialIndex < static_cast<int>(am->materials.size()))
                                    ? &am->materials[submesh.materialIndex] : &s_Plain;
                                deferred.DrawSkinnedMesh(submesh, actMat, s_NoBones, glm::vec4(1.0f), 0.6f, 0.0f, 0.0f,
                                    nullptr, 1.0f, 0.0f, 0, 1.0f, &ex);
                            }
                        }
                    }
                    else if (blockModel && blockModel->model) {
                        const glm::mat4 entityMat = transform.GetTransform();
                        for (const auto& part : blockModel->model->parts) {
                            deferred.DrawCube(BlockPartMatrix(entityMat, part), part.color,
                                part.roughness, part.metallic, part.emissive, 9);   // 9 = equipaggiamento: spigoli smussati e materiali
                        }
                    }
                    else {
                        const auto* surf = scene.GetRegistry().try_get<SurfaceMaterialComponent>(entity);
                        deferred.DrawCube(transform.GetTransform(), baseColor, 0.9f, 0.0f, 0.0f, surf ? surf->id : 0);
                    }
                }
            }
        }
    };

}