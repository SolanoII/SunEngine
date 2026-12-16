#pragma once
// Equipaggiamenti di campo: gli effetti che restano a terra o addosso dopo l'uso.
//   Nube fumogena  (granata "grenade_effect": "smoke"): copre la vista (HasLineOfSight, RaycastUtils.h) per la sua durata.
//   Olio che brucia ("fire"): chi ci sta dentro, se nemico di chi l'ha lanciato, brucia ogni mezzo secondo.
//   Razzo illuminante ("flare"): chi sta nel cerchio di luce resta visibile a tutti (RevealedComponent) finche' dura.
//   Filo spinato ("equipment_type": "barbed_wire"): i nemici che lo attraversano rallentano e si feriscono.
//   Rallentamenti (SlowComponent): tagliola (fermo), filo spinato; li leggono MovementSystem e l'IA.
// Corno da guerra e cassetta del genio stanno in EquipmentSystem (AmmoSystem.h), che usa le funzioni qui sotto.
#include "Components.h"
#include "VfxEvents.h"
#include "DamageResolver.h"
#include "HitUtils.h"
#include "../Scene/Scene.h"
#include "../AssetManager/BlueprintManager.h"
#include <algorithm>
#include <cmath>
#include <unordered_map>
#include <vector>

namespace SunEngine {

    namespace FieldGear {

        inline bool Enemy(entt::registry& reg, entt::entity owner, int team, entt::entity e) {
            if (e == owner || !reg.valid(e) || reg.all_of<CorpseComponent>(e)) return false;
            if (!reg.all_of<UnitStatsComponent, TransformComponent, HealthComponent>(e)) return false;
            if (reg.get<HealthComponent>(e).currentHealth <= 0.0f) return false;
            if (team < 0) return true;
            const auto* t = reg.try_get<TeamComponent>(e);
            return !t || t->team != team;
        }

        inline void Slow(entt::registry& reg, entt::entity e, float mult, float time) {
            auto& s = reg.get_or_emplace<SlowComponent>(e);
            if (s.timeLeft <= 0.0f || mult < s.mult) s.mult = mult;   // vale il rallentamento piu' forte
            s.timeLeft = std::max(s.timeLeft, time);
        }

        inline entt::entity Spawn(Scene& scene, const glm::vec3& pos) {
            const entt::entity e = scene.CreateEntity();
            scene.GetRegistry().emplace<TransformComponent>(e).Position = pos;
            return e;
        }

        // Effetto della granata quando tocca terra o scade la spoletta
        inline void Detonate(Scene& scene, const std::string& effect, const glm::vec3& pos, entt::entity owner, int team,
                             float radius, float duration, float dps) {
            auto& reg = scene.GetRegistry();
            if (effect == "smoke") {
                auto& s = reg.emplace<SmokeCloudComponent>(Spawn(scene, pos));
                s.radius = radius > 0.1f ? radius : 5.0f; s.timeLeft = duration > 0.1f ? duration : 12.0f;
            }
            else if (effect == "fire") {
                auto& f = reg.emplace<FireZoneComponent>(Spawn(scene, pos));
                f.owner = owner; f.team = team;
                f.radius = radius > 0.1f ? radius : 2.5f; f.timeLeft = duration > 0.1f ? duration : 6.0f; f.dps = dps > 0.0f ? dps : 15.0f;
            }
            else if (effect == "flare") {
                auto& f = reg.emplace<FlareComponent>(Spawn(scene, pos));
                f.radius = radius > 0.1f ? radius : 18.0f; f.timeLeft = duration > 0.1f ? duration : 10.0f;
            }
        }

        inline entt::entity PlaceWire(Scene& scene, entt::entity owner, int team, const WeaponBlueprint& bp, const glm::vec3& pos) {
            const entt::entity e = Spawn(scene, pos);
            auto& w = scene.GetRegistry().emplace<BarbedWireComponent>(e);
            w.owner = owner; w.team = team;
            w.radius = bp.effect_radius > 0.1f ? bp.effect_radius : 1.3f;
            w.dps = bp.effect_dps > 0.0f ? bp.effect_dps : 6.0f;
            w.slow = bp.slow_mult < 0.999f ? bp.slow_mult : 0.4f;
            w.timeLeft = bp.effect_duration > 0.1f ? bp.effect_duration : 120.0f;
            return e;
        }
    }

