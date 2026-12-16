// =============================================================================================================
// Mantenimento della squadra (Vs Bot): il costo di ogni partita, come le riparazioni e le munizioni di World of Tanks
// ---------------------------------------------------------------------------------------------------------
// L'energia guadagnata in partita dipende da quello che fai (e chi abbatti vale tanto quanto costa); il conto del
// mantenimento dipende da cosa porti. A fine partita (o se abbandoni) si paga:
//   - Riparazioni: ogni unita' scesa in campo. Chi e' caduto paga tutto, chi e' sopravvissuto un quarto, chi e'
//     rimasto in riserva niente. Il prezzo cresce piu' che in proporzione ai punti (punti x (25 + punti/2)): le
//     unita' d'orda costano poco, l'elite costa tanto. I personaggi speciali (premium) pagano la meta'.
//   - Munizioni e dotazione: ogni colpo sparato e ogni uso di dotazione (granate, mine, casse...) delle unita' che hai
//     guidato tu. Le armi vive dello Sciame ricrescono da sole e non costano.
// Il risultato: con le squadre economiche della CODA I si guadagna sempre; nella CODA III una sconfitta con tutta la
// squadra a terra costa piu' di quanto rende. Se l'energia va sotto zero sei in debito: finche' non torna positiva si
// entra solo nella CODA I (si torna indietro a farmare). Storie, incursione e sopravvivenza non hanno mantenimento.
// =============================================================================================================
#include "GameLayer.h"
#include "UiTheme.h"
#include "Engine/Core/Logger/Log.h"
#include <imgui.h>
#include <algorithm>
#include <cstdio>

namespace SunEngine {

    namespace {
        constexpr int64_t kUpkeepRepairBase = 25;     // riparazione = punti x (25 + punti/2)
        constexpr int64_t kUpkeepPerShotPoint = 2;    // colpo = punti dell'arma x 2
        constexpr int64_t kUpkeepPerUsePoint = 150;   // uso di dotazione = punti dell'oggetto x 150
        int64_t ShotCost(const std::string& weaponRef) {
            const auto* bp = BlueprintManager::Get().GetWeapon(BlueprintManager::BaseId(weaponRef));
            if (!bp || bp->is_melee || bp->living_ammo_per_sec > 0.0f) return 0;   // armi vive: ricrescono
            return static_cast<int64_t>(std::max(1, bp->point_cost)) * kUpkeepPerShotPoint;
        }
        int64_t UseCost(const std::string& eqRef) {
            const auto* bp = BlueprintManager::Get().GetWeapon(BlueprintManager::BaseId(eqRef));
            if (!bp) return 0;
            return static_cast<int64_t>(std::max(1, bp->point_cost)) * kUpkeepPerUsePoint;
        }
    }

    int64_t GameLayer::UnitServiceCost(const TrainedUnit& u, bool fell) const {
        const auto* bp = BlueprintManager::Get().GetUnit(u.blueprintId);
        if (!bp || bp->debug_unit) return 0;   // la Sfera non costa nulla
        const int64_t p = std::max(0, u.CalculateBattlePoints());
        int64_t cost = p * (kUpkeepRepairBase + p / 2);
        if (!fell) cost /= 4;                          // sopravvissuto: solo l'usura
        if (SpecialTierOf(u) > 0) cost /= 2;           // personaggi speciali (premium): meta'
        return cost;
    }

    int64_t GameLayer::SquadServiceMax() const {
        int64_t sum = 0;
        for (int idx : m_SelectedSquadIndices)
            if (idx >= 0 && idx < static_cast<int>(m_PlayerRoster.size())) sum += UnitServiceCost(m_PlayerRoster[idx], true);
        return sum;
    }

    void GameLayer::UpkeepReset() {
        m_Upkeep = UpkeepState();
    }

    // L'unita' che guido entra in campo: da qui si contano i colpi e gli usi
    void GameLayer::UpkeepBeginLife(const TrainedUnit& u) {
        if (m_Upkeep.applied) return;   // (all'avvio il Vs Bot non e' ancora segnato attivo)
        UpkeepEndLife();
        auto& L = m_Upkeep.life;
        L = UpkeepLife();
        L.open = true;
        L.weapons[0] = u.primaryWeaponId; L.weapons[1] = u.secondaryWeaponId;
        for (int i = 0; i < 3; ++i) L.equip[i] = u.equipmentSlots[i];
    }

    // Ogni fotogramma in partita: quanto e' sceso (caricatore + riserva di ogni arma, usi della dotazione). Le
    // risalite (casse di munizioni, rifornimenti) non tolgono nulla dal conto.
    void GameLayer::UpkeepTick() {
        auto& L = m_Upkeep.life;
        if (!m_VsBotActive || !L.open || m_Upkeep.applied) return;
        auto& reg = m_Scene.GetRegistry();
        const auto* a = reg.try_get<AmmoComponent>(m_PlayerEntity);
        if (!a || a->infinite) return;
        const auto* ws = reg.try_get<WeaponStateComponent>(m_PlayerEntity);
        for (int i = 0; i < 2; ++i) {
            const int total = (i == a->activeIndex && ws ? ws->currentAmmo : a->magazine[i]) + a->reserve[i];
            if (L.seen && total < L.ammo[i]) L.shots[i] += L.ammo[i] - total;
            L.ammo[i] = total;
        }
        for (int i = 0; i < 3; ++i) {
            if (L.seen && a->equipmentUses[i] < L.uses[i]) L.used[i] += L.uses[i] - a->equipmentUses[i];
            L.uses[i] = a->equipmentUses[i];
        }
        // il primo fotogramma con le munizioni caricate fa da partenza (all'ingresso la dotazione arriva un attimo dopo)
        if (!L.seen && (L.ammo[0] + L.ammo[1] > 0 || L.uses[0] + L.uses[1] + L.uses[2] > 0 || ++L.waitFrames > 30)) L.seen = true;
    }

