#pragma once

#include "Components.h"
#include "../Scene/Scene.h"
#include "../AssetManager/BlueprintManager.h"

namespace SunEngine {

    class MeleeCombatSystem {
    public:
        void Update(Scene& scene, float deltaTime);
        // Chi ha un nemico entro DamageResolver::kEngageRange (MeleeEngagedComponent): base dell'impaccio delle armi
        // da fuoco a due mani in mischia
        static void UpdateEngagement(Scene& scene);

    private:
        void CheckMeleeHits(Scene& scene, entt::entity attacker, UnitStatsComponent& atkStats, MeleeStateComponent& atkMelee, TransformComponent& atkTrans);
    };

}