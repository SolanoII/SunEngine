#pragma once

#include "Components.h"
#include "../Scene/Scene.h"
#include "../Navigation/NavMeshQuery.h"
#include <unordered_map>

namespace SunEngine {

    class HordeAISystem {
    public:
        void Update(Scene& scene, NavMeshQuery& navQuery, float deltaTime);
    private:
        float m_Time = 0.0f;
        // per ogni preda: quando un altro dell'orda puo' prendersi il prossimo turno d'attacco (i turni non partono insieme)
        std::unordered_map<entt::entity, float> m_NextClaim;
    };

}