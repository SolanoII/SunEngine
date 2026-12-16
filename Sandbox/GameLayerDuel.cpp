// Banco dei duelli (bilanciamento): ogni unita' contro ogni altra, 1 contro 1, N volte, solo bot, senza grafica.
//
//   SUN_DUEL=<file.jsonl>   accende il banco e scrive una riga JSON per duello (a, b, vincitore, tempo, salute rimasta...)
//   SUN_DUEL_REPS=10        duelli per coppia (meta' con le parti scambiate)
//   SUN_DUEL_SLICE=k/n      questa istanza fa solo le coppie k, k+n, k+2n... (piu' istanze in parallelo)
//   SUN_DUEL_TIMEOUT=60     secondi di gioco prima di dichiarare il pari
//   SUN_DUEL_STEPS=6        aggiornamenti di simulazione (1/60 s) per fotogramma
//   SUN_DUEL_ONLY=a,b,...   solo queste unita'
//
// Arena: Maps/duel_arena.json (Tools/MapForge/arenas.py). I due bot partono a 24 m, ognuno con la dotazione di base
// della sua unita'. Il giocatore resta in un angolo, senza squadra (i bot non lo vedono) e con la salute piena.
// Il rapporto lo fa Tools/Balance/report.py.
#include "GameLayer.h"
#include "Engine/Core/Logger/Log.h"
#include <GLFW/glfw3.h>
#include <algorithm>
#include <cstdio>
#include <cmath>
#include <cstdlib>
#include <sstream>

namespace SunEngine {

    bool GameLayer::DuelBenchActive() const { return m_Duel.active; }

    void GameLayer::DuelClearField() {
        auto& reg = m_Scene.GetRegistry();
        std::vector<entt::entity> gone;
        for (auto e : reg.view<BotBrainComponent>()) {
            const auto& b = reg.get<BotBrainComponent>(e);
            if (b.weaponEntity != entt::null && reg.valid(b.weaponEntity)) gone.push_back(b.weaponEntity);
            gone.push_back(e);
        }
        for (auto e : reg.view<CorpseComponent>()) if (e != m_PlayerEntity) gone.push_back(e);
        std::sort(gone.begin(), gone.end()); gone.erase(std::unique(gone.begin(), gone.end()), gone.end());
        for (auto e : gone) {
            if (!reg.valid(e)) continue;
            m_PhysicsSystem.DestroyJoltBody(m_Scene, e);
            m_VsBotUnits.erase(e);
            m_Scene.DestroyEntity(e);
        }
    }