    class FieldGearSystem {
    public:
        void Update(Scene& scene, float dt) {
            auto& reg = scene.GetRegistry();
            Tick<SlowComponent>(reg, dt);
            Tick<RevealedComponent>(reg, dt);
            std::vector<entt::entity> gone;
            static const DamageSplit kFire = DamageSplit::Pure(DamageType::Fire);
            static const DamageSplit kSlash = DamageSplit::Pure(DamageType::Slash);

            for (auto e : reg.view<SmokeCloudComponent, TransformComponent>()) {
                auto& s = reg.get<SmokeCloudComponent>(e);
                s.timeLeft -= dt;
                if (s.timeLeft <= 0.0f) { gone.push_back(e); continue; }
                s.puff -= dt;
                if (s.puff <= 0.0f && s.timeLeft > 1.5f) {
                    s.puff = 0.15f;
                    VfxEvent v; v.kind = VfxKind::SmokeCloud; v.pos = reg.get<TransformComponent>(e).Position; v.scale = s.radius; EmitVfx(v);
                }
            }
            for (auto e : reg.view<FireZoneComponent, TransformComponent>()) {
                auto& f = reg.get<FireZoneComponent>(e);
                f.timeLeft -= dt;
                if (f.timeLeft <= 0.0f) { gone.push_back(e); continue; }
                const glm::vec3 c = reg.get<TransformComponent>(e).Position;
                f.puff -= dt;
                if (f.puff <= 0.0f) { f.puff = 0.08f; VfxEvent v; v.kind = VfxKind::FireBurn; v.pos = c; v.scale = f.radius; EmitVfx(v); }
                Burn(scene, c, f.radius, f.owner, f.team, f.dps * dt, kFire, 1.6f);
            }
            for (auto e : reg.view<FlareComponent, TransformComponent>()) {
                auto& f = reg.get<FlareComponent>(e);
                f.timeLeft -= dt;
                if (f.timeLeft <= 0.0f) { gone.push_back(e); continue; }
                const glm::vec3 c = reg.get<TransformComponent>(e).Position;
                f.puff -= dt;
                if (f.puff <= 0.0f) { f.puff = 0.2f; VfxEvent v; v.kind = VfxKind::FlareLight; v.pos = c; v.scale = f.radius; EmitVfx(v); }
                for (auto u : reg.view<UnitStatsComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
                    const glm::vec3 p = reg.get<TransformComponent>(u).Position;
                    if (glm::length(glm::vec2(p.x - c.x, p.z - c.z)) <= f.radius) reg.get_or_emplace<RevealedComponent>(u).timeLeft = 0.6f;
                }
            }
            for (auto e : reg.view<BarbedWireComponent, TransformComponent>()) {
                auto& w = reg.get<BarbedWireComponent>(e);
                w.timeLeft -= dt;
                if (w.timeLeft <= 0.0f) { gone.push_back(e); continue; }
                const glm::vec3 c = reg.get<TransformComponent>(e).Position;
                for (auto u : reg.view<UnitStatsComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
                    if (!FieldGear::Enemy(reg, w.owner, w.team, u)) continue;
                    const glm::vec3 p = reg.get<TransformComponent>(u).Position;
                    if (glm::length(glm::vec2(p.x - c.x, p.z - c.z)) > w.radius || std::abs(p.y - c.y) > 1.2f) continue;
                    FieldGear::Slow(reg, u, w.slow, 0.3f);
                }
                Burn(scene, c, w.radius, w.owner, w.team, w.dps * dt, kSlash, 1.2f);
            }
            for (auto e : gone) if (reg.valid(e)) scene.DestroyEntity(e);
        }

        // Fine partita: via fumo, fuoco, razzi e filo
        void Clear(Scene& scene) {
            auto& reg = scene.GetRegistry();
            std::vector<entt::entity> all;
            for (auto e : reg.view<SmokeCloudComponent>()) all.push_back(e);
            for (auto e : reg.view<FireZoneComponent>()) all.push_back(e);
            for (auto e : reg.view<FlareComponent>()) all.push_back(e);
            for (auto e : reg.view<BarbedWireComponent>()) all.push_back(e);
            for (auto e : all) if (reg.valid(e)) scene.DestroyEntity(e);
        }

    private:
        template <class T>
        static void Tick(entt::registry& reg, float dt) {
            std::vector<entt::entity> done;
            for (auto e : reg.view<T>()) { auto& c = reg.get<T>(e); c.timeLeft -= dt; if (c.timeLeft <= 0.0f) done.push_back(e); }
            for (auto e : done) reg.remove<T>(e);
        }

        // Danno continuo ai nemici nel cerchio: si accumula e si applica a scatti di mezzo secondo (numeri leggibili)
        std::unordered_map<entt::entity, float> m_Pending;
        void Burn(Scene& scene, const glm::vec3& c, float radius, entt::entity owner, int team, float amount, const DamageSplit& split, float height) {
            auto& reg = scene.GetRegistry();
            for (auto u : reg.view<UnitStatsComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
                if (!FieldGear::Enemy(reg, owner, team, u)) continue;
                const glm::vec3 p = reg.get<TransformComponent>(u).Position;
                if (glm::length(glm::vec2(p.x - c.x, p.z - c.z)) > radius || std::abs(p.y - c.y) > height) continue;
                float& acc = m_Pending[u];
                acc += amount;
                if (acc < 4.0f) continue;
                auto& h = reg.get<HealthComponent>(u);
                const float before = h.currentHealth;
                DamageResolver::ResolveHit(acc, 0, HitboxLocation::LeftLeg, reg.get<UnitStatsComponent>(u), h, &split);
                acc = 0.0f;
                if (owner != entt::null && reg.valid(owner)) EmitHitFeedback(scene, owner, u, p + glm::vec3(0.0f, 0.6f, 0.0f), HitboxLocation::LeftLeg, before);
            }
        }
    };

}
