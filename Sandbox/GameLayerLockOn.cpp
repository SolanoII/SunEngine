// Aggancio in mischia e lettura del colpo, e i ritocchi del mirino.
//
// ALT SINISTRO aggancia il nemico piu' vicino al mirino (entro 10 m, a vista; o chi ti sta addosso entro 4 m);
// ALT di nuovo sgancia. Agganciati la visuale e il corpo seguono il bersaglio e WASD gira attorno a lui.
// Sul bersaglio agganciato (solo su quello) quando carica un colpo compare il TIPO del colpo, con l'anello che si
// chiude fino all'impatto e la risposta che lo batte (carta-sasso-forbice, DamageResolver):
//   arancio PESANTE (lento a partire) -> BASSO (C): lo sbilancia
//   rosso   NORMALE                   -> PESANTE (tieni F): lo assorbe e lo travolge; oppure PARATA (Q)
//   viola   BASSO (veloce)            -> NORMALE (F): lo travolge; oppure PARATA (Q)
// L'indicatore diventa verde quando stai caricando la risposta giusta (o parando, dove la parata vale).
// Il bersaglio morto passa al nemico piu' vicino (entro 7 m); troppo lontano (14 m), fuori vista per 1,5 s o mirando
// con un'arma da fuoco (destro) l'aggancio si scioglie.
//
// Mirino: le tacche si aprono quanto la deviazione vera del prossimo colpo (i colpi cadono dentro); una X arancio
// segna dove il colpo si fermerebbe quando la canna e' dietro un riparo e il mirino no; una spunta al centro conferma
// ogni colpo a segno (rossa sull'uccisione).
#include "GameLayer.h"
#include "Engine/ECS/DamageResolver.h"
#include "Engine/ECS/RaycastUtils.h"
#include "Engine/Core/Input.h"
#include "Engine/Core/MathUtils.h"
#include "Engine/Core/Random.h"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <GLFW/glfw3.h>
#include <imgui.h>
#include <algorithm>
#include <cmath>

namespace SunEngine {

    namespace {
        constexpr float kLockRange = 10.0f;      // per agganciare
        constexpr float kLockBreak = 14.0f;      // oltre si sgancia
        constexpr float kLockSwitch = 7.0f;      // bersaglio caduto: il prossimo entro questa distanza
        constexpr float kLockLostLos = 1.5f;     // secondi fuori vista prima di sganciare

        float FeetY(const entt::registry& reg, entt::entity e, const TransformComponent& t, float* height = nullptr) {
            float h = 1.8f, f = t.Position.y;
            if (const auto* c = reg.try_get<ColliderComponent>(e)) {
                h = std::max(0.6f, c->halfExtents.y * 2.0f * t.Scale.y);
                f = t.Position.y + (c->localCenterOffset.y - c->halfExtents.y) * t.Scale.y;
            }
            if (height) *height = h;
            return f;
        }
        glm::vec3 ChestOf(const entt::registry& reg, entt::entity e) {
            const auto& t = reg.get<TransformComponent>(e);
            float h;
            const float f = FeetY(reg, e, t, &h);
            return glm::vec3(t.Position.x, f + 0.62f * h, t.Position.z);
        }
        float YawTo(const glm::vec3& from, const glm::vec3& to) {
            return glm::degrees(std::atan2(-(to.x - from.x), -(to.z - from.z)));   // avanti = (-sin, -cos)
        }
        float AngleBetween(float a, float b) {
            float d = std::fmod(a - b + 540.0f, 360.0f) - 180.0f;
            return std::abs(d);
        }
    }

    void GameLayer::ReleaseLock() {
        m_Lock.target = entt::null;
        m_Lock.lostTimer = 0.0f;
    }

