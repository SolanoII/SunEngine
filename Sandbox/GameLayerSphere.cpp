// La Sfera: unita' di prova che impugna qualunque arma del gioco, sempre ("equip_all" nel blueprint Units/sfera.json).
//
// Corpo: una sfera di ferro con la fascia d'ottone e l'occhio acceso davanti, disegnata da RenderSystem al posto dei
// cubi dello scheletro (Skeletons/sfera.json), che restano le hitbox. Niente modello animato, niente mani: l'arma
// fluttua davanti alla sfera con le stesse leggi dell'impugnatura dei soldati (WeaponHold.h), applicate a un corpo
// finto fatto di due "spalle" ai lati della sfera e di un braccio teso in avanti. Cosi' ogni arma prende la sua posa
// giusta (fucile, pistola, arma all'anca, da spalla, arma bianca) senza tabelle a parte. Nei colpi di mischia il
// "braccio" scatta in avanti e torna, cosi' anche le armi bianche si vedono colpire.
#include "GameLayer.h"
#include "Engine/ECS/AmmoSystem.h"
#include <glm/gtx/euler_angles.hpp>
#include <imgui.h>
#include <algorithm>
#include <cmath>

namespace SunEngine {

    bool GameLayer::IsSphereUnit(const std::string& unitId) {
        const auto* bp = unitId.empty() ? nullptr : BlueprintManager::Get().GetUnit(unitId);
        return bp && bp->animated_body == "sphere";
    }

    bool GameLayer::PlayerIsSphere() {
        const auto* uid = m_Scene.GetRegistry().try_get<UnitBlueprintId>(m_PlayerEntity);
        return uid && IsSphereUnit(uid->id);
    }

    // Personaggi di debug (la Sfera): come un dio. Ogni fotogramma vita piena e invulnerabile, caricatore e riserva
    // pieni, usi della dotazione al massimo, fiato pieno, morale incrollabile. Vale per il giocatore e per i bot.
    void GameLayer::UpdateDebugUnits() {
        auto& reg = m_Scene.GetRegistry();
        auto& bpm = BlueprintManager::Get();
        for (auto e : reg.view<UnitBlueprintId, HealthComponent>(entt::exclude<CorpseComponent>)) {
            const auto* ub = bpm.GetUnit(reg.get<UnitBlueprintId>(e).id);
            if (!ub || !ub->debug_unit) continue;
            auto& h = reg.get<HealthComponent>(e);
            h.invulnerable = true;
            h.currentHealth = h.maxHealth;
            if (auto* st = reg.try_get<UnitStatsComponent>(e)) { st->stamina = st->maxStamina; st->staminaExhausted = false; st->currentHealth = st->maxHealth; }
            if (auto* mo = reg.try_get<MoraleComponent>(e)) { mo->unbreakable = true; mo->suppression = 0.0f; mo->suppressed = false; }
            const auto* inv = reg.try_get<InventoryComponent>(e);
            auto* ammo = reg.try_get<AmmoComponent>(e);
            if (inv && ammo) {
                ammo->infinite = true;
                for (int i = 0; i < 2; ++i)
                    if (const auto* w = bpm.GetWeapon(inv->GetSlotItemId(i))) {
                        ammo->reserve[i] = std::max(ammo->reserve[i], Ammo::StartingReserve(*w, ub->id));
                        ammo->magazine[i] = std::max(ammo->magazine[i], w->magazine_size);
                    }
                for (int k = 0; k < 3; ++k)
                    if (const auto* w = bpm.GetWeapon(inv->GetSlotItemId(4 + k))) ammo->equipmentUses[k] = std::max(ammo->equipmentUses[k], w->equipment_uses);
            }
            if (auto* ws = reg.try_get<WeaponStateComponent>(e)) {   // il caricatore non scende mai
                if (const auto* wid = reg.try_get<WeaponBlueprintId>(e))
                    if (const auto* w = bpm.GetWeapon(wid->id); w && !w->is_melee && !w->is_equipment && w->magazine_size > 0) {
                        ws->currentAmmo = w->magazine_size;
                        ws->isReloading = false;
                    }
            }
        }
    }

    void GameLayer::GiveSphereOnce() {
        if (m_Profile.sphereGiven || !BlueprintManager::Get().GetUnit("sfera")) return;
        m_Profile.sphereGiven = true;
        for (const auto& u : m_PlayerRoster) if (u.blueprintId == "sfera") return;   // c'e' gia'
        TrainedUnit s{ "Sfera", "sfera", glm::vec4(0.34f, 0.32f, 0.30f, 1.0f) };
        s.ApplyDefaultLoadout();
        m_PlayerRoster.push_back(s);
        EnsureUnitUids();
    }

