// Incursione Profonda: corsa di sopravvivenza di 20 minuti in rovine a stanze generate ogni volta.
//
// - Si sceglie un personaggio: le unita' generiche gia' ricercate nell'albero e i personaggi delle storie. Si parte con
//   l'unita' base del Kingship; gli altri si comprano con le Schegge di Sole, la valuta di questa modalita', e ogni
//   acquisto fa salire del 10% il prezzo del successivo.
// - Le armi colpiscono da sole: il giocatore si muove. I Vrepighs uccisi lasciano schegge di esperienza; a ogni livello
//   si sceglie fra tre (a volte quattro) carte: un'arma nuova, un'arma piu' forte o un equipaggiamento. Al massimo sei
//   armi e sei equipaggiamenti, armi fino al livello 8.
// - Gli equipaggiamenti cambiano le statistiche di tutta la corsa (danno, area, ricarica, quantita', durata, gittata,
//   passo, salute, armatura, rigenerazione, raccolta, fortuna, crescita, avidita', rialzarsi): le stesse famiglie di
//   modificatori dei giochi di questo genere, con oggetti, nomi e numeri di questo mondo.
// - A 20 minuti il sole cade sul terreno: cinque secondi di danno senza fine, muore tutto e la corsa finisce.
// - Ogni oggetto raccolto almeno una volta entra nell'almanacco (schieramento, passo 3).
#include "GameLayer.h"
#include "UiTheme.h"
#include "Engine/Core/Random.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Core/MathUtils.h"
#include "Engine/ECS/Components.h"
#include "Engine/ECS/Tags.h"
#include "Engine/ECS/VfxEvents.h"
#include "Engine/ECS/RaycastUtils.h"
#include "Engine/AssetManager/BlueprintManager.h"
#include <GLFW/glfw3.h>
#include <imgui.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cfloat>
#include <fstream>
#include <random>
#include <string>
#include <vector>
#include <nlohmann/json.hpp>

namespace SunEngine {

    namespace {
        constexpr float kRunLength = 20.0f * 60.0f;   // poi cade il sole
        constexpr float kSunFall = 5.0f;
        constexpr int kMaxWeapons = 6, kMaxPassives = 6, kWeaponMaxLevel = 8;
        constexpr const char* kStarterChar = "unit:kingship_meatshield";
        constexpr const char* kMapId = "incursione_run";

        // ------------------------------------------------------------------------------------------------
        // Armi: ognuna colpisce da se', in un modo suo
        // ------------------------------------------------------------------------------------------------
        enum Weapon { W_Rifle = 0, W_Sweep, W_Orbit, W_Aura, W_Mortar, W_Chain, W_Mines, W_Lance, W_Count };
        struct WeaponDef { const char* key; const char* name; const char* desc; ImVec4 color; };
        const WeaponDef kWeapons[W_Count] = {
            { "w_rifle",  "Fucile di Leva",         "Spara da solo al nemico piu' vicino che vede.",                           ImVec4(0.95f, 0.80f, 0.45f, 1.0f) },
            { "w_sweep",  "Fendente del Giuramento", "Un colpo di lama largo davanti a te; ai livelli alti anche alle spalle.", ImVec4(0.95f, 0.90f, 0.75f, 1.0f) },
            { "w_orbit",  "Schegge di Pietra Nera",  "Frammenti viola che ti girano attorno e tagliano chi tocca.",           ImVec4(0.70f, 0.45f, 0.95f, 1.0f) },
            { "w_aura",   "Incenso Ardente",         "Fumo consacrato attorno a te: brucia e respinge chi si avvicina.",      ImVec4(0.95f, 0.55f, 0.25f, 1.0f) },
            { "w_mortar", "Mortaio da Trincea",      "Granate che cadono su un nemico a caso ed esplodono.",                  ImVec4(0.90f, 0.45f, 0.20f, 1.0f) },
            { "w_chain",  "Arco di Scarica",         "Una scarica che salta da un nemico all'altro.",                         ImVec4(0.55f, 0.80f, 1.00f, 1.0f) },
            { "w_mines",  "Mine a Spina",            "Lascia mine dove passi; scoppiano quando un nemico ci arriva sopra.",   ImVec4(0.90f, 0.30f, 0.20f, 1.0f) },
            { "w_lance",  "Lancia di Luce",          "Un raggio dritto davanti a te che trapassa tutti.",                     ImVec4(1.00f, 0.95f, 0.70f, 1.0f) },
        };
        // Numeri di un'arma a un livello (prima degli equipaggiamenti)
        struct WStats { float dmg = 0, cd = 1, area = 1, dur = 0; int amount = 1, pierce = 0; };
        WStats WeaponStats(int id, int level) {
            WStats s;
            auto at = [&](std::initializer_list<int> lv) { int n = 0; for (int l : lv) n += level >= l ? 1 : 0; return n; };
            switch (id) {
            case W_Rifle:  s.dmg = 10 + 4.0f * at({ 2, 4, 6, 8 }); s.cd = 0.85f - 0.08f * at({ 5, 7 }); s.amount = 1 + at({ 3, 5, 7 }); s.pierce = at({ 6 }); s.area = 20.0f; break;
            case W_Sweep:  s.dmg = 16 + 6.0f * at({ 2, 4, 7 }); s.cd = 1.3f - 0.15f * at({ 5, 8 }); s.area = 3.0f + 0.5f * at({ 3, 6 }); s.amount = 1 + at({ 4, 8 }); break;
            case W_Orbit:  s.dmg = 7 + 3.0f * at({ 2, 5, 8 }); s.amount = 2 + at({ 3, 4, 6, 7 }); s.area = 2.3f + 0.3f * at({ 5 }); s.dur = level >= 8 ? 999.0f : 3.5f; s.cd = 3.0f; break;
            case W_Aura:   s.dmg = 3 + 1.5f * at({ 2, 4, 6, 8 }); s.area = 2.2f + 0.4f * at({ 3, 5, 7 }); s.cd = 0.55f; break;
            case W_Mortar: s.dmg = 22 + 8.0f * at({ 2, 5, 8 }); s.area = 2.4f + 0.4f * at({ 3, 6 }); s.amount = 1 + at({ 4, 7 }); s.cd = 2.6f; break;
            case W_Chain:  s.dmg = 12 + 4.0f * at({ 2, 5, 8 }); s.amount = 3 + at({ 3, 4, 6, 7 }); s.cd = 1.7f; s.area = 6.0f; break;
            case W_Mines:  s.dmg = 26 + 8.0f * at({ 2, 5, 8 }); s.area = 2.2f + 0.3f * at({ 4, 7 }); s.cd = 2.2f - 0.3f * at({ 3, 6 }); s.dur = 9.0f; break;
            case W_Lance:  s.dmg = 18 + 7.0f * at({ 2, 4, 7 }); s.cd = 2.4f - 0.3f * at({ 5 }); s.amount = 1 + at({ 3, 6, 8 }); s.area = 0.9f; break;
            default: break;
            }
            return s;
        }
        // Cosa cambia passando al livello L (dal L-1): testo della carta
        std::string WeaponLevelText(int id, int level) {
            if (level <= 1) return kWeapons[id].desc;
            const WStats a = WeaponStats(id, level - 1), b = WeaponStats(id, level);
            std::string t;
            auto add = [&](const std::string& s) { if (!t.empty()) t += ", "; t += s; };
            char buf[64];
            if (b.dmg != a.dmg) { std::snprintf(buf, sizeof(buf), "+%.0f danno", b.dmg - a.dmg); add(buf); }
            if (b.amount != a.amount) {
                const char* what = id == W_Orbit ? "scheggia" : (id == W_Chain ? "salto" : (id == W_Sweep ? "fendente" : (id == W_Lance ? "raggio" : (id == W_Mortar ? "granata" : "colpo"))));
                std::snprintf(buf, sizeof(buf), "+%d %s", b.amount - a.amount, what); add(buf);
            }
            if (b.cd < a.cd - 0.001f) { std::snprintf(buf, sizeof(buf), "ricarica -%.2f s", a.cd - b.cd); add(buf); }
            if (b.area != a.area && id != W_Rifle && id != W_Chain) { std::snprintf(buf, sizeof(buf), "+%.1f m di area", b.area - a.area); add(buf); }
            if (b.pierce != a.pierce) add("trapassa un nemico in piu'");
            if (b.dur > 100.0f && a.dur < 100.0f) add("non si spengono piu'");
            return t.empty() ? "Piu' forte" : t;
        }

        // ------------------------------------------------------------------------------------------------
        // Equipaggiamenti: modificatori di tutta la corsa
        // ------------------------------------------------------------------------------------------------
        enum Passive { P_Might = 0, P_Area, P_Cooldown, P_Amount, P_Duration, P_Reach, P_Move, P_MaxHp, P_Armor, P_Regen, P_Magnet, P_Luck, P_Growth, P_Greed, P_Revive, P_Count };
        struct PassiveDef { const char* key; const char* name; const char* perLevel; int maxLevel; };
        const PassiveDef kPassives[P_Count] = {
            { "p_might",   "Sigillo del Sangue",       "+10% danno di tutte le armi",                 5 },
            { "p_area",    "Lente Ustoria",            "+10% area di tutte le armi",                  5 },
            { "p_cool",    "Ingranaggio d'Ottone",     "-8% ricarica di tutte le armi",               5 },
            { "p_amount",  "Caricatore Doppio",        "+1 colpo, scheggia, salto o granata per arma", 2 },
            { "p_dur",     "Clessidra di Cenere",      "+12% durata (schegge, mine)",                 5 },
            { "p_reach",   "Canna Rigata",             "+10% gittata e velocita' dei colpi",          5 },
            { "p_move",    "Stivali da Marcia",        "+8% velocita' di movimento",                  5 },
            { "p_hp",      "Giaco di Cuoio Bollito",   "+15% salute massima",                         5 },
            { "p_armor",   "Piastra di Ferro",         "-7% danni subiti",                            5 },
            { "p_regen",   "Unguento del Cerusico",    "+0.3 salute al secondo",                      5 },
            { "p_magnet",  "Calamita di Ferro Nero",   "+30% raggio di raccolta",                     5 },
            { "p_luck",    "Moneta Spezzata",          "+10% fortuna (quarta carta, scrigni, razioni)", 5 },
            { "p_growth",  "Diario del Campo",         "+8% esperienza raccolta",                     5 },
            { "p_greed",   "Borsa del Predone",        "+12% Schegge di Sole a fine corsa",           5 },
            { "p_revive",  "Frammento di Solano",      "Ti rialza una volta con meta' della salute",  1 },
        };

        // Personaggi
        struct IncChar {
            std::string key, name, unitId, desc;
            glm::vec4 color{ 0.6f };
            bool story = false;
            int startWeapon = W_Rifle;
            int bonusPassive = -1;   // un livello di partenza
            int tier = 1;
        };
        int StartWeaponFor(const std::string& unitId) {
            if (unitId.rfind("ordo_", 0) == 0) return W_Aura;
            if (unitId.rfind("vrepighs_", 0) == 0) return W_Orbit;
            if (unitId.rfind("vanguard_", 0) == 0) return W_Sweep;
            return W_Rifle;
        }

        std::string Clock(float seconds) {
            const int s = std::max(0, static_cast<int>(seconds));
            char b[16];
            std::snprintf(b, sizeof(b), "%02d:%02d", s / 60, s % 60);
            return b;
        }
        std::uint32_t Id(entt::entity e) { return static_cast<std::uint32_t>(entt::to_integral(e)); }
        glm::vec3 Fwd(float yawDeg) { const float r = glm::radians(yawDeg); return glm::vec3(-std::sin(r), 0.0f, -std::cos(r)); }