    entt::entity GameLayer::FindLockTarget(float maxDist, float maxAngleDeg, entt::entity exclude) {
        auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(m_PlayerEntity)) return entt::null;
        const auto& pt = reg.get<TransformComponent>(m_PlayerEntity);
        const glm::vec3 eye = ChestOf(reg, m_PlayerEntity) + glm::vec3(0.0f, 0.35f, 0.0f);
        entt::entity best = entt::null;
        float bestScore = 1e9f;
        for (auto e : reg.view<TransformComponent, HealthComponent, UnitStatsComponent>(entt::exclude<CorpseComponent>)) {
            if (e == m_PlayerEntity || e == exclude) continue;
            if (reg.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
            if (SameTeam(reg, m_PlayerEntity, e)) continue;
            if (!reg.all_of<TeamComponent>(e) && !reg.all_of<HordeAgentComponent>(e) && !reg.all_of<TrainingDummyComponent>(e)) continue;
            const glm::vec3 chest = ChestOf(reg, e);
            glm::vec3 d = chest - pt.Position; d.y = 0.0f;
            const float dist = glm::length(d);
            if (dist > maxDist) continue;
            const float ang = AngleBetween(pt.AimYaw, YawTo(pt.Position, chest));
            if (ang > maxAngleDeg) continue;
            if (!HasLineOfSight(m_Scene, eye, chest, m_PlayerEntity)) continue;
            const float score = ang / maxAngleDeg * 0.6f + dist / maxDist * 0.4f;
            if (score < bestScore) { bestScore = score; best = e; }
        }
        return best;
    }

    bool GameLayer::UpdateLockOn(float dt, TransformComponent& t, const glm::vec2& mouseDelta) {
        auto& reg = m_Scene.GetRegistry();
        (void)mouseDelta;
        if (m_Lock.owner != m_PlayerEntity) { m_Lock = LockOnState{}; m_Lock.owner = m_PlayerEntity; }
        m_Lock.noTargetTimer = std::max(0.0f, m_Lock.noTargetTimer - dt);

        const bool key = Input::IsKeyPressed(GLFW_KEY_LEFT_ALT);
        const bool pressed = key && !m_Lock.keyWas;
        m_Lock.keyWas = key;
        if (pressed) {
            if (m_Lock.target != entt::null) ReleaseLock();
            else {
                m_Lock.target = FindLockTarget(kLockRange, 45.0f, entt::null);
                if (m_Lock.target == entt::null) m_Lock.target = FindLockTarget(4.0f, 180.0f, entt::null);   // chi ti sta addosso, anche di lato
                m_Lock.lostTimer = 0.0f;
                if (m_Lock.target == entt::null) m_Lock.noTargetTimer = 1.2f;
            }
        }
        if (m_Lock.target == entt::null) return false;

        // mirando con un'arma da fuoco si torna alla mira libera
        bool rangedAim = false;
        if (Input::IsMouseButtonPressed(GLFW_MOUSE_BUTTON_RIGHT))
            if (const auto* inv = reg.try_get<InventoryComponent>(m_PlayerEntity)) {
                const auto* bp = BlueprintManager::Get().GetWeapon(inv->GetActiveWeaponId());
                rangedAim = bp && !bp->is_melee && !bp->is_equipment && inv->GetEquipStance() != EquipStance::MeleePure;
            }
        const bool alive = reg.valid(m_Lock.target) && !reg.all_of<CorpseComponent>(m_Lock.target) &&
            reg.all_of<HealthComponent, TransformComponent>(m_Lock.target) && reg.get<HealthComponent>(m_Lock.target).currentHealth > 0.0f;
        if (!alive) {
            const entt::entity old = m_Lock.target;
            m_Lock.target = FindLockTarget(kLockSwitch, 100.0f, reg.valid(old) ? old : entt::null);
            m_Lock.lostTimer = 0.0f;
        }
        else if (rangedAim) ReleaseLock();
        else {
            const glm::vec3 chest = ChestOf(reg, m_Lock.target);
            glm::vec3 d = chest - t.Position; d.y = 0.0f;
            if (glm::length(d) > kLockBreak) ReleaseLock();
            else {
                const glm::vec3 eye = ChestOf(reg, m_PlayerEntity) + glm::vec3(0.0f, 0.35f, 0.0f);
                m_Lock.lostTimer = HasLineOfSight(m_Scene, eye, chest, m_PlayerEntity) ? 0.0f : m_Lock.lostTimer + dt;
                if (m_Lock.lostTimer > kLockLostLos) ReleaseLock();
            }
        }
        if (m_Lock.target == entt::null) return false;

        // Visuale e corpo verso il bersaglio
        const glm::vec3 chest = ChestOf(reg, m_Lock.target);
        t.AimYaw = LerpAngle(t.AimYaw, YawTo(t.Position, chest), std::min(1.0f, 12.0f * dt));
        const glm::vec3 eye = ChestOf(reg, m_PlayerEntity) + glm::vec3(0.0f, 0.35f, 0.0f);
        glm::vec3 flat = chest - eye; const float dy = flat.y; flat.y = 0.0f;
        const float wantPitch = std::clamp(glm::degrees(std::atan2(dy, std::max(0.5f, glm::length(flat)))) - 6.0f, -35.0f, 25.0f);
        t.AimPitch += (wantPitch - t.AimPitch) * std::min(1.0f, 8.0f * dt);
        return true;
    }

