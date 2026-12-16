// Rarita' degli oggetti e magazzino (regole e statistiche in ItemRarity.h).
//
// Ogni oggetto creato in officina (comprato dopo la ricerca), trovato come bottino o preso agli avversari e' un
// esemplare nel magazzino, con rarita', tratti e condizione. Le unita' lo equipaggiano dal garage; nel loro slot
// l'esemplare sta come "id#u<numero>#r..#c..#t..", e da quel testo il BlueprintManager ricava le statistiche.
// La dotazione base resta sempre disponibile, comune e senza usura.
#include "GameLayer.h"
#include "UiTheme.h"
#include "DamageUi.h"
#include "Engine/Core/Logger/Log.h"
#include "Engine/Renderer/Core/Texture.h"
#include <imgui.h>
#include <algorithm>
#include <filesystem>
#include <memory>
#include <set>
#include <unordered_map>
#include <random>

extern std::string FindValidDir(const std::string& targetDirName);
namespace SunEngine {

    namespace {
        std::mt19937& ItemRng() { static std::mt19937 rng{ std::random_device{}() }; return rng; }
        const char* kStoreFilters[5] = { "Tutto", "Fuoco", "Bianche", "Equip.", "Armature" };
        int FilterOf(ItemKind k) { return k == ItemKind::Ranged ? 1 : k == ItemKind::Melee ? 2 : k == ItemKind::Equipment ? 3 : 4; }
    }

    void GameLayer::InitItemRarity() {
        BlueprintManager::Get().SetVariantBuilders(
            [](WeaponBlueprint& w, const std::string& suffix) { ApplyWeaponRarity(w, suffix); },
            [](ArmorBlueprint& a, const std::string& suffix) { ApplyArmorRarity(a, suffix); });
    }

    // ------------------------------------------------------------------------------------ profilo
    void GameLayer::InventoryFromProfile() {
        m_Inventory.clear();
        m_NextItemUid = std::max<uint64_t>(1, m_Profile.nextItemUid);
        for (const auto& j : m_Profile.inventory) {
            if (!j.is_object()) continue;
            ItemInstance it;
            it.uid = j.value("uid", static_cast<uint64_t>(0));
            it.itemId = j.value("item", std::string());
            it.rarity = j.value("rarity", 0);
            if (j.value("rv", 1) < kRarityFormatVersion && it.rarity == 4) it.rarity = static_cast<int>(ItemRarity::Legendary);   // salvataggi coi 5 livelli
            it.rarity = std::clamp(it.rarity, 0, kMaxRarity);
            it.condition = std::clamp(j.value("condition", 100.0f), 0.0f, 100.0f);
            it.insured = std::max(0, j.value("insured", 0));
            if (j.contains("traits") && j["traits"].is_array())
                for (const auto& t : j["traits"]) if (t.is_string() && FindTrait(t.get<std::string>())) it.traits.push_back(t.get<std::string>());
            const bool exists = BlueprintManager::Get().GetWeapon(it.itemId) || BlueprintManager::Get().GetArmorPiece(it.itemId);
            if (it.uid == 0 || !exists) continue;   // oggetto non piu' nel gioco
            m_NextItemUid = std::max(m_NextItemUid, it.uid + 1);
            m_Inventory.push_back(std::move(it));
        }
    }

    void GameLayer::InventoryToProfile() {
        m_Profile.inventory = nlohmann::json::array();
        for (const auto& it : m_Inventory)
            m_Profile.inventory.push_back({ {"uid", it.uid}, {"item", it.itemId}, {"rarity", it.rarity}, {"rv", kRarityFormatVersion}, {"condition", it.condition}, {"traits", it.traits}, {"insured", it.insured} });
        m_Profile.nextItemUid = m_NextItemUid;
    }

    // Prima della rarita' gli oggetti ricercati si compravano "per unita'": ognuno diventa un esemplare comune del
    // magazzino, addosso a chi lo aveva equipaggiato. Gli esemplari che le unita' hanno negli slot ma che non sono piu'
    // nel magazzino tornano alla dotazione base.
    void GameLayer::MigrateOwnedItems() {
        int made = 0;
        for (auto& u : m_PlayerRoster) {
            for (const auto& id : u.ownedItems) {
                if (!BlueprintManager::Get().GetWeapon(id) && !BlueprintManager::Get().GetArmorPiece(id)) continue;
                ItemInstance& it = CreateItem(id, 0);
                ++made;
                for (auto* slot : u.Slots()) if (*slot == id) { *slot = it.Ref(); break; }
            }
            u.ownedItems.clear();
            auto slots = u.Slots();
            for (int i = 0; i < TrainedUnit::kSlotCount; ++i) {
                const uint64_t uid = InstanceUidOf(*slots[i]);
                if (uid == 0) continue;
                ItemInstance* it = FindItem(uid);
                if (!it || it->Broken()) *slots[i] = u.DefaultForSlot(i);
                else if (*slots[i] != it->Ref()) *slots[i] = it->Ref();   // rarita' o condizione cambiate
            }
        }
        if (made > 0) SUN_CORE_INFO("Magazzino: {0} oggetti comprati per le unita' diventati esemplari comuni", made);
    }

    // ------------------------------------------------------------------------------------ esemplari
    ItemInstance* GameLayer::FindItem(uint64_t uid) {
        for (auto& it : m_Inventory) if (it.uid == uid) return &it;
        return nullptr;
    }

    int GameLayer::ItemHolder(uint64_t uid) const {
        if (uid == 0) return -1;
        for (int i = 0; i < static_cast<int>(m_PlayerRoster.size()); ++i) {
            auto& u = const_cast<TrainedUnit&>(m_PlayerRoster[i]);
            for (auto* slot : u.Slots()) if (InstanceUidOf(*slot) == uid) return i;
        }
        return -1;
    }

    int64_t GameLayer::ItemValue(const std::string& itemId) const {
        const ResearchNode* n = m_ResearchTree.FindNodeByItem(BlueprintManager::BaseId(itemId));
        return (n && n->purchaseCost > 0) ? n->purchaseCost : 4000;
    }

    ItemInstance& GameLayer::CreateItem(const std::string& itemId, int rarity) {
        ItemInstance it;
        it.uid = m_NextItemUid++;
        it.itemId = BlueprintManager::BaseId(itemId);
        m_Profile.looksOwned.insert(it.itemId);   // comprato o ottenuto: il suo aspetto resta sbloccato per sempre
        SetRarity(it, rarity, ItemRng());
        m_Inventory.push_back(std::move(it));
        return m_Inventory.back();
    }