        void Glow(const glm::vec3& p, float size, const glm::vec4& c, bool big = false) {
            VfxEvent e; e.kind = VfxKind::Glow; e.pos = p; e.scale = size; e.color = c; e.flag = big; EmitVfx(e);
        }
        void GroundRing(const glm::vec3& p, float r, const glm::vec4& c) {
            VfxEvent e; e.kind = VfxKind::GroundRing; e.pos = p; e.scale = r; e.color = c; EmitVfx(e);
        }
        void Explosion(const glm::vec3& p, float r) {
            VfxEvent e; e.kind = VfxKind::Explosion; e.pos = p + glm::vec3(0.0f, 0.3f, 0.0f); e.scale = r; EmitVfx(e);
            FeelEvent f; f.kind = FeelKind::Explosion; f.pos = p; f.scale = r * 0.6f; EmitFeel(f);
        }
        float XpForLevel(int level) { return 5.0f + 8.0f * static_cast<float>(level - 1) + (level > 20 ? 6.0f * static_cast<float>(level - 20) : 0.0f); }
    }

    // ---------------------------------------------------------------------------------------------------------
    // Personaggi, prezzi, almanacco
    // ---------------------------------------------------------------------------------------------------------
    static std::vector<IncChar> IncCharacters(const ResearchTree& tree, const PlayerProfile& profile) {
        std::vector<IncChar> out;
        for (const auto& f : tree.GetFactions()) {
            for (const auto& n : f.nodes) {
                if (n.unitId.empty() || n.premium || tree.IsHiddenUnit(n.unitId)) continue;
                const auto* bp = BlueprintManager::Get().GetUnit(n.unitId);
                if (!bp) continue;
                if (!n.parentId.empty() && !tree.IsResearched(profile, n)) continue;   // solo quelli gia' ricercati
                bool dup = false;
                for (const auto& c : out) dup = dup || c.unitId == n.unitId;
                if (dup) continue;
                IncChar c;
                c.key = "unit:" + n.unitId;
                c.name = n.defaultName;
                c.unitId = n.unitId;
                c.desc = n.name;
                c.color = glm::vec4(n.color[0], n.color[1], n.color[2], n.color[3]);
                c.startWeapon = StartWeaponFor(n.unitId);
                c.tier = n.tier;
                out.push_back(c);
            }
        }
        std::stable_sort(out.begin(), out.end(), [](const IncChar& a, const IncChar& b) {
            if (a.key == kStarterChar) return b.key != kStarterChar;
            if (b.key == kStarterChar) return false;
            return a.tier < b.tier;
        });
        // i personaggi delle storie: arma e un equipaggiamento loro
        struct S { const char* key; const char* name; const char* unit; const char* desc; glm::vec4 col; int w; int p; };
        const S story[] = {
            { "story:martus",  "Martus Kell",     "kingship_recruit",  "Primo Incontro, la fuga dalla Terza Serra",   { 0.80f, 0.62f, 0.52f, 1.0f }, W_Rifle,  P_Move },
            { "story:ordan",   "Sergente Ordan",  "kingship_footman",  "Primo Incontro, la porta del rifugio",        { 0.66f, 0.50f, 0.40f, 1.0f }, W_Rifle,  P_Armor },
            { "story:konrad",  "Konrad von Eber", "vanguard_konrad",   "Ordo Domus Humilitatis, la lama scura",       { 0.78f, 0.62f, 0.52f, 1.0f }, W_Sweep,  P_MaxHp },
            { "story:kragh",   "Kragh",           "vrepighs_kragh",    "Il peso delle pietre, il figlio",             { 0.36f, 0.24f, 0.30f, 1.0f }, W_Orbit,  P_Might },
            { "story:zhelvar", "Il Vecchio",      "vrepighs_zhelvar",  "Il peso delle pietre, il padre",              { 0.42f, 0.30f, 0.50f, 1.0f }, W_Aura,   P_Regen },
            { "story:gorvakh", "Gorvakh",         "vrepighs_gorvakh",  "Il peso delle pietre, il capo della sala",    { 0.25f, 0.18f, 0.22f, 1.0f }, W_Mortar, P_Area },
        };
        for (const auto& s : story) {
            if (!BlueprintManager::Get().GetUnit(s.unit)) continue;
            IncChar c;
            c.key = s.key; c.name = s.name; c.unitId = s.unit; c.desc = s.desc; c.color = s.col;
            c.story = true; c.startWeapon = s.w; c.bonusPassive = s.p; c.tier = 9;
            out.push_back(c);
        }
        return out;
    }
    static bool IncOwned(const PlayerProfile& p, const std::string& key) {
        if (key == kStarterChar) return true;
        const auto it = p.incursion.find("chars");
        if (it == p.incursion.end() || !it->is_array()) return false;
        for (const auto& v : *it) if (v.is_string() && v.get<std::string>() == key) return true;
        return false;
    }
    static int64_t IncPrice(const PlayerProfile& p, const IncChar& c) {
        const int bought = p.incursion.value("bought", 0);
        const double base = c.story ? 400.0 : 120.0 + 15.0 * static_cast<double>(std::max(0, c.tier - 1));
        return static_cast<int64_t>(std::round(base * std::pow(1.10, bought)));
    }
    static bool InAlmanac(const PlayerProfile& p, const std::string& key) {
        const auto it = p.incursion.find("almanac");
        if (it == p.incursion.end() || !it->is_array()) return false;
        for (const auto& v : *it) if (v.is_string() && v.get<std::string>() == key) return true;
        return false;
    }

    std::string GameLayer::IncursionMapPath() const {
        return (PlayerProfile::GetProfilePath().parent_path() / "incursione_run.json").string();
    }

    bool GameLayer::IncursionCharacterReady() const {
        const std::string sel = m_Profile.incursion.value("selected", std::string(kStarterChar));
        if (!IncOwned(m_Profile, sel)) return false;
        for (const auto& c : IncCharacters(m_ResearchTree, m_Profile)) if (c.key == sel) return true;
        return false;
    }
    std::string GameLayer::IncursionCharacterName() const {
        const std::string sel = m_Profile.incursion.value("selected", std::string(kStarterChar));
        for (const auto& c : IncCharacters(m_ResearchTree, m_Profile)) if (c.key == sel) return c.name;
        return "-";
    }
    int GameLayer::IncursionAlmanacCount() const {
        int n = 0;
        for (const auto& w : kWeapons) n += InAlmanac(m_Profile, w.key) ? 1 : 0;
        for (const auto& p : kPassives) n += InAlmanac(m_Profile, p.key) ? 1 : 0;
        return n;
    }

    // ---------------------------------------------------------------------------------------------------------
    // Mappa: rovine a stanze, generate a ogni corsa
    // ---------------------------------------------------------------------------------------------------------
    static nlohmann::json MakeRoomsMap(unsigned seed) {
        std::mt19937 rng(seed);
        auto rnd = [&](float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); };
        auto chance = [&](float p) { return rnd(0.0f, 1.0f) < p; };
        constexpr int N = 5;
        constexpr float R = 24.0f, T = 1.0f, H = 4.2f, DOOR = 6.0f;
        const float half = N * R * 0.5f;
        auto center = [&](int i, int j) { return glm::vec2(-half + R * (i + 0.5f), -half + R * (j + 0.5f)); };