    // ------------------------------------------------------------------ indicatore sul bersaglio agganciato
    void GameLayer::RenderLockOnHUD() {
        auto& reg = m_Scene.GetRegistry();
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        const ImGuiIO& io = ImGui::GetIO();
        const float ui = std::clamp(io.DisplaySize.y / 1080.0f, 0.7f, 2.0f);

        if (m_Lock.noTargetTimer > 0.0f && m_Lock.target == entt::null) {
            const char* txt = "Nessun nemico da agganciare (entro 10 m, davanti)";
            const ImVec2 ts = ImGui::CalcTextSize(txt);
            const ImVec2 p(io.DisplaySize.x * 0.5f - ts.x * 0.5f, io.DisplaySize.y * 0.62f);
            dl->AddText(ImVec2(p.x + 1, p.y + 1), IM_COL32(0, 0, 0, 200), txt);
            dl->AddText(p, IM_COL32(230, 220, 200, static_cast<int>(255 * std::min(1.0f, m_Lock.noTargetTimer))), txt);
        }
        if (m_Lock.target == entt::null || !reg.valid(m_Lock.target) || !reg.all_of<TransformComponent>(m_Lock.target)) return;
        const auto* pm = reg.try_get<MeleeStateComponent>(m_PlayerEntity);
        const auto* tm = reg.try_get<MeleeStateComponent>(m_Lock.target);

        const glm::mat4 vp = m_Camera.GetViewProjection();
        const glm::vec3 chest = ChestOf(reg, m_Lock.target);
        const glm::vec4 clip = vp * glm::vec4(chest, 1.0f);
        if (clip.w <= 0.05f) return;
        const glm::vec3 ndc = glm::vec3(clip) / clip.w;
        const ImVec2 c((ndc.x + 1.0f) * 0.5f * io.DisplaySize.x, (1.0f - ndc.y) * 0.5f * io.DisplaySize.y);
        const float R = 46.0f * ui;

        // rombo dell'aggancio sul petto del bersaglio e cerchio spento
        {
            const float s = 6.0f * ui;
            dl->AddQuad(ImVec2(c.x, c.y - s), ImVec2(c.x + s, c.y), ImVec2(c.x, c.y + s), ImVec2(c.x - s, c.y), IM_COL32(240, 230, 210, 220), 2.0f);
            dl->AddCircle(c, R, IM_COL32(200, 200, 200, 60), 40, 2.0f * ui);
        }

        using AK = DamageResolver::AttackKind;
        const AK incoming = tm && (tm->currentPhase == MeleePhase::Windup || (tm->currentPhase == MeleePhase::Active && !tm->hasHitInThisAttack))
            ? DamageResolver::KindOf(*tm) : AK::None;
        if (incoming != AK::None) {
            // tempo all'impatto (carica + meta' circa della fase attiva)
            float windup = 0.4f, active = 0.1f;
            if (const auto* wbp = DamageResolver::ResolveMeleeWeapon(reg, m_Lock.target); wbp && wbp->hasMoveset) {
                auto it = wbp->moveset.nodes.find(tm->currentAttackNode);
                if (it != wbp->moveset.nodes.end()) {
                    const MeleeTiming tmg = DamageResolver::EffectiveTiming(it->second, tm->currentAttack, tm->currentAttackNode);
                    windup = tmg.windup; active = tmg.active;
                }
            }
            const float total = windup + active * DamageResolver::kMeleeContactPoint;
            const float elapsed = tm->currentPhase == MeleePhase::Windup ? tm->stateTimer : windup + tm->stateTimer;
            const float left01 = std::clamp(1.0f - elapsed / std::max(0.05f, total), 0.0f, 1.0f);

            // stai gia' rispondendo nel modo giusto?
            const AK mine = pm && (pm->currentPhase == MeleePhase::Windup || pm->currentPhase == MeleePhase::Active) ? DamageResolver::KindOf(*pm) : AK::None;
            const bool parrying = pm && DamageResolver::IsParryActive(*pm);
            const bool right = (mine != AK::None && DamageResolver::Beats(mine, incoming)) || (parrying && incoming != AK::Heavy);

            const ImVec4 base = incoming == AK::Low ? ImVec4(0.78f, 0.38f, 1.0f, 1.0f) : (incoming == AK::Heavy ? ImVec4(1.0f, 0.58f, 0.12f, 1.0f) : ImVec4(1.0f, 0.22f, 0.18f, 1.0f));
            const ImVec4 colv = right ? ImVec4(0.35f, 1.0f, 0.45f, 1.0f) : base;
            const float pulse = 0.75f + 0.25f * std::sin(static_cast<float>(ImGui::GetTime()) * 18.0f);
            const ImU32 col = ImGui::GetColorU32(ImVec4(colv.x, colv.y, colv.z, pulse));
            // anello che si chiude fino all'impatto
            dl->PathArcTo(c, R, -1.5707963f, -1.5707963f + 6.2831853f * left01, 48);
            dl->PathStroke(col, 0, 7.0f * ui);
            // simbolo del tipo sopra il bersaglio: uno, due o nessuna barra
            const char* name = incoming == AK::Low ? "BASSO" : (incoming == AK::Heavy ? "PESANTE" : "NORMALE");
            ImGui::PushFont(nullptr);
            const ImVec2 ns = ImGui::CalcTextSize(name);
            const float big = 1.6f;
            const ImVec2 np(c.x - ns.x * big * 0.5f, c.y - R - 14.0f * ui - ns.y * big);
            dl->AddText(ImGui::GetFont(), ImGui::GetFontSize() * big, ImVec2(np.x + 2, np.y + 2), IM_COL32(0, 0, 0, 200), name);
            dl->AddText(ImGui::GetFont(), ImGui::GetFontSize() * big, np, ImGui::GetColorU32(colv), name);
            ImGui::PopFont();

            const char* line = incoming == AK::Heavy ? "rispondi con un BASSO (C): lo sbilancia  -  non parare"
                : (incoming == AK::Normal ? "rispondi con un PESANTE (tieni F): lo assorbe  -  oppure PARATA (Q)"
                                          : "rispondi con un NORMALE (F): lo travolge  -  oppure PARATA (Q)");
            const ImVec2 ts = ImGui::CalcTextSize(line);
            const ImVec2 p(c.x - ts.x * 0.5f, c.y + R + 30.0f * ui);
            dl->AddRectFilled(ImVec2(p.x - 6, p.y - 3), ImVec2(p.x + ts.x + 6, p.y + ts.y + 3), IM_COL32(0, 0, 0, 150), 3.0f);
            dl->AddText(p, ImGui::GetColorU32(colv), line);
        }

        // Stamina del bersaglio: barretta sotto il cerchio
        if (const auto* ts = reg.try_get<UnitStatsComponent>(m_Lock.target); ts && ts->maxStamina > 0.0f) {
            const float w = 70.0f * ui, y = c.y + R + 10.0f * ui;
            const float f = std::clamp(ts->stamina / ts->maxStamina, 0.0f, 1.0f);
            dl->AddRectFilled(ImVec2(c.x - w * 0.5f, y), ImVec2(c.x + w * 0.5f, y + 4.0f * ui), IM_COL32(20, 20, 20, 170));
            dl->AddRectFilled(ImVec2(c.x - w * 0.5f, y), ImVec2(c.x - w * 0.5f + w * f, y + 4.0f * ui), f < 0.25f ? IM_COL32(255, 90, 60, 230) : IM_COL32(230, 210, 120, 220));
            // velocita' dei suoi colpi (abilita' in mischia) e impaccio
            char sp[96];
            const bool enc = DamageResolver::IsEncumbered(reg, m_Lock.target);
            std::snprintf(sp, sizeof(sp), "colpi %d%%%s", static_cast<int>(std::round(DamageResolver::MeleeSpeed(reg, m_Lock.target) * 100.0f)), enc ? "  IMPACCIATO" : "");
            const ImVec2 ss = ImGui::CalcTextSize(sp);
            const ImVec2 sp0(c.x - ss.x * 0.5f, y + 6.0f * ui);
            dl->AddText(ImVec2(sp0.x + 1, sp0.y + 1), IM_COL32(0, 0, 0, 190), sp);
            dl->AddText(sp0, enc ? IM_COL32(255, 170, 80, 230) : IM_COL32(220, 210, 190, 200), sp);
        }

        // Promemoria, in basso
        {
            const char* help = "AGGANCIATO  -  pesante batte normale  -  normale batte basso  -  basso batte pesante  -  F normale, tieni F pesante, C basso, Q parata  -  ALT sgancia";
            const ImVec2 ts = ImGui::CalcTextSize(help);
            const ImVec2 p(io.DisplaySize.x * 0.5f - ts.x * 0.5f, io.DisplaySize.y * 0.80f);   // sopra la barra delle armi
            dl->AddText(ImVec2(p.x + 1, p.y + 1), IM_COL32(0, 0, 0, 190), help);
            dl->AddText(p, IM_COL32(220, 210, 190, 210), help);
        }
    }