    void GameLayer::UpkeepEndLife() {
        auto& L = m_Upkeep.life;
        if (!L.open) return;
        UpkeepTick();
        for (int i = 0; i < 2; ++i) {
            m_Upkeep.shots += L.shots[i];
            m_Upkeep.ammoCost += ShotCost(L.weapons[i]) * L.shots[i];
        }
        for (int i = 0; i < 3; ++i) {
            m_Upkeep.uses += L.used[i];
            m_Upkeep.ammoCost += UseCost(L.equip[i]) * L.used[i];
        }
        L = UpkeepLife();
    }

    // Fine partita o abbandono: il conto della squadra, una volta sola
    void GameLayer::ApplyVsBotUpkeep() {
        if (!m_VsBotActive || m_Upkeep.applied) return;
        UpkeepEndLife();
        m_Upkeep.applied = true;
        const int me = VsBotMeIndex();
        if (me < 0) return;
        UpkeepSettleSquad(m_VsBotPlayers[me].squad);
    }

    // Il conto: riparazioni della squadra (stati finali) piu' munizioni e dotazione gia' contate in m_Upkeep
    void GameLayer::UpkeepSettleSquad(const std::vector<VsBotSlot>& squad) {
        for (const auto& s : squad) {
            if (s.state == VsBotSlotState::Reserve) continue;   // mai scesa in campo
            const bool fell = s.state == VsBotSlotState::Fallen;
            const int64_t c = UnitServiceCost(s.unit, fell);
            if (c <= 0) continue;
            m_Upkeep.repairCost += c;
            m_Upkeep.lines.push_back({ s.unit.customName, fell, c });
        }
        const int64_t total = m_Upkeep.repairCost + m_Upkeep.ammoCost;
        m_Upkeep.before = m_Profile.energy;
        m_Profile.energy -= total;   // puo' andare sotto zero: debito, si torna alla CODA I
        SUN_CORE_INFO("Mantenimento della squadra: riparazioni {0}, munizioni e dotazione {1} ({2} colpi, {3} usi), energia {4} -> {5}",
                      m_Upkeep.repairCost, m_Upkeep.ammoCost, m_Upkeep.shots, m_Upkeep.uses, m_Upkeep.before, m_Profile.energy);
        SaveProfileIfChanged();
    }

    // Riepilogo di fine partita: guadagno, conto del mantenimento, netto
    void GameLayer::RenderUpkeepRecap() {
        if (!m_Upkeep.applied) return;
        const int64_t total = m_Upkeep.repairCost + m_Upkeep.ammoCost;
        ImGui::Spacing();
        Ui::Heading("MANTENIMENTO DELLA SQUADRA");
        if (ImGui::BeginTable("##upkeep", 2, ImGuiTableFlags_SizingStretchProp)) {
            ImGui::TableSetupColumn("voce", ImGuiTableColumnFlags_WidthStretch, 3.0f);
            ImGui::TableSetupColumn("costo", ImGuiTableColumnFlags_WidthStretch, 1.2f);
            for (const auto& l : m_Upkeep.lines) {
                ImGui::TableNextRow();
                ImGui::TableSetColumnIndex(0); ImGui::Text("%s  %s", l.fell ? "Riparazione:" : "Revisione:", l.name.c_str());
                if (!l.fell && ImGui::IsItemHovered()) ImGui::SetTooltip("Sopravvissuto: paga un quarto della riparazione");
                ImGui::TableSetColumnIndex(1); ImGui::TextColored(Ui::Col::Ember, "-%lld", static_cast<long long>(l.cost));
            }
            ImGui::TableNextRow();
            ImGui::TableSetColumnIndex(0); ImGui::Text("Munizioni e dotazione  (%d colpi, %d usi)", m_Upkeep.shots, m_Upkeep.uses);
            ImGui::TableSetColumnIndex(1); ImGui::TextColored(Ui::Col::Ember, "-%lld", static_cast<long long>(m_Upkeep.ammoCost));
            ImGui::EndTable();
        }
        const int64_t net = m_MatchEnergy - total;
        ImGui::TextColored(net >= 0 ? ImVec4(0.50f, 0.74f, 0.44f, 1.0f) : ImVec4(0.90f, 0.30f, 0.17f, 1.0f),
                           "Energia netta della partita: %s%lld", net >= 0 ? "+" : "", static_cast<long long>(net));
        if (m_Profile.energy < 0)
            ImGui::TextColored(ImVec4(0.90f, 0.30f, 0.17f, 1.0f), "In debito (%lld): finche' l'energia non torna positiva puoi entrare solo nella CODA I.",
                               static_cast<long long>(m_Profile.energy));
    }

}