    // Corpo finto della Sfera e leggi dell'impugnatura: vale per il giocatore e per i bot
    bool GameLayer::SphereHold(entt::entity e, bool leftHand, TransformComponent& weaponTransform, const BlockModel* model,
        const WeaponBlueprint* bp, bool otherHandBusy, WeaponHoldState& state, WeaponHoldInput in, float pitchDeg) {
        auto& reg = m_Scene.GetRegistry();
        const auto* pt = reg.try_get<TransformComponent>(e);
        const auto* skel = reg.try_get<SkeletonComponent>(e);
        if (!pt || !skel || skel->data.blocks.empty()) return false;

        // centro e raggio della sfera = blocco del torso
        const auto world = skel->data.ComputeWorldTransforms(pt->Position, pt->Rotation, skel->scale);
        const glm::vec3 c = glm::vec3(world[0][3]);
        const float r = 0.5f * glm::length(glm::vec3(world[0][0]));
        const float yaw = glm::radians(pt->Rotation.y);
        const glm::vec3 up(0.0f, 1.0f, 0.0f);
        const glm::vec3 fwd(-std::sin(yaw), 0.0f, -std::cos(yaw));
        const glm::vec3 right(std::cos(yaw), 0.0f, -std::sin(yaw));
        const float side = leftHand ? -1.0f : 1.0f;

        // colpo di mischia: il braccio finto scatta in avanti e torna (fase attiva), un po' indietro nella carica
        float lunge = 0.0f;
        if (const auto* ms = reg.try_get<MeleeStateComponent>(e)) {
            if (ms->currentPhase == MeleePhase::Active) lunge = 0.28f;
            else if (ms->currentPhase != MeleePhase::None) lunge = -0.06f;
        }

        const bool equipment = bp && !bp->equipment_type.empty();
        if (model && model->hasGripRight && !equipment) {
            WeaponHoldBody body;
            body.shoulder = c + right * (side * r * 0.62f) + up * (r * 0.25f) + fwd * (r * 0.55f);
            body.otherShoulder = c - right * (side * r * 0.62f) + up * (r * 0.25f) + fwd * (r * 0.55f);
            body.elbow = body.shoulder + fwd * (0.16f + lunge * 0.5f) - up * 0.10f;
            body.hand = body.elbow + fwd * (0.18f + lunge * 0.5f) + right * (side * 0.03f);
            body.armLen = glm::distance(body.shoulder, body.elbow) + glm::distance(body.elbow, body.hand);
            body.fwd = fwd;
            in.kind = HoldKindOf(bp, *model, otherHandBusy);
            in.leftHand = leftHand;
            if (lunge > 0.0f) in.aiming = false;
            const WeaponHoldResult res = SolveWeaponHold(state, body, WeaponGripsOf(*model), in);
            weaponTransform.Position = res.position;
            float y = 0.0f, p = 0.0f, ro = 0.0f;
            glm::extractEulerAngleYXZ(res.basis, y, p, ro);   // stesso ordine di TransformComponent::GetTransform
            weaponTransform.Rotation = glm::degrees(glm::vec3(p, y, ro));
            // il calcio non entra nella sfera: spinta fuori lungo la direzione dal centro
            TransformComponent probe = weaponTransform; probe.Scale = glm::vec3(1.0f);
            const glm::vec3 butt = glm::vec3(probe.GetTransform() * glm::vec4(WeaponGripsOf(*model).butt, 1.0f));
            const glm::vec3 d = butt - c;
            const float dl = glm::length(d);
            if (dl < r * 1.02f && dl > 1e-4f) weaponTransform.Position += d / dl * (r * 1.02f - dl);
            return true;
        }

        // attrezzi e armi senza impugnature nel modello: davanti di lato, verso la mira
        weaponTransform.Position = c + right * (side * r * 0.9f) + fwd * (r * 0.8f + lunge) - up * (r * 0.1f);
        weaponTransform.Rotation = glm::vec3(pitchDeg, pt->Rotation.y, 0.0f);
        return true;
    }

    bool GameLayer::PlaceWeaponOnSphere(bool leftHand, TransformComponent& weaponTransform, const BlockModel* model,
        const WeaponBlueprint* bp, bool otherHandBusy) {
        const auto* pt = m_Scene.GetRegistry().try_get<TransformComponent>(m_PlayerEntity);
        if (!pt) return false;
        // mira: la stessa direzione che usa WeaponSystem per il colpo
        glm::mat4 aimRot = glm::rotate(glm::mat4(1.0f), glm::radians(pt->AimYaw), glm::vec3(0.0f, 1.0f, 0.0f));
        aimRot = glm::rotate(aimRot, glm::radians(pt->AimPitch * m_WeaponPitchFactor), glm::vec3(1.0f, 0.0f, 0.0f));
        WeaponHoldInput in;
        in.aimDir = glm::normalize(glm::vec3(aimRot * glm::vec4(0.0f, 0.0f, -1.0f, 0.0f)));
        in.aiming = m_HoldInput.aiming || m_HoldInput.firing || m_PlayerAimingNow;
        in.sprinting = m_HoldInput.sprinting && m_HoldInput.isMoving;
        in.shot = m_HoldInput.shotFired && !leftHand;
        in.speed = m_HoldInput.isMoving ? std::max(0.0f, m_HoldInput.groundSpeed) : 0.0f;
        in.dt = m_HoldDt;
        return SphereHold(m_PlayerEntity, leftHand, weaponTransform, model, bp, otherHandBusy, leftHand ? m_HoldLeft : m_HoldRight, in,
                          pt->AimPitch * m_WeaponPitchFactor);
    }

    // Bot Sfera: l'arma segue la sua mira (sempre "in mira": i bot sparano appena vedono qualcuno)
    bool GameLayer::PlaceBotWeaponOnSphere(entt::entity bot, TransformComponent& weaponTransform, const BlockModel* model, const WeaponBlueprint* bp) {
        const auto* t = m_Scene.GetRegistry().try_get<TransformComponent>(bot);
        if (!t) return false;
        const glm::mat4 aimRot = glm::eulerAngleYXZ(glm::radians(t->AimYaw), glm::radians(t->AimPitch), 0.0f);
        WeaponHoldInput in;
        in.aimDir = glm::normalize(glm::vec3(aimRot * glm::vec4(0.0f, 0.0f, -1.0f, 0.0f)));
        in.aiming = true;
        in.dt = std::min(ImGui::GetIO().DeltaTime, 0.1f);
        return SphereHold(bot, false, weaponTransform, model, bp, false, m_SphereHolds[bot], in, t->AimPitch);
    }
}