    // ------------------------------------------------------------------ mirino: colpo bloccato e conferma dei colpi
    void GameLayer::RenderShotPreview() {
        auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(m_PlayerEntity) || m_Capture.active) return;
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        const ImGuiIO& io = ImGui::GetIO();
        const float ui = std::clamp(io.DisplaySize.y / 1080.0f, 0.7f, 2.0f);
        const ImVec2 center(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f);

        // Impacciato: fucile a due mani con un nemico addosso
        if (DamageResolver::IsEncumbered(reg, m_PlayerEntity)) {
            const char* txt = "IMPACCIATO: arma a due mani in mischia - mira e colpi dimezzati (passa all'arma bianca)";
            const ImVec2 ts = ImGui::CalcTextSize(txt);
            const ImVec2 p(center.x - ts.x * 0.5f, center.y + 70.0f * ui);
            const float a = 0.75f + 0.25f * std::sin(static_cast<float>(ImGui::GetTime()) * 6.0f);
            dl->AddRectFilled(ImVec2(p.x - 6, p.y - 3), ImVec2(p.x + ts.x + 6, p.y + ts.y + 3), IM_COL32(0, 0, 0, 150), 3.0f);
            dl->AddText(p, ImGui::GetColorU32(ImVec4(1.0f, 0.62f, 0.25f, a)), txt);
        }

