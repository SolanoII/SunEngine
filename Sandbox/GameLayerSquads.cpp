// Squadre salvate: composizioni pronte da richiamare con un clic nello schieramento.
//
// Ogni squadra salvata e' un nome e l'elenco ordinato delle sue unita' (per uid, non per posto nel garage: i posti
// cambiano quando si congeda qualcuno). Le unita' non vengono copiate ne' bloccate: la stessa unita' puo' stare in
// tutte le squadre che si vuole. Richiamando una squadra si rifanno gli stessi controlli di quando si aggiunge
// un'unita' a mano (ricostruzione, massimo per tipo, tetto dei punti): chi non entra resta fuori e lo si dice.
#include "GameLayer.h"
#include <algorithm>
#include <cstdio>

namespace SunEngine {

    namespace {
        constexpr int kMaxPresets = 16;

        std::vector<uint64_t> PresetUids(const nlohmann::json& p) {
            std::vector<uint64_t> out;
            if (p.contains("units") && p["units"].is_array())
                for (const auto& v : p["units"]) if (v.is_number_unsigned() || v.is_number_integer()) out.push_back(v.get<uint64_t>());
            return out;
        }
        std::string PresetName(const nlohmann::json& p, int i) {
            std::string n = p.value("name", std::string());
            return n.empty() ? "Squadra " + std::to_string(i + 1) : n;
        }
    }

    void GameLayer::EnsureUnitUids() {
        if (m_Story.active || m_Inc.active) return;   // roster di prestito: gli uid veri sono nel garage messo da parte
        uint64_t next = 1;
        for (const auto& u : m_PlayerRoster) next = std::max(next, u.uid + 1);
        for (auto& u : m_PlayerRoster) if (u.uid == 0) u.uid = next++;
        // due unita' con lo stesso uid (profilo modificato a mano): la seconda ne prende uno nuovo
        for (size_t i = 0; i < m_PlayerRoster.size(); ++i)
            for (size_t j = 0; j < i; ++j)
                if (m_PlayerRoster[i].uid == m_PlayerRoster[j].uid) { m_PlayerRoster[i].uid = next++; break; }
    }

    int GameLayer::RosterIndexOfUid(uint64_t uid) const {
        if (uid == 0) return -1;
        for (int i = 0; i < static_cast<int>(m_PlayerRoster.size()); ++i) if (m_PlayerRoster[i].uid == uid) return i;
        return -1;
    }

    std::vector<uint64_t> GameLayer::CurrentSquadUids() const {
        std::vector<uint64_t> out;
        for (int idx : m_SelectedSquadIndices)
            if (idx >= 0 && idx < static_cast<int>(m_PlayerRoster.size())) out.push_back(m_PlayerRoster[idx].uid);
        return out;
    }

    bool GameLayer::PresetMatchesCurrent(int preset) const {
        if (preset < 0 || preset >= static_cast<int>(m_Profile.squadPresets.size())) return false;
        std::vector<uint64_t> saved;
        for (uint64_t u : PresetUids(m_Profile.squadPresets[preset])) if (RosterIndexOfUid(u) >= 0) saved.push_back(u);
        return saved == CurrentSquadUids();
    }

    void GameLayer::SaveSquadPreset(int preset) {
        EnsureUnitUids();
        auto& list = m_Profile.squadPresets;
        if (!list.is_array()) list = nlohmann::json::array();
        nlohmann::json units = nlohmann::json::array();
        for (uint64_t u : CurrentSquadUids()) units.push_back(u);
        if (preset >= 0 && preset < static_cast<int>(list.size())) {
            list[preset]["units"] = units;
            m_Profile.activeSquadPreset = preset;
            m_DeployMessage.clear();
            return;
        }
        if (static_cast<int>(list.size()) >= kMaxPresets) { m_DeployMessage = "Puoi salvare al massimo " + std::to_string(kMaxPresets) + " squadre."; return; }
        // nome libero: "Squadra N" col primo numero non usato
        std::string name;
        for (int n = 1; n < 100; ++n) {
            name = "Squadra " + std::to_string(n);
            bool used = false;
            for (const auto& p : list) if (p.value("name", std::string()) == name) { used = true; break; }
            if (!used) break;
        }
        list.push_back({ {"name", name}, {"units", units} });
        m_Profile.activeSquadPreset = static_cast<int>(list.size()) - 1;
        m_DeployMessage.clear();
        // appena salvata: si propone subito di darle un nome
        m_RenamePreset = m_Profile.activeSquadPreset; m_RenameFocus = true;
        std::snprintf(m_RenameBuf, sizeof(m_RenameBuf), "%s", name.c_str());
    }

