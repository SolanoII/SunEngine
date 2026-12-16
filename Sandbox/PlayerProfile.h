#pragma once

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>
#include <nlohmann/json.hpp>

namespace SunEngine {

    // Profilo locale del giocatore: impostazioni, valute, esperienza e roster.
    // Salvato come JSON in %APPDATA%\ProjectSunCollector\profile.json (Linux/macOS: ~/.local/share/...),
    // cosi' sopravvive a una ricompilazione/pulizia della cartella di build.
    //
    // ATTENZIONE: e' un file locale, quindi modificabile dal giocatore. Va bene per energia, exp e
    // impostazioni; la "Pietra Nera" (valuta a pagamento) e' qui solo un SALDO segnaposto. Quando ci
    // sara' un acquisto reale il saldo dovra' vivere lato server.
    struct PlayerProfile {
        // 2 = punti studio ed energia in migliaia (un'uccisione vecchia = 1000): i profili v1 vengono moltiplicati x1000
        static constexpr int kVersion = 2;

        // --- Impostazioni ---
        int   resolutionIdx = 0;
        bool  fullscreen = false;
        float volumeSFX = 0.8f;
        float volumeVoice = 0.8f;
        float volumeMusic = 0.8f;
        float volumeMaster = 1.0f;
        std::uint64_t netId = 0;        // identificativo in rete (casuale, creato al primo avvio)
        std::string netName;            // nome mostrato ai compagni di squadra
        std::string netServer;          // server d'incontro ("indirizzo[:porta]"), vuoto = solo rete locale
        float cameraShake = 1.0f;       // scossoni della telecamera (0 = spenti)
        bool  hitStop = true;           // fermo-immagine sui colpi di mischia
        bool  animatedPlayer = false;   // false = personaggio a cuboni, true = modello animato FBX
        float uiScale = 1.0f;           // scala dell'interfaccia sopra quella automatica della risoluzione (0.7 .. 1.4)
        bool  gfxSSAO = true;           // occlusione ambientale
        bool  gfxFXAA = true;           // antialiasing
        bool  gfxAtmosphere = true;     // cielo, nebbia, polvere, correzione colore
        bool  gfxAutoDone = false;      // qualita' grafica gia' scelta in base alla scheda video (primo avvio)
        bool  sphereGiven = false;      // la Sfera (unita' di prova che impugna ogni arma) e' gia' arrivata nel garage
        bool  welcomeSeen = false;      // benvenuto del primo avvio gia' chiuso (si riapre da Opzioni -> Guida rapida)
        bool  playedOnce = false;       // ha gia' giocato almeno una partita: il pulsante GIOCA smette di pulsare
        // Aspetti trasmogrificati da mostrare: 0 tutti, 1 tutti tranne quelli degli avversari, 2 solo i miei, 3 nessuno
        // (si vede l'equipaggiamento com'e' davvero)
        int   lookMode = 0;
        // Tutte le altre regolazioni grafiche (qualita', ombre, pelle, sporco, materiali, atmosfera): le scrive e le
        // legge il GameLayer, qui restano un oggetto JSON (il profilo non conosce il renderer).
        nlohmann::json graphics = nlohmann::json::object();

        // --- Valute ---
        int64_t energy = 0;       // valuta principale: a fine partita meta' dei punti studio guadagnati
        int64_t blackStone = 0;   // "Pietra Nera": valuta premium (a pagamento)
        bool vip = false;         // VIP (negozio, 1000 Pietra Nera): +25% di punti studio ed energia a fine partita
        int  garageUpgrades = 0;  // ampliamenti del garage comprati nel negozio (+5 posti ciascuno)
        int64_t sunShards = 0;    // "Schegge di Sole": valuta dell'Incursione Profonda (personaggi della modalita')
        // Incursione Profonda: personaggi sbloccati ("chars"), quanti ne hai comprati ("bought", per il prezzo),
        // oggetti trovati almeno una volta ("almanac"), record per personaggio ("best"). Lo legge il GameLayer.
        nlohmann::json incursion = nlohmann::json::object();

        // --- Progressione ---
        // Punti studio per TIPO di unita' (id blueprint): si guadagnano giocando con quell'unita' e si
        // spendono per sbloccare la ricerca dei suoi "figli" nell'albero (come l'XP in World of Tanks).
        std::unordered_map<std::string, int64_t> studyPoints;
        std::set<std::string> researchedNodes;   // id dei nodi dell'albero di ricerca gia' sbloccati
        std::unordered_map<std::string, int64_t> weaponExp;   // id blueprint arma -> exp
        // Aspetti sbloccati (trasmogrificazione): id base degli oggetti comprati o avuti in dotazione. Restano per sempre,
        // anche se l'oggetto si rompe, si perde o si vende, e si usano gratis.
        std::set<std::string> looksOwned;
        nlohmann::json story = nlohmann::json::object();      // PVE-STORY: capitoli finiti e record (li legge il GameLayer)