    // Dopo un potenziamento, una riparazione o l'usura: le unita' che lo hanno addosso prendono il testo nuovo
    void GameLayer::RefreshItemRefs(uint64_t uid) {
        ItemInstance* it = FindItem(uid);
        for (auto& u : m_PlayerRoster) {
            auto slots = u.Slots();
            for (int i = 0; i < TrainedUnit::kSlotCount; ++i) {
                if (InstanceUidOf(*slots[i]) != uid) continue;
                *slots[i] = (it && !it->Broken()) ? it->Ref() : u.DefaultForSlot(i);
            }
        }
    }

    void GameLayer::RemoveItem(uint64_t uid) {
        m_Inventory.erase(std::remove_if(m_Inventory.begin(), m_Inventory.end(), [&](const ItemInstance& i) { return i.uid == uid; }), m_Inventory.end());
        RefreshItemRefs(uid);   // chi lo aveva torna alla dotazione base
        if (m_SelectedItemUid == uid) m_SelectedItemUid = 0;
    }

    // Morte con gli oggetti addosso: Wear = -34% di condizione (a zero si rompe), Break = si rompe, Lose = si perde
    void GameLayer::ApplyDeathToItems(int rosterIndex, DeathRule rule) {
        if (rule == DeathRule::None || rosterIndex < 0 || rosterIndex >= static_cast<int>(m_PlayerRoster.size())) return;
        std::vector<uint64_t> uids;
        for (auto* slot : m_PlayerRoster[rosterIndex].Slots()) if (const uint64_t u = InstanceUidOf(*slot)) uids.push_back(u);
        for (uint64_t uid : uids) {
            ItemInstance* it = FindItem(uid);
            if (!it) continue;
            if (rule == DeathRule::Lose) { SUN_CORE_INFO("Oggetto perso: {0}", it->itemId); RemoveItem(uid); continue; }
            it->condition = rule == DeathRule::Break ? 0.0f : std::max(0.0f, it->condition - kWearPerDeath);
            RefreshItemRefs(uid);
        }
    }

    // ------------------------------------------------------------------------------------ consumo con l'uso
    // Ogni fotogramma in partita (non nella storia): colpi sparati dall'arma in mano (il caricatore che scende senza
    // ricaricare) e piastre delle armature consumate dai colpi presi. I colpi in mischia si contano in CollectMatchXp.
    void GameLayer::TrackItemWear() {
        auto& reg = m_Scene.GetRegistry();
        if (m_Story.active || m_Inc.active || !reg.valid(m_PlayerEntity)) return;   // storia e incursione: personaggi loro
        if (PlayerIsSphere()) return;   // la Sfera non consuma nulla
        if (const auto* wid = reg.try_get<WeaponBlueprintId>(m_PlayerEntity)) {
            const auto* ws = reg.try_get<WeaponStateComponent>(m_PlayerEntity);
            const uint64_t uid = InstanceUidOf(wid->id);
            if (ws && wid->id == m_WearLastWeapon && m_WearLastAmmo >= 0 && ws->currentAmmo < m_WearLastAmmo && !ws->isReloading && uid)
                m_WearPending[uid] += kWearPerShot * static_cast<float>(m_WearLastAmmo - ws->currentAmmo);
            m_WearLastWeapon = wid->id;
            m_WearLastAmmo = ws ? ws->currentAmmo : -1;
        }
        if (const auto* st = reg.try_get<UnitStatsComponent>(m_PlayerEntity)) {
            const ArmorPiece* pieces[6] = { &st->armorSet.head, &st->armorSet.torso, &st->armorSet.leftArm, &st->armorSet.rightArm, &st->armorSet.leftLeg, &st->armorSet.rightLeg };
            for (const ArmorPiece* p : pieces) {
                const uint64_t uid = InstanceUidOf(p->id);
                if (!uid || p->maxDurability <= 0.0f) continue;
                const float lost = std::clamp(1.0f - p->currentDurability / p->maxDurability, 0.0f, 1.0f);
                float& w = m_ArmorWorn[uid];
                w = std::max(w, lost);
            }
        }
    }

    void GameLayer::FlushItemWear() {
        for (const auto& [uid, frac] : m_ArmorWorn) m_WearPending[uid] += frac * kArmorWearPerLife;
        for (const auto& [uid, loss] : m_WearPending) {
            ItemInstance* it = FindItem(uid);
            if (!it || loss <= 0.0f) continue;
            it->condition = std::max(0.0f, it->condition - loss);
            RefreshItemRefs(uid);
        }
        m_WearPending.clear();
        m_ArmorWorn.clear();
        m_WearLastWeapon.clear();
        m_WearLastAmmo = -1;
    }

    // Bottino di fine missione: un oggetto a caso fra quelli che le unita' della fazione possono usare
    uint64_t GameLayer::GrantMissionLoot(const std::string& faction, int minRarity) {
        auto& bpm = BlueprintManager::Get();
        std::string prefix = faction == "Kingship" ? "kingship_" : faction == "Vanguard" ? "vanguard_" : faction == "Vrepighs" ? "vrepighs_" : faction == "Sciame" ? "sciame_" : "";
        auto forFaction = [&](const std::vector<std::string>& allowed) {
            for (const auto& a : allowed) if (prefix.empty() || a.rfind(prefix, 0) == 0 || (faction == "Kingship" && a.rfind("league_", 0) == 0)) return true;   // la Courier's League e' del Kingship
            return false;
        };
        std::vector<std::string> pool;
        for (const auto& [id, w] : bpm.GetWeapons()) {
            if (w.allowed_units.empty() || !forFaction(w.allowed_units)) continue;
            if (id.find("claws") != std::string::npos || id.find("bash") != std::string::npos) continue;   // parti del corpo
            pool.push_back(id);
        }
        for (const auto& [id, a] : bpm.GetArmorPieces()) if (!a.allowed_units.empty() && forFaction(a.allowed_units)) pool.push_back(id);
        if (pool.empty()) return 0;
        std::sort(pool.begin(), pool.end());
        const std::string pick = pool[std::uniform_int_distribution<size_t>(0, pool.size() - 1)(ItemRng())];
        ItemInstance& it = CreateItem(pick, RollLootRarity(ItemRng(), minRarity));
        m_LastLootUid = it.uid;
        SUN_CORE_INFO("Bottino: {0} ({1})", it.itemId, Rarity(it.rarity).name);
        return it.uid;
    }