    void GameLayer::UpdateDuelBench(float dt) {
        auto& D = m_Duel;
        if (D.stage == 0) {
            const char* out = std::getenv("SUN_DUEL");
            if (!out || !*out) { D.stage = -1; return; }
            if (m_GameState != GameState::MainMenu || ++D.frames < 30) return;
            D.out = out;
            D.reps = std::max(1, std::getenv("SUN_DUEL_REPS") ? std::atoi(std::getenv("SUN_DUEL_REPS")) : 10);
            D.timeout = std::getenv("SUN_DUEL_TIMEOUT") ? static_cast<float>(std::atof(std::getenv("SUN_DUEL_TIMEOUT"))) : 60.0f;
            D.steps = std::clamp(std::getenv("SUN_DUEL_STEPS") ? std::atoi(std::getenv("SUN_DUEL_STEPS")) : 6, 1, 30);
            int sk = 0, sn = 1;
            if (const char* sl = std::getenv("SUN_DUEL_SLICE")) std::sscanf(sl, "%d/%d", &sk, &sn);
            std::vector<std::string> units;
            if (const char* only = std::getenv("SUN_DUEL_ONLY")) {
                std::stringstream ss(only); std::string id;
                while (std::getline(ss, id, ',')) if (BlueprintManager::Get().GetUnit(id)) units.push_back(id);
            }
            else for (const auto& [id, bp] : BlueprintManager::Get().GetUnits()) if (!bp.debug_unit) units.push_back(id);   // la Sfera non duella
            std::sort(units.begin(), units.end());
            int k = 0;
            for (size_t i = 0; i < units.size(); ++i)
                for (size_t j = i + 1; j < units.size(); ++j, ++k)
                    if (sn <= 1 || k % sn == sk) D.pairs.push_back({ units[i], units[j] });
            SUN_CORE_INFO("[duelli] {0} unita', {1} coppie in questa istanza, {2} duelli per coppia", units.size(), D.pairs.size(), D.reps);
            // partita "libera" nell'arena, con un'unita' qualsiasi per il giocatore (resta fuori dai duelli)
            TrainedUnit me{ "Arbitro", units.empty() ? "kingship_recruit" : units[0], glm::vec4(0.5f) };
            me.ApplyDefaultLoadout();
            m_PlayerRoster.push_back(me);
            m_SelectedSquadIndices = { static_cast<int>(m_PlayerRoster.size()) - 1 };
            m_SelectedVaultIndex = m_SelectedSquadIndices[0];
            m_SelectedMapId = std::getenv("SUN_DUEL_MAP") ? std::getenv("SUN_DUEL_MAP") : "duel_arena";   // SUN_DUEL_MAP: duelli su un'altra mappa
            m_SelectedEventIndex = 1;
            StartDeployment(0);
            D.active = true; D.stage = 1; D.pair = 0; D.rep = 0; D.fighting = false;
            return;
        }
        if (D.stage != 1) return;
        auto& reg = m_Scene.GetRegistry();
        // il giocatore: nell'angolo, senza squadra, intoccabile
        if (reg.valid(m_PlayerEntity)) {
            if (reg.all_of<TeamComponent>(m_PlayerEntity)) reg.remove<TeamComponent>(m_PlayerEntity);
            if (auto* h = reg.try_get<HealthComponent>(m_PlayerEntity)) h->currentHealth = h->maxHealth;
        }
        if (!D.fighting) {
            if (D.pair >= D.pairs.size()) {
                SUN_CORE_INFO("[duelli] finito: {0} coppie", D.pairs.size());
                D.stage = 2;
                if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1);
                return;
            }
            DuelClearField();
            const auto& [ua, ub] = D.pairs[D.pair];
            const bool swap = D.rep % 2 == 1;   // meta' dei duelli con le parti scambiate
            glm::vec3 north(-5.0f, 0.0f, 12.0f), south(5.0f, 0.0f, -12.0f);   // sfalsati: il pilastro non sta sulla linea
            if (m_SelectedMapId != "duel_arena" && !m_CurrentMapData.playerSpawnPoints.empty() && !m_CurrentMapData.enemySpawnPoints.empty()) {
                north = m_CurrentMapData.playerSpawnPoints[0]; south = m_CurrentMapData.enemySpawnPoints[0];   // basi della mappa
            }
            TrainedUnit a{ "A", ua, glm::vec4(0.55f, 0.5f, 0.45f, 1.0f) }, b{ "B", ub, glm::vec4(0.55f, 0.5f, 0.45f, 1.0f) };
            a.ApplyDefaultLoadout(); b.ApplyDefaultLoadout();
            D.a = SpawnBot(a, 0, swap ? south : north, swap ? 0.0f : 180.0f, -1);
            D.b = SpawnBot(b, 1, swap ? north : south, swap ? 180.0f : 0.0f, -1);
            m_BotAI.SetTeamBases(swap ? south : north, swap ? north : south);
            D.t = 0.0f; D.fighting = true; D.firstHit = -1.0f;
            D.hpA0 = reg.valid(D.a) ? reg.get<HealthComponent>(D.a).maxHealth : 1.0f;
            D.hpB0 = reg.valid(D.b) ? reg.get<HealthComponent>(D.b).maxHealth : 1.0f;
            return;
        }
        D.t += dt;
        static const bool trace = std::getenv("SUN_DUEL_TRACE") != nullptr;   // ogni 2 s: posizione e intenzione dei due
        if (trace && std::fmod(D.t, 2.0f) < dt) {
            for (entt::entity e : { D.a, D.b }) {
                if (!reg.valid(e)) continue;
                const auto& tr = reg.get<TransformComponent>(e);
                const auto* br = reg.try_get<BotBrainComponent>(e);
                const auto* mc = reg.try_get<MoraleComponent>(e);
                SUN_CORE_INFO("[traccia] id={17} t={0:.0f} {1} pos=({2:.1f},{3:.1f},{4:.1f}) yaw={5:.0f} intent={6} target={7} vis={8} goal={9} path={10} cerca={11} morale={12} hp={13:.0f} colpi={14} ricarica={15} arma={16}",
                    D.t, e == D.a ? "A" : "B", tr.Position.x, tr.Position.y, tr.Position.z, tr.AimYaw, br ? static_cast<int>(br->intent) : -1,
                    br && br->target != entt::null, br && br->targetVisible, br && br->hasMoveGoal, br ? br->path.size() : 0, br && br->searching,
                    mc ? static_cast<int>(mc->zone) : -1, reg.get<HealthComponent>(e).currentHealth,
                    reg.all_of<WeaponStateComponent>(e) ? reg.get<WeaponStateComponent>(e).currentAmmo : -1,
                    reg.all_of<WeaponStateComponent>(e) && reg.get<WeaponStateComponent>(e).isReloading,
                    reg.all_of<WeaponBlueprintId>(e) ? reg.get<WeaponBlueprintId>(e).id : std::string("-"), static_cast<std::uint32_t>(e));
            }
        }
        auto hpOf = [&](entt::entity e) { const auto* h = reg.valid(e) ? reg.try_get<HealthComponent>(e) : nullptr; return h ? std::max(0.0f, h->currentHealth) : 0.0f; };
        const float ha = hpOf(D.a), hb = hpOf(D.b);
        const bool deadA = ha <= 0.0f, deadB = hb <= 0.0f;
        if (D.firstHit < 0.0f && (ha < D.hpA0 - 0.5f || hb < D.hpB0 - 0.5f)) D.firstHit = D.t;   // primo colpo a segno: si sono trovati
        if (!deadA && !deadB && D.t < D.timeout) return;
        // esito: chi resta in piedi; allo scadere vince chi ha piu' salute in proporzione (pari se vicini)
        int winner = -1;   // 0 = a, 1 = b
        if (deadA != deadB) winner = deadA ? 1 : 0;
        else if (!deadA && !deadB) {
            const float fa = ha / D.hpA0, fb = hb / D.hpB0;
            if (std::abs(fa - fb) > 0.1f) winner = fa > fb ? 0 : 1;
        }
        const auto& [ua, ub] = D.pairs[D.pair];
        float dist = -1.0f;
        if (reg.valid(D.a) && reg.valid(D.b)) dist = glm::distance(reg.get<TransformComponent>(D.a).Position, reg.get<TransformComponent>(D.b).Position);
        char line[512];
        std::snprintf(line, sizeof(line), "{\"a\":\"%s\",\"b\":\"%s\",\"winner\":%d,\"time\":%.2f,\"timeout\":%s,\"hpA\":%.3f,\"hpB\":%.3f,\"swap\":%s,\"dist\":%.1f,\"first_hit\":%.1f}\n",
            ua.c_str(), ub.c_str(), winner, D.t, (!deadA && !deadB) ? "true" : "false", ha / D.hpA0, hb / D.hpB0, D.rep % 2 ? "true" : "false", dist, D.firstHit);
        if (FILE* f = std::fopen(D.out.c_str(), "a")) { std::fputs(line, f); std::fclose(f); }
        ++D.done;
        if (D.done % 20 == 0) SUN_CORE_INFO("[duelli] {0}/{1}", D.done, D.pairs.size() * D.reps);
        D.fighting = false;
        if (++D.rep >= D.reps) { D.rep = 0; ++D.pair; }
    }
}