        // Canna dietro un riparo: dove si fermerebbe davvero il colpo
        glm::vec3 bp;
        if (m_Lock.target == entt::null && m_WeaponSystem.PreviewShotBlocked(m_Scene, m_PlayerEntity, bp)) {
            const glm::vec4 clip = m_Camera.GetViewProjection() * glm::vec4(bp, 1.0f);
            if (clip.w > 0.05f) {
                const glm::vec3 ndc = glm::vec3(clip) / clip.w;
                const ImVec2 p((ndc.x + 1.0f) * 0.5f * io.DisplaySize.x, (1.0f - ndc.y) * 0.5f * io.DisplaySize.y);
                const float s = 7.0f * ui;
                const ImU32 col = IM_COL32(255, 140, 40, 230);
                dl->AddLine(ImVec2(p.x - s, p.y - s), ImVec2(p.x + s, p.y + s), col, 2.5f * ui);
                dl->AddLine(ImVec2(p.x - s, p.y + s), ImVec2(p.x + s, p.y - s), col, 2.5f * ui);
                dl->AddCircle(p, s * 1.6f, IM_COL32(255, 140, 40, 120), 16, 1.5f * ui);
            }
        }

        // Conferma al centro: quattro tacche diagonali per ogni colpo a segno (rosse sull'uccisione)
        float newest = 1e9f; bool killed = false;
        for (auto e : reg.view<HitMarkerComponent>()) {
            const auto& m = reg.get<HitMarkerComponent>(e);
            if (m.sinceHit < newest) { newest = m.sinceHit; killed = m.killed; }
        }
        constexpr float kTick = 0.16f;
        if (newest < kTick) {
            const float k = 1.0f - newest / kTick;
            const float in = (6.0f + 4.0f * (1.0f - k)) * ui, out = in + 7.0f * ui;
            const ImU32 col = killed ? IM_COL32(255, 70, 50, static_cast<int>(255 * k)) : IM_COL32(255, 255, 255, static_cast<int>(240 * k));
            for (int i = 0; i < 4; ++i) {
                const float sx = (i & 1) ? 1.0f : -1.0f, sy = (i & 2) ? 1.0f : -1.0f;
                dl->AddLine(ImVec2(center.x + sx * in * 0.7071f, center.y + sy * in * 0.7071f),
                            ImVec2(center.x + sx * out * 0.7071f, center.y + sy * out * 0.7071f), col, 2.2f * ui);
            }
        }
    }
}

