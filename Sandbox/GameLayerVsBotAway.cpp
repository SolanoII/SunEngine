// =============================================================================================================
// Vs Bot: partite lasciate in corso (come World of Tanks)
// ---------------------------------------------------------------------------------------------------------
// Chi esce da una partita non la chiude: la sua squadra continua guidata dall'IA e il risultato (esperienza, energia,
// mantenimento, oggetti) arriva quando la partita finisce davvero.
//   - Ultimo giocatore vero in partita (da solo, o tutti gli altri gia' usciti): la partita continua qui. Le unita'
//     passano all'IA, tu guardi da spettatore e alla fine c'e' la solita schermata dei risultati.
//   - In squadra con altri ancora in partita: torni al garage subito. L'host prende la tua squadra con la sua IA e a
//     fine partita ti manda il risultato (anche se nel frattempo sei in un'altra partita); se non arriva entro 20
//     minuti, o lasci il gruppo, conta come una sconfitta.
// Quando in partita restano solo bot (nessun giocatore vero con unita' da guidare) il gioco va a x10, cosi' finisce
// prima.
// =============================================================================================================
#include "GameLayer.h"
#include "UiTheme.h"
#include "Engine/Core/Logger/Log.h"
#include <GLFW/glfw3.h>
#include <imgui.h>
#include <algorithm>
#include <cstdio>

namespace SunEngine {

    // Restano solo bot? Nessun giocatore vero (presente) ha ancora unita' in campo o in riserva
    bool GameLayer::VsBotOnlyBots() const {
        if (!m_VsBotActive || m_VsBotResult != 0 || m_VsBotWarmup > 0.0f) return false;
        for (const auto& p : m_VsBotPlayers) {
            if (!p.human) continue;
            if (!p.local && m_Net.active && m_Net.remotes.find(p.owner) == m_Net.remotes.end()) continue;   // non piu' in partita
            if (p.active >= 0 || p.CountState(VsBotSlotState::InField) + p.CountState(VsBotSlotState::Reserve) > 0) return false;
        }
        return true;
    }

    // Altri giocatori veri ancora collegati alla partita?
    bool GameLayer::VsBotOtherHumansIn() const {
        if (!m_Net.active) return false;
        for (const auto& p : m_VsBotPlayers)
            if (p.human && !p.local && m_Net.remotes.find(p.owner) != m_Net.remotes.end()) return true;
        return false;
    }

    // ABBANDONA (pausa o schermata dell'unita' caduta)
    void GameLayer::VsBotAbandon() {
        if (!m_VsBotActive) return;
        if (m_VsBotResult != 0) { LeaveVsBotMatch(); return; }
        if (NetIsAuthority() && !VsBotOtherHumansIn()) { VsBotGoAway(); return; }   // la partita continua qui
        VsBotStorePending();   // la continua l'host: il risultato arriva dopo
        LeaveVsBotMatch();
    }