        // --- Selezioni del garage ---
        std::vector<int> squadIndices;
        // Squadre salvate: [{"name":..., "units":[uid dell'unita', ...]}]. La stessa unita' puo' stare in piu' squadre.
        nlohmann::json squadPresets = nlohmann::json::array();
        int activeSquadPreset = -1;   // squadra salvata da cui viene quella in uso (-1 = nessuna)
        std::string selectedMapId;
        int selectedEventIndex = 0;

        // Roster serializzato da GameLayer (array di oggetti): il profilo non conosce TrainedUnit.
        nlohmann::json roster = nlohmann::json::array();
        // Magazzino: esemplari degli oggetti (rarita', condizione, tratti), scritti e letti dal GameLayer
        nlohmann::json inventory = nlohmann::json::array();
        uint64_t nextItemUid = 1;

        // ---------------------------------------------------------------
        static std::filesystem::path GetProfilePath() {
            std::string base;
#ifdef _WIN32
            char* buf = nullptr; size_t len = 0;
            if (_dupenv_s(&buf, &len, "APPDATA") == 0 && buf) { base = buf; free(buf); }
#else
            if (const char* home = std::getenv("HOME")) base = std::string(home) + "/.local/share";
#endif
            if (base.empty()) return std::filesystem::path("SaveData") / "profile.json";
            const std::filesystem::path dir = std::filesystem::path(base) / "ProjectSunCollector";
            // Il progetto aveva un altro nome (cartella ProjectTrazyn): la prima volta copia il vecchio profilo nella cartella nuova,
            // cosi' roster, valute e impostazioni non si perdono (la cartella vecchia resta come copia di sicurezza).
            const std::filesystem::path oldFile = std::filesystem::path(base) / "ProjectTrazyn" / "profile.json";
            std::error_code ec;
            if (!std::filesystem::exists(dir / "profile.json", ec) && std::filesystem::exists(oldFile, ec)) {
                std::filesystem::create_directories(dir, ec);
                std::filesystem::copy_file(oldFile, dir / "profile.json", ec);
            }
            return dir / "profile.json";
        }

        nlohmann::json ToJson() const {
            nlohmann::json j;
            j["version"] = kVersion;
            j["settings"] = { {"resolutionIdx", resolutionIdx}, {"fullscreen", fullscreen},
                              {"volumeSFX", volumeSFX}, {"volumeVoice", volumeVoice}, {"volumeMusic", volumeMusic},
                              {"volumeMaster", volumeMaster},
                              {"animatedPlayer", animatedPlayer}, {"uiScale", uiScale},
                              {"gfxSSAO", gfxSSAO}, {"gfxFXAA", gfxFXAA}, {"gfxAtmosphere", gfxAtmosphere},
                              {"graphics", graphics}, {"gfxAutoDone", gfxAutoDone}, {"welcomeSeen", welcomeSeen}, {"sphereGiven", sphereGiven}, {"playedOnce", playedOnce},
                              {"cameraShake", cameraShake}, {"hitStop", hitStop}, {"lookMode", lookMode},
                              {"netId", std::to_string(netId)}, {"netName", netName}, {"netServer", netServer} };
            j["currency"] = { {"energy", energy}, {"blackStone", blackStone}, {"sunShards", sunShards} };
            j["shop"] = { {"vip", vip}, {"garageUpgrades", garageUpgrades} };
            // std::map per ottenere un ordine stabile (serve al confronto "e' cambiato qualcosa?")
            nlohmann::json w = nlohmann::json::object();
            std::vector<std::string> keys;
            for (const auto& kv : weaponExp) keys.push_back(kv.first);
            std::sort(keys.begin(), keys.end());
            for (const auto& k : keys) w[k] = weaponExp.at(k);
            j["weaponExp"] = w;
            nlohmann::json sp = nlohmann::json::object();
            std::vector<std::string> spKeys;
            for (const auto& kv : studyPoints) spKeys.push_back(kv.first);
            std::sort(spKeys.begin(), spKeys.end());
            for (const auto& k : spKeys) sp[k] = studyPoints.at(k);
            j["research"] = { {"studyPoints", sp}, {"researchedNodes", std::vector<std::string>(researchedNodes.begin(), researchedNodes.end())} };
            j["garage"] = { {"squadIndices", squadIndices}, {"selectedMapId", selectedMapId},
                            {"selectedEventIndex", selectedEventIndex}, {"squadPresets", squadPresets},
                            {"activeSquadPreset", activeSquadPreset} };
            j["roster"] = roster;
            j["inventory"] = inventory;
            j["nextItemUid"] = nextItemUid;
            j["story"] = story;
            j["incursion"] = incursion;
            j["looks"] = std::vector<std::string>(looksOwned.begin(), looksOwned.end());
            return j;
        }