// ------------------------------------------------------------------ banco dell'aggancio
// SUN_TEST_LOCK=<mappa>: il giocatore aggancia un bot nemico da mischia e risponde come una persona che legge
// l'indicatore (~0,15 s dopo l'inizio della carica): al pesante col basso, al normale col pesante o la parata, al basso
// col normale o la parata. Ogni tanto attacca lui con un colpo a caso. Conta gli esiti; con SUN_TEST_SHOTS e
// SUN_TEST_HUD fa le foto dell'indicatore.
//   SUN_TEST_LOCK_ENEMY=vrepighs_tusker  SUN_TEST_LOCK_PLAYER=kingship_footman  SUN_TEST_LOCK_MODE=legge|fermo
//   SUN_TEST_LOCK_OUT=<file>  SUN_TEST_SECONDS=60
namespace SunEngine {
    void GameLayer::UpdateLockTest(float dt) {
        static const char* map = std::getenv("SUN_TEST_LOCK");
        if (!map || !*map) return;
        using AK = DamageResolver::AttackKind;
        static int stage = 0, frames = 0, shots = 0;
        static float clock = 0.0f, nextAttack = 2.0f, nextShot = 0.0f, actAt = -1.0f, altAt = -1.0f, fRelease = -1.0f;
        static int actKey = 0;   // 1 F (normale), 2 F tenuto (pesante), 3 C (basso), 4 Q (parata)
        static entt::entity enemy = entt::null;
        static bool fDown = false, cDown = false, qDown = false, altDown = false, prevAttacking = false, counted = false;
        static float prevParry = 0.0f, prevHp = 0.0f, prevTHp = 0.0f;
        static MeleePhase prevTPhase = MeleePhase::None;
        static int inc[3] = { 0, 0, 0 }, incHit[3] = { 0, 0, 0 }, incAbs[3] = { 0, 0, 0 }, incParry[3] = { 0, 0, 0 }, staggered[3] = { 0, 0, 0 };
        static int myAtk = 0, myHit = 0, lockedFrames = 0, totalFrames = 0, myStarts = 0;
        static std::string prevNode;
        static double dmgSum = 0.0, speedSum = 0.0, coneSum = 0.0; static int encFrames = 0;
        static const bool spam = std::getenv("SUN_TEST_LOCK_SPAM") != nullptr;   // F martellato ogni 3 fotogrammi
        static int curType = 0;
        static const bool reads = !std::getenv("SUN_TEST_LOCK_MODE") || std::string(std::getenv("SUN_TEST_LOCK_MODE")) != "fermo";
        static const float total = std::getenv("SUN_TEST_SECONDS") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_SECONDS"))) : 60.0f;
        auto& reg = m_Scene.GetRegistry();

        if (stage == 0) {
            if (m_GameState != GameState::MainMenu || ++frames < 40) return;
            const char* pu = std::getenv("SUN_TEST_LOCK_PLAYER");
            TrainedUnit me{ "Duellante", pu && *pu ? pu : "kingship_footman", glm::vec4(0.5f) };
            me.ApplyDefaultLoadout();
            m_PlayerRoster.push_back(me);
            m_SelectedSquadIndices = { static_cast<int>(m_PlayerRoster.size()) - 1 };
            m_SelectedVaultIndex = m_SelectedSquadIndices[0];
            m_SelectedMapId = map;
            m_SelectedEventIndex = 1;
            m_UseAnimatedPlayer = true;
            StartDeployment(0);
            stage = 1;
            return;
        }
        if (m_GameState != GameState::Gameplay || !reg.valid(m_PlayerEntity)) return;
        auto press = [&](int key, bool& down, bool want) {
            if (want && !down) { Input::OnKeyPressed(key); down = true; }
            else if (!want && down) { Input::OnKeyReleased(key); down = false; }
        };
        auto& pt = reg.get<TransformComponent>(m_PlayerEntity);
        if (stage == 1) {
            if (++frames < 80) return;
            const char* eu = std::getenv("SUN_TEST_LOCK_ENEMY");
            TrainedUnit u{ "Avversario", eu && *eu ? eu : "vrepighs_tusker", glm::vec4(0.5f, 0.45f, 0.4f, 1.0f) };
            u.ApplyDefaultLoadout();
            {   // in mezzo alla mappa, verso il centro: alle spalle c'e' spazio per la camera (le basi stanno contro i muri)
                const glm::vec3 p = MovementSystem::FindSafeSpot(m_Scene, glm::vec3(0.0f, pt.Position.y, 6.0f), 0.4f, 1.8f);
                pt.Position = glm::vec3(p.x, pt.Position.y, p.z);
                m_PhysicsSystem.SetBodyPosition(m_Scene, m_PlayerEntity, pt.Position);
            }
            pt.AimYaw = YawTo(pt.Position, glm::vec3(0.0f));
            pt.Rotation.y = pt.AimYaw;
            const float yaw = glm::radians(pt.AimYaw);
            const glm::vec3 at = pt.Position + glm::vec3(-std::sin(yaw), 0.0f, -std::cos(yaw)) * 3.5f;
            reg.emplace_or_replace<TeamComponent>(m_PlayerEntity, TeamComponent{ 0 });   // senza squadra i bot non vedono il giocatore
            enemy = SpawnBot(u, 1, at, pt.AimYaw + 180.0f, -1);
            if (auto* eh = reg.try_get<HealthComponent>(enemy)) { eh->maxHealth = 5000.0f; eh->currentHealth = 5000.0f; }   // non muore in un colpo
            m_LockTestActive = true;
            if (const char* sl = std::getenv("SUN_TEST_LOCK_SLOT"))   // es. 0 = fucile a due mani in mano (prova dell'impaccio)
                if (auto* inv = reg.try_get<InventoryComponent>(m_PlayerEntity)) inv->currentSlot = std::atoi(sl);
            altAt = 0.3f;
            stage = 2;
            SUN_CORE_INFO("[aggancio] prova su {0}: nemico {1}", map, u.blueprintId);
            return;
        }
        clock += dt; ++totalFrames;
        if (!reg.valid(enemy)) stage = 3;
        auto* pm = reg.try_get<MeleeStateComponent>(m_PlayerEntity);
        auto* ph = reg.try_get<HealthComponent>(m_PlayerEntity);
        auto* tm = reg.valid(enemy) ? reg.try_get<MeleeStateComponent>(enemy) : nullptr;
        auto* th = reg.valid(enemy) ? reg.try_get<HealthComponent>(enemy) : nullptr;
        if (!pm || !ph || !tm || !th) { if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1); return; }

