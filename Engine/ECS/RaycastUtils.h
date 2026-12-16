#pragma once

#include <glm/glm.hpp>
#include <entt/entt.hpp>
#include <algorithm>
#include <cmath>

#include "Components.h"
#include "Tags.h"
#include "../Scene/Scene.h"
#include "../Scene/TerrainShape.h"

namespace SunEngine {

    // Ray-AABB slab test. Ritorna true se il raggio colpisce il box entro maxDist.
    // outT riceve la distanza del primo hit.
    inline bool IntersectAABB(const glm::vec3& origin, const glm::vec3& dir,
        const glm::vec3& minB, const glm::vec3& maxB,
        float maxDist, float& outT) {
        float tMin = 0.0f, tMax = maxDist;
        for (int a = 0; a < 3; ++a) {
            if (std::abs(dir[a]) < 0.0001f) {
                if (origin[a] < minB[a] || origin[a] > maxB[a]) return false;
            }
            else {
                float invD = 1.0f / dir[a];
                float t0 = (minB[a] - origin[a]) * invD;
                float t1 = (maxB[a] - origin[a]) * invD;
                if (invD < 0.0f) std::swap(t0, t1);
                tMin = (std::max)(tMin, t0);
                tMax = (std::min)(tMax, t1);
                if (tMax < tMin) return false;
            }
        }
        outT = tMin;
        return tMin > 0.0f;
    }

    // Test LOS contro i soli ostacoli statici (muri, props).
    // Ritorna true se la linea da `from` a `to` è libera.
    // ignoreEntity: entità da ignorare (di solito il caller stesso).
    inline bool HasLineOfSight(Scene& scene,
        const glm::vec3& from,
        const glm::vec3& to,
        entt::entity ignoreEntity = entt::null) {
        glm::vec3 delta = to - from;
        float dist = glm::length(delta);
        if (dist < 0.001f) return true;

        glm::vec3 dir = delta / dist;

        auto& reg = scene.GetRegistry();
        auto staticView = reg.view<TransformComponent, ColliderComponent>(
            entt::exclude<PlayerTag, HealthComponent, CorpseComponent>   // <-- AGGIUNTO
        );
        // Nubi delle granate fumogene: chi ci sta dietro (o dentro, oltre i 2 metri) non si vede
        for (auto e : reg.view<SmokeCloudComponent, TransformComponent>()) {
            const auto& sc = reg.get<SmokeCloudComponent>(e);
            if (sc.timeLeft < 1.0f) continue;   // si sta diradando
            const glm::vec3 c = reg.get<TransformComponent>(e).Position + glm::vec3(0.0f, 1.0f, 0.0f);
            const float r = sc.radius * std::min(1.0f, sc.timeLeft / 2.0f + 0.5f);
            const float t = std::clamp(glm::dot(c - from, dir), 0.0f, dist);
            const glm::vec3 q = from + dir * t;
            if (glm::length(q - c) < r && dist > 2.0f) return false;
        }

        const TerrainShape* terrain = CollisionLegacy() ? nullptr : reg.ctx().find<TerrainShape>();
        if (terrain) {   // l'orlo dei crateri copre la vista; i pezzi a blocchi del terreno no
            float tt;
            if (terrain->Raycast(from, dir, dist - 0.05f, tt) && tt > 0.01f) return false;
        }
        for (auto e : staticView) {
            if (e == ignoreEntity) continue;
            if (terrain && reg.all_of<TerrainPieceTag>(e)) continue;

            const auto& trans = staticView.get<TransformComponent>(e);
            const auto& col = staticView.get<ColliderComponent>(e);

            // FIX #1: il box e' centrato su Position + localCenterOffset (non su Position)
            glm::vec3 half = col.halfExtents * trans.Scale;
            glm::vec3 center = GetColliderWorldCenter(trans, col);
            glm::vec3 minB = center - half;
            glm::vec3 maxB = center + half;

            float t;
            // Sottraggo un epsilon per non considerare il bersaglio stesso come ostruzione
            if (IntersectAABB(from, dir, minB, maxB, dist - 0.05f, t) && t > 0.01f) {
                return false;
            }
        }
        return true;
    }

}