        // Tollerante: campi mancanti = valori di default; valori fuori range = clamp.
        static PlayerProfile FromJson(const nlohmann::json& j) {
            PlayerProfile p;
            if (!j.is_object()) return p;
            auto clamp01 = [](float v) { return std::clamp(v, 0.0f, 1.0f); };
            if (j.contains("settings") && j["settings"].is_object()) {
                const auto& s = j["settings"];
                p.resolutionIdx = std::max(0, s.value("resolutionIdx", 0));
                p.fullscreen = s.value("fullscreen", false);
                p.volumeSFX = clamp01(s.value("volumeSFX", 0.8f));
                p.volumeVoice = clamp01(s.value("volumeVoice", 0.8f));
                p.volumeMusic = clamp01(s.value("volumeMusic", 0.8f));
                p.volumeMaster = clamp01(s.value("volumeMaster", 1.0f));
                p.animatedPlayer = s.value("animatedPlayer", false);
                p.uiScale = std::clamp(s.value("uiScale", 1.0f), 0.7f, 1.4f);
                p.gfxSSAO = s.value("gfxSSAO", true);
                p.gfxFXAA = s.value("gfxFXAA", true);
                p.gfxAtmosphere = s.value("gfxAtmosphere", true);
                if (s.contains("graphics") && s["graphics"].is_object()) p.graphics = s["graphics"];
                p.gfxAutoDone = s.value("gfxAutoDone", false);
                p.welcomeSeen = s.value("welcomeSeen", false);
                p.sphereGiven = s.value("sphereGiven", false);
                p.playedOnce = s.value("playedOnce", false);
                p.cameraShake = std::clamp(s.value("cameraShake", 1.0f), 0.0f, 1.5f);
                p.hitStop = s.value("hitStop", true);
                p.lookMode = std::clamp(s.value("lookMode", 0), 0, 3);
                {   // l'identificativo e' salvato come testo: un numero a 64 bit non sopravvive in tutti i lettori JSON
                    const std::string id = s.value("netId", std::string());
                    p.netId = id.empty() ? 0 : std::strtoull(id.c_str(), nullptr, 10);
                    p.netName = s.value("netName", std::string());
                    if (p.netName.size() > 24) p.netName.resize(24);
                    p.netServer = s.value("netServer", std::string());
                    if (p.netServer.size() > 90) p.netServer.resize(90);
                }
            }
            if (j.contains("currency") && j["currency"].is_object()) {
                p.energy = j["currency"].value("energy", static_cast<int64_t>(0));   // puo' essere negativa: debito del mantenimento (Vs Bot)
                p.blackStone = std::max<int64_t>(0, j["currency"].value("blackStone", 0));
                p.sunShards = std::max<int64_t>(0, j["currency"].value("sunShards", static_cast<int64_t>(0)));
            }
            if (j.contains("weaponExp") && j["weaponExp"].is_object()) {
                for (auto it = j["weaponExp"].begin(); it != j["weaponExp"].end(); ++it) {
                    if (it.value().is_number_integer()) p.weaponExp[it.key()] = std::max<int64_t>(0, it.value().get<int64_t>());
                }
            }
            if (j.contains("research") && j["research"].is_object()) {
                const auto& r = j["research"];
                if (r.contains("studyPoints") && r["studyPoints"].is_object()) {
                    for (auto it = r["studyPoints"].begin(); it != r["studyPoints"].end(); ++it) {
                        if (it.value().is_number_integer()) p.studyPoints[it.key()] = std::max<int64_t>(0, it.value().get<int64_t>());
                    }
                }
                if (r.contains("researchedNodes") && r["researchedNodes"].is_array()) {
                    for (const auto& v : r["researchedNodes"]) if (v.is_string()) p.researchedNodes.insert(v.get<std::string>());
                }
            }
            if (j.contains("shop") && j["shop"].is_object()) {
                p.vip = j["shop"].value("vip", false);
                p.garageUpgrades = std::max(0, j["shop"].value("garageUpgrades", 0));
            }
            if (j.contains("story") && j["story"].is_object()) p.story = j["story"];
            if (j.contains("incursion") && j["incursion"].is_object()) p.incursion = j["incursion"];
            if (j.contains("looks") && j["looks"].is_array())
                for (const auto& v : j["looks"]) if (v.is_string()) p.looksOwned.insert(v.get<std::string>());
            // Profilo salvato prima della scala x1000: energia e punti studio passano alle migliaia
            if (j.value("version", 1) < 2) {
                p.energy *= 1000;
                for (auto& kv : p.studyPoints) kv.second *= 1000;
            }
            if (j.contains("garage") && j["garage"].is_object()) {
                const auto& g = j["garage"];
                if (g.contains("squadIndices") && g["squadIndices"].is_array()) {
                    for (const auto& v : g["squadIndices"]) if (v.is_number_integer()) p.squadIndices.push_back(v.get<int>());
                }
                p.selectedMapId = g.value("selectedMapId", std::string());
                p.selectedEventIndex = std::max(0, g.value("selectedEventIndex", 0));
                if (g.contains("squadPresets") && g["squadPresets"].is_array()) p.squadPresets = g["squadPresets"];
                p.activeSquadPreset = g.value("activeSquadPreset", -1);
            }
            if (j.contains("roster") && j["roster"].is_array()) p.roster = j["roster"];
            if (j.contains("inventory") && j["inventory"].is_array()) p.inventory = j["inventory"];
            p.nextItemUid = std::max<uint64_t>(1, j.value("nextItemUid", static_cast<uint64_t>(1)));
            return p;
        }