    void GameLayer::LoadSquadPreset(int preset) {
        if (preset < 0 || preset >= static_cast<int>(m_Profile.squadPresets.size())) return;
        std::vector<int> squad;
        std::unordered_map<std::string, int> perType;
        int points = 0, missing = 0, rebuilding = 0, overCap = 0, overPoints = 0;
        for (uint64_t uid : PresetUids(m_Profile.squadPresets[preset])) {
            const int idx = RosterIndexOfUid(uid);
            if (idx < 0) { ++missing; continue; }
            if (std::find(squad.begin(), squad.end(), idx) != squad.end()) continue;
            const TrainedUnit& u = m_PlayerRoster[idx];
            if (RebuildSecondsLeft(u) > 0) { ++rebuilding; continue; }
            const auto* bp = BlueprintManager::Get().GetUnit(u.blueprintId);
            if (perType[u.blueprintId] >= (bp ? bp->max_per_squad : 5)) { ++overCap; continue; }
            const int cost = u.CalculateBattlePoints();
            if (points + cost > MAX_SQUAD_POINTS) { ++overPoints; continue; }
            ++perType[u.blueprintId]; points += cost; squad.push_back(idx);
        }
        const std::string name = PresetName(m_Profile.squadPresets[preset], preset);
        if (squad.empty()) {
            m_DeployMessage = "\"" + name + "\": nessuna delle sue unita' puo' entrare adesso (congedate o in ricostruzione).";
            return;
        }
        m_SelectedSquadIndices = std::move(squad);
        m_Profile.activeSquadPreset = preset;
        m_DeletePreset = -1;
        std::string why;
        auto add = [&](int n, const char* what) { if (n > 0) { if (!why.empty()) why += ", "; why += std::to_string(n) + " " + what; } };
        add(rebuilding, "in ricostruzione");
        add(missing, missing == 1 ? "congedata" : "congedate");
        add(overCap, "oltre il massimo per tipo");
        add(overPoints, "oltre il tetto dei punti");
        m_DeployMessage = why.empty() ? std::string() : "\"" + name + "\" caricata, ma restano fuori: " + why + ".";
        ApplyUnitVisuals(m_PlayerRoster[m_SelectedSquadIndices[0]]);
    }

    void GameLayer::ForgetUnitInPresets(uint64_t uid) {
        if (uid == 0 || !m_Profile.squadPresets.is_array()) return;
        for (auto& p : m_Profile.squadPresets) {
            nlohmann::json units = nlohmann::json::array();
            for (uint64_t u : PresetUids(p)) if (u != uid) units.push_back(u);
            p["units"] = units;
        }
    }

