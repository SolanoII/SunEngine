// Sciame: la catena di comando fra le unita' (vedi il documento di design dello Sciame).
//
//   Nodo        ogni unita' dello Sciame di grado piu' alto ("swarm_rank") e' un possibile capo per quelle sotto di lei:
//               uno Sciamante (grado 1) puo' collegarsi a un Artigliante (2) o a qualunque grado sopra.
//   Legame      il giocatore si collega o si stacca col tasto B (al nodo migliore in raggio: il grado piu' alto, poi il
//               piu' vicino). Chi si stacca aspetta 15 s prima di potersi ricollegare. I bot si collegano da soli.
//               Se il nodo muore il legame cade (senza attesa).
//   Coeso       collegato e entro il raggio del nodo (o nodo lui stesso, con qualcuno collegato): piu' mira e forza
//               in mischia; muovendosi dentro la zona di una bandiera, o verso di lei, anche piu' veloce.
//   Istinto     senza nodo e senza nessuno collegato: piu' resistente, ma piu' lento e meno preciso.
//   Bandiere    il nodo indica cosa vuole (come in Mount & Blade): Z muoviti qui, X attacca qui, H difendi qui,
//               N ritira la bandiera. Ognuno segue l'ordine del capo piu' alto nella sua catena che ne ha dato uno.
//               I bot collegati vanno alla bandiera (o restano vicino al nodo se non c'e' ordine).
//   Bonus       le unita' "sciame" si rafforzano per ogni altra unita' sciame alleata vicina (fino a 5).
//   Rinascita   nel 5 contro 5 un'unita' "sciame" rientra vicino al nodo a cui era collegata, se e' ancora vivo.
#include <glad/glad.h>
#include "GameLayer.h"
#include "UiTheme.h"
#include "Engine/Core/Input.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Core/Random.h"
#include <GLFW/glfw3.h>
#include <imgui.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace SunEngine {

    namespace {
        constexpr float kLinkRange = 30.0f;        // per collegarsi
        constexpr float kCohesionRange = 35.0f;    // per restare coesi (oltre: Istinto finche' non ci si riavvicina)
        constexpr float kRelinkWait = 15.0f;       // dopo uno stacco volontario
        constexpr float kFlagRadius = 7.0f;
        constexpr float kSwarmRange = 6.0f;
        constexpr int kSwarmMax = 5;
        const char* kFlagName[3] = { "MUOVITI", "ATTACCA", "DIFENDI" };
        const ImVec4 kFlagCol[3] = { ImVec4(0.55f, 0.75f, 0.95f, 1.0f), ImVec4(0.95f, 0.35f, 0.3f, 1.0f), ImVec4(0.95f, 0.8f, 0.35f, 1.0f) };
        const ImVec4 kSwarmPurple(0.72f, 0.42f, 0.95f, 1.0f);

        float Flat(const glm::vec3& a, const glm::vec3& b) { return glm::length(glm::vec2(a.x - b.x, a.z - b.z)); }
    }

    int GameLayer::SwarmRank(entt::entity e) const {
        const auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(e)) return 0;
        const auto* uid = reg.try_get<UnitBlueprintId>(e);
        const auto* bp = uid ? BlueprintManager::Get().GetUnit(uid->id) : nullptr;
        return bp ? bp->swarm_rank : 0;
    }

    bool GameLayer::SwarmAlive(entt::entity e) const {
        const auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(e) || reg.any_of<CorpseComponent, RagdollComponent>(e)) return false;
        const auto* h = reg.try_get<HealthComponent>(e);
        return h && h->currentHealth > 0.0f;
    }

    std::string GameLayer::SwarmName(entt::entity e) const {
        const auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(e)) return std::string();
        if (e == m_PlayerEntity) return "te";
        if (const auto* b = reg.try_get<BotBrainComponent>(e); b && !b->displayName.empty()) return b->displayName;
        const auto* uid = reg.try_get<UnitBlueprintId>(e);
        const auto* bp = uid ? BlueprintManager::Get().GetUnit(uid->id) : nullptr;
        return bp ? bp->displayName : std::string("nodo");
    }

    // Miglior nodo per e: alleato vivo dello Sciame di grado piu' alto, entro il raggio (grado piu' alto, poi piu' vicino)
    entt::entity GameLayer::SwarmBestNode(entt::entity e) const {
        const auto& reg = m_Scene.GetRegistry();
        const int rank = SwarmRank(e);
        const auto* te = reg.try_get<TransformComponent>(e);
        if (rank <= 0 || !te) return entt::null;
        entt::entity best = entt::null; int bestRank = 0; float bestD = 1e9f;
        for (auto o : reg.view<UnitBlueprintId, TransformComponent, HealthComponent>()) {
            if (o == e || !SwarmAlive(o)) continue;
            const int r = SwarmRank(o);
            if (r <= rank) continue;
            if (reg.all_of<TeamComponent>(e) || reg.all_of<TeamComponent>(o)) { if (!SameTeam(reg, e, o)) continue; }
            const float d = Flat(reg.get<TransformComponent>(o).Position, te->Position);
            if (d > kLinkRange) continue;
            if (r > bestRank || (r == bestRank && d < bestD)) { best = o; bestRank = r; bestD = d; }
        }
        return best;
    }

    void GameLayer::SwarmPlaceFlag(entt::entity owner, int kind, const glm::vec3& pos) {
        m_SwarmFlags.erase(std::remove_if(m_SwarmFlags.begin(), m_SwarmFlags.end(), [&](const SwarmFlag& f) { return f.owner == owner; }), m_SwarmFlags.end());
        if (kind < 0) return;
        SwarmFlag f; f.owner = owner; f.kind = kind; f.pos = pos; f.radius = kFlagRadius;
        m_SwarmFlags.push_back(f);
    }

    const GameLayer::SwarmFlag* GameLayer::SwarmFlagOf(entt::entity owner) const {
        for (const auto& f : m_SwarmFlags) if (f.owner == owner) return &f;
        return nullptr;
    }

    // Ordine valido per e: la bandiera del capo piu' alto della sua catena che ne ha messa una (se e' un nodo, anche la sua)
    const GameLayer::SwarmFlag* GameLayer::SwarmOrderFor(entt::entity e, entt::entity* from) const {
        const SwarmFlag* order = SwarmFlagOf(e);
        if (from) *from = order ? e : entt::null;
        entt::entity cur = e;
        for (int depth = 0; depth < 10; ++depth) {
            auto it = m_Swarm.find(cur);
            if (it == m_Swarm.end() || it->second.node == entt::null) break;
            cur = it->second.node;
            if (const SwarmFlag* f = SwarmFlagOf(cur)) { order = f; if (from) *from = cur; }
        }
        return order;
    }

    glm::vec3 GameLayer::SwarmAimGround() const {
        const auto& reg = m_Scene.GetRegistry();
        const glm::mat4 v = m_Camera.GetView();
        const glm::vec3 dir = -glm::normalize(glm::vec3(v[0][2], v[1][2], v[2][2]));
        const glm::vec3 cam = m_Camera.GetPosition();
        float groundY = 0.0f;
        if (const auto* pt = reg.try_get<TransformComponent>(m_PlayerEntity)) {
            groundY = pt->Position.y;
            if (const auto* c = reg.try_get<ColliderComponent>(m_PlayerEntity)) groundY += (c->localCenterOffset.y - c->halfExtents.y) * pt->Scale.y;
        }
        float t = 30.0f;
        if (dir.y < -0.02f) t = std::min(60.0f, (groundY - cam.y) / dir.y);
        glm::vec3 p = cam + dir * t; p.y = groundY;
        return p;
    }

    glm::vec3 GameLayer::SwarmRespawnPoint(entt::entity lastNode, const std::string& unitId, const glm::vec3& fallback) const {
        const auto* bp = BlueprintManager::Get().GetUnit(unitId);
        if (!bp || bp->swarm_role != "sciame" || !SwarmAlive(lastNode)) return fallback;
        const auto& t = m_Scene.GetRegistry().get<TransformComponent>(lastNode);
        const float a = Random::Range(0.0f, 6.2831853f);
        glm::vec3 p = t.Position + glm::vec3(std::cos(a) * 2.5f, 0.0f, std::sin(a) * 2.5f);
        p.y = std::max(p.y, fallback.y);
        SUN_CORE_INFO("Sciame: {0} rinasce vicino al suo nodo", unitId);
        return p;
    }

    entt::entity GameLayer::SwarmNodeOf(entt::entity e) const {
        auto it = m_Swarm.find(e);
        return it == m_Swarm.end() ? entt::null : (it->second.node != entt::null ? it->second.node : it->second.lastNode);
    }

    void GameLayer::UpdateSwarm(float dt) {
        auto& reg = m_Scene.GetRegistry();
        // unita' dello Sciame in campo
        std::vector<entt::entity> units;
        for (auto e : reg.view<UnitBlueprintId, TransformComponent, UnitStatsComponent>()) if (SwarmRank(e) > 0 && SwarmAlive(e)) units.push_back(e);
        for (auto it = m_Swarm.begin(); it != m_Swarm.end();) {
            if (!SwarmAlive(it->first)) {
                if (it->second.guardAdded && reg.valid(it->first) && reg.all_of<BotGuardPostComponent>(it->first)) reg.remove<BotGuardPostComponent>(it->first);
                it = m_Swarm.erase(it);
            }
            else ++it;
        }
        m_SwarmFlags.erase(std::remove_if(m_SwarmFlags.begin(), m_SwarmFlags.end(), [&](const SwarmFlag& f) { return !SwarmAlive(f.owner); }), m_SwarmFlags.end());
        for (auto& f : m_SwarmFlags) f.age += dt;
        if (units.empty()) return;

        const bool canInput = m_GameState == GameState::Gameplay && !m_IsPaused && !ImGui::GetIO().WantTextInput;
        auto edge = [&](int key, bool& was) { const bool down = canInput && Input::IsKeyPressed(key); const bool hit = down && !was; was = down; return hit; };
        const bool keyB = edge(GLFW_KEY_B, m_SwarmKeyDown[0]);
        const bool keyZ = edge(GLFW_KEY_Z, m_SwarmKeyDown[1]);
        const bool keyX = edge(GLFW_KEY_X, m_SwarmKeyDown[2]);
        const bool keyH = edge(GLFW_KEY_H, m_SwarmKeyDown[3]);
        const bool keyN = edge(GLFW_KEY_N, m_SwarmKeyDown[4]);
        if (m_SwarmToastTime > 0.0f) m_SwarmToastTime -= dt;

        // 1) legami
        for (auto e : units) {
            SwarmState& s = m_Swarm[e];
            s.cooldown = std::max(0.0f, s.cooldown - dt);
            if (s.node != entt::null && (!SwarmAlive(s.node) || SwarmRank(s.node) <= SwarmRank(e))) { s.node = entt::null; }   // nodo caduto
            // aggregato (GameLayerAggregates.cpp): il suo nodo e' il capo, finche' vive
            if (e != m_PlayerEntity)
                if (const auto* ag = reg.try_get<AggregateComponent>(e); ag && SwarmAlive(ag->leader) && SwarmRank(ag->leader) > SwarmRank(e)) {
                    s.node = ag->leader; s.lastNode = ag->leader;
                    continue;
                }
            const bool isPlayer = e == m_PlayerEntity;
            if (isPlayer) {
                if (keyB) {
                    if (s.node != entt::null) {
                        m_SwarmToast = "Ti sei staccato da " + SwarmName(s.node) + ": puoi ricollegarti fra 15 s";
                        s.node = entt::null; s.cooldown = kRelinkWait;
                    }
                    else if (s.cooldown > 0.0f) m_SwarmToast = "Non puoi ancora ricollegarti (" + std::to_string(static_cast<int>(std::ceil(s.cooldown))) + " s)";
                    else {
                        const entt::entity n = SwarmBestNode(e);
                        if (n == entt::null) m_SwarmToast = "Nessun nodo di grado superiore entro 30 m";
                        else { s.node = n; m_SwarmToast = "Collegato a " + SwarmName(n) + " (grado " + std::to_string(SwarmRank(n)) + ")"; }
                    }
                    m_SwarmToastTime = 3.0f;
                }
            }
            else if (s.node == entt::null && s.cooldown <= 0.0f) {
                s.think -= dt;
                if (s.think <= 0.0f) { s.think = Random::Range(0.6f, 1.2f); s.node = SwarmBestNode(e); }
            }
            if (s.node != entt::null) s.lastNode = s.node;
        }
        // seguaci di ogni nodo
        for (auto e : units) m_Swarm[e].followers = 0;
        for (auto e : units) { auto& s = m_Swarm[e]; if (s.node != entt::null && m_Swarm.count(s.node)) ++m_Swarm[s.node].followers; }

        // 2) bandiere: il giocatore nodo coi tasti, i bot nodo da soli
        for (auto e : units) {
            SwarmState& s = m_Swarm[e];
            if (e == m_PlayerEntity) {
                if (keyZ || keyX || keyH) {
                    const int kind = keyZ ? 0 : keyX ? 1 : 2;
                    SwarmPlaceFlag(e, kind, SwarmAimGround());
                    m_SwarmToast = std::string("Bandiera: ") + kFlagName[kind] + (s.followers > 0 ? "" : " (nessuno e' collegato a te)");
                    m_SwarmToastTime = 2.5f;
                }
                if (keyN && SwarmFlagOf(e)) { SwarmPlaceFlag(e, -1, glm::vec3(0.0f)); m_SwarmToast = "Bandiera ritirata"; m_SwarmToastTime = 2.0f; }
                continue;
            }
            if (s.followers <= 0) { if (SwarmFlagOf(e)) SwarmPlaceFlag(e, -1, glm::vec3(0.0f)); continue; }
            s.flagThink -= dt;
            if (s.flagThink > 0.0f) continue;
            s.flagThink = Random::Range(3.5f, 5.5f);
            const auto* brain = reg.try_get<BotBrainComponent>(e);
            if (brain && brain->target != entt::null && reg.valid(brain->target))
                SwarmPlaceFlag(e, 1, brain->lastKnownTargetPos);   // attacca dove sta il suo bersaglio
            else SwarmPlaceFlag(e, -1, glm::vec3(0.0f));            // nessun ordine: i seguaci gli restano attorno
        }

        // 3) stato, bonus e comportamento
        for (auto e : units) {
            SwarmState& s = m_Swarm[e];
            const auto& t = reg.get<TransformComponent>(e);
            const auto* uid = reg.try_get<UnitBlueprintId>(e);
            const auto* bp = uid ? BlueprintManager::Get().GetUnit(uid->id) : nullptr;
            const bool swarmRole = bp && bp->swarm_role == "sciame";
            const bool linked = s.node != entt::null && Flat(reg.get<TransformComponent>(s.node).Position, t.Position) <= kCohesionRange;
            s.coeso = linked || s.followers > 0;
            s.istinto = !s.coeso;
            // vicini dello sciame
            s.swarmCount = 0;
            if (swarmRole)
                for (auto o : units) {
                    if (o == e) continue;
                    const auto* ou = reg.try_get<UnitBlueprintId>(o);
                    const auto* obp = ou ? BlueprintManager::Get().GetUnit(ou->id) : nullptr;
                    if (!obp || obp->swarm_role != "sciame") continue;
                    if ((reg.all_of<TeamComponent>(e) || reg.all_of<TeamComponent>(o)) && !SameTeam(reg, e, o)) continue;
                    if (Flat(reg.get<TransformComponent>(o).Position, t.Position) <= kSwarmRange) ++s.swarmCount;
                }
            s.swarmCount = std::min(s.swarmCount, kSwarmMax);
            // ordine (bandiera) e velocita' nella zona
            entt::entity from = entt::null;
            const SwarmFlag* order = s.coeso ? SwarmOrderFor(e, &from) : nullptr;
            s.orderKind = order ? order->kind : -1;
            s.orderFrom = from;
            if (order) s.orderPos = order->pos;
            if (auto* ag = reg.try_get<AggregateComponent>(e)) {   // aggregato: l'ordine lo esegue l'IA, dentro il guinzaglio dal capo
                ag->orderKind = order ? order->kind : -1;
                if (order) { ag->orderPos = order->pos; ag->orderRadius = order->radius; }
            }
            glm::vec3 vel(0.0f);
            if (s.hasLast && dt > 0.0f) vel = (t.Position - s.lastPos) / dt;
            s.lastPos = t.Position; s.hasLast = true; vel.y = 0.0f;
            bool zoneBoost = false;
            if (order && glm::length(vel) > 0.5f) {
                const glm::vec3 toFlag = order->pos - t.Position;
                const float d = Flat(order->pos, t.Position);
                zoneBoost = d <= order->radius || (d > 0.1f && glm::dot(glm::normalize(glm::vec3(toFlag.x, 0.0f, toFlag.z)), glm::normalize(vel)) > 0.7f);
            }
            s.zoneBoost = zoneBoost;
            // buff (sovrascrive ogni fotogramma: le unita' dello Sciame non hanno altri buff di fazione)
            FactionBuffComponent b;
            float taken = 1.0f;
            if (s.coeso) { b.accuracyMult = 1.15f; b.meleeDamageMult = 1.15f; b.spreadMult = 0.9f; if (zoneBoost) b.moveSpeedMult = 1.12f; }
            else { b.accuracyMult = 0.85f; b.spreadMult = 1.15f; b.moveSpeedMult = 0.9f; taken = 0.85f; }
            if (s.swarmCount > 0) { b.meleeDamageMult *= 1.0f + 0.06f * s.swarmCount; b.accuracyMult *= 1.0f + 0.03f * s.swarmCount; }
            reg.emplace_or_replace<FactionBuffComponent>(e, b);
            if (auto* st = reg.try_get<UnitStatsComponent>(e)) st->swarmDamageTakenMult = taken;
            // bot collegati: vanno dove dice la bandiera, altrimenti restano attorno al nodo
            if (e != m_PlayerEntity && reg.all_of<BotBrainComponent>(e)) {
                const bool owned = s.guardAdded || !reg.all_of<BotGuardPostComponent>(e);
                if (owned && reg.all_of<AggregateComponent>(e)) {   // l'aggregato segue il capo da se' (BotAISystem), niente presidio
                    if (s.guardAdded) { if (reg.all_of<BotGuardPostComponent>(e)) reg.remove<BotGuardPostComponent>(e); s.guardAdded = false; }
                }
                else if (owned) {
                    if (s.coeso && s.node != entt::null) {
                        BotGuardPostComponent g;
                        if (order) { g.pos = order->pos; g.leash = order->kind == 1 ? 30.0f : order->kind == 2 ? order->radius * 2.5f : order->radius; }
                        else { g.pos = reg.get<TransformComponent>(s.node).Position; g.leash = 14.0f; }
                        reg.emplace_or_replace<BotGuardPostComponent>(e, g);
                        s.guardAdded = true;
                    }
                    else if (s.guardAdded) { if (reg.all_of<BotGuardPostComponent>(e)) reg.remove<BotGuardPostComponent>(e); s.guardAdded = false; }
                }
            }
        }
    }

    void GameLayer::RenderSwarmHud() {
        auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(m_PlayerEntity) || SwarmRank(m_PlayerEntity) <= 0 || !SwarmAlive(m_PlayerEntity)) return;
        auto it = m_Swarm.find(m_PlayerEntity);
        if (it == m_Swarm.end()) return;
        const SwarmState& s = it->second;
        ImGuiIO& io = ImGui::GetIO();
        // bandiere della mia squadra nel mondo
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        const glm::mat4 vp = m_Camera.GetViewProjection();
        for (const auto& f : m_SwarmFlags) {
            if (!reg.valid(f.owner)) continue;
            if ((reg.all_of<TeamComponent>(f.owner) || reg.all_of<TeamComponent>(m_PlayerEntity)) && !SameTeam(reg, f.owner, m_PlayerEntity)) continue;
            const glm::vec4 c = vp * glm::vec4(f.pos + glm::vec3(0.0f, 1.2f, 0.0f), 1.0f);
            if (c.w <= 0.05f) continue;
            const ImVec2 p((c.x / c.w * 0.5f + 0.5f) * io.DisplaySize.x, (1.0f - (c.y / c.w * 0.5f + 0.5f)) * io.DisplaySize.y);
            const bool mine = f.owner == m_PlayerEntity || f.owner == s.orderFrom;
            const ImU32 col = ImGui::ColorConvertFloat4ToU32(ImVec4(kFlagCol[f.kind].x, kFlagCol[f.kind].y, kFlagCol[f.kind].z, mine ? 1.0f : 0.45f));
            dl->AddLine(ImVec2(p.x, p.y), ImVec2(p.x, p.y + 26.0f), col, 2.0f);
            dl->AddTriangleFilled(ImVec2(p.x, p.y), ImVec2(p.x + 18.0f, p.y + 6.0f), ImVec2(p.x, p.y + 12.0f), col);
            char buf[64]; std::snprintf(buf, sizeof(buf), "%s %.0f m", kFlagName[f.kind], Flat(f.pos, reg.get<TransformComponent>(m_PlayerEntity).Position));
            dl->AddText(ImVec2(p.x + 22.0f, p.y), col, buf);
        }
        // riquadro dello stato
        ImGui::SetNextWindowPos(ImVec2(20.0f, io.DisplaySize.y - 190.0f), ImGuiCond_Always);
        ImGui::SetNextWindowBgAlpha(0.55f);
        ImGui::Begin("##SciameHud", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoFocusOnAppearing);
        if (s.node != entt::null) {
            const float d = Flat(reg.get<TransformComponent>(s.node).Position, reg.get<TransformComponent>(m_PlayerEntity).Position);
            ImGui::TextColored(s.coeso ? kSwarmPurple : ImVec4(0.95f, 0.6f, 0.25f, 1.0f), s.coeso ? "COESO" : "FUORI RAGGIO");
            ImGui::SameLine(); ImGui::Text("nodo: %s (grado %d) - %.0f m", SwarmName(s.node).c_str(), SwarmRank(s.node), d);
        }
        else if (s.followers > 0) {
            ImGui::TextColored(kSwarmPurple, "NODO"); ImGui::SameLine(); ImGui::Text("%d collegat%s a te", s.followers, s.followers == 1 ? "o" : "i");
        }
        else {
            ImGui::TextColored(ImVec4(0.95f, 0.6f, 0.25f, 1.0f), "ISTINTO"); ImGui::SameLine();
            ImGui::TextDisabled("piu' resistente, piu' lento, meno preciso");
            if (s.cooldown > 0.0f) ImGui::Text("Ricollegamento fra %.0f s", std::ceil(s.cooldown));
            else {
                const entt::entity n = SwarmBestNode(m_PlayerEntity);
                if (n != entt::null) ImGui::Text("B: collegati a %s (grado %d)", SwarmName(n).c_str(), SwarmRank(n));
                else ImGui::TextDisabled("Nessun nodo di grado superiore vicino");
            }
        }
        if (s.coeso) ImGui::TextDisabled("+15%% mira e forza in mischia%s", s.zoneBoost ? ", +12% velocita' verso la bandiera" : "");
        if (s.swarmCount > 0) ImGui::TextColored(kSwarmPurple, "Sciame x%d: +%d%% mischia", s.swarmCount, s.swarmCount * 6);
        if (s.orderKind >= 0) {
            ImGui::TextColored(kFlagCol[s.orderKind], "Ordine: %s", kFlagName[s.orderKind]);
            if (s.orderFrom != entt::null && s.orderFrom != m_PlayerEntity) { ImGui::SameLine(); ImGui::TextDisabled("(da %s)", SwarmName(s.orderFrom).c_str()); }
        }
        if (s.node != entt::null) ImGui::TextDisabled("B: staccati (poi 15 s di attesa)");
        if (s.followers > 0 || SwarmRank(m_PlayerEntity) > 1) ImGui::TextDisabled("Z muoviti  X attacca  H difendi  N ritira");
        if (m_SwarmToastTime > 0.0f && !m_SwarmToast.empty()) ImGui::TextColored(ImVec4(0.95f, 0.92f, 0.85f, std::min(1.0f, m_SwarmToastTime)), "%s", m_SwarmToast.c_str());
        ImGui::End();
    }
}