        // passaggi: un albero che tocca tutte le stanze, piu' qualche porta in piu' (si gira in tondo)
        bool openE[N][N] = {}, openS[N][N] = {}, wideE[N][N] = {}, wideS[N][N] = {};
        bool seen[N][N] = {};
        std::vector<std::pair<int, int>> stack{ { N / 2, N / 2 } };
        seen[N / 2][N / 2] = true;
        while (!stack.empty()) {
            auto [i, j] = stack.back();
            std::vector<int> dirs;
            if (i + 1 < N && !seen[i + 1][j]) dirs.push_back(0);
            if (i - 1 >= 0 && !seen[i - 1][j]) dirs.push_back(1);
            if (j + 1 < N && !seen[i][j + 1]) dirs.push_back(2);
            if (j - 1 >= 0 && !seen[i][j - 1]) dirs.push_back(3);
            if (dirs.empty()) { stack.pop_back(); continue; }
            const int d = dirs[std::uniform_int_distribution<int>(0, static_cast<int>(dirs.size()) - 1)(rng)];
            int ni = i, nj = j;
            if (d == 0) { openE[i][j] = true; ni = i + 1; }
            else if (d == 1) { openE[i - 1][j] = true; ni = i - 1; }
            else if (d == 2) { openS[i][j] = true; nj = j + 1; }
            else { openS[i][j - 1] = true; nj = j - 1; }
            seen[ni][nj] = true;
            stack.push_back({ ni, nj });
        }
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) {
            if (i + 1 < N && !openE[i][j] && chance(0.38f)) openE[i][j] = true;
            if (j + 1 < N && !openS[i][j] && chance(0.38f)) openS[i][j] = true;
            if (openE[i][j] && chance(0.18f)) wideE[i][j] = true;   // sale grandi: niente muro fra le due stanze
            if (openS[i][j] && chance(0.18f)) wideS[i][j] = true;
        }

        nlohmann::json st = nlohmann::json::array();
        const nlohmann::json wallCol = { 0.30f, 0.29f, 0.28f, 1.0f };
        auto block = [&](float x, float z, float sx, float sy, float sz, const char* mat, const nlohmann::json& col) {
            st.push_back({ { "type", "block" }, { "position", { x, 0.0f, z } }, { "scale", { sx, sy, sz } }, { "color", col }, { "material", mat } });
        };
        // muro lungo x (a z fissa) da x0 a x1, con o senza porta in mezzo
        auto wallX = [&](float z, float x0, float x1, bool door) {
            if (!door) { block((x0 + x1) * 0.5f, z, x1 - x0, H, T, "concrete", wallCol); return; }
            const float m = (x0 + x1) * 0.5f, a = m - DOOR * 0.5f, b = m + DOOR * 0.5f;
            block((x0 + a) * 0.5f, z, a - x0, H, T, "concrete", wallCol);
            block((b + x1) * 0.5f, z, x1 - b, H, T, "concrete", wallCol);
        };
        auto wallZ = [&](float x, float z0, float z1, bool door) {
            if (!door) { block(x, (z0 + z1) * 0.5f, T, H, z1 - z0, "concrete", wallCol); return; }
            const float m = (z0 + z1) * 0.5f, a = m - DOOR * 0.5f, b = m + DOOR * 0.5f;
            block(x, (z0 + a) * 0.5f, T, H, a - z0, "concrete", wallCol);
            block(x, (b + z1) * 0.5f, T, H, z1 - b, "concrete", wallCol);
        };
        // bordo esterno
        wallX(-half, -half - T, half + T, false);
        wallX(half, -half - T, half + T, false);
        wallZ(-half, -half, half, false);
        wallZ(half, -half, half, false);
        // muri fra le stanze (pilastri agli incroci: i muri non si toccano a meta')
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) {
            const glm::vec2 c = center(i, j);
            if (i + 1 < N && !wideE[i][j]) wallZ(c.x + R * 0.5f, c.y - R * 0.5f + T * 0.5f, c.y + R * 0.5f - T * 0.5f, openE[i][j]);
            if (j + 1 < N && !wideS[i][j]) wallX(c.y + R * 0.5f, c.x - R * 0.5f + T * 0.5f, c.x + R * 0.5f - T * 0.5f, openS[i][j]);
            if (i + 1 < N && j + 1 < N) block(c.x + R * 0.5f, c.y + R * 0.5f, 1.6f, H + 0.4f, 1.6f, "concrete", { 0.26f, 0.25f, 0.24f, 1.0f });
        }
        // dentro le stanze: pilastri, un rudere, barricate basse (lontano dalle porte e dal centro della partenza)
        const nlohmann::json pillarCol = { 0.34f, 0.32f, 0.30f, 1.0f };
        const nlohmann::json crateCol = { 0.36f, 0.30f, 0.22f, 1.0f };
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) {
            const glm::vec2 c = center(i, j);
            const bool start = i == N / 2 && j == N / 2;
            const int kind = start ? 1 : std::uniform_int_distribution<int>(0, 4)(rng);
            if (kind == 1) {          // quattro pilastri
                const float o = start ? 7.0f : rnd(4.5f, 6.5f);
                for (int k = 0; k < 4; ++k) block(c.x + (k % 2 ? o : -o), c.y + (k / 2 ? o : -o), 1.4f, 3.6f, 1.4f, "concrete", pillarCol);
            }
            else if (kind == 2) {     // rudere in mezzo
                const float w = rnd(3.0f, 5.0f), d = rnd(3.0f, 5.0f);
                block(c.x + rnd(-2.0f, 2.0f), c.y + rnd(-2.0f, 2.0f), w, rnd(1.6f, 2.6f), d, "rubble", { 0.33f, 0.30f, 0.27f, 1.0f });
            }
            else if (kind == 3) {     // barricate basse e casse
                const int n = std::uniform_int_distribution<int>(3, 5)(rng);
                for (int k = 0; k < n; ++k) {
                    const float a = rnd(0.0f, 6.283f), r = rnd(3.5f, 8.0f);
                    const bool along = chance(0.5f);
                    block(c.x + std::cos(a) * r, c.y + std::sin(a) * r, along ? 3.0f : 0.7f, 0.9f, along ? 0.7f : 3.0f, "wood", crateCol);
                }
            }
            else if (kind == 4) {     // anello di pilastri
                for (int k = 0; k < 6; ++k) {
                    const float a = 6.283f * k / 6.0f + rnd(-0.2f, 0.2f);
                    block(c.x + std::cos(a) * 7.0f, c.y + std::sin(a) * 7.0f, 1.2f, 3.2f, 1.2f, "concrete", pillarCol);
                }
            }
        }
        nlohmann::json enemySp = nlohmann::json::array();
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) { const glm::vec2 c = center(i, j); enemySp.push_back({ c.x, 0.5f, c.y }); }
        nlohmann::json j;
        j["id"] = kMapId;
        j["name"] = "Incursione Profonda";
        j["terrain"] = { { "size", { N * R + 6.0f, 1.0f, N * R + 6.0f } }, { "color", { 0.22f, 0.20f, 0.18f, 1.0f } }, { "skirt", 50.0f } };
        j["player_spawn_points"] = nlohmann::json::array({ { 0.0f, 0.5f, 0.0f } });
        j["enemy_spawn_points"] = enemySp;
        j["scatter_props"] = false;
        j["structures"] = st;
        return j;
    }

    // ---------------------------------------------------------------------------------------------------------
    // Inizio, statistiche, livelli
    // ---------------------------------------------------------------------------------------------------------
    bool GameLayer::StartIncursion() {
        const std::string sel = m_Profile.incursion.value("selected", std::string(kStarterChar));
        if (!IncOwned(m_Profile, sel)) return false;
        IncChar ch;
        bool found = false;
        for (const auto& c : IncCharacters(m_ResearchTree, m_Profile)) if (c.key == sel) { ch = c; found = true; }
        if (!found) return false;

        if (!m_Inc.active) {   // il garage si mette da parte (anche quando si rigioca resta quello di prima)
            m_IncBackupRoster = m_PlayerRoster;
            m_IncBackupSquad = m_SelectedSquadIndices;
            m_IncBackupMap = m_SelectedMapId;
            m_IncBackupEvent = m_SelectedEventIndex;
        }
        // la mappa di questa corsa
        {
            const unsigned seed = static_cast<unsigned>(Random::RangeInt(1, 2000000000));
            std::ofstream f(IncursionMapPath());
            if (!f) { SUN_CORE_ERROR("Incursione: non riesco a scrivere la mappa in {0}", IncursionMapPath()); return false; }
            f << MakeRoomsMap(seed).dump();
        }
        TrainedUnit u{ ch.name, ch.unitId, ch.color };
        u.ApplyDefaultLoadout();
        u.primaryWeaponId.clear(); u.secondaryWeaponId.clear(); u.meleeWeaponId.clear();   // le armi della corsa fanno da sole
        for (auto& e : u.equipmentSlots) e.clear();
        m_PlayerRoster = { u };
        m_SelectedSquadIndices = { 0 };
        m_SelectedMapId = kMapId;
        m_SelectedEventIndex = 2;

        m_Inc = IncursionState{};
        m_Inc.active = true;
        m_Inc.charKey = ch.key;
        m_Inc.charName = ch.name;
        m_Inc.xpNext = XpForLevel(1);
        m_Inc.spawnTimer = 2.0f;
        m_Inc.eliteTimer = 60.0f;
        StartDeployment(0);
        if (m_GameState != GameState::Gameplay) { EndIncursion(); return false; }

        auto& reg = m_Scene.GetRegistry();
        if (auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity)) m_Inc.baseMaxHp = hp->maxHealth;
        // arma di partenza e l'equipaggiamento del personaggio
        m_Inc.weapons.push_back(IncRunWeapon{ ch.startWeapon });
        if (!InAlmanac(m_Profile, kWeapons[ch.startWeapon].key)) {
            m_Profile.incursion["almanac"].push_back(kWeapons[ch.startWeapon].key);
            m_Inc.newAlmanac.push_back(kWeapons[ch.startWeapon].name);
        }
        if (ch.bonusPassive >= 0) IncursionGain(100 + ch.bonusPassive);
        IncursionApplyStats();
        if (auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity)) hp->currentHealth = hp->maxHealth;
        m_PartyToasts.push_back({ "Incursione Profonda: resisti finche' il sole non cade", 5.0f });
        SUN_CORE_INFO("Incursione: {0} ({1}), arma {2}", ch.name, ch.unitId, kWeapons[ch.startWeapon].name);
        return true;
    }

    // Modificatori della corsa (livello di un equipaggiamento)
    static int PassiveLevel(const IncursionState& s, int p) {
        for (const auto& [id, lv] : s.passives) if (id == p) return lv;
        return 0;
    }

    void GameLayer::IncursionApplyStats() {
        auto& reg = m_Scene.GetRegistry();
        if (!reg.valid(m_PlayerEntity)) return;
        auto& run = reg.get_or_emplace<RunSpeedComponent>(m_PlayerEntity);
        run.mult = 1.0f + 0.08f * PassiveLevel(m_Inc, P_Move);
        if (auto* st = reg.try_get<UnitStatsComponent>(m_PlayerEntity)) st->runDamageTakenMult = std::pow(0.93f, static_cast<float>(PassiveLevel(m_Inc, P_Armor)));
        if (auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity)) {
            const float newMax = m_Inc.baseMaxHp * (1.0f + 0.15f * PassiveLevel(m_Inc, P_MaxHp));
            if (newMax > hp->maxHealth) hp->currentHealth += newMax - hp->maxHealth;   // la salute in piu' arriva subito
            hp->maxHealth = newMax;
            hp->currentHealth = std::min(hp->currentHealth, hp->maxHealth);
        }
        m_Inc.revives = std::max(m_Inc.revives, 0);
    }

    // Applica una scelta (carta del livello, scrigno o bonus del personaggio)
    void GameLayer::IncursionGain(int choice) {
        std::string almanacKey, name;
        if (choice < 100) {
            const int id = std::clamp(choice, 0, W_Count - 1);
            bool owned = false;
            for (auto& w : m_Inc.weapons) if (w.id == id) { w.level = std::min(kWeaponMaxLevel, w.level + 1); owned = true; }
            if (!owned && static_cast<int>(m_Inc.weapons.size()) < kMaxWeapons) m_Inc.weapons.push_back(IncRunWeapon{ id });
            almanacKey = kWeapons[id].key; name = kWeapons[id].name;
        }
        else if (choice < 200) {
            const int p = std::clamp(choice - 100, 0, P_Count - 1);
            bool owned = false;
            for (auto& [id, lv] : m_Inc.passives) if (id == p) { lv = std::min(kPassives[p].maxLevel, lv + 1); owned = true; }
            if (!owned && static_cast<int>(m_Inc.passives.size()) < kMaxPassives) m_Inc.passives.push_back({ p, 1 });
            if (p == P_Revive) m_Inc.revives += 1;
            almanacKey = kPassives[p].key; name = kPassives[p].name;
            IncursionApplyStats();
        }
        else if (choice == 200) {   // razione: salute
            if (auto* hp = m_Scene.GetRegistry().try_get<HealthComponent>(m_PlayerEntity)) hp->currentHealth = std::min(hp->maxHealth, hp->currentHealth + hp->maxHealth * 0.5f);
        }
        else if (choice == 201) m_Inc.shardsEarned += 15;   // sacchetto di schegge
        if (!almanacKey.empty() && !InAlmanac(m_Profile, almanacKey)) {
            m_Profile.incursion["almanac"].push_back(almanacKey);
            m_Inc.newAlmanac.push_back(name);
        }
    }

    // Tre carte (quattro con un po' di fortuna) fra armi nuove, armi da potenziare ed equipaggiamenti
    void GameLayer::IncursionOffer() {
        std::vector<int> pool;
        for (const auto& w : m_Inc.weapons) if (w.level < kWeaponMaxLevel) pool.push_back(w.id);
        if (static_cast<int>(m_Inc.weapons.size()) < kMaxWeapons)
            for (int i = 0; i < W_Count; ++i) {
                bool owned = false;
                for (const auto& w : m_Inc.weapons) owned = owned || w.id == i;
                if (!owned) pool.push_back(i);
            }
        for (const auto& [id, lv] : m_Inc.passives) if (lv < kPassives[id].maxLevel) pool.push_back(100 + id);
        if (static_cast<int>(m_Inc.passives.size()) < kMaxPassives)
            for (int i = 0; i < P_Count; ++i) if (PassiveLevel(m_Inc, i) == 0) pool.push_back(100 + i);
        std::shuffle(pool.begin(), pool.end(), std::mt19937(std::random_device{}()));
        const float luck = 0.10f * PassiveLevel(m_Inc, P_Luck);
        const int n = Random::Chance(0.10f + luck) ? 4 : 3;
        m_Inc.offer.assign(pool.begin(), pool.begin() + std::min<size_t>(pool.size(), static_cast<size_t>(n)));
        if (m_Inc.offer.empty()) m_Inc.offer = { 200, 201 };
    }

    bool GameLayer::IncursionTryRevive() {
        if (!m_Inc.active || m_Inc.result != 0 || m_Inc.sunT >= 0.0f || m_Inc.revives <= 0) return false;
        auto& reg = m_Scene.GetRegistry();
        auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity);
        if (!hp) return false;
        m_Inc.revives -= 1;
        hp->currentHealth = hp->maxHealth * 0.5f;
        const glm::vec3 me = reg.get<TransformComponent>(m_PlayerEntity).Position;
        Explosion(me, 4.0f);
        for (auto e : reg.view<HordeAgentComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
            auto& t = reg.get<TransformComponent>(e);
            glm::vec3 d = t.Position - me; d.y = 0.0f;
            const float l = glm::length(d);
            if (l < 6.0f) {
                if (l > 0.01f) t.Position += d / l * (6.0f - l);
                IncursionHit(e, 40.0f, me, false);
            }
        }
        m_PartyToasts.push_back({ "Il Frammento di Solano ti rialza", 3.5f });
        return true;
    }

    // Colpo di un'arma della corsa: danno, uccisione, quel che cade
    void GameLayer::IncursionHit(entt::entity e, float dmg, const glm::vec3& from, bool feel) {
        auto& reg = m_Scene.GetRegistry();
        auto* hp = reg.try_get<HealthComponent>(e);
        if (!hp || hp->currentHealth <= 0.0f || reg.any_of<CorpseComponent>(e)) return;
        dmg *= 1.0f + 0.10f * PassiveLevel(m_Inc, P_Might);
        hp->currentHealth -= dmg;
        const auto& t = reg.get<TransformComponent>(e);
        const bool killed = hp->currentHealth <= 0.0f;
        if (feel) {
            FeelEvent f; f.kind = FeelKind::Impact; f.pos = t.Position + glm::vec3(0.0f, 1.0f, 0.0f);
            f.dir = glm::normalize(t.Position - from + glm::vec3(0.0f, 0.001f, 0.0f)); f.hitUnit = true; f.killed = killed;
            f.source = Id(m_PlayerEntity); f.target = Id(e); f.fx = WeaponFx::Ballistic; f.scale = dmg;
            EmitFeel(f);
        }
        if (!killed) return;
        ++m_Inc.kills;
        const glm::vec3 p = t.Position;
        const bool elite = m_Inc.elites.erase(Id(e)) > 0;
        const float luck = 0.10f * PassiveLevel(m_Inc, P_Luck);
        if (elite) m_Inc.pickups.push_back({ p, 1.0f, 3 });
        else {
            IncPickup g; g.pos = p + glm::vec3(Random::Range(-0.3f, 0.3f), 0.0f, Random::Range(-0.3f, 0.3f));
            g.value = m_Inc.time > 600.0f ? 2.0f : 1.0f;
            if (Random::Chance(0.06f)) g.value *= 4.0f;   // scheggia grande
            m_Inc.pickups.push_back(g);
            if (Random::Chance(0.012f * (1.0f + luck * 3.0f))) m_Inc.pickups.push_back({ p + glm::vec3(0.5f, 0.0f, 0.0f), 1.0f, 1 });
            else if (Random::Chance(0.004f)) m_Inc.pickups.push_back({ p + glm::vec3(-0.5f, 0.0f, 0.0f), 1.0f, 2 });
        }
        if (m_Inc.pickups.size() > 420) {   // troppe schegge a terra: le piu' vecchie si fondono nella piu' vicina
            IncPickup old = m_Inc.pickups.front();
            m_Inc.pickups.erase(m_Inc.pickups.begin());
            if (old.kind == 0) {
                float best = 1e9f; IncPickup* into = nullptr;
                for (auto& q : m_Inc.pickups) if (q.kind == 0) { const float d = glm::distance(q.pos, old.pos); if (d < best) { best = d; into = &q; } }
                if (into) into->value += old.value;
            }
        }
    }

    void GameLayer::IncursionFinish(int result) {
        if (m_Inc.result != 0) return;
        m_Inc.result = result;
        const float greed = 1.0f + 0.12f * PassiveLevel(m_Inc, P_Greed);
        const float base = m_Inc.kills * 0.15f + m_Inc.time / 60.0f * 8.0f + m_Inc.level * 2.0f + (result == 3 ? 25.0f : 0.0f);
        m_Inc.shardsEarned += static_cast<int>(std::round(base * greed));
        m_Profile.sunShards += m_Inc.shardsEarned;
        auto& best = m_Profile.incursion["best"][m_Inc.charKey];
        if (!best.is_object()) best = nlohmann::json::object();
        if (m_Inc.time > best.value("time", 0.0f) || (m_Inc.time >= best.value("time", 0.0f) && m_Inc.kills > best.value("kills", 0))) {
            best["time"] = m_Inc.time; best["kills"] = m_Inc.kills; best["level"] = m_Inc.level;
            m_Inc.newRecord = true;
        }
        m_Profile.incursion["runs"] = m_Profile.incursion.value("runs", 0) + 1;
        SaveProfileIfChanged();
        m_Inc.choosing = false;
        m_IsPaused = true;
        if (GLFWwindow* window = glfwGetCurrentContext()) glfwSetInputMode(window, GLFW_CURSOR, GLFW_CURSOR_NORMAL);
        SUN_CORE_INFO("Incursione finita ({0}): {1}, livello {2}, {3} uccisioni, {4} schegge", result, Clock(m_Inc.time), m_Inc.level, m_Inc.kills, m_Inc.shardsEarned);
    }

    // ---------------------------------------------------------------------------------------------------------
    // La corsa, ogni fotogramma
    // ---------------------------------------------------------------------------------------------------------
    void GameLayer::UpdateIncursion(float deltaTime, const glm::vec3& playerPos) {
        if (!m_Inc.active || m_Inc.result != 0 || m_Inc.choosing) return;
        auto& reg = m_Scene.GetRegistry();
        auto* myHp = reg.try_get<HealthComponent>(m_PlayerEntity);
        auto* myT = reg.try_get<TransformComponent>(m_PlayerEntity);
        if (!myHp || !myT) return;
        m_Inc.time += deltaTime;
        const glm::vec3 me = myT->Position;
        const glm::vec3 chest = me + glm::vec3(0.0f, 1.1f, 0.0f);
        const float t = m_Inc.time;

        // ---- il sole cade ----
        if (m_Inc.time >= kRunLength - 60.0f && !m_Inc.warned) { m_Inc.warned = true; m_PartyToasts.push_back({ "Il cielo brucia: il sole sta cadendo", 5.0f }); }
        if (m_Inc.time >= kRunLength && m_Inc.sunT < 0.0f) { m_Inc.sunT = 0.0f; m_PartyToasts.push_back({ "IL SOLE CADE", 5.0f }); }
        if (m_Inc.sunT >= 0.0f) {
            m_Inc.sunT += deltaTime;
            for (auto e : reg.view<HordeAgentComponent, HealthComponent>(entt::exclude<CorpseComponent>)) reg.get<HealthComponent>(e).currentHealth = 0.0f;
            m_Inc.sunBlastTimer -= deltaTime;
            if (m_Inc.sunBlastTimer <= 0.0f) {
                m_Inc.sunBlastTimer = 0.12f;
                const float a = Random::Range(0.0f, 6.283f), d = Random::Range(3.0f, 26.0f);
                Explosion(me + glm::vec3(std::cos(a) * d, 0.0f, std::sin(a) * d), Random::Range(3.0f, 6.0f));
            }
            myHp->currentHealth = myHp->maxHealth * std::max(0.0f, 1.0f - m_Inc.sunT / kSunFall);
            if (m_Inc.sunT >= kSunFall) { myHp->currentHealth = 0.0f; IncursionFinish(3); }
            return;
        }
        if (myHp->currentHealth <= 0.0f) {
            if (!IncursionTryRevive()) IncursionFinish(2);
            return;
        }

        // ---- i colpi dei Vrepighs pesano sempre di piu': meta' all'inizio, un po' piu' del normale alla fine ----
        if (auto* st = reg.try_get<UnitStatsComponent>(m_PlayerEntity))
            st->runDamageTakenMult = (0.5f + 0.6f * std::min(1.0f, t / kRunLength)) * std::pow(0.93f, static_cast<float>(PassiveLevel(m_Inc, P_Armor)));

        // ---- rigenerazione ----
        const float regen = 0.3f * PassiveLevel(m_Inc, P_Regen);
        if (regen > 0.0f) myHp->currentHealth = std::min(myHp->maxHealth, myHp->currentHealth + regen * deltaTime);

        // ---- nemici: chi c'e' ----
        struct Foe { entt::entity e; glm::vec3 p; float d; };
        std::vector<Foe> foes;
        for (auto e : reg.view<HordeAgentComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
            if (reg.get<HealthComponent>(e).currentHealth <= 0.0f) continue;
            const glm::vec3 p = reg.get<TransformComponent>(e).Position;
            foes.push_back({ e, p, glm::distance(glm::vec2(p.x, p.z), glm::vec2(me.x, me.z)) });
        }
        std::sort(foes.begin(), foes.end(), [](const Foe& a, const Foe& b) { return a.d < b.d; });

        // ---- arrivi: sempre di piu', sempre piu' duri; un capo ogni tanto ----
        const int cap = std::min(70, 6 + static_cast<int>(t / 10.0f));
        m_Inc.spawnTimer -= deltaTime;
        if (m_Inc.spawnTimer <= 0.0f) {
            m_Inc.spawnTimer = std::max(0.4f, 2.2f - t / 500.0f);
            const int batch = std::min(cap - static_cast<int>(foes.size()), 1 + static_cast<int>(t / 180.0f));
            const float hpScale = 1.0f + t / 90.0f;
            for (int i = 0; i < batch; ++i) {
                const float a = Random::Range(0.0f, 6.283f), d = Random::Range(16.0f, 30.0f);
                glm::vec3 p = m_NavQuery.GetNearestValidPoint(me + glm::vec3(std::cos(a) * d, 0.0f, std::sin(a) * d));
                if (glm::distance(p, me) < 10.0f) continue;
                p.y = std::max(p.y, 0.5f);
                const entt::entity e = SpawnNetVrepigh(p);
                if (auto* h = reg.try_get<HealthComponent>(e)) { h->maxHealth = 22.0f * hpScale; h->currentHealth = h->maxHealth; }
            }
        }
        m_Inc.eliteTimer -= deltaTime;
        if (m_Inc.eliteTimer <= 0.0f) {
            m_Inc.eliteTimer = 75.0f;
            const float a = Random::Range(0.0f, 6.283f);
            const glm::vec3 p = m_NavQuery.GetNearestValidPoint(me + glm::vec3(std::cos(a) * 20.0f, 0.0f, std::sin(a) * 20.0f));
            const entt::entity e = SpawnNetVrepigh(glm::vec3(p.x, std::max(p.y, 0.5f), p.z));
            if (auto* h = reg.try_get<HealthComponent>(e)) { h->maxHealth = 22.0f * (1.0f + t / 90.0f) * 12.0f; h->currentHealth = h->maxHealth; }
            if (auto* c = reg.try_get<ColorComponent>(e)) { c->Color = glm::vec4(0.35f, 0.06f, 0.05f, 1.0f); c->BaseColor = c->Color; }
            m_Inc.elites.insert(Id(e));
            m_PartyToasts.push_back({ "Un capo dei Vrepighs: porta uno scrigno", 3.5f });
        }

        // ---- armi ----
        const float area = 1.0f + 0.10f * PassiveLevel(m_Inc, P_Area);
        const float cdMul = std::max(0.4f, 1.0f - 0.08f * PassiveLevel(m_Inc, P_Cooldown));
        const int extra = PassiveLevel(m_Inc, P_Amount);
        const float durMul = 1.0f + 0.12f * PassiveLevel(m_Inc, P_Duration);
        const float reach = 1.0f + 0.10f * PassiveLevel(m_Inc, P_Reach);
        const glm::vec3 fwd = Fwd(myT->AimYaw);
        auto visible = [&](const glm::vec3& p) { return HasLineOfSight(m_Scene, chest, p + glm::vec3(0.0f, 1.0f, 0.0f), m_PlayerEntity); };
        auto trail = [&](const glm::vec3& a, const glm::vec3& b, WeaponFx fx, const glm::vec4& col, float speed, bool unit, bool impact = true) {
            const entt::entity e = m_Scene.CreateEntity();
            auto& tr = reg.emplace<TrailRequestComponent>(e);
            tr.start = a; tr.end = b; tr.color = col; tr.fx = static_cast<int>(fx);
            tr.travelTime = std::max(0.02f, glm::distance(a, b) / speed); tr.totalLife = tr.travelTime + 0.35f;
            tr.hitSomething = impact; tr.hitUnit = unit;
        };
        auto shotFeel = [&](const glm::vec3& p, const glm::vec3& d, WeaponFx fx, float dmg) {
            FeelEvent f; f.kind = FeelKind::Shot; f.pos = p; f.dir = d; f.fx = fx; f.source = Id(m_PlayerEntity); f.scale = dmg; EmitFeel(f);
        };

        for (auto& w : m_Inc.weapons) {
            const WStats s = WeaponStats(w.id, w.level);
            const glm::vec4 col(kWeapons[w.id].color.x, kWeapons[w.id].color.y, kWeapons[w.id].color.z, 1.0f);
            for (auto it = w.hitCd.begin(); it != w.hitCd.end();) { it->second -= deltaTime; it = it->second <= 0.0f ? w.hitCd.erase(it) : std::next(it); }
            w.timer -= deltaTime;
            switch (w.id) {
            case W_Rifle: {
                if (w.timer > 0.0f) break;
                const float range = s.area * reach;
                std::vector<const Foe*> targets;
                for (const auto& f : foes) { if (f.d > range) break; if (visible(f.p)) targets.push_back(&f); if (static_cast<int>(targets.size()) >= s.amount + extra) break; }
                if (targets.empty()) { w.timer = 0.15f; break; }
                w.timer = s.cd * cdMul;
                for (size_t k = 0; k < static_cast<size_t>(s.amount + extra); ++k) {
                    const Foe& f = *targets[k % targets.size()];
                    const glm::vec3 aim = f.p + glm::vec3(0.0f, 1.1f, 0.0f);
                    glm::vec3 dir = aim - chest; const float len = glm::length(dir); if (len < 0.01f) continue; dir /= len;
                    // trapassa: chi sta sulla linea dietro il primo
                    int left = 1 + s.pierce;
                    for (const auto& g : foes) {
                        if (left <= 0) break;
                        const glm::vec3 v = g.p + glm::vec3(0.0f, 1.1f, 0.0f) - chest;
                        const float along = glm::dot(v, dir);
                        if (along < 0.0f || along > range) continue;
                        if (glm::length(v - dir * along) > 0.55f) continue;
                        IncursionHit(g.e, s.dmg, me, true); --left;
                    }
                    trail(chest + dir * 0.5f, chest + dir * std::min(range, len + 4.0f * (s.pierce > 0)), WeaponFx::Ballistic, col, 90.0f * reach, true);
                    shotFeel(chest, dir, WeaponFx::Ballistic, s.dmg);
                }
                break;
            }
            case W_Sweep: {
                if (w.timer > 0.0f) break;
                const float r = s.area * area;
                bool any = false;
                for (const auto& f : foes) { if (f.d > r + 0.5f) break; any = true; }
                if (!any) { w.timer = 0.1f; break; }
                w.timer = s.cd * cdMul;
                const int n = s.amount + extra;
                for (int k = 0; k < n; ++k) {
                    const float yaw = myT->AimYaw + (k == 1 ? 180.0f : (k == 2 ? 90.0f : (k == 3 ? -90.0f : 0.0f)));
                    const glm::vec3 d = Fwd(yaw), side = glm::vec3(-d.z, 0.0f, d.x);
                    VfxEvent sl; sl.kind = VfxKind::MeleeSlash; sl.variant = 2; sl.scale = 0.18f;
                    sl.pos = chest + side * r * 0.9f + d * 0.3f; sl.pos2 = chest - side * r * 0.9f + d * 0.3f; sl.dir = chest + d * r * 1.3f;
                    EmitVfx(sl);
                    FeelEvent fs; fs.kind = FeelKind::MeleeSwing; fs.pos = chest; fs.source = Id(m_PlayerEntity); fs.variant = 2; EmitFeel(fs);
                    for (const auto& f : foes) {
                        if (f.d > r) break;
                        glm::vec3 v = f.p - me; v.y = 0.0f;
                        if (glm::length(v) > 0.3f && glm::dot(glm::normalize(v), d) < 0.35f) continue;   // arco di ~140 gradi
                        IncursionHit(f.e, s.dmg, me, false);
                        VfxEvent h; h.kind = VfxKind::MeleeHit; h.pos = f.p + glm::vec3(0.0f, 1.1f, 0.0f); h.dir = d; h.pos2 = f.p; h.variant = 1; EmitVfx(h);
                        if (reg.valid(f.e)) reg.get<TransformComponent>(f.e).Position += d * 0.4f;
                    }
                }
                break;
            }
            case W_Orbit: {
                // accese per un po', poi spente (al livello 8 sempre accese)
                const float on = s.dur * durMul, off = s.cd * cdMul;
                if (w.timer <= 0.0f) { w.on = !w.on; w.timer = w.on ? on : off; }
                if (!w.on) break;
                w.phase += deltaTime * 3.2f * reach;
                const int n = s.amount + extra;
                const float r = s.area * area;
                for (int k = 0; k < n; ++k) {
                    const float a = w.phase + 6.283f * k / n;
                    const glm::vec3 p = me + glm::vec3(std::cos(a) * r, 1.0f, std::sin(a) * r);
                    Glow(p, 0.26f, glm::vec4(0.75f, 0.45f, 1.0f, 0.95f));
                    Glow(p, 0.10f, glm::vec4(1.0f, 0.9f, 1.0f, 1.0f));
                    for (const auto& f : foes) {
                        if (f.d > r + 1.5f) break;
                        if (glm::distance(glm::vec2(f.p.x, f.p.z), glm::vec2(p.x, p.z)) > 0.75f) continue;
                        if (w.hitCd.count(Id(f.e))) continue;
                        w.hitCd[Id(f.e)] = 0.5f;
                        IncursionHit(f.e, s.dmg, me, true);
                    }
                }
                break;
            }
            case W_Aura: {
                const float r = s.area * area;
                if (w.timer > 0.0f) break;
                w.timer = s.cd * cdMul;
                GroundRing(me, r, glm::vec4(1.0f, 0.55f, 0.2f, 0.55f));
                for (const auto& f : foes) {
                    if (f.d > r) break;
                    IncursionHit(f.e, s.dmg, me, false);
                    if (!reg.valid(f.e)) continue;
                    glm::vec3 v = f.p - me; v.y = 0.0f;
                    if (glm::length(v) > 0.01f) reg.get<TransformComponent>(f.e).Position += glm::normalize(v) * 0.25f;
                }
                break;
            }
            case W_Mortar: {
                if (w.timer > 0.0f) break;
                std::vector<const Foe*> near;
                for (const auto& f : foes) { if (f.d > 16.0f * reach) break; near.push_back(&f); }
                if (near.empty()) { w.timer = 0.2f; break; }
                w.timer = s.cd * cdMul;
                for (int k = 0; k < s.amount + extra; ++k) {
                    const Foe& f = *near[Random::RangeInt(0, static_cast<int>(near.size()) - 1)];
                    m_Inc.blasts.push_back({ f.p, 0.7f, s.area * area, s.dmg });
                    trail(chest + glm::vec3(0.0f, 1.0f, 0.0f), f.p + glm::vec3(0.0f, 0.4f, 0.0f), WeaponFx::Explosive, col, glm::distance(chest, f.p) / 0.7f, false, false);
                }
                shotFeel(chest, glm::vec3(0, 1, 0), WeaponFx::Explosive, s.dmg);
                break;
            }
            case W_Chain: {
                if (w.timer > 0.0f) break;
                const Foe* first = nullptr;
                for (const auto& f : foes) { if (f.d > 14.0f * reach) break; if (visible(f.p)) { first = &f; break; } }
                if (!first) { w.timer = 0.2f; break; }
                w.timer = s.cd * cdMul;
                std::vector<entt::entity> hit{ first->e };
                glm::vec3 from = chest, at = first->p;
                for (int k = 0; k < s.amount + extra; ++k) {
                    const glm::vec3 to = at + glm::vec3(0.0f, 1.1f, 0.0f);
                    trail(from, to, WeaponFx::Laser, glm::vec4(0.55f, 0.8f, 1.0f, 1.0f), 160.0f, true);
                    IncursionHit(hit.back(), s.dmg, me, true);
                    // il prossimo: il piu' vicino a questo, non ancora colpito
                    const Foe* next = nullptr; float bd = s.area * area;
                    for (const auto& g : foes) {
                        if (std::find(hit.begin(), hit.end(), g.e) != hit.end()) continue;
                        const float d = glm::distance(g.p, at);
                        if (d < bd) { bd = d; next = &g; }
                    }
                    if (!next) break;
                    from = to; at = next->p; hit.push_back(next->e);
                }
                shotFeel(chest, glm::normalize(first->p - me + glm::vec3(0.0f, 0.001f, 0.0f)), WeaponFx::Laser, s.dmg);
                break;
            }
            case W_Mines: {
                if (w.timer <= 0.0f) {
                    w.timer = s.cd * cdMul;
                    if (m_Inc.mines.size() < static_cast<size_t>(6 + 2 * extra)) m_Inc.mines.push_back({ me, s.dur * durMul, 0.6f });
                }
                for (auto& m : m_Inc.mines) {
                    m.life -= deltaTime; m.arm -= deltaTime;
                    const float blink = 0.5f + 0.5f * std::sin(t * 9.0f);
                    Glow(m.pos + glm::vec3(0.0f, 0.15f, 0.0f), 0.12f + 0.06f * blink, glm::vec4(1.0f, 0.25f, 0.15f, 0.9f));
                    if (m.arm > 0.0f || m.life <= 0.0f) continue;
                    for (const auto& f : foes) {
                        if (glm::distance(glm::vec2(f.p.x, f.p.z), glm::vec2(m.pos.x, m.pos.z)) < 1.4f) { m_Inc.blasts.push_back({ m.pos, 0.0f, s.area * area, s.dmg }); m.life = 0.0f; break; }
                    }
                }
                m_Inc.mines.erase(std::remove_if(m_Inc.mines.begin(), m_Inc.mines.end(), [](const IncMine& m) { return m.life <= 0.0f; }), m_Inc.mines.end());
                break;
            }
            case W_Lance: {
                if (w.timer > 0.0f) break;
                const float len = 18.0f * reach;
                bool any = false;
                for (const auto& f : foes) { if (f.d > len) break; any = true; }
                if (!any) { w.timer = 0.2f; break; }
                w.timer = s.cd * cdMul;
                const int n = s.amount + extra;
                for (int k = 0; k < n; ++k) {
                    const float spread = n > 1 ? (static_cast<float>(k) - (n - 1) * 0.5f) * 18.0f : 0.0f;
                    const glm::vec3 d = Fwd(myT->AimYaw + spread);
                    trail(chest + d * 0.6f, chest + d * len, WeaponFx::Precision, glm::vec4(1.0f, 0.95f, 0.7f, 1.0f), 300.0f, false);
                    for (const auto& f : foes) {
                        if (f.d > len) break;
                        const glm::vec3 v = f.p + glm::vec3(0.0f, 1.1f, 0.0f) - chest;
                        const float along = glm::dot(v, d);
                        if (along < 0.0f || along > len) continue;
                        if (glm::length(v - d * along) > s.area * area) continue;
                        IncursionHit(f.e, s.dmg, me, true);
                    }
                }
                shotFeel(chest, fwd, WeaponFx::Precision, s.dmg);
                break;
            }
            default: break;
            }
        }
        // granate e mine che scoppiano
        for (auto& b : m_Inc.blasts) {
            b.delay -= deltaTime;
            if (b.delay > 0.0f) continue;
            Explosion(b.pos, b.radius);
            for (auto e : reg.view<HordeAgentComponent, TransformComponent, HealthComponent>(entt::exclude<CorpseComponent>)) {
                const glm::vec3 p = reg.get<TransformComponent>(e).Position;
                if (glm::distance(glm::vec2(p.x, p.z), glm::vec2(b.pos.x, b.pos.z)) <= b.radius) IncursionHit(e, b.dmg, b.pos, false);
            }
        }
        m_Inc.blasts.erase(std::remove_if(m_Inc.blasts.begin(), m_Inc.blasts.end(), [](const IncBlast& b) { return b.delay <= 0.0f; }), m_Inc.blasts.end());

        // ---- raccolta: esperienza, razioni, calamite, scrigni ----
        const float magnet = 2.0f * (1.0f + 0.30f * PassiveLevel(m_Inc, P_Magnet));
        const float growth = 1.0f + 0.08f * PassiveLevel(m_Inc, P_Growth);
        bool vacuum = false;
        for (auto& g : m_Inc.pickups) {
            const float d = glm::distance(glm::vec2(g.pos.x, g.pos.z), glm::vec2(me.x, me.z));
            if (g.kind == 0 && d < magnet) g.flying = true;
            if (g.kind != 0 && d < 1.3f) g.flying = true;
            if (g.flying) {
                glm::vec3 v = me + glm::vec3(0.0f, 0.4f, 0.0f) - g.pos;
                const float l = glm::length(v);
                if (l < 0.6f) {
                    if (g.kind == 0) { m_Inc.xp += g.value * growth; }
                    else if (g.kind == 1) { myHp->currentHealth = std::min(myHp->maxHealth, myHp->currentHealth + myHp->maxHealth * 0.3f); m_PartyToasts.push_back({ "Razione da campo: +30% salute", 2.5f }); }
                    else if (g.kind == 2) { vacuum = true; m_PartyToasts.push_back({ "Calamita: tutte le schegge a te", 2.5f }); }
                    else if (g.kind == 3) {
                        const int n = Random::Chance(0.15f + 0.10f * PassiveLevel(m_Inc, P_Luck)) ? 3 : 1;
                        std::string got;
                        for (int k = 0; k < n; ++k) {
                            IncursionOffer();
                            const int c = m_Inc.offer[Random::RangeInt(0, static_cast<int>(m_Inc.offer.size()) - 1)];
                            IncursionGain(c);
                            if (!got.empty()) got += ", ";
                            got += c < 100 ? kWeapons[c].name : (c < 200 ? kPassives[c - 100].name : "provviste");
                        }
                        m_Inc.offer.clear();
                        m_PartyToasts.push_back({ "Scrigno: " + got, 4.0f });
                    }
                    g.value = -1.0f;
                    continue;
                }
                g.pos += v / l * std::min(l, (8.0f + 10.0f * std::max(0.0f, 1.0f - l / 6.0f)) * deltaTime);
            }
            // a terra: luce del colore del tipo
            glm::vec4 c(0.35f, 0.65f, 1.0f, 0.9f);
            float sz = 0.13f + 0.04f * std::min(4.0f, g.value);
            if (g.kind == 1) { c = glm::vec4(0.4f, 1.0f, 0.4f, 0.9f); sz = 0.25f; }
            else if (g.kind == 2) { c = glm::vec4(0.8f, 0.8f, 0.9f, 0.9f); sz = 0.25f; }
            else if (g.kind == 3) { c = glm::vec4(1.0f, 0.78f, 0.3f, 1.0f); sz = 0.45f; }
            else if (g.value >= 4.0f) c = glm::vec4(0.95f, 0.35f, 0.3f, 0.95f);
            const float bob = 0.35f + 0.08f * std::sin(t * 3.0f + g.pos.x);
            Glow(g.pos + glm::vec3(0.0f, g.flying ? 0.0f : bob, 0.0f), sz, c, g.kind == 3);
        }
        if (vacuum) for (auto& g : m_Inc.pickups) if (g.kind == 0) g.flying = true;
        m_Inc.pickups.erase(std::remove_if(m_Inc.pickups.begin(), m_Inc.pickups.end(), [](const IncPickup& g) { return g.value < 0.0f; }), m_Inc.pickups.end());

        // ---- livelli ----
        while (m_Inc.xp >= m_Inc.xpNext) {
            m_Inc.xp -= m_Inc.xpNext;
            ++m_Inc.level;
            ++m_Inc.pendingLevels;
            m_Inc.xpNext = XpForLevel(m_Inc.level);
        }
        if (m_Inc.pendingLevels > 0 && !m_Inc.choosing) {
            IncursionOffer();
            m_Inc.choosing = true;
            m_IsPaused = true;
            if (GLFWwindow* window = glfwGetCurrentContext()) glfwSetInputMode(window, GLFW_CURSOR, GLFW_CURSOR_NORMAL);
        }

        // ---- corpi: non piu' di 35 a terra ----
        std::vector<entt::entity> corpses;
        for (auto e : reg.view<CorpseComponent, HordeAgentComponent>()) corpses.push_back(e);
        if (corpses.size() > 35) {
            std::sort(corpses.begin(), corpses.end());
            for (size_t k = 0; k + 35 < corpses.size(); ++k) {
                m_PhysicsSystem.DestroyJoltBody(m_Scene, corpses[k]);
                m_Scene.DestroyEntity(corpses[k]);
            }
        }
        (void)playerPos;
    }

    // ---------------------------------------------------------------------------------------------------------
    // Interfaccia: carte del livello, HUD, fine corsa
    // ---------------------------------------------------------------------------------------------------------
    static void CardText(int choice, const IncursionState& s, std::string& title, std::string& tag, std::string& body, ImVec4& col) {
        if (choice < 100) {
            int lv = 0;
            for (const auto& w : s.weapons) if (w.id == choice) lv = w.level;
            title = kWeapons[choice].name;
            col = kWeapons[choice].color;
            char b[48];
            if (lv == 0) { tag = "ARMA NUOVA"; body = kWeapons[choice].desc; }
            else { std::snprintf(b, sizeof(b), "ARMA  -  LIVELLO %d", lv + 1); tag = b; body = WeaponLevelText(choice, lv + 1); }
        }
        else if (choice < 200) {
            const int p = choice - 100;
            const int lv = PassiveLevel(s, p);
            title = kPassives[p].name;
            col = Ui::Col::Phosphor;
            char b[48];
            if (lv == 0) tag = "EQUIPAGGIAMENTO NUOVO";
            else { std::snprintf(b, sizeof(b), "EQUIPAGGIAMENTO  -  LIVELLO %d", lv + 1); tag = b; }
            body = kPassives[p].perLevel;
        }
        else if (choice == 200) { title = "Razione da campo"; tag = "PROVVISTE"; body = "Recuperi meta' della salute."; col = Ui::Col::Verdigris; }
        else { title = "Sacchetto di schegge"; tag = "PROVVISTE"; body = "+15 Schegge di Sole a fine corsa."; col = Ui::Col::Gold; }
    }

    void GameLayer::RenderIncursionLevelUp() {
        ImGuiIO& io = ImGui::GetIO();
        ImDrawList* fg = ImGui::GetBackgroundDrawList();
        fg->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(4, 4, 6, 170));
        const int n = static_cast<int>(m_Inc.offer.size());
        const float cw = 260.0f, ch = 300.0f, gap = 18.0f;
        const float W = n * cw + (n - 1) * gap;
        ImGui::SetNextWindowPos(ImVec2((io.DisplaySize.x - W) * 0.5f - 20.0f, io.DisplaySize.y * 0.5f - ch * 0.5f - 90.0f));
        ImGui::SetNextWindowSize(ImVec2(W + 40.0f, ch + 150.0f));
        ImGui::Begin("##inclevel", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoMove);
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const ImVec2 o = ImGui::GetCursorScreenPos();
        char title[64]; std::snprintf(title, sizeof(title), "LIVELLO %d", m_Inc.level - m_Inc.pendingLevels + 1);
        ImFont* fT = Ui::FontTitle();
        const ImVec2 ts = fT->CalcTextSizeA(fT->FontSize, FLT_MAX, 0.0f, title);
        dl->AddText(fT, fT->FontSize, ImVec2(o.x + 20.0f + (W - ts.x) * 0.5f, o.y), Ui::U32(Ui::Col::Gold), title);
        const char* sub = "Scegli cosa portare con te  (tasti 1-4)";
        ImFont* fB = Ui::FontBody();
        const ImVec2 ss = fB->CalcTextSizeA(fB->FontSize, FLT_MAX, 0.0f, sub);
        dl->AddText(fB, fB->FontSize, ImVec2(o.x + 20.0f + (W - ss.x) * 0.5f, o.y + fT->FontSize + 6.0f), Ui::U32(Ui::Col::Ash), sub);
        int picked = -1;
        for (int i = 0; i < n; ++i) {
            const ImVec2 a(o.x + 20.0f + i * (cw + gap), o.y + fT->FontSize + 40.0f), b(a.x + cw, a.y + ch);
            ImGui::SetCursorScreenPos(a);
            char id[16]; std::snprintf(id, sizeof(id), "##card%d", i);
            if (ImGui::InvisibleButton(id, ImVec2(cw, ch))) picked = i;
            const bool hov = ImGui::IsItemHovered();
            if (ImGui::IsKeyPressed(static_cast<ImGuiKey>(ImGuiKey_1 + i))) picked = i;
            std::string tt, tag, body; ImVec4 col;
            CardText(m_Inc.offer[i], m_Inc, tt, tag, body, col);
            Ui::ChamferRect(dl, a, b, 14.0f, hov ? IM_COL32(40, 31, 16, 245) : IM_COL32(16, 14, 18, 240), Ui::U32(hov ? Ui::Col::Gold : col, 0.9f), hov ? 2.0f : 1.2f);
            dl->AddRectFilled(ImVec2(a.x + 1.0f, a.y + 1.0f), ImVec2(a.x + 5.0f, b.y - 15.0f), Ui::U32(col));
            Ui::EclipseSigil(dl, ImVec2(a.x + cw * 0.5f, a.y + 62.0f), 26.0f, Ui::U32(col), 0.9f);
            ImFont* fS = Ui::FontSmall(); ImFont* fH = Ui::FontHeading(); ImFont* fR = Ui::FontRead();
            dl->AddText(fS, fS->FontSize, ImVec2(a.x + 20.0f, a.y + 108.0f), Ui::U32(col), tag.c_str());
            dl->AddText(fH, fH->FontSize, ImVec2(a.x + 20.0f, a.y + 108.0f + fS->FontSize + 4.0f), Ui::U32(Ui::Col::Bone), tt.c_str(), nullptr, cw - 40.0f);
            dl->AddText(fR, fR->FontSize, ImVec2(a.x + 20.0f, a.y + 150.0f + fS->FontSize + fH->FontSize), Ui::U32(Ui::Col::Bone, 0.9f), body.c_str(), nullptr, cw - 40.0f);
            char k[8]; std::snprintf(k, sizeof(k), "%d", i + 1);
            dl->AddText(fS, fS->FontSize, ImVec2(b.x - 26.0f, b.y - 26.0f), Ui::U32(Ui::Col::Ash), k);
        }
        ImGui::End();
        if (picked >= 0 && picked < n) {
            IncursionGain(m_Inc.offer[picked]);
            m_Inc.offer.clear();
            m_Inc.pendingLevels = std::max(0, m_Inc.pendingLevels - 1);
            if (m_Inc.pendingLevels > 0) IncursionOffer();
            else {
                m_Inc.choosing = false;
                m_IsPaused = false;
                if (GLFWwindow* window = glfwGetCurrentContext()) glfwSetInputMode(window, GLFW_CURSOR, GLFW_CURSOR_DISABLED);
            }
        }
    }

    void GameLayer::RenderIncursionHUD() {
        ImGuiIO& io = ImGui::GetIO();
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        // barra dell'esperienza in cima
        const float barH = 10.0f;
        dl->AddRectFilled(ImVec2(0, 0), ImVec2(io.DisplaySize.x, barH), IM_COL32(10, 10, 14, 220));
        dl->AddRectFilled(ImVec2(0, 0), ImVec2(io.DisplaySize.x * std::clamp(m_Inc.xp / std::max(1.0f, m_Inc.xpNext), 0.0f, 1.0f), barH), Ui::U32(ImVec4(0.35f, 0.65f, 1.0f, 1.0f)));
        ImFont* fS = Ui::FontSmall(); ImFont* fN = Ui::FontStrong(); ImFont* fT = Ui::FontTitle();
        char b[64];
        std::snprintf(b, sizeof(b), "LV %d", m_Inc.level);
        dl->AddText(fN, fN->FontSize, ImVec2(io.DisplaySize.x - 90.0f, barH + 4.0f), Ui::U32(Ui::Col::Bone), b);
        // tempo al centro: quanto manca alla caduta del sole
        const float left = std::max(0.0f, kRunLength - m_Inc.time);
        const std::string clk = Clock(m_Inc.time);
        const ImVec2 cs = fT->CalcTextSizeA(fT->FontSize, FLT_MAX, 0.0f, clk.c_str());
        dl->AddText(fT, fT->FontSize, ImVec2((io.DisplaySize.x - cs.x) * 0.5f, barH + 6.0f), Ui::U32(left < 60.0f ? Ui::Col::Ember : Ui::Col::Bone), clk.c_str());
        std::snprintf(b, sizeof(b), "il sole cade tra %s", Clock(left).c_str());
        const ImVec2 ls = fS->CalcTextSizeA(fS->FontSize, FLT_MAX, 0.0f, b);
        dl->AddText(fS, fS->FontSize, ImVec2((io.DisplaySize.x - ls.x) * 0.5f, barH + 10.0f + cs.y), Ui::U32(left < 60.0f ? Ui::Col::Ember : Ui::Col::Ash), b);
        std::snprintf(b, sizeof(b), "Vrepighs abbattuti: %d", m_Inc.kills);
        dl->AddText(fS, fS->FontSize, ImVec2(io.DisplaySize.x - 220.0f, barH + 30.0f), Ui::U32(Ui::Col::Ember), b);
        // armi ed equipaggiamenti in basso a sinistra
        float x = 20.0f, y = io.DisplaySize.y - 96.0f;
        for (const auto& w : m_Inc.weapons) {
            const ImVec4 c = kWeapons[w.id].color;
            Ui::ChamferRect(dl, ImVec2(x, y), ImVec2(x + 40.0f, y + 40.0f), 6.0f, IM_COL32(16, 14, 18, 220), Ui::U32(c), 1.2f);
            Ui::EclipseSigil(dl, ImVec2(x + 20.0f, y + 18.0f), 9.0f, Ui::U32(c), 0.9f);
            std::snprintf(b, sizeof(b), "%d", w.level);
            dl->AddText(fS, fS->FontSize, ImVec2(x + 28.0f, y + 24.0f), Ui::U32(Ui::Col::Bone), b);
            x += 46.0f;
        }
        x = 20.0f; y += 46.0f;
        for (const auto& [id, lv] : m_Inc.passives) {
            Ui::ChamferRect(dl, ImVec2(x, y), ImVec2(x + 40.0f, y + 40.0f), 6.0f, IM_COL32(16, 14, 18, 220), Ui::U32(Ui::Col::Phosphor, 0.8f), 1.0f);
            std::snprintf(b, sizeof(b), "%c", kPassives[id].name[0]);
            dl->AddText(fN, fN->FontSize, ImVec2(x + 10.0f, y + 8.0f), Ui::U32(Ui::Col::Phosphor), b);
            std::snprintf(b, sizeof(b), "%d", lv);
            dl->AddText(fS, fS->FontSize, ImVec2(x + 28.0f, y + 24.0f), Ui::U32(Ui::Col::Bone), b);
            x += 46.0f;
        }
        if (m_Inc.revives > 0) {
            std::snprintf(b, sizeof(b), "Frammento di Solano: ti rialza %d volta", m_Inc.revives);
            dl->AddText(fS, fS->FontSize, ImVec2(20.0f, io.DisplaySize.y - 118.0f), Ui::U32(Ui::Col::Gold), b);
        }
        // il sole che cade: cielo che si accende, poi tutto bianco
        const float pre = std::clamp((m_Inc.time - (kRunLength - 60.0f)) / 60.0f, 0.0f, 1.0f);
        if (pre > 0.0f && m_Inc.sunT < 0.0f) dl->AddRectFilledMultiColor(ImVec2(0, 0), ImVec2(io.DisplaySize.x, io.DisplaySize.y * 0.5f),
            IM_COL32(255, 140, 40, static_cast<int>(70 * pre)), IM_COL32(255, 140, 40, static_cast<int>(70 * pre)), IM_COL32(255, 120, 30, 0), IM_COL32(255, 120, 30, 0));
        if (m_Inc.sunT >= 0.0f) {
            const float k = std::clamp(m_Inc.sunT / kSunFall, 0.0f, 1.0f);
            ImDrawList* top = ImGui::GetForegroundDrawList();
            top->AddRectFilled(ImVec2(0, 0), io.DisplaySize, IM_COL32(255, static_cast<int>(200 + 55 * k), static_cast<int>(120 + 135 * k), static_cast<int>(80 + 175 * k)));
            top->AddCircleFilled(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * (0.1f + 0.4f * k)), 60.0f + 900.0f * k * k, IM_COL32(255, 250, 230, static_cast<int>(200 * k)));
        }
    }

    void GameLayer::RenderIncursionEnd() {
        ImGuiIO& io = ImGui::GetIO();
        ImGui::GetBackgroundDrawList()->AddRectFilled(ImVec2(0, 0), io.DisplaySize, m_Inc.result == 3 ? IM_COL32(250, 240, 220, 235) : IM_COL32(4, 4, 6, 200));
        ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f), ImGuiCond_Always, ImVec2(0.5f, 0.5f));
        ImGui::SetNextWindowSize(ImVec2(560.0f, 0.0f));
        ImGui::Begin("INCURSIONE PROFONDA", nullptr, ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoCollapse);
        if (m_Inc.result == 3) {
            Ui::Heading("IL SOLE E' CADUTO", Ui::Col::Gold);
            ImGui::TextWrapped("Hai resistito fino alla fine. Poi il sole e' sceso sulle rovine e non e' rimasto niente.");
            ImGui::TextColored(Ui::Col::Ash, "C'e' un modo per superare questo momento. Non ancora.");
        }
        else {
            Ui::Heading("CADUTO", Ui::Col::Ember);
            ImGui::TextWrapped("%s e' caduto nelle rovine.", m_Inc.charName.c_str());
        }
        ImGui::Spacing(); ImGui::Separator(); ImGui::Spacing();
        ImGui::Text("Personaggio: %s", m_Inc.charName.c_str());
        ImGui::Text("Tempo: %s", Clock(m_Inc.time).c_str());
        ImGui::Text("Livello: %d", m_Inc.level);
        ImGui::Text("Vrepighs abbattuti: %d", m_Inc.kills);
        ImGui::TextColored(Ui::Col::Gold, "Schegge di Sole: +%d  (ora ne hai %lld)", m_Inc.shardsEarned, static_cast<long long>(m_Profile.sunShards));
        if (m_Inc.newRecord) ImGui::TextColored(Ui::Col::Gold, "Nuovo record con questo personaggio!");
        if (!m_Inc.newAlmanac.empty()) {
            ImGui::Spacing();
            ImGui::TextColored(Ui::Col::Phosphor, "Nuovo nell'almanacco:");
            for (const auto& n : m_Inc.newAlmanac) ImGui::BulletText("%s", n.c_str());
        }
        ImGui::Spacing();
        const float halfW = (ImGui::GetContentRegionAvail().x - ImGui::GetStyle().ItemSpacing.x) * 0.5f;
        const bool again = Ui::Button("Un'altra corsa", ImVec2(halfW, 42.0f), Ui::Btn::Primary);
        ImGui::SameLine();
        const bool back = Ui::Button("Torna al menu", ImVec2(halfW, 42.0f));
        ImGui::End();
        if (again) {
            ResetMatchState(true);
            if (StartIncursion()) {
                if (GLFWwindow* window = glfwGetCurrentContext()) glfwSetInputMode(window, GLFW_CURSOR, GLFW_CURSOR_DISABLED);
            }
            else IncursionLeaveToMenu();
        }
        else if (back) IncursionLeaveToMenu();
    }

    void GameLayer::IncursionLeaveToMenu() {
        auto& reg = m_Scene.GetRegistry();
        std::vector<entt::entity> toDestroy;
        for (auto e : reg.view<HealthComponent>(entt::exclude<PlayerTag>)) toDestroy.push_back(e);
        for (auto e : toDestroy) {
            if (!reg.valid(e)) continue;
            m_PhysicsSystem.DestroyJoltBody(m_Scene, e);
            m_Scene.DestroyEntity(e);
        }
        ClearPlayerDeathState();
        if (auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity)) hp->currentHealth = hp->maxHealth;
        m_IsPaused = false;
        m_PlayerDeathHandled = false;
        m_GameState = GameState::MainMenu;   // il cambio di stato chiama ResetMatchState ed EndIncursion
        m_CurrentTab = MenuTab::Deployment;
        m_DeployStep = 2;
        if (GLFWwindow* window = glfwGetCurrentContext()) glfwSetInputMode(window, GLFW_CURSOR, GLFW_CURSOR_NORMAL);
    }

    void GameLayer::EndIncursion() {
        if (!m_Inc.active) return;
        auto& reg = m_Scene.GetRegistry();
        if (reg.valid(m_PlayerEntity)) {
            reg.remove<RunSpeedComponent>(m_PlayerEntity);
            if (auto* st = reg.try_get<UnitStatsComponent>(m_PlayerEntity)) st->runDamageTakenMult = 1.0f;
        }
        m_PlayerRoster = m_IncBackupRoster;
        m_SelectedSquadIndices = m_IncBackupSquad;
        m_SelectedMapId = m_IncBackupMap;
        m_SelectedEventIndex = m_IncBackupEvent;
        m_IncBackupRoster.clear();
        m_IncBackupSquad.clear();
        m_Inc = IncursionState{};
        SaveProfileIfChanged();
        if (m_PlayerRoster.empty()) return;
        if (m_SelectedSquadIndices.empty() || m_SelectedSquadIndices[0] >= static_cast<int>(m_PlayerRoster.size())) m_SelectedSquadIndices = { 0 };
        if (m_SelectedVaultIndex >= static_cast<int>(m_PlayerRoster.size())) m_SelectedVaultIndex = 0;
        ApplyUnitVisuals(m_PlayerRoster[m_SelectedSquadIndices[0]]);
    }

    // ---------------------------------------------------------------------------------------------------------
    // Schieramento: passo 2 (personaggio) e passo 3 (almanacco e avvio)
    // ---------------------------------------------------------------------------------------------------------
    void GameLayer::RenderIncursionCharacters(float x0, float y0, float W, float H) {
        ImDrawList* dl = ImGui::GetWindowDrawList();
        ImFont* fT = Ui::FontTitle(); ImFont* fB = Ui::FontBody(); ImFont* fS = Ui::FontSmall(); ImFont* fN = Ui::FontStrong(); ImFont* fH = Ui::FontHeading();
        dl->AddText(fT, fT->FontSize, ImVec2(x0, y0), Ui::U32(Ui::Col::Bone), "SCEGLI IL PERSONAGGIO");
        char b[160];
        std::snprintf(b, sizeof(b), "SCHEGGE DI SOLE  %lld", static_cast<long long>(m_Profile.sunShards));
        const ImVec2 bs = fN->CalcTextSizeA(fN->FontSize, FLT_MAX, 0.0f, b);
        dl->AddText(fN, fN->FontSize, ImVec2(x0 + W - bs.x, y0 + 8.0f), Ui::U32(Ui::Col::Gold), b);
        const char* hint = "Le unita' che hai ricercato e i personaggi delle storie. Si comprano con le Schegge di Sole, che si guadagnano "
                           "solo qui; ogni personaggio comprato fa salire del 10% il prezzo del prossimo.";
        dl->AddText(fB, fB->FontSize, ImVec2(x0, y0 + fT->FontSize + 8.0f), Ui::U32(Ui::Col::Ash), hint, nullptr, W);
        const float listY = y0 + fT->FontSize + 14.0f + fB->CalcTextSizeA(fB->FontSize, FLT_MAX, W, hint).y;

        const auto chars = IncCharacters(m_ResearchTree, m_Profile);
        std::string sel = m_Profile.incursion.value("selected", std::string(kStarterChar));
        ImGui::SetCursorScreenPos(ImVec2(x0, listY));
        ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
        ImGui::BeginChild("##incchars", ImVec2(W, y0 + H - listY), false);
        ImDrawList* ld = ImGui::GetWindowDrawList();
        const int cols = W > 900.0f ? 4 : 3;
        const float gap = 12.0f, cw = (W - 14.0f - gap * (cols - 1)) / cols, ch = 132.0f;
        const ImVec2 o = ImGui::GetCursorScreenPos();
        for (size_t i = 0; i < chars.size(); ++i) {
            const auto& c = chars[i];
            const ImVec2 a(o.x + (i % cols) * (cw + gap), o.y + (i / cols) * (ch + gap)), e(a.x + cw, a.y + ch);
            const bool owned = IncOwned(m_Profile, c.key), selected = c.key == sel;
            const int64_t price = IncPrice(m_Profile, c);
            ImGui::SetCursorScreenPos(a);
            std::snprintf(b, sizeof(b), "##ch%zu", i);
            const bool clicked = ImGui::InvisibleButton(b, ImVec2(cw, ch));
            const bool hov = ImGui::IsItemHovered();
            const ImVec4 acc = selected ? Ui::Col::Gold : (owned ? Ui::Col::Brass : (c.story ? Ui::Col::Amethyst : Ui::Col::Steel));
            Ui::ChamferRect(ld, a, e, 12.0f, selected ? IM_COL32(40, 31, 16, 240) : (hov ? IM_COL32(28, 24, 20, 235) : IM_COL32(16, 14, 18, 225)), Ui::U32(hov ? Ui::Col::Gold : acc, 0.9f), selected ? 2.0f : 1.0f);
            ld->AddRectFilled(ImVec2(a.x + 1.0f, a.y + 1.0f), ImVec2(a.x + 6.0f, e.y - 13.0f), ImGui::ColorConvertFloat4ToU32(ImVec4(c.color.r, c.color.g, c.color.b, 1.0f)));
            const auto* bp = BlueprintManager::Get().GetUnit(c.unitId);
            ld->AddText(fS, fS->FontSize, ImVec2(a.x + 16.0f, a.y + 10.0f), Ui::U32(c.story ? Ui::Col::Amethyst : Ui::Col::Brass), c.story ? "PERSONAGGIO DELLA STORIA" : (bp ? bp->displayName.c_str() : c.unitId.c_str()));
            ld->AddText(fH, fH->FontSize, ImVec2(a.x + 16.0f, a.y + 14.0f + fS->FontSize), Ui::U32(Ui::Col::Bone), c.name.c_str(), nullptr, cw - 30.0f);
            std::snprintf(b, sizeof(b), "Salute %.0f  -  passo %.1f", bp ? bp->health : 100.0f, bp ? bp->base_speed : 5.0f);
            ld->AddText(fS, fS->FontSize, ImVec2(a.x + 16.0f, a.y + 22.0f + fS->FontSize + fH->FontSize), Ui::U32(Ui::Col::Ash), b);
            std::snprintf(b, sizeof(b), "Parte con: %s%s%s", kWeapons[c.startWeapon].name, c.bonusPassive >= 0 ? " + " : "", c.bonusPassive >= 0 ? kPassives[c.bonusPassive].name : "");
            ld->AddText(fS, fS->FontSize, ImVec2(a.x + 16.0f, a.y + 26.0f + 2.0f * fS->FontSize + fH->FontSize), Ui::U32(Ui::Col::Bone, 0.85f), b, nullptr, cw - 30.0f);
            const float by = e.y - 30.0f;
            if (selected) ld->AddText(fN, fN->FontSize, ImVec2(a.x + 16.0f, by), Ui::U32(Ui::Col::Gold), "SCELTO");
            else if (owned) ld->AddText(fS, fS->FontSize, ImVec2(a.x + 16.0f, by + 3.0f), Ui::U32(Ui::Col::Verdigris), "SBLOCCATO: clicca per sceglierlo");
            else {
                std::snprintf(b, sizeof(b), "%lld SCHEGGE", static_cast<long long>(price));
                ld->AddText(fN, fN->FontSize, ImVec2(a.x + 16.0f, by), Ui::U32(m_Profile.sunShards >= price ? Ui::Col::Gold : Ui::Col::Ember), b);
            }
            if (clicked) {
                if (owned) { m_Profile.incursion["selected"] = c.key; sel = c.key; }
                else if (m_Profile.sunShards >= price) {
                    m_Profile.sunShards -= price;
                    m_Profile.incursion["chars"].push_back(c.key);
                    m_Profile.incursion["bought"] = m_Profile.incursion.value("bought", 0) + 1;
                    m_Profile.incursion["selected"] = c.key; sel = c.key;
                    SaveProfileIfChanged();
                    m_PartyToasts.push_back({ "Sbloccato: " + c.name, 3.0f });
                }
            }
            if (hov && !owned) ImGui::SetTooltip(m_Profile.sunShards >= price ? "Clicca per comprarlo" : "Schegge di Sole insufficienti: si guadagnano giocando l'Incursione Profonda");
        }
        const int rows = static_cast<int>((chars.size() + cols - 1) / cols);
        ImGui::SetCursorScreenPos(ImVec2(o.x, o.y + rows * (ch + gap)));
        ImGui::Dummy(ImVec2(1.0f, 1.0f));
        ImGui::EndChild();
        ImGui::PopStyleColor();
    }

    void GameLayer::RenderIncursionStart(float x0, float y0, float W, float H) {
        ImDrawList* dl = ImGui::GetWindowDrawList();
        ImFont* fT = Ui::FontTitle(); ImFont* fB = Ui::FontBody(); ImFont* fS = Ui::FontSmall(); ImFont* fH = Ui::FontHeading();
        dl->AddText(fT, fT->FontSize, ImVec2(x0, y0), Ui::U32(Ui::Col::Bone), "ALMANACCO");
        char b[200];
        std::snprintf(b, sizeof(b), "%d oggetti scoperti su %d. Ogni arma o equipaggiamento che raccogli in una corsa resta qui.", IncursionAlmanacCount(), W_Count + P_Count);
        dl->AddText(fB, fB->FontSize, ImVec2(x0, y0 + fT->FontSize + 8.0f), Ui::U32(Ui::Col::Ash), b, nullptr, W);
        const float gridY = y0 + fT->FontSize + 14.0f + fB->FontSize + 6.0f;
        const float btnH = 60.0f, gridH = H - (gridY - y0) - btnH - 20.0f;

        ImGui::SetCursorScreenPos(ImVec2(x0, gridY));
        ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
        ImGui::BeginChild("##incalm", ImVec2(W, gridH), false);
        ImDrawList* ld = ImGui::GetWindowDrawList();
        const int cols = W > 900.0f ? 4 : 3;
        const float gap = 10.0f, cw = (W - 14.0f - gap * (cols - 1)) / cols, ch = 92.0f;
        ImVec2 o = ImGui::GetCursorScreenPos();
        auto section = [&](const char* title) {
            ld->AddText(fH, fH->FontSize, o, Ui::U32(Ui::Col::Gold), title);
            o.y += fH->FontSize + 8.0f;
        };
        auto card = [&](int idx, const char* key, const char* name, const char* desc, const ImVec4& col, const char* extra) {
            const ImVec2 a(o.x + (idx % cols) * (cw + gap), o.y + (idx / cols) * (ch + gap)), e(a.x + cw, a.y + ch);
            const bool known = InAlmanac(m_Profile, key);
            Ui::ChamferRect(ld, a, e, 10.0f, known ? IM_COL32(18, 16, 20, 230) : IM_COL32(10, 10, 12, 210), Ui::U32(known ? col : Ui::Col::Steel, known ? 0.9f : 0.4f), 1.0f);
            if (known) {
                ld->AddText(fH, fH->FontSize, ImVec2(a.x + 14.0f, a.y + 8.0f), Ui::U32(col), name);
                ld->AddText(fS, fS->FontSize, ImVec2(a.x + 14.0f, a.y + 12.0f + fH->FontSize), Ui::U32(Ui::Col::Bone, 0.9f), desc, nullptr, cw - 28.0f);
                if (extra) ld->AddText(fS, fS->FontSize, ImVec2(a.x + 14.0f, e.y - 8.0f - fS->FontSize), Ui::U32(Ui::Col::Ash), extra);
            }
            else {
                ld->AddText(fH, fH->FontSize, ImVec2(a.x + 14.0f, a.y + 8.0f), Ui::U32(Ui::Col::Steel), "???");
                ld->AddText(fS, fS->FontSize, ImVec2(a.x + 14.0f, a.y + 12.0f + fH->FontSize), Ui::U32(Ui::Col::Steel), "Non ancora trovato");
            }
        };
        section("ARMI");
        for (int i = 0; i < W_Count; ++i) card(i, kWeapons[i].key, kWeapons[i].name, kWeapons[i].desc, kWeapons[i].color, "fino al livello 8");
        o.y += ((W_Count + cols - 1) / cols) * (ch + gap) + 6.0f;
        section("EQUIPAGGIAMENTI");
        for (int i = 0; i < P_Count; ++i) {
            char lv[32]; std::snprintf(lv, sizeof(lv), "fino al livello %d", kPassives[i].maxLevel);
            card(i, kPassives[i].key, kPassives[i].name, kPassives[i].perLevel, Ui::Col::Phosphor, lv);
        }
        o.y += ((P_Count + cols - 1) / cols) * (ch + gap);
        ImGui::SetCursorScreenPos(o);
        ImGui::Dummy(ImVec2(1.0f, 1.0f));
        ImGui::EndChild();
        ImGui::PopStyleColor();

        // avvio
        const bool party = NetSquadMatchAvailable();
        const float bw = std::min(520.0f, W);
        ImGui::SetCursorScreenPos(ImVec2(x0 + (W - bw) * 0.5f, y0 + H - btnH));
        std::snprintf(b, sizeof(b), "INIZIA L'INCURSIONE CON %s", IncursionCharacterName().c_str());
        if (Ui::Button(party ? "SOLO IN SINGOLO, PER ORA" : b, ImVec2(bw, btnH - 6.0f), Ui::Btn::Primary, !party && IncursionCharacterReady())) {
            if (!StartIncursion()) m_DeployMessage = "Non sono riuscito a preparare l'incursione.";
        }
    }

}