    // Colonna di sinistra dello schieramento: l'elenco delle squadre salvate e cosa farne.
    void GameLayer::RenderSquadPresets(float x, float y, float w, float h) {
        EnsureUnitUids();
        auto& list = m_Profile.squadPresets;
        if (!list.is_array()) list = nlohmann::json::array();
        int& active = m_Profile.activeSquadPreset;
        if (active >= static_cast<int>(list.size())) active = -1;
        const bool modified = active >= 0 && !PresetMatchesCurrent(active);

        ImDrawList* dl = ImGui::GetWindowDrawList();
        Ui::ChamferRect(dl, ImVec2(x, y), ImVec2(x + w, y + h), 14.0f, IM_COL32(14, 13, 15, 230), Ui::U32(Ui::Col::Brass, 0.7f), 1.0f);
        const float pad = 14.0f, iw = w - pad * 2.0f;
        const float btnH = 42.0f, gap = 8.0f;
        const float actionsH = btnH + (active >= 0 ? (btnH + gap) * 2.0f : 0.0f) + pad;

        ImGui::SetCursorScreenPos(ImVec2(x + pad, y + 12.0f));
        ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
        ImGui::BeginChild("##squadpresets", ImVec2(iw + 6.0f, std::max(60.0f, y + h - actionsH - (y + 12.0f) - 6.0f)), false);
        ImGui::PushTextWrapPos(iw);
        Ui::Heading("SQUADRE SALVATE");
        ImGui::TextColored(Ui::Col::Ash, "Clicca per usarla. La stessa unita' puo' stare in piu' squadre.");
        ImGui::PopTextWrapPos();
        ImGui::Dummy(ImVec2(1.0f, 4.0f));
        if (list.empty()) {
            ImGui::PushTextWrapPos(iw);
            ImGui::TextColored(Ui::Col::Steel, "Nessuna squadra salvata. Componi la squadra qui accanto e premi SALVA COME NUOVA.");
            ImGui::PopTextWrapPos();
        }
        int load = -1;
        for (int i = 0; i < static_cast<int>(list.size()); ++i) {
            ImGui::PushID(i);
            const std::string name = PresetName(list[i], i);
            if (m_RenamePreset == i) {
                ImGui::SetNextItemWidth(iw);
                if (m_RenameFocus) { ImGui::SetKeyboardFocusHere(); m_RenameFocus = false; }
                const bool enter = ImGui::InputText("##rename", m_RenameBuf, sizeof(m_RenameBuf), ImGuiInputTextFlags_EnterReturnsTrue | ImGuiInputTextFlags_AutoSelectAll);
                const float bw = (iw - gap) * 0.5f;
                const bool ok = Ui::Button("OK", ImVec2(bw, 34.0f), Ui::Btn::Normal);
                ImGui::SameLine(0.0f, gap);
                const bool cancel = Ui::Button("ANNULLA", ImVec2(bw, 34.0f), Ui::Btn::Ghost);
                if (enter || ok) {
                    std::string n = m_RenameBuf;
                    while (!n.empty() && n.back() == ' ') n.pop_back();
                    if (!n.empty()) list[i]["name"] = n;
                    m_RenamePreset = -1;
                }
                else if (cancel || ImGui::IsKeyPressed(ImGuiKey_Escape)) m_RenamePreset = -1;
            }
            else {
                int n = 0, pts = 0, gone = 0;
                std::string who;
                for (uint64_t u : PresetUids(list[i])) {
                    const int idx = RosterIndexOfUid(u);
                    if (idx < 0) { ++gone; continue; }
                    ++n; pts += m_PlayerRoster[idx].CalculateBattlePoints();
                    who += (who.empty() ? "" : "\n") + std::to_string(n) + ".  " + m_PlayerRoster[idx].customName;
                }
                char sub[96];
                const bool sel = active == i;
                std::snprintf(sub, sizeof(sub), "%d unita'  -  %d punti%s", n, pts, sel && modified ? "  -  MODIFICATA" : (gone ? "  -  ne manca qualcuna" : ""));
                if (Ui::ListItem("##preset", name.c_str(), sub, sel, ImVec2(iw, 0.0f))) load = i;
                if (!who.empty()) Ui::Tip(who.c_str());
            }
            ImGui::Dummy(ImVec2(1.0f, 2.0f));
            ImGui::PopID();
        }
        ImGui::EndChild();
        ImGui::PopStyleColor();
        if (load >= 0) { m_RenamePreset = -1; LoadSquadPreset(load); }

        // azioni, in fondo alla colonna
        float by = y + h - actionsH;
        ImGui::SetCursorScreenPos(ImVec2(x + pad, by));
        const bool canSave = !m_SelectedSquadIndices.empty() && static_cast<int>(list.size()) < kMaxPresets;
        if (Ui::Button("+  SALVA COME NUOVA", ImVec2(iw, btnH), Ui::Btn::Normal, canSave)) { m_DeletePreset = -1; SaveSquadPreset(-1); }
        Ui::Tip("Salva la squadra composta adesso, nell'ordine d'ingresso attuale, come una nuova squadra.");
        if (active >= 0) {
            by += btnH + gap;
            ImGui::SetCursorScreenPos(ImVec2(x + pad, by));
            char lbl[96]; std::snprintf(lbl, sizeof(lbl), modified ? "SALVA MODIFICHE" : "NESSUNA MODIFICA");
            if (Ui::Button(lbl, ImVec2(iw, btnH), Ui::Btn::Normal, modified && !m_SelectedSquadIndices.empty())) { m_DeletePreset = -1; SaveSquadPreset(active); }
            Ui::Tip("Sovrascrive la squadra salvata scelta con quella composta adesso.");
            by += btnH + gap;
            ImGui::SetCursorScreenPos(ImVec2(x + pad, by));
            const float bw = (iw - gap) * 0.5f;
            if (Ui::Button("RINOMINA", ImVec2(bw, btnH), Ui::Btn::Ghost)) {
                m_DeletePreset = -1; m_RenamePreset = active; m_RenameFocus = true;
                std::snprintf(m_RenameBuf, sizeof(m_RenameBuf), "%s", PresetName(list[active], active).c_str());
            }
            ImGui::SameLine(0.0f, gap);
            const bool confirm = m_DeletePreset == active;
            if (Ui::Button(confirm ? "CONFERMI?" : "ELIMINA", ImVec2(bw, btnH), Ui::Btn::Danger)) {
                if (!confirm) m_DeletePreset = active;
                else {
                    list.erase(list.begin() + active);
                    m_DeletePreset = -1; m_RenamePreset = -1; active = -1;
                }
            }
            Ui::Tip(confirm ? "Clicca di nuovo per eliminarla. Le unita' restano nel garage." : "Elimina solo la squadra salvata: le unita' restano nel garage.");
        }
    }

