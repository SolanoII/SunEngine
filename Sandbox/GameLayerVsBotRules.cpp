// Regole contro le partite ferme del Vs Bot.
//
// 1) Niente scontri per 60 s (nessun danno fra le due squadre): tutte le posizioni vengono rivelate, come una vista
//    a raggi X. Ogni giocatore vede le sagome dei nemici attraverso i muri (riquadro rosso, distanza, freccia sul
//    bordo dello schermo se e' fuori vista) e i bot sanno dove sono i nemici e vanno a prenderli. Torna tutto normale
//    al primo colpo a segno fra le squadre.
// 2) Base: finito il riscaldamento si puo' restare al massimo 10 s nella propria base (di fila). Poi si perde l'8% della
//    salute massima al secondo finche' non si esce. I bot dopo 6 s escono da soli verso il centro della mappa.
//
// In rete: i danni della base li applica chi possiede l'unita' (io la mia, l'autorita' i bot); il tempo senza scontri
// lo conta ognuno guardando la salute delle unita' (le copie in rete arrivano con la salute aggiornata).
#include "GameLayer.h"
#include "Engine/Core/Logger/Log.h"
#include <imgui.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace SunEngine {

    namespace {
        constexpr float kNoFightReveal = 60.0f;   // secondi senza scontri prima della vista a raggi X
        constexpr float kBaseStay = 10.0f;        // secondi concessi nella propria base
        constexpr float kBaseBotLeave = 6.0f;     // i bot escono da soli dopo questi secondi
        constexpr float kBaseDrain = 0.08f;       // salute massima persa al secondo, oltre il limite
    }

    void GameLayer::VsBotRulesReset() {
        m_VsBotNoFight = 0.0f;
        m_VsBotXray = false;
        m_VsBotXrayTick = 0.0f;
        m_VsBotBaseTime.clear();
        m_VsBotPrevHp.clear();
    }

    bool GameLayer::VsBotInOwnBase(entt::entity e, int team) const {
        const VsBotZone& z = m_VsBotZones[team == 1 ? 1 : 0];
        if (!z.valid) return false;
        const auto* t = m_Scene.GetRegistry().try_get<TransformComponent>(e);
        if (!t) return false;
        return t->Position.x > z.min.x && t->Position.x < z.max.x && t->Position.z > z.min.y && t->Position.z < z.max.y;
    }

    void GameLayer::UpdateVsBotRules(float dt) {
        if (!m_VsBotActive || m_VsBotResult != 0) return;
        if (m_VsBotWarmup > 0.0f) { VsBotRulesReset(); return; }
        auto& reg = m_Scene.GetRegistry();
        const bool auth = NetIsAuthority();
        auto teamOf = [&](entt::entity e) { const auto* tc = reg.try_get<TeamComponent>(e); return tc ? (tc->team == 1 ? 1 : 0) : -1; };

        // --- base: tempo di fila dentro la propria, poi la salute cala
        std::unordered_map<entt::entity, float> drained;   // salute tolta qui (non e' uno scontro)
        auto units = reg.view<TeamComponent, HealthComponent, TransformComponent>(entt::exclude<CorpseComponent>);
        for (auto e : units) {
            auto& hp = units.get<HealthComponent>(e);
            if (hp.currentHealth <= 0.0f) continue;
            const int team = teamOf(e);
            float& stay = m_VsBotBaseTime[e];
            if (!VsBotInOwnBase(e, team)) { stay = 0.0f; continue; }
            stay += dt;
            const bool mine = e == m_PlayerEntity || (auth && !reg.all_of<NetGhostComponent>(e));
            if (!mine) continue;
            // i bot escono da soli: l'ultimo contatto diventa il centro della mappa
            if (auto* br = reg.try_get<BotBrainComponent>(e); br && stay > kBaseBotLeave && !br->targetVisible) {
                const glm::vec2 mid = (m_VsBotZones[0].min + m_VsBotZones[0].max + m_VsBotZones[1].min + m_VsBotZones[1].max) * 0.25f;
                br->lastContactPos = glm::vec3(mid.x, reg.get<TransformComponent>(e).Position.y, mid.y);
                br->contactAge = 0.0f;
            }
            if (stay > kBaseStay) {
                const float bite = kBaseDrain * hp.maxHealth * dt;
                if (!hp.invulnerable) hp.currentHealth -= bite;
                drained[e] += bite;
            }
        }
        for (auto it = m_VsBotBaseTime.begin(); it != m_VsBotBaseTime.end();)
            it = reg.valid(it->first) ? std::next(it) : m_VsBotBaseTime.erase(it);

        // --- scontro: un'unita' ha perso salute e l'ultimo colpo viene dall'altra squadra
        bool fight = false;
        for (auto e : units) {
            const float now = units.get<HealthComponent>(e).currentHealth;
            auto prev = m_VsBotPrevHp.find(e);
            if (prev != m_VsBotPrevHp.end()) {
                const auto d = drained.find(e);
                const float lost = prev->second - now - (d != drained.end() ? d->second : 0.0f);
                if (lost > 0.01f) {
                    const auto* lh = reg.try_get<LastHitComponent>(e);
                    const int by = lh && reg.valid(lh->by) ? teamOf(lh->by) : -1;
                    if (by >= 0 && by != teamOf(e)) fight = true;
                }
            }
            m_VsBotPrevHp[e] = now;
        }
        for (auto it = m_VsBotPrevHp.begin(); it != m_VsBotPrevHp.end();)
            it = reg.valid(it->first) ? std::next(it) : m_VsBotPrevHp.erase(it);

        if (fight) {
            if (m_VsBotXray) SUN_CORE_INFO("[vs bot] scontro: fine della vista a raggi X");
            m_VsBotNoFight = 0.0f;
            m_VsBotXray = false;
        }
        else m_VsBotNoFight += dt;
        static const float reveal = std::getenv("SUN_TEST_XRAY") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_XRAY"))) : kNoFightReveal;   // prove
        if (!m_VsBotXray && m_VsBotNoFight >= reveal) {
            m_VsBotXray = true;
            m_VsBotXrayTick = 0.0f;
            SUN_CORE_INFO("[vs bot] {0:.0f} s senza scontri: posizioni rivelate", m_VsBotNoFight);
        }

        // --- raggi X per i bot: ognuno sa dov'e' il nemico piu' vicino
        if (m_VsBotXray && auth) {
            m_VsBotXrayTick -= dt;
            if (m_VsBotXrayTick <= 0.0f) {
                m_VsBotXrayTick = 1.5f;
                for (auto e : reg.view<BotBrainComponent, TeamComponent, TransformComponent>(entt::exclude<CorpseComponent, NetGhostComponent>)) {
                    auto& br = reg.get<BotBrainComponent>(e);
                    if (br.targetVisible) continue;
                    const int team = teamOf(e);
                    const glm::vec3 me = reg.get<TransformComponent>(e).Position;
                    float best = 1e9f; glm::vec3 where(0.0f);
                    for (auto o : units) {
                        if (teamOf(o) == team || units.get<HealthComponent>(o).currentHealth <= 0.0f) continue;
                        const glm::vec3 p = units.get<TransformComponent>(o).Position;
                        const float d = glm::distance(p, me);
                        if (d < best) { best = d; where = p; }
                    }
                    if (best < 1e8f) {
                        br.lastContactPos = where;
                        br.contactAge = 0.0f;
                    }
                }
            }
        }
    }

    void GameLayer::RenderVsBotRules() {
        if (!m_VsBotActive || m_VsBotResult != 0 || m_VsBotWarmup > 0.0f) return;
        auto& reg = m_Scene.GetRegistry();
        ImGuiIO& io = ImGui::GetIO();
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        const float t = static_cast<float>(ImGui::GetTime());
        const float pulse = 0.65f + 0.35f * std::sin(t * 5.0f);
        auto centered = [&](float y, const char* s, ImU32 col, float scale) {
            ImFont* f = ImGui::GetFont();
            const float fs = f->FontSize * scale;
            const ImVec2 sz = f->CalcTextSizeA(fs, FLT_MAX, 0.0f, s);
            const ImVec2 p((io.DisplaySize.x - sz.x) * 0.5f, y);
            dl->AddRectFilled(ImVec2(p.x - 14, p.y - 6), ImVec2(p.x + sz.x + 14, p.y + sz.y + 6), IM_COL32(8, 6, 6, 170), 3.0f);
            dl->AddText(f, fs, p, col, s);
        };

        // avviso e conto alla rovescia della base
        if (reg.valid(m_PlayerEntity)) {
            const auto it = m_VsBotBaseTime.find(m_PlayerEntity);
            const auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity);
            if (it != m_VsBotBaseTime.end() && it->second > 0.0f && hp && hp->currentHealth > 0.0f) {
                char s[96];
                if (it->second <= kBaseStay) {
                    std::snprintf(s, sizeof(s), "ESCI DALLA BASE: %d", static_cast<int>(std::ceil(kBaseStay - it->second)));
                    centered(io.DisplaySize.y * 0.30f, s, IM_COL32(240, 200, 110, 255), 1.5f);
                }
                else {
                    std::snprintf(s, sizeof(s), "FUORI DALLA BASE! STAI PERDENDO SALUTE");
                    centered(io.DisplaySize.y * 0.30f, s, IM_COL32(255, 70, 50, static_cast<int>(255 * pulse)), 1.5f);
                }
            }
        }

        // tempo senza scontri
        if (!m_VsBotXray && m_VsBotNoFight > kNoFightReveal - 15.0f) {
            char s[96];
            std::snprintf(s, sizeof(s), "Nessuno scontro: posizioni rivelate tra %d s", static_cast<int>(std::ceil(kNoFightReveal - m_VsBotNoFight)));
            centered(96.0f, s, IM_COL32(230, 200, 140, 230), 1.0f);
        }
        if (!m_VsBotXray) return;
        centered(96.0f, "NESSUNO SCONTRO DA 60 S: POSIZIONI RIVELATE", IM_COL32(255, 90, 70, static_cast<int>(255 * pulse)), 1.15f);

        // sagome dei nemici attraverso i muri
        const glm::mat4 vp = m_Camera.GetViewProjection();
        const glm::vec3 eye = m_Camera.GetPosition();
        const int mine = m_VsBotMyTeam;
        auto toScreen = [&](const glm::vec3& w, ImVec2& out) {
            const glm::vec4 q = vp * glm::vec4(w, 1.0f);
            if (q.w <= 0.05f) return false;
            out = ImVec2((q.x / q.w * 0.5f + 0.5f) * io.DisplaySize.x, (1.0f - (q.y / q.w * 0.5f + 0.5f)) * io.DisplaySize.y);
            return true;
        };
        const ImU32 red = IM_COL32(255, 60, 45, static_cast<int>(220 * pulse));
        const ImU32 redFill = IM_COL32(255, 40, 30, static_cast<int>(45 * pulse));
        for (auto e : reg.view<TeamComponent, HealthComponent, TransformComponent>(entt::exclude<CorpseComponent>)) {
            const auto& tc = reg.get<TeamComponent>(e);
            if ((tc.team == 1 ? 1 : 0) == mine || reg.get<HealthComponent>(e).currentHealth <= 0.0f || e == m_PlayerEntity) continue;
            const auto& tr = reg.get<TransformComponent>(e);
            float height = 1.9f, half = 0.45f;
            if (const auto* col = reg.try_get<ColliderComponent>(e)) {
                height = std::max(0.6f, col->halfExtents.y * 2.0f * tr.Scale.y);
                half = std::max(0.3f, std::max(col->halfExtents.x * tr.Scale.x, col->halfExtents.z * tr.Scale.z));
            }
            ImVec2 a, b;
            const bool okA = toScreen(tr.Position, a), okB = toScreen(tr.Position + glm::vec3(0.0f, height, 0.0f), b);
            const float dist = glm::distance(eye, tr.Position);
            char label[32]; std::snprintf(label, sizeof(label), "%.0f m", dist);
            const bool onScreen = okA && okB && b.y < io.DisplaySize.y && a.y > 0.0f && a.x > 0.0f && a.x < io.DisplaySize.x;
            if (onScreen) {
                const float h = std::max(26.0f, a.y - b.y);   // anche da lontano si vede
                const float w = std::max(10.0f, h * (half * 2.0f + 0.2f) / height);
                const ImVec2 p0(a.x - w * 0.5f, b.y), p1(a.x + w * 0.5f, a.y);
                dl->AddRectFilled(p0, p1, redFill, w * 0.3f);
                dl->AddRect(p0, p1, red, w * 0.3f, 0, 2.0f);
                dl->AddText(ImVec2(a.x - ImGui::CalcTextSize(label).x * 0.5f, b.y - ImGui::GetFontSize() - 2.0f), red, label);
            }
            else {
                // freccia sul bordo dello schermo, verso il nemico
                const glm::vec3 c = tr.Position + glm::vec3(0.0f, height * 0.5f, 0.0f);
                const glm::vec4 q = vp * glm::vec4(c, 1.0f);
                glm::vec2 ndc(q.x / std::max(std::abs(q.w), 0.001f), q.y / std::max(std::abs(q.w), 0.001f));
                if (q.w < 0.0f) ndc = -ndc;
                if (glm::length(ndc) < 0.001f) ndc = glm::vec2(0.0f, -1.0f);
                const glm::vec2 dir = glm::normalize(ndc);
                const float k = std::min(0.9f / std::max(std::abs(dir.x), 1e-4f), 0.85f / std::max(std::abs(dir.y), 1e-4f));
                const glm::vec2 e2 = dir * k;
                const ImVec2 sp((e2.x * 0.5f + 0.5f) * io.DisplaySize.x, (1.0f - (e2.y * 0.5f + 0.5f)) * io.DisplaySize.y);
                const ImVec2 d(dir.x, -dir.y);
                const ImVec2 n(-d.y, d.x);
                dl->AddTriangleFilled(ImVec2(sp.x + d.x * 16, sp.y + d.y * 16), ImVec2(sp.x - d.x * 8 + n.x * 10, sp.y - d.y * 8 + n.y * 10),
                                      ImVec2(sp.x - d.x * 8 - n.x * 10, sp.y - d.y * 8 - n.y * 10), red);
                dl->AddText(ImVec2(sp.x - d.x * 34 - ImGui::CalcTextSize(label).x * 0.5f, sp.y - d.y * 34 - 8.0f), red, label);
            }
        }
    }
}
