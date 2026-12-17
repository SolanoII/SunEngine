// Riprese per i video di presentazione: il gioco gira da solo secondo un copione e scrive un .mp4 (serve ffmpeg).
//
//   SUN_CAPTURE=<copione.txt>   una riga chiave=valore per volta (# commento)
//   SUN_FIXED_DT=0.0333         passo fisso: la ripresa e' fluida anche se un fotogramma ci mette un secondo
//   SUN_WINDOW=1920x1080        dimensione della finestra (= del video)
//
// Chiavi del copione:
//   out=<file.mp4>  mode=battle|menu  quality=0..3  warmup=3 (secondi non ripresi)  seconds=6  fps=30  hud=0|1
//   slowmo=1 (0.5 = meta' velocita' durante la ripresa)
//   battle:  map=<id>  team0=<unita'>*<n>,...  team1=...  at0=x,z  at1=x,z (centri; senza: punti di partenza della mappa)
//            spacing=1.8
//            look=chiave:valore,...  prova della resa (anteprime): key (esposizione automatica, 0.15), fog (densita'),
//                         fogr/fogg/fogb (colore nebbia), sat, con (contrasto), black (neri), hdri (luce del cielo), vig
//            tomenu=<s>   a quel secondo si torna al garage (prova del ritorno al menu)
//            shottest=x,z colpi lenti in volo verso +x (plasma, razzo, gravita', laser a turno): la luce che portano
//            vfxtest=x,z  prova degli effetti dei colpi: ogni 0,3 s un lampo alla bocca (fucile, pompa, cecchino a turno)
//                         in x,z, cinque impatti in fila davanti (terra, pietra, lamiera, legno, sacchi) e due colpi su un
//                         corpo (carne, corazza)
//   menu:    tab=garage|deploy|research|shop|showcase|servers|story|store|codex  faction=<scheda ricerca>  codex=<n>
//            customize=<scheda> options=1  deploystep=0..2  aggr=2:0,3:1 (aggregati: posto:capo)  event=<modalita'>  presets=Nome:0,1,2;Altro:1,3 (squadre salvate, posti nel roster)
//   camera:  cam=orbit|shoulder|path   focus=team0|team1|all|fight|unit:<squadra>:<n>|x,y,z   lift=1.2 smooth=2
//            orbit: yaw0 yawspeed (gradi/s) pitch pitch1 dist dist1 (da ... a ... lungo la ripresa) shoulder height
//            shoulder: segue l'unita' del focus da dietro (dist, shoulder, height, pitch)
//            path: keys=t x y z yaw pitch dist; t x y z yaw pitch dist; ...   (interpolati con dolcezza)
//
// Il giocatore resta sotto la mappa, fuori da tutto. A fine ripresa il gioco si chiude.
#include "GameLayer.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Core/MathUtils.h"
#include <glad/glad.h>
#include <GLFW/glfw3.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>

#ifdef _WIN32
#define popen _popen
#define pclose _pclose
#endif

namespace SunEngine {

    void CaptureApplyGraphicsPreset(DeferredRenderer& r, int level);   // GameLayer.cpp

    std::string GameLayer::CaptureKey(const char* key, const char* def) const {
        const auto it = m_Capture.kv.find(key);
        return it != m_Capture.kv.end() ? it->second : std::string(def);
    }

    float GameLayer::CaptureNum(const char* key, float def) const {
        const auto it = m_Capture.kv.find(key);
        return it != m_Capture.kv.end() && !it->second.empty() ? static_cast<float>(std::atof(it->second.c_str())) : def;
    }

    static float CapEase(float x) { x = std::clamp(x, 0.0f, 1.0f); return x * x * (3.0f - 2.0f * x); }

    void GameLayer::CaptureStop() {
        auto& C = m_Capture;
        if (C.pipe) {
            const int rc = pclose(C.pipe);
            C.pipe = nullptr;
            const std::string out = CaptureKey("out", "ripresa.mp4");
            std::error_code ec;
            if (rc == 0) std::filesystem::rename(out + ".part.mp4", out, ec);
            SUN_CORE_INFO("[riprese] {0}: {1} fotogrammi, ffmpeg {2}", out, C.written, rc);
        }
        C.recording = false;
        C.stage = 2;
        if (GLFWwindow* w = glfwGetCurrentContext()) glfwSetWindowShouldClose(w, 1);
    }