        // ALT per agganciare (e di nuovo se l'aggancio si e' perso)
        if (m_Lock.target == entt::null && altAt < 0.0f) altAt = clock + 0.2f;
        press(GLFW_KEY_LEFT_ALT, altDown, altAt >= 0.0f && clock >= altAt && clock < altAt + 0.05f);
        if (altAt >= 0.0f && clock >= altAt + 0.1f) altAt = -1.0f;
        if (m_Lock.target == enemy) ++lockedFrames;

        // Colpo del nemico in arrivo: lo conta e (se "legge") sceglie la risposta che lo batte
        const AK incoming = tm->currentPhase == MeleePhase::Windup ? DamageResolver::KindOf(*tm) : AK::None;
        const bool attacking = incoming != AK::None;
        if (attacking && !prevAttacking) {
            curType = incoming == AK::Low ? 2 : (incoming == AK::Heavy ? 1 : 0);
            ++inc[curType]; counted = false;
            if (reads && pm->currentPhase == MeleePhase::None) {
                actAt = clock + 0.15f;
                actKey = incoming == AK::Heavy ? 3 : (incoming == AK::Normal ? (Random::Chance(0.5f) ? 2 : 4) : (Random::Chance(0.5f) ? 1 : 4));
                if (actKey == 4) actAt = clock + (incoming == AK::Normal ? 0.50f : 0.30f);   // la parata va data quando l'anello sta per chiudersi
            }
            if (shots < 6 && clock >= nextShot) { nextShot = clock + 2.5f; m_SwarmTestShot = true; ++shots; }
        }
        prevAttacking = attacking;
        // I miei colpi: ogni tanto, quando il nemico non attacca, un colpo a caso
        if (actAt < 0.0f && clock >= nextAttack && pm->currentPhase == MeleePhase::None && !attacking) {
            actAt = clock; actKey = Random::RangeInt(1, 3); ++myAtk;
            nextAttack = clock + Random::Range(1.4f, 2.4f);
        }
        if (spam) { actAt = (totalFrames % 3 == 0) ? clock : -1.0f; actKey = 1; }
        if (pm->currentPhase == MeleePhase::Windup && pm->currentAttack != MeleeAttackType::Parry && pm->currentAttackNode != prevNode && !pm->currentAttackNode.empty()) ++myStarts;
        prevNode = pm->currentPhase == MeleePhase::Windup ? pm->currentAttackNode : std::string();
        const bool go = actAt >= 0.0f && clock >= actAt;
        if (go) {   // F breve = normale, F tenuto 0,3 s = pesante, C = basso, Q = parata
            if (actKey == 1) { press(GLFW_KEY_F, fDown, true); fRelease = clock + 0.06f; }
            else if (actKey == 2) { press(GLFW_KEY_F, fDown, true); fRelease = clock + 0.30f; }
            else if (actKey == 3) press(GLFW_KEY_C, cDown, true);
            else press(GLFW_KEY_Q, qDown, true);
            actAt = -1.0f;
        }
        else {
            if (fDown && clock >= fRelease) press(GLFW_KEY_F, fDown, false);
            if (cDown) press(GLFW_KEY_C, cDown, false);
            if (qDown && pm->currentAttack == MeleeAttackType::Parry) press(GLFW_KEY_Q, qDown, false);
        }