    // Ultimo giocatore vero: le mie unita' passano all'IA e la partita va avanti (a x10: restano solo bot)
    void GameLayer::VsBotGoAway() {
        const int me = VsBotMeIndex();
        if (me < 0) { LeaveVsBotMatch(); return; }
        auto& p = m_VsBotPlayers[me];
        auto& reg = m_Scene.GetRegistry();
        UpkeepEndLife();
        CollectMatchXp(0.0f, false);
        m_MatchPlayerDied = true;   // uscire conta come cadere (ricompensa ridotta)
        const auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity);
        const bool alive = hp && hp->currentHealth > 0.0f && !reg.all_of<CorpseComponent>(m_PlayerEntity);
        if (p.active >= 0 && alive) {   // l'unita' che guidavo resta dov'e', guidata dall'IA
            auto& s = p.squad[p.active];
            const auto& pt = reg.get<TransformComponent>(m_PlayerEntity);
            const glm::vec3 pos = pt.Position;
            const float yaw = pt.AimYaw, frac = hp->maxHealth > 0.0f ? hp->currentHealth / hp->maxHealth : 1.0f;
            const entt::entity e = SpawnBot(s.unit, p.team, pos, yaw, -1);
            if (e != entt::null) {
                if (auto* bh = reg.try_get<HealthComponent>(e)) bh->currentHealth = std::max(1.0f, bh->maxHealth * frac);
                if (auto* br = reg.try_get<BotBrainComponent>(e)) br->displayName = s.unit.customName + " (IA)";
                for (auto a : reg.view<AggregateComponent>()) {   // i suoi aggregati seguono il nuovo corpo
                    auto& ag = reg.get<AggregateComponent>(a);
                    if (ag.leader == m_PlayerEntity) ag.leader = e;
                }
                s.entity = e;
                m_PhysicsSystem.RefreshBodies(m_Scene);
            }
            else { s.state = VsBotSlotState::Reserve; p.active = -1; }
            // il mio corpo esce di scena: sotto la mappa, fuori combattimento
            if (auto* t = reg.try_get<TransformComponent>(m_PlayerEntity)) {
                t->Position.y -= 400.0f;
                m_PhysicsSystem.SetBodyPosition(m_Scene, m_PlayerEntity, t->Position);
            }
            if (auto* h = reg.try_get<HealthComponent>(m_PlayerEntity)) h->currentHealth = 0.0f;
        }
        p.human = false;     // da qui la squadra e' dell'IA (resta "local": il risultato e' mio)
        p.respawnTimer = 0.0f;
        m_VsBotAway = true;
        m_IsPaused = false;
        if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetInputMode(w, GLFW_CURSOR, GLFW_CURSOR_NORMAL);
        SUN_CORE_INFO("Vs Bot: sei uscito, la tua squadra continua guidata dall'IA");
    }

    // Host: un giocatore vero e' uscito (o non si sente piu'): la sua squadra la prende l'IA, il risultato glielo mando
    void GameLayer::VsBotDepartedToAi(VsBotPlayer& p) {
        auto& reg = m_Scene.GetRegistry();
        VsBotApplyRemoteAggregates(p);   // i suoi aggregati in campo restano, sciolti
        if (auto it = m_VsBotRemoteAggr.find(p.owner); it != m_VsBotRemoteAggr.end()) {
            for (const auto& [slot, h] : it->second.held) if (reg.valid(h.first)) reg.remove<AggregateComponent>(h.first);
            m_VsBotRemoteAggr.erase(it);
        }
        if (p.active >= 0 && p.active < static_cast<int>(p.squad.size())) {
            auto& s = p.squad[p.active];
            if (s.state == VsBotSlotState::InField && !reg.valid(s.entity)) s.state = VsBotSlotState::Reserve;   // la sua copia e' sparita: torna in riserva
        }
        p.active = -1;
        p.respawnTimer = 0.0f;
        p.human = false;
        p.departed = true;
        m_PartyToasts.push_back({ p.name + " e' uscito: la sua squadra continua con l'IA", 4.0f });
        SUN_CORE_INFO("Vs Bot: {0} e' uscito, la sua squadra passa all'IA", p.name);
    }

    // Esco mentre altri restano: metto da parte quello che serve per il conto, che si fa quando arriva il risultato
    void GameLayer::VsBotStorePending() {
        const int me = VsBotMeIndex();
        if (me < 0) return;
        UpkeepEndLife();
        FlushItemWear();
        CollectMatchXp(0.0f, false);
        VsBotPending pd;
        pd.active = true;
        pd.matchId = m_Net.matchId;
        pd.self = m_Party.SelfId();
        pd.team = m_VsBotPlayers[me].team == 1 ? 1 : 0;
        pd.since = glfwGetTime();
        pd.xp = m_MatchXp;
        pd.squad = m_VsBotPlayers[me].squad;
        pd.ammoCost = m_Upkeep.ammoCost; pd.shots = m_Upkeep.shots; pd.uses = m_Upkeep.uses;
        pd.pvp = VsBotIsPvp();
        m_VsBotPending = std::move(pd);
        m_Upkeep.applied = true;          // il conto lo fa il risultato
        m_BattleLootSettled = true;       // anche gli oggetti
        m_MatchXpApplied = true;          // e l'esperienza
        SUN_CORE_INFO("Vs Bot: uscito dalla partita {0}, il risultato arriva dall'host", m_VsBotPending.matchId);
    }

    // Arriva il risultato della partita lasciata (o scade l'attesa): esperienza, energia, mantenimento, oggetti
    void GameLayer::VsBotSettlePending(int winner, const std::vector<std::uint8_t>& states, bool timedOut) {
        auto& pd = m_VsBotPending;
        if (!pd.active || pd.settled) return;
        pd.settled = true;
        for (size_t k = 0; k < states.size() && k < pd.squad.size(); ++k)
            pd.squad[k].state = states[k] == 1 ? VsBotSlotState::InField : (states[k] == 2 ? VsBotSlotState::Fallen : VsBotSlotState::Reserve);
        if (timedOut) for (auto& s : pd.squad) if (s.state == VsBotSlotState::InField) s.state = VsBotSlotState::Fallen;
        const bool won = !timedOut && winner == pd.team;
        const bool lost = timedOut || (winner >= 0 && winner != pd.team);
        const double mult = (won ? 0.75 : 0.5) * (m_Profile.vip ? 1.25 : 1.0);   // sei uscito: come essere caduti
        pd.label = timedOut ? "Risultato non arrivato: conta come sconfitta" : won ? "Vittoria (eri uscito)" : (winner < 0 ? "Pareggio (eri uscito)" : "Sconfitta (eri uscito)");
        for (const auto& [unitId, lines] : pd.xp) {
            int64_t unitXp = 0;
            for (const auto& l : lines) unitXp += l.xp;
            const int64_t gain = static_cast<int64_t>(std::llround(static_cast<double>(unitXp) * mult));
            m_Profile.studyPoints[unitId] += gain;
            pd.study += gain;
        }
        pd.energy = pd.study / 2;
        m_Profile.energy += pd.energy;
        // mantenimento: riparazioni con gli stati finali, munizioni contate fino all'uscita
        for (const auto& s : pd.squad) {
            if (s.state == VsBotSlotState::Reserve) continue;
            const bool fell = s.state == VsBotSlotState::Fallen;
            const int64_t c = UnitServiceCost(s.unit, fell);
            if (c > 0) { pd.upkeep += c; pd.lines.push_back({ s.unit.customName, fell, c }); }
            if (fell) MarkSpecialFallen(s.rosterIdx);
        }
        pd.upkeep += pd.ammoCost;
        m_Profile.energy -= pd.upkeep;
        // oggetti (senza toccare il bottino della partita in corso, se ce n'e' una)
        const size_t before = m_BattleLoot.size();
        SettleSquadItems(pd.squad, lost, pd.pvp);
        pd.loot.assign(m_BattleLoot.begin() + static_cast<std::ptrdiff_t>(before), m_BattleLoot.end());
        m_BattleLoot.resize(before);
        pd.show = true;
        if (m_GameState == GameState::Gameplay) m_PartyToasts.push_back({ "Partita precedente: " + pd.label + " (dettagli nel garage)", 5.0f });
        SUN_CORE_INFO("Vs Bot: risultato della partita lasciata {0}: {1}, +{2} punti studio, +{3} energia, mantenimento {4}",
                      pd.matchId, pd.label, pd.study, pd.energy, pd.upkeep);
        SaveProfileIfChanged();
    }

    // Attesa del risultato: 20 minuti, o finche' resto nel gruppo
    void GameLayer::UpdateVsBotPending() {
        auto& pd = m_VsBotPending;
        if (!pd.active || pd.settled) return;
        if (glfwGetTime() - pd.since > 1200.0 || m_Party.GetState() != Net::PartyState::InParty) VsBotSettlePending(-1, {}, true);
    }

    // Schermata dell'uscita (ultimo giocatore vero): la partita va avanti senza di te
    void GameLayer::RenderVsBotAway() {
        ImGuiIO& io = ImGui::GetIO();
        ImGui::SetNextWindowPos(ImVec2(24.0f, io.DisplaySize.y * 0.5f), ImGuiCond_Always, ImVec2(0.0f, 0.5f));
        ImGui::SetNextWindowSize(ImVec2(440, 0));
        ImGui::Begin("SEI USCITO DALLA BATTAGLIA", nullptr, ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoCollapse);
        ImGui::TextWrapped("La tua squadra continua guidata dall'IA. Quando la battaglia finisce ricevi il risultato: esperienza ed energia (come se fossi caduto), mantenimento e oggetti.");
        ImGui::Spacing();
        if (VsBotOnlyBots()) ImGui::TextColored(Ui::Col::Gold, "Restano solo bot: velocita' x%d", kVsBotFastForward);
        int units[2] = { 0, 0 };
        for (const auto& p : m_VsBotPlayers) units[p.team == 1 ? 1 : 0] += p.CountState(VsBotSlotState::InField) + p.CountState(VsBotSlotState::Reserve);
        const int my = m_VsBotMyTeam;
        ImGui::Text("Unita' rimaste: la tua squadra %d, gli avversari %d", units[my], units[1 - my]);
        const int secs = std::max(0, static_cast<int>(m_VsBotTimeLimit - m_VsBotTime));
        ImGui::Text("Tempo rimasto: %d:%02d", secs / 60, secs % 60);
        ImGui::Spacing(); ImGui::Separator();
        if (Ui::Button("CHIUDI ORA (CONTA COME SCONFITTA)", ImVec2(-1.0f, 34.0f), Ui::Btn::Danger)) {
            SettleBattleItems(true);
            LeaveVsBotMatch();   // conto della squadra pagato, niente ricompensa
        }
        ImGui::End();
    }

    // Garage: il risultato della partita lasciata in corso
    void GameLayer::RenderVsBotPendingResult() {
        auto& pd = m_VsBotPending;
        if (!pd.show || m_GameState != GameState::MainMenu) return;
        ImGuiIO& io = ImGui::GetIO();
        ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f), ImGuiCond_Always, ImVec2(0.5f, 0.5f));
        ImGui::SetNextWindowSize(ImVec2(520, 0));
        ImGui::Begin("PARTITA PRECEDENTE", nullptr, ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoCollapse);
        ImGui::TextColored(pd.label.find("Vittoria") == 0 ? Ui::Col::Verdigris : Ui::Col::Ember, "%s", pd.label.c_str());
        ImGui::Spacing();
        ImGui::TextColored(ImVec4(0.36f, 0.80f, 0.74f, 1.0f), "Punti studio: +%lld", static_cast<long long>(pd.study));
        ImGui::TextColored(ImVec4(0.95f, 0.77f, 0.36f, 1.0f), "Energia: +%lld", static_cast<long long>(pd.energy));
        for (const auto& l : pd.lines) ImGui::Text("   %s %s: -%lld", l.fell ? "Riparazione" : "Revisione", l.name.c_str(), static_cast<long long>(l.cost));
        ImGui::Text("   Munizioni e dotazione (%d colpi, %d usi): -%lld", pd.shots, pd.uses, static_cast<long long>(pd.ammoCost));
        const int64_t net = pd.energy - pd.upkeep;
        ImGui::TextColored(net >= 0 ? Ui::Col::Verdigris : Ui::Col::Ember, "Energia netta: %s%lld", net >= 0 ? "+" : "", static_cast<long long>(net));
        for (const auto& l : pd.loot) {
            const std::string base = BlueprintManager::BaseId(l.ref);
            std::string name = base;
            if (const auto* w = BlueprintManager::Get().GetWeapon(base)) name = w->displayName; else if (const auto* a = BlueprintManager::Get().GetArmorPiece(base)) name = a->displayName;
            ImGui::TextColored(Ui::Col::Rust, "%s: %s", name.c_str(), l.kind == 3 ? "rotto, da riparare" : l.kind == 1 ? "perso" : "salvato dall'assicurazione");
        }
        if (m_Profile.energy < 0) ImGui::TextColored(Ui::Col::Ember, "In debito (%lld): solo la CODA I finche' non torna positiva.", static_cast<long long>(m_Profile.energy));
        ImGui::Spacing();
        if (Ui::Button("OK", ImVec2(-1.0f, 34.0f), Ui::Btn::Primary)) pd = VsBotPending();
        ImGui::End();
    }

}