    std::string GameLayer::ItemLabel(const std::string& slotId, const std::string& baseName) const {
        if (slotId.find("#u") == std::string::npos) return baseName;
        const ItemRefInfo r = ParseItemRef(slotId);
        std::string s = baseName + "  [" + Rarity(r.rarity).name;
        if (r.condition < 99.5f) s += ", " + std::to_string(static_cast<int>(std::lround(r.condition))) + "%";
        return s + "]";
    }

    // ------------------------------------------------------------------------------------ garage: scelta per slot
    // Per un oggetto: la dotazione base (se e' della sua dotazione), gli esemplari del magazzino liberi o gia' suoi,
    // e "crea" (energia) se e' ricercato. Ritorna true se lo slot e' cambiato.
    bool GameLayer::DrawSlotChoices(TrainedUnit& unit, std::string& slotRef, const std::string& itemId, const std::string& name, bool isArmor) {
        const ResearchNode* node = m_ResearchTree.FindNodeByItem(itemId);
        const bool researched = !node || m_ResearchTree.IsResearched(m_Profile, *node);
        bool changed = false;
        ImGui::PushID(itemId.c_str());
        // dotazione base: sempre disponibile, comune, non si consuma
        bool isBase = false;
        if (const auto* ubp = BlueprintManager::Get().GetUnit(unit.blueprintId)) {
            isBase = ubp->default_primary == itemId || ubp->default_secondary == itemId || ubp->default_melee == itemId;
            for (const auto& e : ubp->default_equipment) isBase = isBase || e == itemId;
            for (const auto& a : ubp->default_armor) isBase = isBase || a == itemId;
            if (ubp->equip_all && !isArmor) isBase = true;   // la Sfera: ogni arma come dotazione base, sempre
        }
        if (isBase) {
            ImGui::PushStyleColor(ImGuiCol_Text, Rarity(0).color);
            if (ImGui::Selectable((name + "   [dotazione base]").c_str(), slotRef == itemId) && slotRef != itemId) { slotRef = itemId; changed = true; }
            ImGui::PopStyleColor();
        }
        // esemplari del magazzino
        const int me = static_cast<int>(&unit - m_PlayerRoster.data());
        for (const auto& it : m_Inventory) {
            if (it.itemId != itemId) continue;
            const int holder = ItemHolder(it.uid);
            const bool mine = InstanceUidOf(slotRef) == it.uid;
            if (holder >= 0 && holder != me) continue;               // addosso a un'altra unita'
            ImGui::PushID(static_cast<int>(it.uid));
            std::string label = name + "   [" + Rarity(it.rarity).name + "]";
            if (it.condition < 99.5f) label += "  " + std::to_string(static_cast<int>(std::lround(it.condition))) + "%";
            if (it.Broken()) label += "  ROTTO";
            ImGui::PushStyleColor(ImGuiCol_Text, it.Broken() ? Ui::Col::Ash : Rarity(it.rarity).color);
            if (ImGui::Selectable(label.c_str(), mine, it.Broken() ? ImGuiSelectableFlags_Disabled : 0) && !mine) { slotRef = it.Ref(); changed = true; }
            ImGui::PopStyleColor();
            if (ImGui::IsItemHovered() && !it.traits.empty()) {
                std::string tip;
                for (const auto& t : it.traits) if (const ItemTrait* tr = FindTrait(t)) tip += std::string(tr->name) + ": " + tr->effect + "\n";
                ImGui::SetTooltip("%s", tip.c_str());
            }
            ImGui::PopID();
        }
        // officina: crea un esemplare nuovo (comune)
        const int64_t cost = node ? node->purchaseCost : 0;
        if (!researched) {
            ImGui::Selectable((name + "   [DA RICERCARE]").c_str(), false, ImGuiSelectableFlags_Disabled);
        }
        else if (!isBase || node) {
            const std::string lab = "   + Crea " + name + " (" + std::to_string(static_cast<long long>(cost > 0 ? cost : ItemValue(itemId))) + " energia)";
            ImGui::PushStyleColor(ImGuiCol_Text, Ui::Col::Ash);
            if (ImGui::Selectable(lab.c_str(), false)) {
                const int64_t price = cost > 0 ? cost : ItemValue(itemId);
                if (m_Profile.energy >= price) {
                    m_Profile.energy -= price;
                    ItemInstance& it = CreateItem(itemId, 0);
                    slotRef = it.Ref();
                    changed = true;
                    m_ResearchMessage = "Creato e equipaggiato su " + unit.customName + ": " + name + " (comune)";
                }
                else m_ResearchMessage = "Energia insufficiente per creare " + name;
                m_ResearchMessageTimer = 4.0f;
            }
            ImGui::PopStyleColor();
        }
        ImGui::PopID();
        return changed;
    }

    // ------------------------------------------------------------------------------------ icone
    struct GameLayer::IconCacheImpl {
        std::unordered_map<std::string, std::unique_ptr<GpuTexture>> tex;
        std::set<std::string> missing;
        std::string dir;
    };
    unsigned int GameLayer::IconTexture(const std::string& rel) {
        if (!m_Icons) { m_Icons = std::make_shared<IconCacheImpl>(); m_Icons->dir = FindValidDir("Icons"); }
        if (m_Icons->missing.count(rel)) return 0;
        if (auto it = m_Icons->tex.find(rel); it != m_Icons->tex.end()) return it->second->GetID();
        const std::string path = m_Icons->dir + rel + ".png";
        std::error_code ec;
        auto t = std::make_unique<GpuTexture>();
        if (m_Icons->dir.empty() || !std::filesystem::exists(path, ec) || !t->LoadFromFile(path, false, false)) { m_Icons->missing.insert(rel); return 0; }
        const unsigned int id = t->GetID();
        m_Icons->tex[rel] = std::move(t);
        return id;
    }