// ------------------------------------------------------------------------------------------ prova automatica
// SUN_TEST_VSBOT=<unita'> avvia da solo un 5 contro 5 con quell'unita' (CODA I, senza riscaldamento) e salva una foto
// della partita ogni 2,5 s in SUN_TEST_SHOTS (ppm, con l'interfaccia), poi chiude il gioco. SUN_TEST_BOTS=<prefissi>
// (es. "sciame_") limita le unita' dei bot. Al terzo secondo il giocatore mette una bandiera "attacca" davanti a se'.
namespace SunEngine {
    void GameLayer::UpdateSwarmTest(float dt) {
        static const char* unit = std::getenv("SUN_TEST_VSBOT");
        if (!unit || !*unit) return;
        static int stage = 0, frames = 0;
        static float t = 0.0f, nextShot = 1.0f;
        if (stage == 0) {
            if (m_GameState != GameState::MainMenu || ++frames < 40) return;
            TrainedUnit u{ "Prova", unit, glm::vec4(0.45f, 0.2f, 0.62f, 1.0f) };
            u.ApplyDefaultLoadout();
            m_PlayerRoster.push_back(u);
            m_SelectedSquadIndices = { static_cast<int>(m_PlayerRoster.size()) - 1 };
            // SUN_TEST_AGGR=<unita'>,<n>: n unita' di quel tipo in squadra, aggregate alla prima
            if (const char* ag = std::getenv("SUN_TEST_AGGR"); ag && *ag) {
                EnsureUnitUids();
                std::string spec = ag; const size_t c = spec.find(',');
                const std::string type = spec.substr(0, c);
                const int n = c == std::string::npos ? 2 : std::atoi(spec.c_str() + c + 1);
                const std::uint64_t lead = m_PlayerRoster[m_SelectedSquadIndices[0]].uid;
                for (int i = 0; i < n; ++i) {
                    TrainedUnit a{ "Aggregato " + std::to_string(i + 1), type, glm::vec4(0.45f, 0.2f, 0.62f, 1.0f) };
                    a.ApplyDefaultLoadout();
                    m_PlayerRoster.push_back(a);
                    EnsureUnitUids();
                    m_PlayerRoster.back().aggregateOf = lead;
                    m_SelectedSquadIndices.push_back(static_cast<int>(m_PlayerRoster.size()) - 1);
                }
            }
            m_SelectedVaultIndex = m_SelectedSquadIndices[0];
            if (!StartVsBotMatch(std::getenv("SUN_TEST_TIER") ? std::atoi(std::getenv("SUN_TEST_TIER")) : 0)) { SUN_CORE_ERROR("[prova] partita non avviata: {0}", m_VsBotMessage); if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1); stage = 3; return; }
            m_VsBotWarmup = 0.0f;
            if (const char* tl = std::getenv("SUN_TEST_TIMELIMIT")) m_VsBotTimeLimit = static_cast<float>(std::atof(tl));   // partita breve: fine a tempo
            stage = 1; t = 0.0f;
            SUN_CORE_INFO("[prova] partita avviata con {0}", unit);
            return;
        }
        if (stage != 1) return;
        t += dt;
        // SUN_TEST_ORDER=<0|1|2|-1>: che bandiera mette il giocatore al terzo secondo (-1 nessuna; di base attacca);
        // SUN_TEST_ORDER_DIST: a quanti metri davanti (di base 14)
        static const int testOrder = std::getenv("SUN_TEST_ORDER") ? std::atoi(std::getenv("SUN_TEST_ORDER")) : 1;
        static const float testOrderDist = std::getenv("SUN_TEST_ORDER_DIST") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_ORDER_DIST"))) : 14.0f;
        if (testOrder >= 0 && t > 3.0f && !SwarmFlagOf(m_PlayerEntity) && SwarmRank(m_PlayerEntity) > 1) {
            const auto& pt = m_Scene.GetRegistry().get<TransformComponent>(m_PlayerEntity);
            const float yr = glm::radians(pt.Rotation.y);
            SwarmPlaceFlag(m_PlayerEntity, testOrder, pt.Position + glm::vec3(-std::sin(yr), 0.0f, -std::cos(yr)) * testOrderDist);
            SUN_CORE_INFO("[prova] bandiera {0} a {1:.0f} m", testOrder, testOrderDist);
        }
        // il giocatore cammina in avanti a tratti (le zampe devono muoversi)
        if (auto* pt = m_Scene.GetRegistry().try_get<TransformComponent>(m_PlayerEntity); pt && !std::getenv("SUN_TEST_ADVANCE")) {
            static float yaw0 = pt->Rotation.y;
            pt->Rotation.y = yaw0 + std::sin(t * 0.4f) * 40.0f; pt->AimYaw = pt->Rotation.y;
        }
        // SUN_TEST_ADVANCE=1: il giocatore va incontro al nemico piu' vicino (le foto inquadrano lo scontro)
        static const bool advance = std::getenv("SUN_TEST_ADVANCE") != nullptr;
        if (advance && t > 2.0f) {
            auto& reg = m_Scene.GetRegistry();
            auto* pt = reg.try_get<TransformComponent>(m_PlayerEntity);
            const auto* myTeam = reg.try_get<TeamComponent>(m_PlayerEntity);
            entt::entity best = entt::null; float bd = 1e9f;
            if (pt && myTeam)
                for (auto e : reg.view<TeamComponent, HealthComponent, TransformComponent>(entt::exclude<CorpseComponent>)) {
                    if (reg.get<TeamComponent>(e).team == myTeam->team || reg.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
                    const float d = glm::distance(reg.get<TransformComponent>(e).Position, pt->Position);
                    if (d < bd) { bd = d; best = e; }
                }
            if (best != entt::null && bd > 12.0f) {
                glm::vec3 to = reg.get<TransformComponent>(best).Position - pt->Position; to.y = 0.0f;
                const glm::vec3 step = glm::normalize(to) * std::min(bd - 12.0f, 5.0f * dt);
                glm::vec3 np = pt->Position + step;
                np.y = GetGroundHeightAt(m_Scene, np + glm::vec3(0.0f, 1.0f, 0.0f), pt->Position.y + 1.5f).value_or(pt->Position.y);
                pt->Position = np; m_PhysicsSystem.SetBodyPosition(m_Scene, m_PlayerEntity, np);
                pt->Rotation.y = glm::degrees(std::atan2(-to.x, -to.z)); pt->AimYaw = pt->Rotation.y;
            }
        }
        // SUN_TEST_FAKEREMOTE=1: un bot alleato con aggregati fa da "compagno in rete" (la sua unita' e' la copia di un
        // giocatore vero): i suoi aggregati li deve creare e muovere il codice dell'host per i compagni
        static bool faked = false;
        if (std::getenv("SUN_TEST_FAKEREMOTE") && !faked && t > 1.0f) {
            for (auto& p : m_VsBotPlayers) {
                if (p.human || p.active < 0) continue;
                bool hasAggr = false;
                for (const auto& sl : p.squad) if (sl.leader == p.active) hasAggr = true;
                if (!hasAggr) continue;
                VsBotClearAggregatesInField(p);
                p.human = true; p.local = false; p.owner = 777;
                auto& rm = m_Net.remotes[static_cast<Net::PeerId>(777)];
                rm.puppet = p.squad[p.active].entity; rm.alive = true;
                faked = true;
                SUN_CORE_INFO("[prova] {0} ora fa da compagno in rete (slot {1})", p.name, p.active);
                break;
            }
        }
        // SUN_TEST_FIRE=1: finti consumi del giocatore (3 colpi al secondo e un uso di dotazione al quinto secondo), per
        // provare il conto delle munizioni del mantenimento
        if (std::getenv("SUN_TEST_FIRE")) {
            static float acc = 0.0f; static bool usedEq = false;
            auto& reg = m_Scene.GetRegistry();
            acc += dt;
            if (acc >= 1.0f) {
                acc -= 1.0f;
                auto* am = reg.try_get<AmmoComponent>(m_PlayerEntity);
                auto* ws = reg.try_get<WeaponStateComponent>(m_PlayerEntity);
                if (am && ws && am->activeIndex >= 0 && ws->currentAmmo >= 3) ws->currentAmmo -= 3;
                else if (am && am->magazine[0] >= 3) am->magazine[0] -= 3;   // arma da fuoco non in mano
            }
            if (!usedEq && t > 5.0f) if (auto* a = reg.try_get<AmmoComponent>(m_PlayerEntity); a && a->equipmentUses[0] > 0) { a->equipmentUses[0] -= 1; usedEq = true; }
        }
        // SUN_TEST_AWAY=<s>: a quel secondo il giocatore abbandona (la partita deve continuare, a x10 se restano solo bot)
        static const float awayAt = std::getenv("SUN_TEST_AWAY") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_AWAY"))) : -1.0f;
        static bool wentAway = false;
        static double awayWall = 0.0;
        if (awayAt > 0.0f && !wentAway && t >= awayAt) {
            wentAway = true; awayWall = glfwGetTime();
            VsBotAbandon();
            SUN_CORE_INFO("[prova] abbandono: away {0}, solo bot {1}", m_VsBotAway, VsBotOnlyBots());
        }
        static bool loggedEnd = false;
        if (wentAway && !loggedEnd && m_VsBotResult != 0) {
            loggedEnd = true;
            SUN_CORE_INFO("[prova] fine partita dopo l'abbandono: tempo di gioco {0:.0f} s, tempo vero {1:.1f} s", m_VsBotTime, glfwGetTime() - awayWall);
        }
        // SUN_TEST_PENDING=1: al decimo secondo prova il conto di una partita lasciata in corso (risultato finto: vittoria,
        // prima unita' caduta)
        if (std::getenv("SUN_TEST_PENDING")) {
            static bool done = false;
            if (!done && t > 10.0f) {
                done = true;
                VsBotStorePending();
                std::vector<std::uint8_t> st(m_VsBotPending.squad.size(), 0);
                if (!st.empty()) st[0] = 2;
                VsBotSettlePending(m_VsBotPending.team, st, false);
                SUN_CORE_INFO("[prova] partita lasciata: {0}, +{1} studio, +{2} energia, mantenimento {3}, mostra {4}",
                              m_VsBotPending.label, m_VsBotPending.study, m_VsBotPending.energy, m_VsBotPending.upkeep, m_VsBotPending.show);
            }
        }
        // SUN_TEST_KILLME=<s>: a quel secondo il giocatore cade; un secondo dopo prende il controllo di un aggregato
        static const float killAt = std::getenv("SUN_TEST_KILLME") ? static_cast<float>(std::atof(std::getenv("SUN_TEST_KILLME"))) : -1.0f;
        static bool killed = false, took = false;
        if (killAt > 0.0f && !killed && t >= killAt) {
            killed = true;
            if (auto* hp = m_Scene.GetRegistry().try_get<HealthComponent>(m_PlayerEntity)) hp->currentHealth = 0.0f;
            SUN_CORE_INFO("[prova] il giocatore cade");
        }
        if (killed && !took && t >= killAt + 1.5f) {
            took = true;
            const int me = VsBotMeIndex();
            if (me >= 0) for (int i = 0; i < static_cast<int>(m_VsBotPlayers[me].squad.size()); ++i)
                if (m_VsBotPlayers[me].squad[i].state == VsBotSlotState::InField && i != m_VsBotPlayers[me].active) { VsBotTakeOver(i); SUN_CORE_INFO("[prova] presa di controllo dello slot {0}: attivo {1}", i, m_VsBotPlayers[me].active); break; }
        }
        if (t >= nextShot) { nextShot += 2.5f; m_SwarmTestShot = true; }   // foto in OnImGuiRender, a scena disegnata
        static float nextLog = 2.0f;
        if (t >= nextLog) {
            nextLog += 4.0f;
            int coesi = 0, istinto = 0, collegati = 0, inSciame = 0;
            for (const auto& [e, st] : m_Swarm) { coesi += st.coeso; istinto += st.istinto; collegati += st.node != entt::null; inSciame += st.swarmCount > 0; }
            const auto it = m_Swarm.find(m_PlayerEntity);
            SUN_CORE_INFO("[prova] t={0:.0f}s sciame in campo {1}: coesi {2}, istinto {3}, collegati {4}, con bonus di sciame {5}; io: seguaci {6}, bandiere {7}",
                t, m_Swarm.size(), coesi, istinto, collegati, inSciame, it != m_Swarm.end() ? it->second.followers : -1, m_SwarmFlags.size());
            // aggregati: per ogni giocatore, stato degli slot e distanza dal capo
            auto& reg = m_Scene.GetRegistry();
            for (const auto& p : m_VsBotPlayers) {
                std::string line;
                for (int i = 0; i < static_cast<int>(p.squad.size()); ++i) {
                    const auto& sl = p.squad[i];
                    char b[128];
                    float d = -1.0f;
                    if (sl.state == VsBotSlotState::InField && reg.valid(sl.entity))
                        if (const auto* ag = reg.try_get<AggregateComponent>(sl.entity); ag && reg.valid(ag->leader))
                            d = glm::distance(reg.get<TransformComponent>(sl.entity).Position, reg.get<TransformComponent>(ag->leader).Position);
                    int intent = -1, hasT = 0, mv = 0;
                    if (sl.state == VsBotSlotState::InField && reg.valid(sl.entity))
                        if (const auto* br = reg.try_get<BotBrainComponent>(sl.entity)) { intent = static_cast<int>(br->intent); hasT = br->target != entt::null; mv = br->isMoving; }
                    int ok = -1; float fd = -1.0f;
                    if (sl.state == VsBotSlotState::InField && reg.valid(sl.entity))
                        if (const auto* ag = reg.try_get<AggregateComponent>(sl.entity); ag && ag->orderKind >= 0) {
                            ok = ag->orderKind; const auto& ep = reg.get<TransformComponent>(sl.entity).Position;
                            fd = glm::length(glm::vec2(ag->orderPos.x - ep.x, ag->orderPos.z - ep.z));
                        }
                    std::snprintf(b, sizeof(b), " [%d %s%s L%d%s d%.0f i%d t%d m%d o%d f%.0f]", i, sl.unit.blueprintId.substr(7).c_str(), i == p.active ? "*" : "",
                        sl.leader, sl.state == VsBotSlotState::InField ? "F" : sl.state == VsBotSlotState::Fallen ? "X" : "R", d, intent, hasT, mv, ok, fd);
                    line += b;
                }
                SUN_CORE_INFO("[aggr] {0} t{1}:{2}", p.name, p.team, line);
            }
        }
        static const float total = std::getenv("SUN_TEST_SECONDS") ? std::max(5.0f, static_cast<float>(std::atof(std::getenv("SUN_TEST_SECONDS")))) : 26.0f;
        if (t > total) { stage = 2; if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1); }
    }

    void GameLayer::CaptureSwarmTestShot() {
        m_SwarmTestShot = false;
        static int shot = 0;
        const char* dir = std::getenv("SUN_TEST_SHOTS");
        GLFWwindow* win = glfwGetCurrentContext();
        int w = 0, h = 0; if (win) glfwGetFramebufferSize(win, &w, &h);
        if (!dir || w <= 0 || h <= 0) return;
        std::vector<unsigned char> px(static_cast<size_t>(w) * h * 3);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, 0);
        glReadBuffer(GL_BACK);
        glPixelStorei(GL_PACK_ALIGNMENT, 1);
        glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, px.data());
        char name[256]; std::snprintf(name, sizeof(name), "%s/prova_%02d.ppm", dir, shot++);
        if (FILE* f = std::fopen(name, "wb")) {
            std::fprintf(f, "P6\n%d %d\n255\n", w, h);
            for (int y = h - 1; y >= 0; --y) std::fwrite(px.data() + static_cast<size_t>(y) * w * 3, 1, static_cast<size_t>(w) * 3, f);
            std::fclose(f);
        }
    }
}
