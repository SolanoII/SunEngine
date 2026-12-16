// Aggregati: truppe della stessa squadra assegnate a un capo (per ora lo Sciame: l'Artigliante porta fino a due
// Sciamanti, il Predone due Artiglianti e cinque Sciamanti; "aggregates" nel blueprint dell'unita', gli oggetti con
// "aggregate_bonus" ne aggiungono). Nel Vs Bot gli aggregati entrano in campo col capo, li guida l'IA e non se ne
// allontanano (AggregateComponent). Quando il capo cade il legame si scioglie: il giocatore puo' prendere il
// controllo di uno di loro (dalla schermata dell'unita' caduta), i bot lo fanno da soli.
//
// In rete i bot degli aggregati, anche quelli dei compagni, li crea e li muove l'IA dell'host (vedi sotto).
//
// L'assegnazione del giocatore e' salvata sull'unita' del garage (TrainedUnit::aggregateOf = uid del capo) e vale
// quando capo e aggregato sono nella stessa squadra. Un capo non puo' essere a sua volta aggregato.
#include "GameLayer.h"
#include "UiTheme.h"
#include <imgui.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>

namespace SunEngine {

    std::map<std::string, int> GameLayer::AggregateCaps(const TrainedUnit& leader) const {
        std::map<std::string, int> caps;
        const auto& bm = BlueprintManager::Get();
        if (const auto* bp = bm.GetUnit(leader.blueprintId)) for (const auto& [type, n] : bp->aggregates) caps[type] += n;
        auto addWeapon = [&](const std::string& id) {
            if (id.empty() || id == "none") return;
            if (const auto* w = bm.GetWeapon(id)) for (const auto& [type, n] : w->aggregate_bonus) caps[type] += n;
        };
        addWeapon(leader.primaryWeaponId); addWeapon(leader.secondaryWeaponId); addWeapon(leader.meleeWeaponId);
        for (const auto& e : leader.equipmentSlots) addWeapon(e);
        for (int slot = 0; slot < kArmorSlotCount; ++slot) {
            const std::string& id = leader.ArmorSlotId(slot);
            if (id.empty() || id == "none") continue;
            if (const auto* a = bm.GetArmorPiece(id)) for (const auto& [type, n] : a->aggregateBonus) caps[type] += n;
        }
        for (auto it = caps.begin(); it != caps.end();) { if (it->second <= 0) it = caps.erase(it); else ++it; }
        return caps;
    }

    // Chi e' aggregato di chi in una squadra, dalle scelte salvate sulle unita' (aggregateOf): vale il legame verso
    // un capo che non e' a sua volta aggregato di qualcuno della squadra, se il tipo e' fra i suoi e c'e' posto
    // (nell'ordine della squadra). Risultato: per ogni unita' il posto del capo, -1 = nessuno.
    std::vector<int> GameLayer::ResolveAggregates(const std::vector<const TrainedUnit*>& units) const {
        const int n = static_cast<int>(units.size());
        std::vector<int> out(n, -1);
        auto find = [&](std::uint64_t uid, int self) { if (uid == 0) return -1; for (int k = 0; k < n; ++k) if (k != self && units[k]->uid == uid) return k; return -1; };
        std::vector<int> ptr(n);
        for (int i = 0; i < n; ++i) ptr[i] = find(units[i]->aggregateOf, i);
        std::vector<std::map<std::string, int>> used(n);
        std::vector<std::map<std::string, int>> caps(n);
        std::vector<bool> capsDone(n, false);
        for (int i = 0; i < n; ++i) {
            const int L = ptr[i];
            if (L < 0 || ptr[L] >= 0) continue;   // nessun capo in squadra, o il capo e' a sua volta aggregato
            if (!capsDone[L]) { caps[L] = AggregateCaps(*units[L]); capsDone[L] = true; }
            const auto c = caps[L].find(units[i]->blueprintId);
            if (c == caps[L].end() || used[L][c->first] >= c->second) continue;
            ++used[L][c->first];
            out[i] = L;
        }
        return out;
    }