    // Tessera del magazzino: icona su fondo chiaro, bordo del colore della rarita'. Passandoci sopra: nome, rarita',
    // condizione (durabilita' rimasta), chi lo ha addosso, assicurazione.
    bool GameLayer::DrawItemTile(const ItemInstance& it, float size, bool selected) {
        auto& bpm = BlueprintManager::Get();
        std::string name = it.itemId;
        if (const auto* w = bpm.GetWeapon(it.itemId)) name = w->displayName; else if (const auto* a = bpm.GetArmorPiece(it.itemId)) name = a->displayName;
        const RarityInfo& ri = Rarity(it.rarity);
        ImGui::PushID(static_cast<int>(it.uid));
        const ImVec2 p = ImGui::GetCursorScreenPos(), q(p.x + size, p.y + size);
        const bool clicked = ImGui::InvisibleButton("##tile", ImVec2(size, size));
        const bool hov = ImGui::IsItemHovered();
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const ImU32 rc = ImGui::GetColorU32(ri.color);
        if (selected) dl->AddRect(ImVec2(p.x - 4, p.y - 4), ImVec2(q.x + 4, q.y + 4), ImGui::GetColorU32(ImVec4(1.0f, 0.92f, 0.6f, 0.9f)), 4.0f, 0, 2.0f);
        dl->AddRectFilled(p, q, it.Broken() ? IM_COL32(120, 112, 104, 255) : (hov ? IM_COL32(242, 236, 222, 255) : IM_COL32(226, 219, 203, 255)), 3.0f);
        if (const unsigned int tex = IconTexture("Items/" + it.itemId)) {
            const float pad = size * 0.08f;
            dl->AddImage(reinterpret_cast<ImTextureID>(static_cast<intptr_t>(tex)), ImVec2(p.x + pad, p.y + pad), ImVec2(q.x - pad, q.y - pad),
                         ImVec2(0, 0), ImVec2(1, 1), it.Broken() ? IM_COL32(255, 255, 255, 110) : IM_COL32_WHITE);
        }
        else dl->AddText(ImVec2(p.x + 6, p.y + size * 0.4f), IM_COL32(20, 20, 20, 255), name.substr(0, 10).c_str());
        dl->AddRect(p, q, rc, 3.0f, 0, 4.0f);                                 // bordo = rarita'
        // condizione: barretta in basso
        const float c = std::clamp(it.condition / 100.0f, 0.0f, 1.0f);
        dl->AddRectFilled(ImVec2(p.x + 5, q.y - 9), ImVec2(q.x - 5, q.y - 5), IM_COL32(0, 0, 0, 90));
        dl->AddRectFilled(ImVec2(p.x + 5, q.y - 9), ImVec2(p.x + 5 + (size - 10) * c, q.y - 5),
                          c > 0.6f ? IM_COL32(96, 160, 90, 255) : (c > 0.25f ? IM_COL32(200, 130, 50, 255) : IM_COL32(200, 60, 40, 255)));
        if (it.Broken()) { dl->AddLine(ImVec2(p.x + 8, p.y + 8), ImVec2(q.x - 8, q.y - 12), IM_COL32(190, 40, 30, 255), 4.0f); dl->AddLine(ImVec2(q.x - 8, p.y + 8), ImVec2(p.x + 8, q.y - 12), IM_COL32(190, 40, 30, 255), 4.0f); }
        if (it.insured > 0) {   // scudetto: assicurato
            const ImVec2 s(q.x - 16, p.y + 6);
            dl->AddTriangleFilled(ImVec2(s.x, s.y), ImVec2(s.x + 11, s.y), ImVec2(s.x + 5.5f, s.y + 13), IM_COL32(214, 172, 60, 255));
            dl->AddRectFilled(ImVec2(s.x, s.y), ImVec2(s.x + 11, s.y + 5), IM_COL32(214, 172, 60, 255));
        }
        const int holder = ItemHolder(it.uid);
        if (holder >= 0) dl->AddCircleFilled(ImVec2(p.x + 10, p.y + 10), 5.0f, IM_COL32(40, 40, 40, 230));   // addosso a qualcuno
        if (hov) {
            ImGui::BeginTooltip();
            ImGui::Text("%s", name.c_str());
            ImGui::TextColored(ri.color, "%s", ri.name);
            ImGui::TextColored(c > 0.6f ? Ui::Col::Verdigris : (c > 0.25f ? Ui::Col::Rust : Ui::Col::Ember), it.Broken() ? "Durabilita': 0%% (ROTTO)" : "Durabilita': %d%%",
                               static_cast<int>(std::lround(it.condition)));
            if (holder >= 0) ImGui::TextColored(Ui::Col::Ash, "Addosso a %s", m_PlayerRoster[holder].customName.c_str());
            if (it.insured > 0) ImGui::TextColored(Ui::Col::Gold, "Assicurato: %d %s", it.insured, it.insured == 1 ? "partita" : "partite");
            ImGui::EndTooltip();
        }
        ImGui::PopID();
        return clicked;
    }