        // Esiti dei colpi del nemico
        if (pm->parrySuccessTimer > prevParry + 0.1f) { ++incParry[curType]; counted = true; }
        if (ph->currentHealth < prevHp - 0.01f && !counted) {
            const AK mine = (pm->currentPhase == MeleePhase::Windup || pm->currentPhase == MeleePhase::Active) ? DamageResolver::KindOf(*pm) : AK::None;
            const AK theirs = curType == 2 ? AK::Low : (curType == 1 ? AK::Heavy : AK::Normal);
            if (mine != AK::None && DamageResolver::Beats(mine, theirs)) ++incAbs[curType]; else ++incHit[curType];
            counted = true;
        }
        if (tm->currentPhase == MeleePhase::Stunned && prevTPhase != MeleePhase::Stunned && pm->parrySuccessTimer <= 0.0f) ++staggered[curType];
        prevTPhase = tm->currentPhase;
        if (th->currentHealth < prevTHp - 0.01f) { ++myHit; dmgSum += prevTHp - th->currentHealth; }
        speedSum += DamageResolver::MeleeSpeed(reg, m_PlayerEntity);
        coneSum += WeaponSystem::CurrentCone(m_Scene, m_PlayerEntity);
        if (DamageResolver::IsEncumbered(reg, m_PlayerEntity)) ++encFrames;
        prevParry = pm->parrySuccessTimer;
        // nessuno muore durante la prova
        ph->currentHealth = ph->maxHealth; th->currentHealth = th->maxHealth;
        prevHp = ph->currentHealth; prevTHp = th->currentHealth;
        if (auto* st = reg.try_get<UnitStatsComponent>(m_PlayerEntity)) st->stamina = st->maxStamina;

        if (clock >= total || stage == 3) {
            const char* outPath = std::getenv("SUN_TEST_LOCK_OUT");
            if (FILE* f = std::fopen(outPath && *outPath ? outPath : "aggancio.txt", "w")) {
                static const char* names[3] = { "normali", "pesanti", "bassi" };
                std::fprintf(f, "mappa %s, %.0f s, giocatore %s, agganciato il %.0f%% del tempo\n", map, clock, reads ? "che legge l'indicatore" : "fermo", 100.0 * lockedFrames / std::max(1, totalFrames));
                for (int i = 0; i < 3; ++i)
                    std::fprintf(f, "colpi %s del nemico: %d -> parati %d, assorbiti (meta' danno) %d, presi in pieno %d; nemico sbilanciato/travolto %d volte\n",
                        names[i], inc[i], incParry[i], incAbs[i], incHit[i], staggered[i]);
                std::fprintf(f, "velocita' media dei miei colpi %.0f%%, impacciato il %.0f%% del tempo, deviazione media del tiro %.1f mrad, danno medio dei miei colpi %.1f\n",
                    100.0 * speedSum / std::max(1, totalFrames), 100.0 * encFrames / std::max(1, totalFrames), 1000.0 * coneSum / std::max(1, totalFrames), myHit ? dmgSum / myHit : 0.0);
                std::fprintf(f, "miei colpi (di iniziativa): %d, colpi miei a segno in tutto: %d, colpi partiti %d (%.2f al secondo)\n", myAtk, myHit, myStarts, myStarts / std::max(1.0f, clock));
                std::fclose(f);
            }
            if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1);
        }
    }
}
