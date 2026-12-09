// Elenco delle uccisioni (kill feed): in alto a destra, chi ha ucciso chi e con cosa. Partite Vs Bot (anche in rete).
//
// Come si sa chi ha ucciso: ogni colpo che toglie salute lascia sul bersaglio un LastHitComponent (HitUtils.h:
// RecordLastHit, da EmitHitFeedback ed esplosioni). Qui, a ogni fotogramma, si notano le unita' che passano da vive a
// morte e si legge il loro ultimo colpo: vale per il giocatore, per i bot e per le copie in rete, qualunque sia la
// strada della morte. Senza ultimo colpo (es. caduta) la riga dice solo che l'unita' e' caduta.
#include "GameLayer.h"
#include "UiTheme.h"
#include "Engine/Core/Logger/Log.h"
#include <imgui.h>
#include <algorithm>
#include <cfloat>

namespace SunEngine {

    namespace {
        constexpr float kFeedLife = 7.0f;      // secondi a schermo
        constexpr size_t kFeedMax = 6;         // righe al massimo
    }

    std::string GameLayer::KillFeedName(entt::entity e, int* team) const {
        const auto& reg = m_Scene.GetRegistry();
        if (team) *team = -1;
        if (!reg.valid(e)) return "?";
        if (const auto* t = reg.try_get<TeamComponent>(e); t && team) *team = t->team;
        std::string who;
        if (e == m_PlayerEntity) {
            for (const auto& p : m_VsBotPlayers) if (p.local) { who = p.name; break; }
            if (who.empty()) who = "Tu";
            if (team) *team = m_VsBotMyTeam;
        }
        else if (const auto* b = reg.try_get<BotBrainComponent>(e); b && !b->displayName.empty()) who = b->displayName;
        else {
            for (const auto& p : m_VsBotPlayers)
                for (const auto& s : p.squad) if (s.entity == e) { who = p.name; if (team) *team = p.team; break; }
        }
        std::string unit;
        if (const auto* uid = reg.try_get<UnitBlueprintId>(e))
            if (const auto* bp = BlueprintManager::Get().GetUnit(uid->id)) unit = bp->displayName;
        if (who.empty()) return unit.empty() ? "?" : unit;
        if (unit.empty() || who.find('(') != std::string::npos) return who;   // i bot hanno gia' il soprannome fra parentesi
        return who + " (" + unit + ")";
    }

    void GameLayer::UpdateKillFeed(float dt) {
        for (auto& k : m_KillFeed) k.age += dt;
        m_KillFeed.erase(std::remove_if(m_KillFeed.begin(), m_KillFeed.end(), [](const KillFeedEntry& k) { return k.age > kFeedLife; }), m_KillFeed.end());
        if (!m_VsBotActive) { m_KillFeedDead.clear(); return; }
        auto& reg = m_Scene.GetRegistry();
        // via le unita' sparite o tornate in vita (rientro): potranno morire di nuovo
        for (auto it = m_KillFeedDead.begin(); it != m_KillFeedDead.end();) {
            const auto* h = reg.valid(*it) ? reg.try_get<HealthComponent>(*it) : nullptr;
            if (!h || h->currentHealth > 0.0f) it = m_KillFeedDead.erase(it); else ++it;
        }
        for (auto e : reg.view<HealthComponent, UnitBlueprintId>()) {
            if (reg.get<HealthComponent>(e).currentHealth > 0.0f || m_KillFeedDead.count(e)) continue;
            if (reg.all_of<GrugnComponent>(e) || reg.all_of<TrainingDummyComponent>(e)) continue;
            m_KillFeedDead.insert(e);
            KillFeedEntry k;
            k.victim = KillFeedName(e, &k.victimTeam);
            if (const auto* lh = reg.try_get<LastHitComponent>(e); lh && reg.valid(lh->by) && lh->by != e) {
                k.killer = KillFeedName(lh->by, &k.killerTeam);
                if (lh->weaponId == "@esplosione") k.weapon = "esplosione";
                else if (const auto* w = BlueprintManager::Get().GetWeapon(lh->weaponId)) k.weapon = w->displayName;
                k.melee = lh->melee;
                k.mine = lh->by == m_PlayerEntity;
            }
            k.minesDeath = e == m_PlayerEntity;
            SUN_CORE_INFO("[uccisione] {0} -> {1} ({2}{3})", k.killer.empty() ? "-" : k.killer, k.victim, k.weapon.empty() ? "?" : k.weapon, k.melee ? ", mischia" : "");
            m_KillFeed.push_back(std::move(k));
            if (m_KillFeed.size() > kFeedMax) m_KillFeed.erase(m_KillFeed.begin());
        }
    }

    void GameLayer::RenderKillFeed() {
        if (m_KillFeed.empty()) return;
        ImGuiIO& io = ImGui::GetIO();
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        ImFont* f = Ui::FontBody();
        const float fs = f->FontSize;
        const float right = io.DisplaySize.x - 18.0f;
        float y = 64.0f;
        auto teamCol = [&](int team, float a) {
            if (team < 0) return Ui::U32(Ui::Col::Bone, a);
            return team == m_VsBotMyTeam ? IM_COL32(110, 210, 255, static_cast<int>(255 * a)) : IM_COL32(255, 95, 80, static_cast<int>(255 * a));
        };
        for (const auto& k : m_KillFeed) {
            const float a = k.age > kFeedLife - 1.0f ? std::max(0.0f, kFeedLife - k.age) : 1.0f;
            // pezzi della riga, da sinistra: uccisore, [arma], vittima
            const bool solo = k.killer.empty();
            std::string mid = solo ? "  e' caduto  " : (k.weapon.empty() ? (k.melee ? "  [mischia]  " : "  >  ") : "  [" + k.weapon + "]  ");
            const float wK = solo ? 0.0f : f->CalcTextSizeA(fs, FLT_MAX, 0.0f, k.killer.c_str()).x;
            const float wM = f->CalcTextSizeA(fs, FLT_MAX, 0.0f, mid.c_str()).x;
            const float wV = f->CalcTextSizeA(fs, FLT_MAX, 0.0f, k.victim.c_str()).x;
            const float w = wK + wM + wV;
            float x = right - w;
            const bool hot = k.mine || k.minesDeath;   // mie uccisioni o mia morte: riquadro acceso
            dl->AddRectFilled(ImVec2(x - 10.0f, y - 3.0f), ImVec2(right + 8.0f, y + fs + 4.0f), IM_COL32(8, 8, 10, static_cast<int>((hot ? 200 : 150) * a)), 3.0f);
            if (hot) dl->AddRect(ImVec2(x - 10.0f, y - 3.0f), ImVec2(right + 8.0f, y + fs + 4.0f), Ui::U32(k.mine ? Ui::Col::Gold : Ui::Col::Ember, 0.85f * a), 3.0f, 0, 1.5f);
            if (solo) {
                dl->AddText(f, fs, ImVec2(x, y), teamCol(k.victimTeam, a), k.victim.c_str()); x += wV;
                dl->AddText(f, fs, ImVec2(x, y), Ui::U32(Ui::Col::Ash, a), mid.c_str());
            }
            else {
                dl->AddText(f, fs, ImVec2(x, y), teamCol(k.killerTeam, a), k.killer.c_str()); x += wK;
                dl->AddText(f, fs, ImVec2(x, y), Ui::U32(Ui::Col::Ash, a), mid.c_str()); x += wM;
                dl->AddText(f, fs, ImVec2(x, y), teamCol(k.victimTeam, a), k.victim.c_str());
            }
            y += fs + 10.0f;
        }
    }
}