    // ------------------------------------------------------------------------------------ magazzino
    void GameLayer::RenderStorehouseUI() {
        ImGuiIO& io = ImGui::GetIO();
        auto& bpm = BlueprintManager::Get();
        ImGui::SetNextWindowPos(ImVec2(0.0f, 60.0f));
        ImGui::SetNextWindowSize(ImVec2(io.DisplaySize.x, io.DisplaySize.y - 60.0f));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(26.0f, 16.0f));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0.0f);
        ImGui::Begin("##MAGAZZINO", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoResize |
            ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoScrollbar);
        ImGui::PopStyleVar(2);
        Ui::Backdrop(ImGui::GetWindowDrawList(), ImVec2(0.0f, 60.0f), io.DisplaySize);   // pagina piena, come Negozio e Server
        Ui::Title("MAGAZZINO");
        {   // a destra del titolo: quanti esemplari e quanta energia per potenziare e riparare
            char st[96]; std::snprintf(st, sizeof(st), "%d ESEMPLARI", static_cast<int>(m_Inventory.size()));
            ImGui::SameLine(0.0f, 24.0f); ImGui::SetCursorPosY(ImGui::GetCursorPosY() + 8.0f);
            Ui::Chip(st, Ui::Col::Gold);
            ImGui::SameLine(0.0f, 18.0f); ImGui::SetCursorPosY(ImGui::GetCursorPosY() + 2.0f);
            Ui::Currency("ENERGIA", static_cast<long long>(m_Profile.energy), Ui::Col::Gold);
        }
        ImGui::TextColored(Ui::Col::Ash, "Gli esemplari trovati e creati: rarita', condizione, tratti. Qui si potenziano, si riparano e si assicurano.");
        Ui::Divider();
        ImGui::Spacing();

        auto nameOf = [&](const std::string& id) {
            if (const auto* w = bpm.GetWeapon(id)) return w->displayName;
            if (const auto* a = bpm.GetArmorPiece(id)) return a->displayName;
            return id;
        };

        // --- elenco
        ImGui::BeginChild("##store_list", ImVec2(440.0f, 0.0f), true);
        Ui::Heading("OGGETTI");
        for (int f = 0; f < 5; ++f) {   // vanno a capo se non ci stanno (caratteri grandi)
            const float need = ImGui::GetFrameHeight() + ImGui::GetStyle().ItemInnerSpacing.x + ImGui::CalcTextSize(kStoreFilters[f]).x;
            if (f) {
                ImGui::SameLine();
                if (ImGui::GetContentRegionAvail().x < need) ImGui::NewLine();
            }
            if (ImGui::RadioButton(kStoreFilters[f], m_StoreFilter == f)) m_StoreFilter = f;
        }
        ImGui::Spacing();
        std::vector<ItemInstance*> shown;
        for (auto& it : m_Inventory) if (m_StoreFilter == 0 || FilterOf(KindOfItem(it.itemId)) == m_StoreFilter) shown.push_back(&it);
        std::sort(shown.begin(), shown.end(), [](const ItemInstance* a, const ItemInstance* b) { return a->rarity != b->rarity ? a->rarity > b->rarity : a->uid < b->uid; });
        if (shown.empty()) {
            ImGui::PushTextWrapPos(0.0f);
            ImGui::TextColored(Ui::Col::Ash, "Vuoto. Gli oggetti si creano dal garage (Modifica ed equipaggia: \"+ Crea\" dopo la ricerca), "
                                             "si trovano come bottino alla fine delle missioni della PVE-STORY e, piu' avanti, si prendono agli avversari.");
            ImGui::PopTextWrapPos();
        }
        {   // griglia di icone (bordo = rarita'; passandoci sopra: nome, rarita', durabilita')
            const float tile = 76.0f, gap = 10.0f;
            const int perRow = std::max(1, static_cast<int>((ImGui::GetContentRegionAvail().x + gap) / (tile + gap)));
            int col = 0;
            for (ItemInstance* it : shown) {
                if (col > 0) ImGui::SameLine(0.0f, gap);
                if (DrawItemTile(*it, tile, m_SelectedItemUid == it->uid)) m_SelectedItemUid = it->uid;
                if (++col >= perRow) { col = 0; ImGui::Dummy(ImVec2(0.0f, gap * 0.4f)); }
            }
        }
        ImGui::EndChild();
        ImGui::SameLine();

        // --- scheda
        ImGui::BeginChild("##store_card", ImVec2(0.0f, 0.0f), false);
        ItemInstance* sel = FindItem(m_SelectedItemUid);
        if (!sel) {
            Ui::Heading("LE DIECI RARITA'");
            ImGui::Spacing();
            {   // scala delle rarita': una fascia per gradino, dal comune al divino
                ImDrawList* dl = ImGui::GetWindowDrawList();
                ImFont* fb = Ui::FontBody(); ImFont* fs = Ui::FontSmall();
                const float rw = std::min(560.0f, ImGui::GetContentRegionAvail().x), rh = 34.0f;
                for (int r = 0; r < kRarityCount; ++r) {
                    const RarityInfo& ri = Rarity(r);
                    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + rw, a.y + rh);
                    dl->AddRectFilled(a, b, IM_COL32(18, 16, 14, 230));
                    dl->AddRectFilled(a, ImVec2(a.x + 4.0f, b.y), Ui::U32(ri.color));
                    dl->AddRectFilledMultiColor(ImVec2(a.x + 4.0f, a.y), ImVec2(a.x + 4.0f + rw * 0.35f, b.y), Ui::U32(ri.color, 0.16f), Ui::U32(ri.color, 0.0f), Ui::U32(ri.color, 0.0f), Ui::U32(ri.color, 0.16f));
                    dl->AddText(fb, fb->FontSize, ImVec2(a.x + 16.0f, a.y + (rh - fb->FontSize) * 0.5f), Ui::U32(ri.color), ri.name);
                    char t[64]; std::snprintf(t, sizeof(t), "statistiche x%.2f", ri.statMult);
                    dl->AddText(fs, fs->FontSize, ImVec2(a.x + 190.0f, a.y + (rh - fs->FontSize) * 0.5f), Ui::U32(Ui::Col::Bone), t);
                    if (ri.traits) {
                        std::snprintf(t, sizeof(t), "+%d %s", ri.traits, ri.traits == 1 ? "tratto" : "tratti");
                        dl->AddText(fs, fs->FontSize, ImVec2(b.x - fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, t).x - 14.0f, a.y + (rh - fs->FontSize) * 0.5f), Ui::U32(Ui::Col::Ash), t);
                    }
                    ImGui::Dummy(ImVec2(rw, rh + 4.0f));
                }
            }
            ImGui::Spacing();
            ImGui::PushTextWrapPos(0.0f);
            ImGui::TextColored(Ui::Col::Ash, "Gli oggetti appena creati sono comuni. Si potenziano qui con l'energia, si trovano come bottino alla fine delle "
                                             "missioni e, piu' avanti, si prendono agli avversari. Nella 5v5 e nella sopravvivenza si consumano: ogni colpo sparato -0,03%%, "
                                             "ogni colpo in mischia a segno -0,15%%, le armature fino a -25%% secondo i colpi presi, e morire con l'oggetto addosso -34%%. "
                                             "A zero si rompe e va riparato. La dotazione base non si consuma mai.");
            ImGui::PopTextWrapPos();
            ImGui::EndChild(); ImGui::End();
            return;
        }
        const std::string name = nameOf(sel->itemId);
        const RarityInfo& ri = Rarity(sel->rarity);
        Ui::Title(name.c_str(), ri.color);
        ImGui::TextColored(ri.color, "%s", ri.name);
        ImGui::SameLine(); ImGui::TextColored(Ui::Col::Ash, "  esemplare n. %llu", static_cast<unsigned long long>(sel->uid));
        ImGui::Spacing();
        ImGui::TextColored(Ui::Col::Ash, "Condizione");
        ImGui::PushStyleColor(ImGuiCol_PlotHistogram, sel->condition > 60.0f ? Ui::Col::Verdigris : (sel->condition > 25.0f ? Ui::Col::Rust : Ui::Col::Ember));
        ImGui::ProgressBar(sel->condition / 100.0f, ImVec2(360.0f, 16.0f), sel->Broken() ? "ROTTO" : (std::to_string(static_cast<int>(std::lround(sel->condition))) + "%").c_str());
        ImGui::PopStyleColor();
        ImGui::Spacing();

        // statistiche: base -> questo esemplare
        Ui::Heading("STATISTICHE");
        const std::string ref = sel->Ref();
        if (ImGui::BeginTable("##st", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_BordersInnerH | ImGuiTableFlags_SizingStretchProp)) {
            ImGui::TableSetupColumn(""); ImGui::TableSetupColumn("Base"); ImGui::TableSetupColumn("Questo");
            ImGui::TableHeadersRow();
            auto row = [](const char* lab, float a, float b, bool lowerIsBetter = false) {
                if (a == 0.0f && b == 0.0f) return;
                ImGui::TableNextRow();
                ImGui::TableSetColumnIndex(0); ImGui::TextColored(Ui::Col::Ash, "%s", lab);
                ImGui::TableSetColumnIndex(1); ImGui::Text("%.3g", a);
                ImGui::TableSetColumnIndex(2);
                const bool better = lowerIsBetter ? b < a - 1e-4f : b > a + 1e-4f, worse = lowerIsBetter ? b > a + 1e-4f : b < a - 1e-4f;
                ImGui::TextColored(better ? Ui::Col::Verdigris : (worse ? Ui::Col::Ember : Ui::Col::Bone), "%.3g", b);
            };
            if (const auto* b = bpm.GetWeapon(sel->itemId)) {
                const auto* v = bpm.GetWeapon(ref);
                row("Danno", b->base_damage, v->base_damage);
                row("Danno d'esplosione", b->explosion_damage, v->explosion_damage);
                row("Raggio d'esplosione", b->explosion_radius, v->explosion_radius);
                row("Caricatore", static_cast<float>(b->magazine_size), static_cast<float>(v->magazine_size));
                row("Ricarica (s)", b->reload_time_sec, v->reload_time_sec, true);
                row("Dispersione", b->spread_base, v->spread_base, true);
                row("Portata (m)", b->range_effective, v->range_effective);
                row("Perforazione", static_cast<float>(b->armor_penetration), static_cast<float>(v->armor_penetration));
                row("Rinculo", b->recoil_force, v->recoil_force, true);
                row("Portata in mischia (m)", b->is_melee ? b->melee_reach : 0.0f, v->is_melee ? v->melee_reach : 0.0f);
                row("Usi", static_cast<float>(b->equipment_uses), static_cast<float>(v->equipment_uses));
                row("Cura", b->heal_amount, v->heal_amount);
            }
            else if (const auto* b2 = bpm.GetArmorPiece(sel->itemId)) {
                const auto* v = bpm.GetArmorPiece(ref);
                row("Armatura", static_cast<float>(b2->armorRating), static_cast<float>(v->armorRating));
                row("Resistenza", b2->maxDurability, v->maxDurability);
                row("Copertura", b2->coverage, v->coverage);
                row("Peso (kg)", b2->weight, v->weight, true);
            }
            ImGui::EndTable();
        }
        {   // costo in punti battaglia (PvP): cresce con la potenza dell'esemplare
            int pb = 0, pv = 0;
            if (const auto* b = bpm.GetWeapon(sel->itemId)) { pb = b->point_cost; pv = bpm.GetWeapon(ref)->point_cost; }
            else if (const auto* a = bpm.GetArmorPiece(sel->itemId)) { pb = a->pointCost; pv = bpm.GetArmorPiece(ref)->pointCost; }
            ImGui::TextColored(Ui::Col::Ash, "Costo in punti battaglia:"); ImGui::SameLine();
            ImGui::TextColored(pv > pb ? Ui::Col::Gold : Ui::Col::Bone, "%d", pv); ImGui::SameLine();
            ImGui::TextColored(Ui::Col::Ash, pv != pb ? "(base %d: piu' forte = costa di piu' nelle code)" : "(come la versione base)", pb);
        }
        // tipi di danno / difese (DamageTypes.h)
        if (const auto* b = bpm.GetWeapon(sel->itemId); b && (b->base_damage > 0.0f || b->explosion_damage > 0.0f)) {
            const auto* v = bpm.GetWeapon(ref);
            ImGui::Spacing(); Ui::Heading("TIPO DI DANNO");
            DamageUi::SplitBar(v->damage, 360.0f, v->damage_pure ? "(puro: i tratti lo possono solo rinforzare)" : nullptr);
            if (v->damage.Text() != b->damage.Text()) ImGui::TextColored(Ui::Col::Ash, "Base: %s", b->damage.Text().c_str());
        }
        else if (const auto* b2 = bpm.GetArmorPiece(sel->itemId)) {
            const auto* v = bpm.GetArmorPiece(ref);
            ImGui::Spacing(); Ui::Heading("DIFESE");
            DamageUi::ResistRows(v->resist, 160.0f, &b2->resist);
            if (b2->resist_pure) ImGui::TextColored(Ui::Col::Ash, "Difese pure: i tratti possono solo rinforzare quelle che ci sono.");
        }
        if (!sel->traits.empty()) {
            ImGui::Spacing(); Ui::Heading("TRATTI");
            for (const auto& t : sel->traits) if (const ItemTrait* tr = FindTrait(t)) {
                ImGui::TextColored(tr->dmgType >= 0 ? DamageUi::Col(tr->dmgType) : ri.color, "%s", tr->name); ImGui::SameLine(200.0f); ImGui::Text("%s", tr->effect);
            }
        }

        // chi puo' usarlo
        ImGui::Spacing(); Ui::Heading("CHI PUO' USARLO");
        {
            std::string who;
            const auto* w = bpm.GetWeapon(sel->itemId);
            const auto* a = bpm.GetArmorPiece(sel->itemId);
            for (const auto& u : m_PlayerRoster) {
                const bool can = w ? bpm.CanEquip(*w, u.blueprintId) : (a && bpm.CanEquip(*a, u.blueprintId));
                if (can) who += (who.empty() ? "" : ", ") + u.customName;
            }
            const int holder = ItemHolder(sel->uid);
            ImGui::PushTextWrapPos(0.0f);
            if (holder >= 0) ImGui::TextColored(Ui::Col::Gold, "Addosso a: %s", m_PlayerRoster[holder].customName.c_str());
            ImGui::TextColored(Ui::Col::Bone, "Nel tuo garage: %s", who.empty() ? "nessuna unita' (serve un'unita' che lo possa equipaggiare)" : who.c_str());
            ImGui::PopTextWrapPos();
        }

        // azioni
        ImGui::Spacing(); Ui::Divider(); ImGui::Spacing();
        const int64_t value = ItemValue(sel->itemId);
        auto say = [&](const std::string& m) { m_StoreMessage = m; m_StoreMessageTimer = 4.0f; };
        if (sel->rarity < kMaxRarity) {
            const int64_t up = UpgradeCost(value, sel->rarity);
            const std::string lab = std::string("POTENZIA A ") + Rarity(sel->rarity + 1).name + "  (" + std::to_string(static_cast<long long>(up)) + " energia)";
            if (Ui::Button(lab.c_str(), ImVec2(380.0f, 36.0f), Ui::Btn::Primary, m_Profile.energy >= up && !sel->Broken())) {
                m_Profile.energy -= up;
                SetRarity(*sel, sel->rarity + 1, ItemRng());
                RefreshItemRefs(sel->uid);
                say(name + " ora e' " + Rarity(sel->rarity).name);
            }
        }
        else ImGui::TextColored(ri.color, "Rarita' massima.");
        if (sel->condition < 100.0f) {
            const int64_t rc = RepairCost(value, *sel);
            if (Ui::Button(("RIPARA  (" + std::to_string(static_cast<long long>(rc)) + " energia)").c_str(), ImVec2(380.0f, 32.0f), Ui::Btn::Normal, m_Profile.energy >= rc)) {
                m_Profile.energy -= rc;
                sel->condition = 100.0f;
                RefreshItemRefs(sel->uid);
                say(name + " riparato");
            }
        }
        // assicurazione: per le prossime N partite del Vs Bot in cui e' in squadra non si perde (PvP) e non si rompe (IA)
        ImGui::Spacing();
        if (sel->insured > 0) ImGui::TextColored(Ui::Col::Gold, "Assicurato per %d %s del Vs Bot: se l'unita' che lo porta cade e la tua squadra perde, resta tuo e intero.",
                                                 sel->insured, sel->insured == 1 ? "partita" : "partite");
        else ImGui::TextColored(Ui::Col::Ash, "Non assicurato: se l'unita' che lo porta cade e la tua squadra perde, contro l'IA si rompe, in PvP va ai vincitori.");
        for (int k = 0; k < 4; ++k) {
            const int n = kInsurePacks[k];
            const int64_t c = InsureCost(value, sel->rarity, n);
            if (k) ImGui::SameLine();
            ImGui::PushID(1000 + k);
            const std::string lab = "+" + std::to_string(n) + (n == 1 ? " partita" : " partite") + "\n" + std::to_string(static_cast<long long>(c)) + " energia";
            if (Ui::Button(lab.c_str(), ImVec2(120.0f, 40.0f), Ui::Btn::Normal, m_Profile.energy >= c)) {
                m_Profile.energy -= c;
                const bool was = sel->insured > 0;
                sel->insured += n;
                if (!was) RefreshItemRefs(sel->uid);
                say(name + " assicurato per altre " + std::to_string(n) + (n == 1 ? " partita" : " partite"));
            }
            ImGui::PopID();
        }
        ImGui::Spacing();
        const int64_t dv = DismantleValue(value, sel->rarity);
        if (Ui::Button(("SMONTA  (+" + std::to_string(static_cast<long long>(dv)) + " energia)").c_str(), ImVec2(380.0f, 28.0f), Ui::Btn::Ghost)) {
            m_Profile.energy += dv;
            say(name + " smontato");
            RemoveItem(sel->uid);
        }
        if (m_StoreMessageTimer > 0.0f) { m_StoreMessageTimer -= io.DeltaTime; ImGui::Spacing(); ImGui::TextColored(Ui::Col::Verdigris, "%s", m_StoreMessage.c_str()); }
        ImGui::EndChild();
        ImGui::End();
    }

    // ------------------------------------------------------------------------------------ bottino della battaglia (PvP)
    // Solo Vs Bot con giocatori veri in entrambe le squadre. Contro i soli bot gli oggetti non si perdono (si consumano).
    bool GameLayer::VsBotIsPvp() const {
        if (!m_VsBotActive || !m_Net.active) return false;
        bool team[2] = { false, false };
        for (const auto& p : m_VsBotPlayers) if (p.human) team[p.team == 1 ? 1 : 0] = true;
        return team[0] && team[1];
    }

    // Punti fatti in partita: esperienza dei danni e delle uccisioni (decide la parte del bottino)
    int64_t GameLayer::MatchCombatScore() const {
        int64_t s = 0;
        for (const auto& [unit, lines] : m_MatchXp)
            s += lines[static_cast<size_t>(XpCategory::Damage)].xp + lines[static_cast<size_t>(XpCategory::Kill)].xp;
        return s;
    }

    // Fine partita (o abbandono) per me: se ho perso, gli oggetti addosso alle mie unita' cadute sono persi (PvP: vanno
    // ai vincitori) o, contro l'IA, rotti (da riparare in magazzino), tranne quelli assicurati; a ogni partita del Vs
    // Bot l'assicurazione degli oggetti in squadra scende di uno.
    void GameLayer::SettleBattleItems(bool lost) {
        if (m_BattleLootSettled || !m_VsBotActive) return;
        const bool pvp = VsBotIsPvp();
        m_BattleLootSettled = true;
        const int me = VsBotMeIndex();
        if (me < 0) return;
        SettleSquadItems(m_VsBotPlayers[me].squad, lost, pvp);
    }

    // Esemplari addosso a una squadra a fine partita (anche quella di una partita lasciata in corso, quando arriva il
    // risultato): sconfitta e unita' caduta = rotto (IA) o perso (PvP), tranne gli assicurati; l'assicurazione scende
    void GameLayer::SettleSquadItems(const std::vector<VsBotSlot>& squad, bool lost, bool pvp) {
        std::set<uint64_t> done;
        for (const auto& slot : squad) {
            TrainedUnit u = slot.unit;
            for (auto* ref : u.Slots()) {
                const uint64_t uid = InstanceUidOf(*ref);
                if (!uid || !done.insert(uid).second) continue;
                ItemInstance* it = FindItem(uid);
                if (!it) continue;
                if (lost && slot.state == VsBotSlotState::Fallen) {
                    if (it->insured <= 0 && !pvp) {   // contro l'IA: rotto, si ripara in magazzino
                        it->condition = 0.0f;
                        m_BattleLoot.push_back({ it->Ref(), 3, u.customName });
                        SUN_CORE_INFO("Sconfitta contro l'IA: rotto {0}", it->itemId);
                        RefreshItemRefs(uid);
                        continue;
                    }
                    if (it->insured <= 0) {
                        m_BattleLoot.push_back({ it->Ref(), 1, u.customName });
                        SUN_CORE_INFO("Bottino della battaglia: perso {0}", it->itemId);
                        RemoveItem(uid);
                        continue;
                    }
                    m_BattleLoot.push_back({ it->Ref(), 2, u.customName });
                }
                if (it->insured > 0 && --it->insured == 0) RefreshItemRefs(uid);
            }
        }
        SaveProfileIfChanged();
    }

    // Host: divide gli oggetti caduti della squadra sconfitta fra i giocatori veri della squadra vincitrice. Ognuno
    // riceve una parte del valore proporzionale ai punti che ha fatto: gli oggetti, dal piu' prezioso, vanno a chi e'
    // piu' indietro rispetto alla sua parte. Ritorna (destinatario, esemplare) e in 'from' chi lo perde.
    std::vector<std::pair<std::uint64_t, std::string>> GameLayer::ComputeBattleLoot(int winnerTeam, std::vector<std::uint64_t>* from) const {
        std::vector<std::pair<std::uint64_t, std::string>> out;
        if (winnerTeam < 0) return out;
        struct Item { std::string ref; std::uint64_t owner; double value; };
        std::vector<Item> pool;
        struct Winner { std::uint64_t owner; double score; double got = 0.0; };
        std::vector<Winner> winners;
        for (const auto& p : m_VsBotPlayers) {
            if (!p.human) continue;
            const std::uint64_t owner = p.local ? m_Party.SelfId() : p.owner;
            if ((p.team == 1 ? 1 : 0) == winnerTeam) {
                winners.push_back({ owner, static_cast<double>(std::max<int64_t>(0, p.local ? MatchCombatScore() : p.score)) });
                continue;
            }
            std::set<uint64_t> seen;
            for (const auto& slot : p.squad) {
                if (slot.state != VsBotSlotState::Fallen) continue;
                TrainedUnit u = slot.unit;
                for (auto* ref : u.Slots()) {
                    const ItemRefInfo info = ParseItemRef(*ref);
                    if (!info.isInstance || info.insured || !seen.insert(info.uid).second) continue;
                    pool.push_back({ *ref, owner, LootValue(ItemValue(*ref), info) });
                }
            }
        }
        if (winners.empty() || pool.empty()) return out;
        std::sort(pool.begin(), pool.end(), [](const Item& a, const Item& b) { return a.value != b.value ? a.value > b.value : a.ref < b.ref; });
        std::sort(winners.begin(), winners.end(), [](const Winner& a, const Winner& b) { return a.score != b.score ? a.score > b.score : a.owner < b.owner; });
        double total = 0.0;
        for (const auto& w : winners) total += w.score;
        double given = 0.0;
        for (const auto& it : pool) {
            given += it.value;
            int best = 0; double bestNeed = -1e300;
            for (int i = 0; i < static_cast<int>(winners.size()); ++i) {
                const double share = total > 0.0 ? winners[i].score / total : 1.0 / winners.size();
                const double need = share * given - winners[i].got;
                if (need > bestNeed + 1e-9) { bestNeed = need; best = i; }
            }
            winners[best].got += it.value;
            out.emplace_back(winners[best].owner, it.ref);
            if (from) from->push_back(it.owner);
        }
        return out;
    }

    // Un oggetto del bottino e' mio: diventa un esemplare del mio magazzino (stessa rarita', condizione e tratti)
    void GameLayer::ReceiveBattleLoot(std::uint64_t fromOwner, const std::string& ref) {
        if (!m_BattleLootSeen.insert(std::to_string(fromOwner) + "|" + ref).second) return;
        const std::string base = BlueprintManager::BaseId(ref);
        if (!BlueprintManager::Get().GetWeapon(base) && !BlueprintManager::Get().GetArmorPiece(base)) return;
        const ItemRefInfo info = ParseItemRef(ref);
        ItemInstance it;
        it.uid = m_NextItemUid++;
        it.itemId = base;
        it.rarity = info.rarity;
        it.condition = info.condition;
        for (const auto& t : info.traits) if (FindTrait(t)) it.traits.push_back(t);
        m_Inventory.push_back(it);
        std::string who = "un avversario";
        for (const auto& p : m_VsBotPlayers) if (p.human && p.owner == fromOwner && !p.name.empty()) who = p.name;
        m_BattleLoot.push_back({ it.Ref(), 0, who });
        SUN_CORE_INFO("Bottino della battaglia: preso {0} ({1}) da {2}", base, Rarity(it.rarity).name, who);
        SaveProfileIfChanged();
    }

    void GameLayer::RenderBattleLoot() {
        if (!VsBotIsPvp() && m_BattleLoot.empty()) return;
        auto& bpm = BlueprintManager::Get();
        Ui::Heading("BOTTINO DELLA BATTAGLIA");
        if (m_BattleLoot.empty()) {
            ImGui::TextColored(Ui::Col::Ash, m_VsBotResult == 1 ? "In arrivo dall'host... (gli sconfitti non avevano oggetti in palio)" :
                                             m_VsBotResult == 2 ? "Nessun oggetto perso." : "Pareggio: nessun bottino.");
            return;
        }
        for (const auto& l : m_BattleLoot) {
            const ItemRefInfo r = ParseItemRef(l.ref);
            const std::string base = BlueprintManager::BaseId(l.ref);
            std::string name = base;
            if (const auto* w = bpm.GetWeapon(base)) name = w->displayName; else if (const auto* a = bpm.GetArmorPiece(base)) name = a->displayName;
            ImGui::TextColored(Rarity(r.rarity).color, "%s  [%s]", name.c_str(), Rarity(r.rarity).name);
            ImGui::SameLine(330.0f);
            if (l.kind == 0) ImGui::TextColored(Ui::Col::Verdigris, "PRESO a %s", l.other.c_str());
            else if (l.kind == 1) ImGui::TextColored(Ui::Col::Ember, "PERSO (era addosso a %s)", l.other.c_str());
            else if (l.kind == 3) ImGui::TextColored(Ui::Col::Rust, "ROTTO (era addosso a %s): da riparare in magazzino", l.other.c_str());
            else ImGui::TextColored(Ui::Col::Gold, "SALVATO dall'assicurazione");
        }
    }
}