    void GameLayer::CaptureFrame() {
        auto& C = m_Capture;
        GLFWwindow* win = glfwGetCurrentContext();
        int w = 0, h = 0; if (win) glfwGetFramebufferSize(win, &w, &h);
        if (w <= 0 || h <= 0) return;
        if (!C.pipe) {
            C.w = w; C.h = h;
            const std::string out = CaptureKey("out", "ripresa.mp4");
            char cmd[1024];
            std::snprintf(cmd, sizeof(cmd),
                "ffmpeg -y -loglevel error -f rawvideo -pix_fmt rgb24 -s %dx%d -r %d -i - -vf vflip "
                "-c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p \"%s.part.mp4\"",
                w, h, static_cast<int>(CaptureNum("fps", 30.0f)), out.c_str());
            C.pipe = popen(cmd, "w");
            if (!C.pipe) { SUN_CORE_ERROR("[riprese] ffmpeg non parte"); CaptureStop(); return; }
        }
        if (w != C.w || h != C.h) return;
        static std::vector<unsigned char> px;
        px.resize(static_cast<size_t>(w) * h * 3);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, 0);
        glReadBuffer(GL_BACK);
        glPixelStorei(GL_PACK_ALIGNMENT, 1);
        glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, px.data());
        std::fwrite(px.data(), 1, px.size(), C.pipe);
        ++C.written;
    }

    void GameLayer::UpdateCapture(float dt) {
        auto& C = m_Capture;
        if (C.stage == 0) {
            const char* script = std::getenv("SUN_CAPTURE");
            if (!script || !*script) { C.stage = -1; return; }
            if (m_GameState != GameState::MainMenu || ++C.frames < 40) return;
            std::ifstream in(script);
            std::string line;
            while (std::getline(in, line)) {
                if (line.empty() || line[0] == '#') continue;
                const size_t eq = line.find('=');
                if (eq == std::string::npos) continue;
                C.kv[line.substr(0, eq)] = line.substr(eq + 1);
            }
            C.warmup = CaptureNum("warmup", 3.0f);
            C.seconds = CaptureNum("seconds", 6.0f);
            C.slowmo = CaptureNum("slowmo", 1.0f);
            if (C.kv.count("quality")) CaptureApplyGraphicsPreset(m_DeferredRenderer, static_cast<int>(CaptureNum("quality", 3.0f)));
            C.active = true;
            C.t = -C.warmup;
            m_UseAnimatedPlayer = true;   // corpi veri, non i cuboni delle hitbox
            // roster=Nome:unita';Nome:unita';...  la squadra del garage (dotazione di base); energy= e stone= le valute
            if (C.kv.count("roster")) {
                m_PlayerRoster.clear();
                std::stringstream rs(CaptureKey("roster"));
                std::string item;
                while (std::getline(rs, item, ';')) {
                    const size_t colon = item.find(':');
                    if (colon == std::string::npos || !BlueprintManager::Get().GetUnit(item.substr(colon + 1))) continue;
                    TrainedUnit u{ item.substr(0, colon), item.substr(colon + 1), glm::vec4(0.42f, 0.36f, 0.30f, 1.0f) };
                    u.ApplyDefaultLoadout();
                    m_PlayerRoster.push_back(u);
                }
                m_SelectedSquadIndices.clear();
                for (int i = 0; i < static_cast<int>(m_PlayerRoster.size()) && i < 5; ++i) m_SelectedSquadIndices.push_back(i);
                m_SelectedVaultIndex = static_cast<int>(CaptureNum("select", 0.0f));
                // armi forzate sull'unita' scelta del garage: rprimary=, rsecondary=, rmelee= (rslot=1 la mette in mano)
                if (m_SelectedVaultIndex >= 0 && m_SelectedVaultIndex < static_cast<int>(m_PlayerRoster.size())) {
                    TrainedUnit& ru = m_PlayerRoster[m_SelectedVaultIndex];
                    if (C.kv.count("rprimary")) ru.primaryWeaponId = CaptureKey("rprimary");
                    if (C.kv.count("rsecondary")) ru.secondaryWeaponId = CaptureKey("rsecondary");
                    if (C.kv.count("rmelee")) ru.meleeWeaponId = CaptureKey("rmelee");
                }
                if (m_SelectedVaultIndex >= 0 && m_SelectedVaultIndex < static_cast<int>(m_PlayerRoster.size())) ApplyUnitVisuals(m_PlayerRoster[m_SelectedVaultIndex]);   // anteprima del garage
            }
            // aggr=2:0,3:0,4:1  aggregati (posto nel roster : posto del capo)
            if (C.kv.count("aggr")) {
                EnsureUnitUids();
                std::stringstream as(CaptureKey("aggr"));
                std::string item;
                while (std::getline(as, item, ',')) {
                    const size_t colon = item.find(':');
                    if (colon == std::string::npos) continue;
                    const int a = std::atoi(item.c_str()), l = std::atoi(item.c_str() + colon + 1);
                    if (a >= 0 && l >= 0 && a < static_cast<int>(m_PlayerRoster.size()) && l < static_cast<int>(m_PlayerRoster.size()))
                        m_PlayerRoster[a].aggregateOf = m_PlayerRoster[l].uid;
                }
            }
            if (C.kv.count("energy")) m_Profile.energy = static_cast<int64_t>(CaptureNum("energy", 0.0f));
            if (C.kv.count("stone")) m_Profile.blackStone = static_cast<int64_t>(CaptureNum("stone", 0.0f));
            if (CaptureKey("mode", "battle") == "menu") {
                static const std::map<std::string, MenuTab> tabs = {
                    { "garage", MenuTab::StasisVault }, { "deploy", MenuTab::Deployment }, { "research", MenuTab::Research },
                    { "shop", MenuTab::Shop }, { "showcase", MenuTab::Showcase }, { "servers", MenuTab::Servers },
                    { "story", MenuTab::Story }, { "store", MenuTab::Storehouse }, { "codex", MenuTab::Codex }, { "home", MenuTab::Home } };
                const auto it = tabs.find(CaptureKey("tab", "garage"));
                m_CurrentTab = it != tabs.end() ? it->second : MenuTab::StasisVault;
                if (C.kv.count("faction")) m_ResearchFactionTab = CaptureKey("faction");
                if (C.kv.count("codex")) m_CodexCategory = static_cast<int>(CaptureNum("codex", 0.0f));
                if (C.kv.count("customize")) {   // customize=<scheda>: la personalizzazione dell'unita' scelta
                    m_ShowCustomizeModal = true; m_CustomizeMainTab = static_cast<int>(CaptureNum("customize", 0.0f));
                    m_CustomizeHasBackup = false; m_CustomizeZoom = 1.0f;
                }
                if (C.kv.count("options")) m_ShowOptionsMenu = true;
                if (C.kv.count("deploystep")) m_DeployStep = static_cast<int>(CaptureNum("deploystep", 0.0f));
                if (C.kv.count("event")) m_SelectedEventIndex = static_cast<int>(CaptureNum("event", 3.0f));
                // presets=Nome:0,1,2;Altro:1,3  squadre salvate (posti nel roster); la prima viene caricata
                if (C.kv.count("presets")) {
                    EnsureUnitUids();
                    m_Profile.squadPresets = nlohmann::json::array();
                    std::stringstream ps(CaptureKey("presets"));
                    std::string item;
                    while (std::getline(ps, item, ';')) {
                        const size_t colon = item.find(':');
                        if (colon == std::string::npos) continue;
                        nlohmann::json units = nlohmann::json::array();
                        std::stringstream us(item.substr(colon + 1));
                        std::string n;
                        while (std::getline(us, n, ',')) {
                            const int i = std::atoi(n.c_str());
                            if (i >= 0 && i < static_cast<int>(m_PlayerRoster.size())) units.push_back(m_PlayerRoster[i].uid);
                        }
                        m_Profile.squadPresets.push_back({ {"name", item.substr(0, colon)}, {"units", units} });
                    }
                    if (!m_Profile.squadPresets.empty()) LoadSquadPreset(0);
                }
                C.stage = 1;
                SUN_CORE_INFO("[riprese] menu {0}", CaptureKey("tab", "garage"));
                return;
            }
            TrainedUnit me{ "Regista", "kingship_recruit", glm::vec4(0.5f) };
            me.ApplyDefaultLoadout();
            m_PlayerRoster.push_back(me);
            m_SelectedSquadIndices = { static_cast<int>(m_PlayerRoster.size()) - 1 };
            m_SelectedVaultIndex = m_SelectedSquadIndices[0];
            m_SelectedMapId = CaptureKey("map", "vsbot_trincee");
            m_SelectedEventIndex = 1;
            StartDeployment(0);
            C.stage = 3;   // al prossimo fotogramma: le squadre
            return;
        }
        if (C.stage == 3) {
            if (m_GameState != GameState::Gameplay) return;
            auto center = [&](int team) {
                const std::string at = CaptureKey(team == 0 ? "at0" : "at1");
                if (!at.empty()) { float x = 0, z = 0; std::sscanf(at.c_str(), "%f,%f", &x, &z); return glm::vec3(x, 0.0f, z); }
                const auto& pts = team == 0 ? m_CurrentMapData.playerSpawnPoints : m_CurrentMapData.enemySpawnPoints;
                return pts.empty() ? glm::vec3(team == 0 ? -20.0f : 20.0f, 0.0f, 0.0f) : pts[0];
            };
            const glm::vec3 c0 = center(0), c1 = center(1);
            const float spacing = CaptureNum("spacing", 1.8f);
            for (int team = 0; team < 2; ++team) {
                const glm::vec3 c = team == 0 ? c0 : c1, other = team == 0 ? c1 : c0;
                glm::vec3 fwd = other - c; fwd.y = 0.0f;
                fwd = glm::length(fwd) > 0.1f ? glm::normalize(fwd) : glm::vec3(0, 0, -1);
                const glm::vec3 side(-fwd.z, 0.0f, fwd.x);
                const float yaw = glm::degrees(std::atan2(-fwd.x, -fwd.z));
                std::vector<std::string> ids;
                std::stringstream ss(CaptureKey(team == 0 ? "team0" : "team1"));
                std::string item;
                while (std::getline(ss, item, ',')) {
                    int n = 1; const size_t star = item.find('*');
                    if (star != std::string::npos) { n = std::max(1, std::atoi(item.c_str() + star + 1)); item = item.substr(0, star); }
                    if (!BlueprintManager::Get().GetUnit(item)) { SUN_CORE_ERROR("[riprese] unita' sconosciuta {0}", item); continue; }
                    for (int i = 0; i < n; ++i) ids.push_back(item);
                }
                const int perRow = std::max(1, static_cast<int>(std::ceil(std::sqrt(static_cast<float>(ids.size()) * 2.0f))));
                for (size_t i = 0; i < ids.size(); ++i) {
                    const int row = static_cast<int>(i) / perRow, col = static_cast<int>(i) % perRow;
                    glm::vec3 p = c + side * ((col - (perRow - 1) * 0.5f) * spacing) - fwd * (row * spacing);
                    p.y = GetGroundHeightAt(m_Scene, p + glm::vec3(0, 6.0f, 0), p.y + 8.0f).value_or(c.y);
                    TrainedUnit u{ ids[i], ids[i], glm::vec4(0.55f, 0.5f, 0.45f, 1.0f) };
                    u.ApplyDefaultLoadout();
                    // armi forzate per la prova (anche quelle non assegnate a nessuno): primary0=, secondary1=, melee0=
                    const std::string tn = std::to_string(team);
                    if (C.kv.count("primary" + tn)) u.primaryWeaponId = CaptureKey(("primary" + tn).c_str());
                    if (C.kv.count("secondary" + tn)) u.secondaryWeaponId = CaptureKey(("secondary" + tn).c_str());
                    if (C.kv.count("melee" + tn)) u.meleeWeaponId = CaptureKey(("melee" + tn).c_str());
                    if (C.kv.count("equip" + tn)) u.equipmentSlots[0] = CaptureKey(("equip" + tn).c_str());   // equipaggiamento in prova
                    const entt::entity e = SpawnBot(u, team, p, yaw, -1);
                    if (e != entt::null) C.team[team].push_back(e);
                    // capacita' di tiro forzata per la prova (accuracy0=100): un bot che non sbaglia mostra la meccanica
                    if (e != entt::null && C.kv.count("accuracy" + tn))
                        if (auto* st = m_Scene.GetRegistry().try_get<UnitStatsComponent>(e)) st->accuracySkill = CaptureNum(("accuracy" + tn).c_str(), st->accuracySkill);
                }
            }
            m_BotAI.SetTeamBases(c0, c1);
            // gear=smoke,fire,flare,wire,trap: effetti degli equipaggiamenti di campo stesi fra le due squadre (prova)
            if (C.kv.count("gear")) {
                const glm::vec3 mid = (c0 + c1) * 0.5f;
                glm::vec3 dv = c1 - c0; dv.y = 0.0f; dv = glm::length(dv) > 0.1f ? glm::normalize(dv) : glm::vec3(0, 0, -1);
                const glm::vec3 side(-dv.z, 0.0f, dv.x);
                std::stringstream gs(CaptureKey("gear")); std::string g; int k = 0;
                while (std::getline(gs, g, ',')) {
                    glm::vec3 p = mid + side * ((k - 1.5f) * 4.0f); ++k;
                    p.y = GetGroundHeightAt(m_Scene, p + glm::vec3(0, 6.0f, 0), p.y + 8.0f).value_or(mid.y);
                    if (g == "smoke") FieldGear::Detonate(m_Scene, "smoke", p, entt::null, 0, 5.0f, 30.0f, 0.0f);
                    else if (g == "fire") FieldGear::Detonate(m_Scene, "fire", p, entt::null, 0, 3.0f, 30.0f, 18.0f);
                    else if (g == "flare") FieldGear::Detonate(m_Scene, "flare", p, entt::null, 0, 18.0f, 30.0f, 0.0f);
                    else if (const auto* bp = BlueprintManager::Get().GetWeapon(g == "wire" ? "barbed_wire_roll" : g)) {
                        EnsureWeaponMesh(bp->id);   // il modello vero si carica quando serve
                        if (bp->equipment_type == "barbed_wire") {
                            const entt::entity w = FieldGear::PlaceWire(m_Scene, entt::null, 0, *bp, p);
                            m_Scene.GetRegistry().emplace<MeshComponent>(w, 0u);
                            auto& cc = m_Scene.GetRegistry().emplace<ColorComponent>(w); cc.Color = cc.BaseColor = glm::vec4(0.5f);
                            if (const BlockModel* m = m_BlockModels.Find(bp->id)) { m_Scene.GetRegistry().emplace<BlockModelComponent>(w, BlockModelComponent{ m }); m_Scene.GetRegistry().get<TransformComponent>(w).Scale = glm::vec3(1.4f, 1.0f, 3.5f); }
                        }
                        else if (bp->equipment_type == "landmine") Explosives::PlaceMine(m_Scene, entt::null, *bp, p, 0.0f, &m_BlockModels);
                    }
                }
            }
            SUN_CORE_INFO("[riprese] {0} contro {1} su {2}", C.team[0].size(), C.team[1].size(), m_SelectedMapId);
            C.stage = 1;
            return;
        }
        if (C.stage != 1) return;
        // il giocatore: sotto la mappa, senza squadra, intoccabile
        auto& reg = m_Scene.GetRegistry();
        if (CaptureKey("mode", "battle") != "menu" && m_GameState == GameState::Gameplay && reg.valid(m_PlayerEntity)) {   // tornati al garage (tomenu) resta dov'e'
            if (reg.all_of<TeamComponent>(m_PlayerEntity)) reg.remove<TeamComponent>(m_PlayerEntity);
            if (auto* hp = reg.try_get<HealthComponent>(m_PlayerEntity)) hp->currentHealth = hp->maxHealth;
            const glm::vec3 hide(0.0f, -60.0f, 0.0f);
            if (auto* tr = reg.try_get<TransformComponent>(m_PlayerEntity)) tr->Position = hide;
            m_PhysicsSystem.SetBodyPosition(m_Scene, m_PlayerEntity, hide);
        }
        // prova dell'arpione (tether=1): al primo fotogramma il primo della squadra 0 ha gia' infilzato il primo della 1
        static bool s_TetherDone = false;   // una ripresa per avvio del gioco: la prova si fa una volta
        if (C.kv.count("tether") && !s_TetherDone && C.t >= -0.2f && !C.team[0].empty() && !C.team[1].empty()) {
            s_TetherDone = true;
            const entt::entity s = C.team[0][0], tg = C.team[1][0];
            if (reg.valid(s) && reg.valid(tg)) {
                const auto& st = reg.get<TransformComponent>(s); const auto& tt = reg.get<TransformComponent>(tg);
                HarpoonTetherComponent hp; hp.target = tg;
                hp.anchorLocal = glm::vec3(0.0f, 1.15f, -0.1f); hp.dirLocal = glm::vec3(0.0f, 0.0f, 1.0f);
                hp.muzzleLocal = glm::vec3(0.25f, 1.35f, -1.0f);
                hp.length = glm::length(glm::vec2(tt.Position.x - st.Position.x, tt.Position.z - st.Position.z)) + 0.3f;
                if (const auto* w = BlueprintManager::Get().GetWeapon(reg.get<InventoryComponent>(s).GetActiveWeaponId()); w && w->harpoon) { hp.reelSpeed = w->harpoon_reel_speed; hp.maxLength = w->harpoon_max_length; }
                reg.emplace_or_replace<HarpoonTetherComponent>(s, hp);
                SUN_CORE_INFO("[arpione] prova: infilzato d'ufficio a {0:.1f} m", hp.length);
            }
        }
        if (C.kv.count("look")) {   // prova della resa (vedi in cima): si riapplica a ogni fotogramma, cosi' vince sul profilo
            Atmosphere& a = m_DeferredRenderer.GetAtmosphere();
            std::stringstream ls(CaptureKey("look"));
            std::string item;
            while (std::getline(ls, item, ',')) {
                const size_t c = item.find(':');
                if (c == std::string::npos) continue;
                const std::string k = item.substr(0, c);
                const float v = std::strtof(item.c_str() + c + 1, nullptr);
                if (k == "key") m_DeferredRenderer.GetAutoExposure().SetKeyValue(v);
                else if (k == "fog") a.fogDensity = v;
                else if (k == "fogr") a.fogColor.r = v; else if (k == "fogg") a.fogColor.g = v; else if (k == "fogb") a.fogColor.b = v;
                else if (k == "sat") a.saturation = v;
                else if (k == "con") a.contrast = v;
                else if (k == "black") a.blackPoint = v;
                else if (k == "hdri") a.hdriIntensity = v;
                else if (k == "vig") a.vignette = v;
            }
        }
        if (C.kv.count("vfxtest")) {   // prova degli effetti dei colpi (vedi in cima)
            static float s_Next = 0.0f; static int s_N = 0;
            if (C.t >= s_Next) {
                s_Next = C.t + 0.3f;
                const std::string at = CaptureKey("vfxtest");
                const size_t c = at.find(',');
                const glm::vec3 o(std::strtof(at.c_str(), nullptr), 0.0f, c == std::string::npos ? 0.0f : std::strtof(at.c_str() + c + 1, nullptr));
                static const WeaponFx guns[3] = { WeaponFx::Ballistic, WeaponFx::Shotgun, WeaponFx::Sniper };
                VfxEvent mz; mz.kind = VfxKind::Muzzle; mz.fx = guns[s_N % 3]; mz.pos = o + glm::vec3(0.0f, 1.4f, 0.0f); mz.dir = glm::vec3(0.0f, 0.0f, 1.0f);
                EmitVfx(mz);
                for (int k = 0; k < 5; ++k) {
                    VfxEvent h; h.kind = VfxKind::SurfaceHit; h.variant = k; h.fx = guns[s_N % 3];
                    h.scale = s_N % 3 == 1 ? 0.5f : (s_N % 3 == 2 ? 2.0f : 1.0f);
                    const bool ground = k == 0 || k == 4;
                    h.pos = o + glm::vec3(-3.0f + 1.5f * k, ground ? 0.02f : 1.0f, 4.0f);
                    h.dir = ground ? glm::vec3(0.0f, 1.0f, 0.0f) : glm::vec3(0.0f, 0.0f, -1.0f);
                    EmitVfx(h);
                }
                for (int k = 0; k < 2; ++k) {   // e due colpi su un corpo: carne e corazza
                    VfxEvent u; u.kind = VfxKind::UnitHit; u.variant = k; u.fx = guns[s_N % 3]; u.flag = s_N % 4 == 3;
                    u.scale = 1.0f; u.pos = o + glm::vec3(-1.0f + 2.0f * k, 1.3f, 2.5f); u.dir = glm::vec3(0.0f, 0.0f, 1.0f);
                    EmitVfx(u);
                }
                ++s_N;
            }
        }
        if (C.kv.count("logpos")) {   // diagnostica: dove sono il giocatore e la telecamera
            static float s_Next = 0.0f;
            if (C.t >= s_Next && m_Scene.GetRegistry().valid(m_PlayerEntity)) {
                s_Next = C.t + 0.5f;
                const glm::vec3 p = m_Scene.GetRegistry().get<TransformComponent>(m_PlayerEntity).Position;
                const glm::vec3 c = glm::vec3(glm::inverse(m_Camera.GetView())[3]);
                SUN_CORE_INFO("[riprese] t={0:.1f} stato={1} giocatore=({2:.1f},{3:.1f},{4:.1f}) camera=({5:.1f},{6:.1f},{7:.1f})", C.t, static_cast<int>(m_GameState), p.x, p.y, p.z, c.x, c.y, c.z);
            }
        }
        if (C.kv.count("tomenu") && m_GameState == GameState::Gameplay && C.t >= CaptureNum("tomenu", 1.0f)) {   // prova del ritorno al garage
            m_GameState = GameState::MainMenu; m_CurrentTab = MenuTab::StasisVault;
        }
        if (C.kv.count("shottest")) {   // colpi lenti in volo (plasma, razzo, gravita', laser) da x,z verso +x: la loro luce
            static float s_NextShot = 0.0f; static int s_Shot = 0;
            if (C.t >= s_NextShot) {
                s_NextShot = C.t + 0.5f;
                const std::string at = CaptureKey("shottest");
                const size_t c = at.find(',');
                const glm::vec3 o(std::strtof(at.c_str(), nullptr), 1.5f, c == std::string::npos ? 0.0f : std::strtof(at.c_str() + c + 1, nullptr));
                static const WeaponFx fxs[4] = { WeaponFx::Plasma, WeaponFx::Explosive, WeaponFx::Gravity, WeaponFx::Laser };
                static const glm::vec4 cols[4] = { { 0.3f, 0.7f, 1.0f, 1.0f }, { 1.0f, 0.45f, 0.1f, 1.0f }, { 0.6f, 0.3f, 1.0f, 1.0f }, { 1.0f, 0.1f, 0.1f, 1.0f } };
                const int i = s_Shot++ % 4;
                const entt::entity te = m_Scene.GetRegistry().create();
                auto& tr = m_Scene.GetRegistry().emplace<TrailRequestComponent>(te);
                tr.start = o; tr.end = o + glm::vec3(14.0f, 0.0f, 0.0f); tr.color = cols[i]; tr.fx = static_cast<int>(fxs[i]);
                tr.isBeam = fxs[i] == WeaponFx::Laser; tr.travelTime = fxs[i] == WeaponFx::Laser ? 0.25f : 0.6f; tr.totalLife = tr.travelTime + 0.05f;
            }
        }
        C.t += dt;
        if (!C.recording && C.t >= 0.0f) { C.recording = true; SUN_CORE_INFO("[riprese] si gira"); }
        if (C.recording && C.t >= C.seconds) CaptureStop();   // C.t conta il tempo della ripresa (il rallentatore agisce dopo)
    }

    void GameLayer::CaptureCamera(float dt) {
        auto& C = m_Capture;
        auto& reg = m_Scene.GetRegistry();
        const float rt = std::max(0.0f, C.t);   // tempo della ripresa (non del gioco)
        const float u = CapEase(rt / std::max(0.1f, C.seconds));
        auto alive = [&](entt::entity e) {
            if (!reg.valid(e) || reg.all_of<CorpseComponent>(e)) return false;
            const auto* h = reg.try_get<HealthComponent>(e);
            return h && h->currentHealth > 0.0f;
        };
        auto pos = [&](entt::entity e) { return reg.get<TransformComponent>(e).Position; };
        const std::string mode = CaptureKey("cam", "orbit");
        const std::string focusKey = CaptureKey("focus", "all");
        entt::entity subject = entt::null;
        glm::vec3 want(0.0f);
        bool have = false;
        if (focusKey.rfind("unit:", 0) == 0) {
            int team = 0, idx = 0; std::sscanf(focusKey.c_str() + 5, "%d:%d", &team, &idx);
            team = std::clamp(team, 0, 1);
            const auto& v = C.team[team];
            // se l'unita' scelta e' morta, la camera passa alla prossima viva della stessa squadra
            for (size_t k = 0; k < v.size(); ++k) { const entt::entity e = v[(idx + k) % v.size()]; if (alive(e)) { subject = e; break; } }
            if (subject != entt::null) { want = pos(subject); have = true; }
        }
        else if (focusKey == "fight") {
            float best = 1e9f;
            for (auto a : C.team[0]) if (alive(a)) for (auto b : C.team[1]) if (alive(b)) {
                const float d = glm::distance(pos(a), pos(b));
                if (d < best) { best = d; want = (pos(a) + pos(b)) * 0.5f; have = true; }
            }
        }
        else if (focusKey == "team0" || focusKey == "team1" || focusKey == "all") {
            int n = 0; glm::vec3 sum(0.0f);
            for (int team = 0; team < 2; ++team) {
                if ((focusKey == "team0" && team != 0) || (focusKey == "team1" && team != 1)) continue;
                for (auto e : C.team[team]) if (alive(e)) { sum += pos(e); ++n; }
            }
            if (n > 0) { want = sum / static_cast<float>(n); have = true; }
        }
        else if (focusKey.find(',') != std::string::npos) {
            std::sscanf(focusKey.c_str(), "%f,%f,%f", &want.x, &want.y, &want.z); have = true;
        }
        if (!have) want = C.focusInit ? C.focus : glm::vec3(0.0f);
        if (focusKey.find(',') == std::string::npos) want.y += CaptureNum("lift", 1.2f);
        const float k = 1.0f - std::exp(-CaptureNum("smooth", 2.0f) * dt);
        if (!C.focusInit) { C.focus = want; C.focusInit = true; }
        else C.focus += (want - C.focus) * k;
        if (C.t < -0.5f * C.warmup) C.focus = want;   // nella preparazione la camera e' gia' al suo posto

        if (mode == "path") {
            struct Key { float t, x, y, z, yaw, pitch, dist; };
            std::vector<Key> keys;
            std::stringstream ss(CaptureKey("keys"));
            std::string item;
            while (std::getline(ss, item, ';')) {
                Key kk{}; if (std::sscanf(item.c_str(), "%f %f %f %f %f %f %f", &kk.t, &kk.x, &kk.y, &kk.z, &kk.yaw, &kk.pitch, &kk.dist) == 7) keys.push_back(kk);
            }
            if (keys.empty()) return;
            size_t i = 0; while (i + 1 < keys.size() && rt > keys[i + 1].t) ++i;
            const Key& a = keys[i]; const Key& b = keys[std::min(i + 1, keys.size() - 1)];
            const float f = b.t > a.t ? CapEase((rt - a.t) / (b.t - a.t)) : 0.0f;
            auto L = [&](float p, float q) { return p + (q - p) * f; };
            m_Camera.SetCameraOffsets(0.0f, 0.0f, L(a.dist, b.dist));
            m_Camera.SetTarget(glm::vec3(L(a.x, b.x), L(a.y, b.y), L(a.z, b.z)), L(a.yaw, b.yaw));
            m_Camera.SetPitch(L(a.pitch, b.pitch));
            m_Camera.SetYawOffset(0.0f);
            return;
        }
        const float pitch = CaptureNum("pitch", -15.0f), pitch1 = CaptureNum("pitch1", pitch);
        const float dist = CaptureNum("dist", 8.0f), dist1 = CaptureNum("dist1", dist);
        float yaw = CaptureNum("yaw0", 0.0f) + CaptureNum("yawspeed", 0.0f) * rt;
        if (mode == "shoulder" && subject != entt::null) {
            const float aim = reg.get<TransformComponent>(subject).AimYaw;
            if (!C.camYawInit || C.t < 0.0f) { C.camYaw = aim; C.camYawInit = true; }
            float d = std::fmod(aim - C.camYaw + 540.0f, 360.0f) - 180.0f;
            C.camYaw += d * (1.0f - std::exp(-CaptureNum("turn", 2.5f) * dt));
            yaw = C.camYaw + CaptureNum("yaw0", 0.0f);
        }
        m_Camera.SetCameraOffsets(CaptureNum("shoulder", 0.0f), CaptureNum("height", 0.0f), dist + (dist1 - dist) * u);
        m_Camera.SetTarget(C.focus, yaw);
        m_Camera.SetPitch(pitch + (pitch1 - pitch) * u);
        m_Camera.SetYawOffset(0.0f);
    }
}