    // ---------------------------------------------------------------------------------------------------------------
    // Squadra del Vs Bot: chi e' aggregato di chi
    // ---------------------------------------------------------------------------------------------------------------
    void GameLayer::VsBotAssignAggregates(VsBotPlayer& p, bool fromRoster) {
        const int n = static_cast<int>(p.squad.size());
        for (auto& s : p.squad) s.leader = -1;
        std::vector<int> leads(n, 0);                       // aggregati gia' assegnati a ogni capo
        std::vector<std::map<std::string, int>> used(n);    // per tipo
        auto capsOf = [&](int i) { return AggregateCaps(p.squad[i].unit); };
        if (fromRoster) {   // il giocatore: le scelte fatte nello schieramento
            std::vector<const TrainedUnit*> units;
            for (const auto& sl : p.squad) units.push_back(&sl.unit);
            const auto res = ResolveAggregates(units);
            for (int i = 0; i < n; ++i) p.squad[i].leader = res[i];
            return;
        }
        // bot: i capi piu' cari scelgono per primi fra chi non e' gia' capo o aggregato
        std::vector<int> order(n);
        for (int i = 0; i < n; ++i) order[i] = i;
        std::stable_sort(order.begin(), order.end(), [&](int a, int b) { return p.squad[a].points > p.squad[b].points; });
        for (int L : order) {
            if (p.squad[L].leader >= 0) continue;
            const auto caps = capsOf(L);
            if (caps.empty()) continue;
            for (const auto& [type, cap] : caps)
                for (int i = 0; i < n && used[L][type] < cap; ++i) {
                    if (i == L || p.squad[i].leader >= 0 || leads[i] > 0 || p.squad[i].unit.blueprintId != type) continue;
                    p.squad[i].leader = L;
                    ++used[L][type]; ++leads[L];
                }
        }
    }

    // In riserva ma legato a un capo ancora in riserva: entra con lui, non da solo
    bool GameLayer::VsBotSlotWaitsLeader(const VsBotPlayer& p, int slot) const {
        if (slot < 0 || slot >= static_cast<int>(p.squad.size())) return false;
        const int L = p.squad[slot].leader;
        return L >= 0 && L < static_cast<int>(p.squad.size()) && p.squad[L].state == VsBotSlotState::Reserve;
    }