        std::string Serialize() const { return ToJson().dump(2); }

        // Id rinominati (GameData/Research/id_migration.json, vecchio -> nuovo): li carica il GameLayer prima del
        // profilo. Al caricamento ogni stringa e ogni chiave del profilo uguale a un vecchio id diventa il nuovo
        // (unita' del roster, armi, armature, oggetti comprati, nodi ricercati, punti studio, esperienza delle armi).
        inline static std::unordered_map<std::string, std::string> s_IdMigration;
        static int MigrateIds(nlohmann::json& j) {
            int changed = 0;
            if (j.is_string()) {
                auto it = s_IdMigration.find(j.get_ref<const std::string&>());
                if (it != s_IdMigration.end()) { j = it->second; ++changed; }
            }
            else if (j.is_array()) {
                for (auto& v : j) changed += MigrateIds(v);
            }
            else if (j.is_object()) {
                nlohmann::json out = nlohmann::json::object();
                for (auto it = j.begin(); it != j.end(); ++it) {
                    std::string key = it.key();
                    if (auto m = s_IdMigration.find(key); m != s_IdMigration.end()) { key = m->second; ++changed; }
                    nlohmann::json v = it.value();
                    changed += MigrateIds(v);
                    if (out.contains(key) && out[key].is_number_integer() && v.is_number_integer())
                        out[key] = out[key].get<int64_t>() + v.get<int64_t>();   // due vecchi id sullo stesso nuovo: si sommano
                    else out[key] = std::move(v);
                }
                j = std::move(out);
            }
            return changed;
        }

        // false = nessun file (primo avvio) oppure file illeggibile. Un file corrotto viene messo da
        // parte come profile.corrupt.json (cosi' non va perso e non viene sovrascritto subito).
        static bool Load(PlayerProfile& out, const std::filesystem::path& path = GetProfilePath()) {
            std::error_code ec;
            if (!std::filesystem::exists(path, ec)) return false;
            try {
                std::ifstream in(path, std::ios::binary);
                nlohmann::json j = nlohmann::json::parse(in);
                if (!s_IdMigration.empty()) MigrateIds(j);
                out = FromJson(j);
                return true;
            }
            catch (...) {
                std::filesystem::path bad = path; bad.replace_filename("profile.corrupt.json");
                std::filesystem::rename(path, bad, ec);
                return false;
            }
        }

        // Scrittura atomica: file temporaneo + rename, cosi' un crash a meta' non lascia un JSON troncato.
        static bool WriteText(const std::string& text, const std::filesystem::path& path = GetProfilePath()) {
            std::error_code ec;
            std::filesystem::create_directories(path.parent_path(), ec);
            std::filesystem::path tmp = path; tmp += ".tmp";
            {
                std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
                if (!out) return false;
                out << text;
                if (!out.good()) return false;
            }
            std::filesystem::rename(tmp, path, ec);
            if (ec) {   // alcuni filesystem non sovrascrivono con rename
                std::filesystem::copy_file(tmp, path, std::filesystem::copy_options::overwrite_existing, ec);
                std::filesystem::remove(tmp);
                return !ec;
            }
            return true;
        }
    };

}