    // Ordine d'ingresso nel riepilogo: la prima entra per prima, le altre sono i rientri. Frecce per spostarle.
    void GameLayer::RenderSquadOrder(float w) {
        int moveFrom = -1, moveTo = -1;
        const int n = static_cast<int>(m_SelectedSquadIndices.size());
        ImFont* f = Ui::FontBody();
        const float bs = ImGui::GetFrameHeight();
        for (int k = 0; k < n; ++k) {
            const int idx = m_SelectedSquadIndices[k];
            if (idx < 0 || idx >= static_cast<int>(m_PlayerRoster.size())) continue;
            ImGui::PushID(k);
            const ImVec2 p = ImGui::GetCursorScreenPos();
            const std::string lead = SquadAggregateLeaderName(idx);
            char line[128];
            if (lead.empty()) std::snprintf(line, sizeof(line), "%d.  %s", k + 1, m_PlayerRoster[idx].customName.c_str());
            else std::snprintf(line, sizeof(line), "%d.  %s  (con %s)", k + 1, m_PlayerRoster[idx].customName.c_str(), lead.c_str());
            ImDrawList* dl = ImGui::GetWindowDrawList();
            dl->PushClipRect(p, ImVec2(p.x + w - bs * 2.0f - 12.0f, p.y + bs), true);
            dl->AddText(f, f->FontSize, ImVec2(p.x, p.y + 4.0f), Ui::U32(k == 0 ? Ui::Col::Gold : Ui::Col::Bone), line);
            dl->PopClipRect();
            ImGui::SetCursorScreenPos(ImVec2(p.x + w - bs * 2.0f - 4.0f, p.y));
            ImGui::BeginDisabled(k == 0);
            if (ImGui::ArrowButton("##up", ImGuiDir_Up)) { moveFrom = k; moveTo = k - 1; }
            ImGui::EndDisabled();
            Ui::Tip("Entra prima");
            ImGui::SameLine(0.0f, 4.0f);
            ImGui::BeginDisabled(k == n - 1);
            if (ImGui::ArrowButton("##down", ImGuiDir_Down)) { moveFrom = k; moveTo = k + 1; }
            ImGui::EndDisabled();
            Ui::Tip("Entra dopo");
            ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + bs + 3.0f));
            ImGui::Dummy(ImVec2(1.0f, 0.0f));
            ImGui::PopID();
        }
        if (moveFrom >= 0 && moveTo >= 0 && moveTo < n) {
            std::swap(m_SelectedSquadIndices[moveFrom], m_SelectedSquadIndices[moveTo]);
            ApplyUnitVisuals(m_PlayerRoster[m_SelectedSquadIndices[0]]);
        }
    }

}