    // ---------------------------------------------------------------------------------------------------------------
    // In campo
    // ---------------------------------------------------------------------------------------------------------------
    void GameLayer::VsBotSpawnAggregates(VsBotPlayer& p, int leaderSlot, entt::entity leaderEntity) {
        if (!NetIsAuthority()) return;   // i bot li simula chi ha l'autorita' (da solo: io)
        auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(leaderEntity) || !reg.all_of<TransformComponent>(leaderEntity)) return;
        const auto& lt = reg.get<TransformComponent>(leaderEntity);
        float footY = lt.Position.y;
        if (const auto* c = reg.try_get<ColliderComponent>(leaderEntity)) footY = lt.Position.y + (c->localCenterOffset.y - c->halfExtents.y) * lt.Scale.y;
        const float yr = glm::radians(lt.AimYaw);
        const glm::vec3 fwd(-std::sin(yr), 0.0f, -std::cos(yr)), right(std::cos(yr), 0.0f, -std::sin(yr));
        int k = 0;
        bool any = false;
        for (int i = 0; i < static_cast<int>(p.squad.size()); ++i) {
            auto& s = p.squad[i];
            if (s.leader != leaderSlot || s.state != VsBotSlotState::Reserve) continue;
            const float side = (k % 2 == 0) ? 1.0f : -1.0f;
            const float rank = 1.0f + static_cast<float>(k / 2);
            glm::vec3 pos = glm::vec3(lt.Position.x, footY, lt.Position.z) - fwd * (1.8f * rank) + right * (side * 1.4f);
            const glm::vec3 nav = m_NavQuery.GetNearestValidPoint(pos);
            if (glm::length(glm::vec2(nav.x - pos.x, nav.z - pos.z)) < 4.0f) pos = nav;
            const entt::entity e = SpawnBot(s.unit, p.team, pos, lt.AimYaw, -1);
            if (e == entt::null) { s.state = VsBotSlotState::Fallen; continue; }
            if (auto* brain = reg.try_get<BotBrainComponent>(e)) {
                brain->displayName = p.local ? s.unit.customName + " (tuo aggregato)" : p.name + " (" + s.unit.customName + ", aggregato)";
                brain->advanceSide = side;
            }
            reg.emplace_or_replace<AggregateComponent>(e, AggregateComponent{ leaderEntity, side, rank, 12.0f });
            s.entity = e;
            s.state = VsBotSlotState::InField;
            ++k; any = true;
        }
        if (any) m_PhysicsSystem.RefreshBodies(m_Scene);
    }

    // Il capo e' caduto: i suoi aggregati restano in campo ma sciolti (combattono da soli)
    void GameLayer::VsBotReleaseAggregates(VsBotPlayer& p, int leaderSlot) {
        auto& reg = m_Scene.GetRegistry();
        for (auto& s : p.squad)
            if (s.leader == leaderSlot && s.state == VsBotSlotState::InField && reg.valid(s.entity)) reg.remove<AggregateComponent>(s.entity);
    }

    // Unita' in campo che non sono quella attiva (aggregati): quando cadono lo slot e' perso
    void GameLayer::VsBotTrackField(VsBotPlayer& p) {
        if (!NetIsAuthority()) return;   // in rete lo stato degli aggregati lo decide l'host (arriva col roster)
        auto& reg = m_Scene.GetRegistry();
        for (int i = 0; i < static_cast<int>(p.squad.size()); ++i) {
            if (i == p.active) continue;
            auto& s = p.squad[i];
            if (s.state != VsBotSlotState::InField) continue;
            const auto* hp = reg.valid(s.entity) ? reg.try_get<HealthComponent>(s.entity) : nullptr;
            if (hp && hp->currentHealth > 0.0f && !reg.all_of<CorpseComponent>(s.entity)) continue;
            if (p.local && !m_Story.active) MarkSpecialFallen(s.rosterIdx);
            m_VsBotUnits.erase(s.entity);
            s.state = VsBotSlotState::Fallen;
            s.entity = entt::null;
        }
    }

    // Via dal campo le unita' non attive (aggregati) e di nuovo in riserva: cambio di base o di giocatore
    void GameLayer::VsBotClearAggregatesInField(VsBotPlayer& p) {
        auto& reg = m_Scene.GetRegistry();
        for (int i = 0; i < static_cast<int>(p.squad.size()); ++i) {
            if (i == p.active) continue;
            auto& s = p.squad[i];
            if (s.state != VsBotSlotState::InField) continue;
            const entt::entity e = s.entity;
            if (reg.valid(e) && !reg.all_of<CorpseComponent>(e)) {
                NetDespawnEnemy(e);
                if (const auto* br = reg.try_get<BotBrainComponent>(e); br && br->weaponEntity != entt::null && reg.valid(br->weaponEntity)) {
                    m_PhysicsSystem.DestroyJoltBody(m_Scene, br->weaponEntity);
                    m_Scene.DestroyEntity(br->weaponEntity);
                }
                m_PhysicsSystem.DestroyJoltBody(m_Scene, e);
                m_Scene.DestroyEntity(e);
            }
            m_VsBotUnits.erase(e);
            s.entity = entt::null;
            s.state = VsBotSlotState::Reserve;
        }
    }

    // Unita' a terra: prendo il controllo di un mio aggregato ancora in vita (resta dov'e', con la vita che ha)
    void GameLayer::VsBotTakeOver(int slot) {
        const int meIdx = VsBotMeIndex();
        if (meIdx < 0) return;
        auto& me = m_VsBotPlayers[meIdx];
        if (me.active >= 0 || slot < 0 || slot >= static_cast<int>(me.squad.size())) return;
        auto& s = me.squad[slot];
        auto& reg = m_Scene.GetRegistry();
        if (s.state != VsBotSlotState::InField || !reg.valid(s.entity)) return;
        const auto* hp = reg.try_get<HealthComponent>(s.entity);
        if (!hp || hp->currentHealth <= 0.0f || reg.all_of<CorpseComponent>(s.entity)) return;
        const float hpFrac = hp->maxHealth > 0.0f ? hp->currentHealth / hp->maxHealth : 1.0f;
        const auto& bt = reg.get<TransformComponent>(s.entity);
        const glm::vec3 at = bt.Position;
        const float yaw = bt.AimYaw;
        const entt::entity e = s.entity;
        NetDespawnEnemy(e);           // host: sparisce per tutti
        NetAggregateTaken(slot, e);   // copia: lo dico all'host e dimentico la copia
        if (const auto* br = reg.try_get<BotBrainComponent>(e); br && br->weaponEntity != entt::null && reg.valid(br->weaponEntity)) {
            m_PhysicsSystem.DestroyJoltBody(m_Scene, br->weaponEntity);
            m_Scene.DestroyEntity(br->weaponEntity);
        }
        m_VsBotUnits.erase(e);
        m_PhysicsSystem.DestroyJoltBody(m_Scene, e);
        m_Scene.DestroyEntity(e);
        s.entity = entt::null;
        s.state = VsBotSlotState::Reserve;   // VsBotEnterHuman la rimette in campo, sotto il mio controllo
        VsBotEnterHuman(slot, &at, yaw, hpFrac);
        m_PartyToasts.push_back({ "Prendi il controllo di " + s.unit.customName, 3.0f });
    }

    // ---------------------------------------------------------------------------------------------------------------
    // In rete: gli aggregati dei compagni. La loro squadra (e chi e' aggregato di chi) arriva da loro con NM_Squad;
    // i bot degli aggregati li crea e li muove l'IA dell'host, che ne tiene lo stato e lo rimanda a tutti col roster.
    // ---------------------------------------------------------------------------------------------------------------
    void GameLayer::VsBotApplyRemoteAggregates(VsBotPlayer& p) {
        auto it = m_VsBotRemoteAggr.find(p.owner);
        if (it == m_VsBotRemoteAggr.end()) return;
        for (const auto& [slot, h] : it->second.held) {
            if (slot < 0 || slot >= static_cast<int>(p.squad.size()) || slot == p.active) continue;
            p.squad[slot].state = h.second;
            p.squad[slot].entity = h.second == VsBotSlotState::InField ? h.first : entt::null;
        }
    }

    void GameLayer::VsBotUpdateRemoteAggregates(VsBotPlayer& p) {
        auto& reg = m_Scene.GetRegistry();
        auto& ra = m_VsBotRemoteAggr[p.owner];
        VsBotApplyRemoteAggregates(p);
        auto copyBack = [&]() {
            for (int i = 0; i < static_cast<int>(p.squad.size()); ++i) {
                const auto& s = p.squad[i];
                if (i == p.active || s.leader < 0) continue;
                if (s.state == VsBotSlotState::InField && s.entity != entt::null) ra.held[i] = { s.entity, VsBotSlotState::InField };
                else if (ra.held.count(i)) ra.held[i] = { entt::null, s.state };
            }
        };
        // cambio di base nel riscaldamento: i suoi aggregati in campo rientrano con lui dall'altra parte
        const int team = p.team == 1 ? 1 : 0;
        if (ra.team >= 0 && ra.team != team) {
            VsBotClearAggregatesInField(p);
            for (auto& [slot, h] : ra.held) h = { entt::null, VsBotSlotState::Reserve };
            ra.leader = -1;
        }
        ra.team = team;
        VsBotTrackField(p);   // caduti
        copyBack();
        // il suo capo in campo: la sua copia qui, se e' viva
        entt::entity puppet = entt::null;
        if (auto rit = m_Net.remotes.find(p.owner); rit != m_Net.remotes.end() && rit->second.alive && reg.valid(rit->second.puppet)) {
            const auto* hp = reg.try_get<HealthComponent>(rit->second.puppet);
            if (hp && hp->currentHealth > 0.0f && !reg.all_of<CorpseComponent>(rit->second.puppet)) puppet = rit->second.puppet;
        }
        const int leaderNow = puppet != entt::null ? p.active : -1;
        if (leaderNow == ra.leader) return;
        if (ra.leader >= 0) VsBotReleaseAggregates(p, ra.leader);   // il capo e' caduto (o ha cambiato unita'): sciolti
        ra.leader = leaderNow;
        if (leaderNow >= 0) {
            VsBotSpawnAggregates(p, leaderNow, puppet);   // i suoi aggregati in riserva entrano con lui
            copyBack();
        }
    }

    // Il compagno ha preso il controllo del suo aggregato: il bot sparisce, lo slot ora e' suo
    void GameLayer::VsBotRemoteAggregateTaken(VsBotPlayer& p, int slot) {
        auto& ra = m_VsBotRemoteAggr[p.owner];
        auto it = ra.held.find(slot);
        if (it == ra.held.end()) return;
        auto& reg = m_Scene.GetRegistry();
        const entt::entity e = it->second.first;
        if (reg.valid(e) && !reg.all_of<CorpseComponent>(e)) {
            NetDespawnEnemy(e);
            if (const auto* br = reg.try_get<BotBrainComponent>(e); br && br->weaponEntity != entt::null && reg.valid(br->weaponEntity)) {
                m_PhysicsSystem.DestroyJoltBody(m_Scene, br->weaponEntity);
                m_Scene.DestroyEntity(br->weaponEntity);
            }
            m_PhysicsSystem.DestroyJoltBody(m_Scene, e);
            m_Scene.DestroyEntity(e);
        }
        m_VsBotUnits.erase(e);
        ra.held.erase(it);
        if (slot >= 0 && slot < static_cast<int>(p.squad.size())) p.squad[slot].entity = entt::null;
    }

    // ---------------------------------------------------------------------------------------------------------------
    // HUD: i miei aggregati (vita, distanza, cosa stanno facendo) e un segno sopra ognuno nel mondo
    // ---------------------------------------------------------------------------------------------------------------
    void GameLayer::RenderAggregateHud() {
        if (!m_VsBotActive) return;
        const int meIdx = VsBotMeIndex();
        if (meIdx < 0) return;
        const VsBotPlayer& me = m_VsBotPlayers[meIdx];
        if (me.active < 0) return;
        auto& reg = m_Scene.GetRegistry();
        const auto* pt = reg.try_get<TransformComponent>(m_PlayerEntity);
        if (!pt) return;
        struct Row { int slot; std::string name; float hp; float dist; bool alive; glm::vec3 pos; };
        std::vector<Row> rows;
        for (int i = 0; i < static_cast<int>(me.squad.size()); ++i) {
            const auto& sl = me.squad[i];
            if (sl.leader != me.active || i == me.active || sl.state == VsBotSlotState::Reserve) continue;
            Row r{ i, sl.unit.customName, 0.0f, -1.0f, false, glm::vec3(0.0f) };
            if (sl.state == VsBotSlotState::InField && reg.valid(sl.entity) && !reg.all_of<CorpseComponent>(sl.entity))
                if (const auto* hp = reg.try_get<HealthComponent>(sl.entity); hp && hp->currentHealth > 0.0f) {
                    r.alive = true;
                    r.hp = hp->maxHealth > 0.0f ? std::clamp(hp->currentHealth / hp->maxHealth, 0.0f, 1.0f) : 1.0f;
                    const auto& et = reg.get<TransformComponent>(sl.entity);
                    r.pos = et.Position;
                    if (const auto* c = reg.try_get<ColliderComponent>(sl.entity)) r.pos.y = et.Position.y + (c->localCenterOffset.y + c->halfExtents.y) * et.Scale.y;   // sopra la testa
                    r.dist = glm::length(glm::vec2(r.pos.x - pt->Position.x, r.pos.z - pt->Position.z));
                }
            rows.push_back(r);
        }
        if (rows.empty()) return;
        static const char* kOrder[3] = { "MUOVITI", "ATTACCA", "DIFENDI" };
        static const ImVec4 kOrderCol[3] = { ImVec4(0.55f, 0.75f, 0.95f, 1.0f), ImVec4(0.95f, 0.35f, 0.3f, 1.0f), ImVec4(0.95f, 0.8f, 0.35f, 1.0f) };
        const SwarmFlag* flag = SwarmFlagOf(m_PlayerEntity);
        ImGuiIO& io = ImGui::GetIO();

        // segno sopra ognuno: numero e vita (si vedono anche dietro ai muri: sono i tuoi)
        ImDrawList* bg = ImGui::GetBackgroundDrawList();
        const glm::mat4 vp = m_Camera.GetViewProjection();
        int n = 0;
        for (const auto& r : rows) {
            ++n;
            if (!r.alive) continue;
            const glm::vec4 c = vp * glm::vec4(r.pos + glm::vec3(0.0f, 0.45f, 0.0f), 1.0f);
            if (c.w <= 0.05f) continue;
            const ImVec2 p((c.x / c.w * 0.5f + 0.5f) * io.DisplaySize.x, (1.0f - (c.y / c.w * 0.5f + 0.5f)) * io.DisplaySize.y);
            const ImU32 purple = IM_COL32(184, 107, 242, 230);
            bg->AddTriangleFilled(ImVec2(p.x - 7.0f, p.y - 9.0f), ImVec2(p.x + 7.0f, p.y - 9.0f), ImVec2(p.x, p.y), purple);
            char num[8]; std::snprintf(num, sizeof(num), "%d", n);
            bg->AddText(ImVec2(p.x - 3.5f, p.y - 26.0f), purple, num);
            bg->AddRectFilled(ImVec2(p.x - 16.0f, p.y + 3.0f), ImVec2(p.x + 16.0f, p.y + 6.0f), IM_COL32(0, 0, 0, 160));
            bg->AddRectFilled(ImVec2(p.x - 16.0f, p.y + 3.0f), ImVec2(p.x - 16.0f + 32.0f * r.hp, p.y + 6.0f),
                r.hp > 0.5f ? IM_COL32(120, 190, 100, 230) : r.hp > 0.25f ? IM_COL32(220, 170, 60, 230) : IM_COL32(220, 70, 50, 230));
        }

        // riquadro in basso a sinistra, sopra quello dello Sciame
        ImGui::SetNextWindowPos(ImVec2(20.0f, io.DisplaySize.y - 200.0f), ImGuiCond_Always, ImVec2(0.0f, 1.0f));
        ImGui::SetNextWindowBgAlpha(0.55f);
        ImGui::Begin("##AggregatiHud", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoFocusOnAppearing);
        int alive = 0;
        for (const auto& r : rows) alive += r.alive ? 1 : 0;
        ImGui::TextColored(ImVec4(0.72f, 0.42f, 0.95f, 1.0f), "AGGREGATI %d / %d", alive, static_cast<int>(rows.size()));
        if (flag && flag->kind >= 0 && flag->kind < 3) { ImGui::SameLine(); ImGui::TextColored(kOrderCol[flag->kind], "  ordine: %s", kOrder[flag->kind]); }
        else { ImGui::SameLine(); ImGui::TextDisabled("  ti seguono"); }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        n = 0;
        for (const auto& r : rows) {
            ++n;
            const ImVec2 c = ImGui::GetCursorScreenPos();
            const float barW = 90.0f, barH = 7.0f, nameW = 150.0f;
            char line[96];
            std::snprintf(line, sizeof(line), "%d  %s", n, r.name.c_str());
            dl->PushClipRect(c, ImVec2(c.x + nameW - 6.0f, c.y + 20.0f), true);
            dl->AddText(ImVec2(c.x, c.y + 1.0f), r.alive ? IM_COL32(226, 214, 190, 255) : IM_COL32(120, 110, 100, 200), line);
            dl->PopClipRect();
            const ImVec2 b(c.x + nameW, c.y + 6.0f);
            if (r.alive) {
                dl->AddRectFilled(b, ImVec2(b.x + barW, b.y + barH), IM_COL32(0, 0, 0, 170));
                dl->AddRectFilled(b, ImVec2(b.x + barW * r.hp, b.y + barH),
                    r.hp > 0.5f ? IM_COL32(120, 190, 100, 235) : r.hp > 0.25f ? IM_COL32(220, 170, 60, 235) : IM_COL32(220, 70, 50, 235));
                char tail[32]; std::snprintf(tail, sizeof(tail), "%.0f m", r.dist);
                dl->AddText(ImVec2(b.x + barW + 10.0f, c.y + 1.0f), r.dist > 12.0f ? IM_COL32(230, 150, 60, 255) : IM_COL32(170, 160, 145, 255), tail);
            }
            else dl->AddText(ImVec2(b.x, c.y + 1.0f), IM_COL32(200, 70, 50, 230), "CADUTO");
            ImGui::Dummy(ImVec2(nameW + barW + 60.0f, 20.0f));
        }
        ImGui::End();
    }

    // ---------------------------------------------------------------------------------------------------------------
    // Schieramento: a chi assegnare gli aggregati (colonna di riepilogo della squadra)
    // ---------------------------------------------------------------------------------------------------------------
    void GameLayer::RenderSquadAggregates(float w) {
        EnsureUnitUids();
        std::vector<int> sq;
        for (int idx : m_SelectedSquadIndices) if (idx >= 0 && idx < static_cast<int>(m_PlayerRoster.size())) sq.push_back(idx);
        std::vector<const TrainedUnit*> units;
        for (int idx : sq) units.push_back(&m_PlayerRoster[idx]);
        const auto res = ResolveAggregates(units);
        const int n = static_cast<int>(sq.size());
        std::vector<int> followers(n, 0);
        for (int i = 0; i < n; ++i) if (res[i] >= 0) ++followers[res[i]];
        // capi: chi non e' aggregato e ha dei posti da aggregato
        std::vector<int> leaders;
        for (int i = 0; i < n; ++i) if (res[i] < 0 && !AggregateCaps(*units[i]).empty()) leaders.push_back(i);
        if (leaders.empty()) return;
        ImGui::Spacing(); ImGui::Separator(); ImGui::Spacing();
        ImGui::TextColored(Ui::Col::Ash, "Aggregati (entrano col capo, li guida l'IA):");
        bool changed = false;
        for (int L : leaders) {
            TrainedUnit& lead = m_PlayerRoster[sq[L]];
            ImGui::PushID(static_cast<int>(lead.uid & 0x7FFFFFFF));
            const auto* lbp = BlueprintManager::Get().GetUnit(lead.blueprintId);
            ImGui::TextColored(Ui::Col::Gold, "%s", lead.customName.c_str());
            ImGui::SameLine(); ImGui::TextDisabled("(%s)", lbp ? lbp->displayName.c_str() : "?");
            for (const auto& [type, cap] : AggregateCaps(lead)) {
                const auto* tbp = BlueprintManager::Get().GetUnit(type);
                int count = 0;
                std::vector<int> cands;
                for (int i = 0; i < n; ++i) {
                    if (i == L || units[i]->blueprintId != type) continue;
                    if (res[i] >= 0 && res[i] != L) continue;      // aggregato di un altro capo
                    if (res[i] < 0 && followers[i] > 0) continue;  // fa gia' da capo a qualcuno
                    if (res[i] == L) ++count;
                    cands.push_back(i);
                }
                ImGui::TextColored(count >= cap ? Ui::Col::Verdigris : Ui::Col::Bone, "   %s: %d / %d", tbp ? tbp->displayName.c_str() : type.c_str(), count, cap);
                if (cands.empty()) { ImGui::SameLine(); ImGui::TextDisabled(" - nessuno libero in squadra"); continue; }
                for (int i : cands) {
                    TrainedUnit& u = m_PlayerRoster[sq[i]];
                    bool on = res[i] == L;
                    char label[128]; std::snprintf(label, sizeof(label), "%s##ag%d", u.customName.c_str(), sq[i]);
                    ImGui::SetCursorPosX(ImGui::GetCursorPosX() + 22.0f);
                    ImGui::BeginDisabled(!on && count >= cap);
                    if (ImGui::Checkbox(label, &on)) { u.aggregateOf = on ? lead.uid : 0; changed = true; }
                    ImGui::EndDisabled();
                }
            }
            ImGui::PopID();
            ImGui::Spacing();
        }
        if (changed) SaveProfileIfChanged();
        (void)w;
    }

    // Nome del capo se l'unita' del garage e' aggregata a qualcuno della squadra scelta ("" = no)
    std::string GameLayer::SquadAggregateLeaderName(int rosterIdx) const {
        std::vector<int> sq;
        for (int idx : m_SelectedSquadIndices) if (idx >= 0 && idx < static_cast<int>(m_PlayerRoster.size())) sq.push_back(idx);
        std::vector<const TrainedUnit*> units;
        int me = -1;
        for (int i = 0; i < static_cast<int>(sq.size()); ++i) { units.push_back(&m_PlayerRoster[sq[i]]); if (sq[i] == rosterIdx) me = i; }
        if (me < 0) return {};
        const auto res = ResolveAggregates(units);
        return res[me] >= 0 ? units[res[me]]->customName : std::string();
    }

}
