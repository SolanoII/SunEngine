// Personalizzazione dell'unita' nel garage: pannello a sinistra, personaggio in anteprima nel resto dello schermo.
//
// Tre schede (Aspetto, Equipaggiamento, Armatura). Equipaggiamento e Armatura hanno la stessa forma:
//   - in alto le SCHEDE DEGLI SLOT: icona, nome (colore della rarita'), numeri che contano; si clicca per sceglierne uno
//   - sotto l'ARSENALE dello slot scelto: tutto quello che l'unita' puo' portare li', con lo stato (in uso, dotazione,
//     esemplare del magazzino, da creare con l'energia, da ricercare) e il confronto con quello che ha addosso
//     (+ verde meglio, - rosso peggio). Un click equipaggia (o crea e equipaggia); passandoci sopra, la scheda completa.
// Le regole degli esemplari (dotazione base, magazzino, officina) sono quelle di DrawSlotChoices (GameLayerItems.cpp).
#include "GameLayer.h"
#include "UiTheme.h"
#include "DamageUi.h"
#include "Engine/Core/Logger/Log.h"
#include <imgui.h>
#include <imgui_internal.h>
#include <glm/gtc/type_ptr.hpp>
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace SunEngine {

    namespace {
        constexpr ImVec4 kTileBg{ 0.886f, 0.859f, 0.796f, 1.0f };   // fondo chiaro delle icone (come il magazzino)

        ImVec4 Fade(const ImVec4& c, float a) { return ImVec4(c.x, c.y, c.z, c.w * a); }

        // icona di un oggetto su fondo chiaro, bordo del colore della rarita'
        void IconBox(ImDrawList* dl, ImVec2 a, float size, unsigned int tex, const ImVec4& rim, bool dim) {
            const ImVec2 b(a.x + size, a.y + size);
            dl->AddRectFilled(a, b, Ui::U32(kTileBg, dim ? 0.35f : 1.0f), 3.0f);
            if (tex) {
                const float pad = size * 0.08f;
                dl->AddImage(reinterpret_cast<ImTextureID>(static_cast<intptr_t>(tex)), ImVec2(a.x + pad, a.y + pad), ImVec2(b.x - pad, b.y - pad),
                             ImVec2(0, 0), ImVec2(1, 1), dim ? IM_COL32(255, 255, 255, 90) : IM_COL32_WHITE);
            }
            dl->AddRect(a, b, Ui::U32(rim, dim ? 0.4f : 0.95f), 3.0f, 0, 2.0f);
        }

        // testo tagliato con i puntini se non ci sta
        std::string Fit(ImFont* f, const std::string& s, float w) {
            if (f->CalcTextSizeA(f->FontSize, FLT_MAX, 0.0f, s.c_str()).x <= w) return s;
            std::string t = s;
            while (!t.empty() && f->CalcTextSizeA(f->FontSize, FLT_MAX, 0.0f, (t + "...").c_str()).x > w) t.pop_back();
            return t + "...";
        }

        void Text(ImDrawList* dl, ImFont* f, ImVec2 p, const ImVec4& c, const std::string& s) { dl->AddText(f, f->FontSize, p, Ui::U32(c), s.c_str()); }

        // una voce del confronto: "Danno 46 +6" (il segno colorato dice se e' meglio o peggio)
        struct Stat { const char* label; float value; float ref; int decimals; bool lowerBetter; bool show; };
        float DrawStats(ImDrawList* dl, ImVec2 p, float maxW, const std::vector<Stat>& st, bool compare) {
            ImFont* fs = Ui::FontSmall();
            float x = p.x;
            for (const Stat& s : st) {
                if (!s.show) continue;
                char v[32], d[32] = "";
                std::snprintf(v, sizeof(v), s.decimals ? "%.1f" : "%.0f", s.value);
                const float delta = s.value - s.ref;
                const bool diff = compare && std::fabs(delta) > (s.decimals ? 0.05f : 0.5f);
                if (diff) std::snprintf(d, sizeof(d), s.decimals ? " %+.1f" : " %+.0f", delta);
                const float wl = fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, s.label).x;
                const float wv = fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, v).x;
                const float wd = diff ? fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, d).x : 0.0f;
                if (x + wl + wv + wd + 6.0f > p.x + maxW) break;
                dl->AddText(fs, fs->FontSize, ImVec2(x, p.y), Ui::U32(Ui::Col::Ash), s.label);
                dl->AddText(fs, fs->FontSize, ImVec2(x + wl + 4.0f, p.y), Ui::U32(Ui::Col::Bone), v);
                if (diff) {
                    const bool better = s.lowerBetter ? delta < 0.0f : delta > 0.0f;
                    dl->AddText(fs, fs->FontSize, ImVec2(x + wl + 4.0f + wv, p.y), Ui::U32(better ? Ui::Col::Verdigris : Ui::Col::Ember), d);
                }
                x += wl + wv + wd + 22.0f;
            }
            return x - p.x;
        }

        std::vector<Stat> WeaponStats(const WeaponBlueprint* w, const WeaponBlueprint* ref) {
            auto dmg = [](const WeaponBlueprint* b) { return b ? (b->explosion_damage > 0.0f ? b->explosion_damage : b->base_damage) : 0.0f; };
            std::vector<Stat> s;
            if (!w) return s;
            if (w->is_equipment) {
                s.push_back({ "Usi", static_cast<float>(w->equipment_uses), ref ? static_cast<float>(ref->equipment_uses) : 0.0f, 0, false, w->equipment_uses > 0 });
                s.push_back({ "Danno", dmg(w), dmg(ref), 0, false, dmg(w) > 0.0f });
            }
            else {
                s.push_back({ "Danno", dmg(w), dmg(ref), 0, false, true });
                s.push_back({ "Cadenza", w->rate_of_fire, ref ? ref->rate_of_fire : 0.0f, 0, false, !w->is_melee && w->rate_of_fire > 0.0f });
                s.push_back({ "Colpi", static_cast<float>(w->magazine_size), ref ? static_cast<float>(ref->magazine_size) : 0.0f, 0, false, !w->is_melee && w->magazine_size > 0 });
                s.push_back({ "Portata", w->range_effective, ref ? ref->range_effective : 0.0f, 0, false, !w->is_melee && w->range_effective > 0.0f });
                s.push_back({ "Perfor.", static_cast<float>(w->armor_penetration), ref ? static_cast<float>(ref->armor_penetration) : 0.0f, 0, false, w->armor_penetration > 0 });
            }
            s.push_back({ "Peso", w->weight_kg, ref ? ref->weight_kg : 0.0f, 1, true, w->weight_kg > 0.0f });
            s.push_back({ "Pti", static_cast<float>(w->point_cost), ref ? static_cast<float>(ref->point_cost) : 0.0f, 0, true, true });
            return s;
        }

        std::vector<Stat> ArmorStats(const ArmorBlueprint* a, const ArmorBlueprint* ref) {
            std::vector<Stat> s;
            if (!a) return s;
            s.push_back({ "AR", static_cast<float>(a->armorRating), ref ? static_cast<float>(ref->armorRating) : 0.0f, 0, false, true });
            s.push_back({ "Integrita'", a->maxDurability, ref ? ref->maxDurability : 0.0f, 0, false, true });
            s.push_back({ "Copertura %", a->coverage * 100.0f, ref ? ref->coverage * 100.0f : 0.0f, 0, false, true });
            s.push_back({ "Peso", a->weight, ref ? ref->weight : 0.0f, 1, true, a->weight > 0.0f });
            s.push_back({ "Pti", static_cast<float>(a->pointCost), ref ? static_cast<float>(ref->pointCost) : 0.0f, 0, true, true });
            return s;
        }
    }

    // ---------------------------------------------------------------------------------------------- scelte per slot
    void GameLayer::GatherSlotChoices(const TrainedUnit& unit, const std::string& slotRef, const std::string& itemId, const std::string& name,
                                      bool isArmor, std::vector<SlotChoice>& out) const {
        const ResearchNode* node = m_ResearchTree.FindNodeByItem(itemId);
        const bool researched = !node || m_ResearchTree.IsResearched(m_Profile, *node);
        bool isBase = false;
        if (const auto* ubp = BlueprintManager::Get().GetUnit(unit.blueprintId)) {
            isBase = ubp->default_primary == itemId || ubp->default_secondary == itemId || ubp->default_melee == itemId;
            for (const auto& e : ubp->default_equipment) isBase = isBase || e == itemId;
            for (const auto& a : ubp->default_armor) isBase = isBase || a == itemId;
            if (ubp->equip_all && !isArmor) isBase = true;
        }
        if (isBase) {
            SlotChoice c; c.kind = SlotChoice::Base; c.itemId = itemId; c.ref = itemId; c.name = name; c.inUse = slotRef == itemId;
            out.push_back(c);
        }
        const int me = static_cast<int>(&unit - m_PlayerRoster.data());
        for (const auto& it : m_Inventory) {
            if (it.itemId != itemId) continue;
            const int holder = ItemHolder(it.uid);
            if (holder >= 0 && holder != me) continue;
            SlotChoice c; c.kind = SlotChoice::Owned; c.itemId = itemId; c.ref = it.Ref(); c.name = name; c.rarity = it.rarity;
            c.condition = it.condition; c.broken = it.Broken(); c.uid = it.uid; c.inUse = InstanceUidOf(slotRef) == it.uid;
            out.push_back(c);
        }
        if (!researched && !isBase) {
            SlotChoice c; c.kind = SlotChoice::Locked; c.itemId = itemId; c.ref = itemId; c.name = name;
            out.push_back(c);
        }
        else if (researched && (!isBase || node)) {
            SlotChoice c; c.kind = SlotChoice::Create; c.itemId = itemId; c.ref = itemId; c.name = name;
            const int64_t cost = node ? node->purchaseCost : 0;
            c.cost = cost > 0 ? cost : ItemValue(itemId);
            out.push_back(c);
        }
    }

    bool GameLayer::ApplySlotChoice(TrainedUnit& unit, std::string& slotRef, const SlotChoice& c) {
        switch (c.kind) {
        case SlotChoice::Locked: return false;
        case SlotChoice::Base: case SlotChoice::Owned:
            if (c.broken || c.inUse) return false;
            slotRef = c.ref; return true;
        case SlotChoice::Create:
            if (m_Profile.energy < c.cost) {
                m_ResearchMessage = "Energia insufficiente per creare " + c.name;
                m_ResearchMessageTimer = 4.0f;
                return false;
            }
            {
                m_Profile.energy -= c.cost;
                ItemInstance& it = CreateItem(c.itemId, 0);
                slotRef = it.Ref();
                m_ResearchMessage = "Creato e equipaggiato su " + unit.customName + ": " + c.name + " (comune)";
                m_ResearchMessageTimer = 4.0f;
            }
            return true;
        }
        return false;
    }

    // ---------------------------------------------------------------------------------------------- pezzi grafici
    namespace {
        // Scheda di uno slot: icona, titolo dello slot, nome dell'oggetto, una riga di numeri. Ritorna true se cliccata.
        bool SlotCard(const char* id, ImVec2 size, const char* slotTitle, const char* hotkey, unsigned int tex, const std::string& name,
                      const ImVec4& nameCol, const std::vector<Stat>& stats, bool selected, bool empty, const char* emptyText, const ImVec4& emptyCol) {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
            const bool clicked = ImGui::InvisibleButton(id, size);
            const bool hov = ImGui::IsItemHovered();
            const ImU32 fill = selected ? Ui::U32(Ui::Col::Gold, 0.12f) : (hov ? IM_COL32(255, 240, 210, 16) : IM_COL32(255, 240, 210, 7));
            Ui::ChamferRect(dl, a, b, 10.0f, fill, Ui::U32(selected ? Ui::Col::Gold : Ui::Col::Steel, selected ? 0.95f : 0.7f), selected ? 1.6f : 1.0f);
            if (selected) Ui::CornerBrackets(dl, ImVec2(a.x - 3, a.y - 3), ImVec2(b.x + 3, b.y + 3), 12.0f, Ui::U32(Ui::Col::Gold), 2.0f);
            const float ic = size.y - 16.0f;
            IconBox(dl, ImVec2(a.x + 8.0f, a.y + 8.0f), ic, empty ? 0u : tex, empty ? Ui::Col::Steel : nameCol, empty);
            ImFont* fs = Ui::FontSmall(); ImFont* fv = Ui::FontStrong();
            const float tx = a.x + 8.0f + ic + 12.0f, tw = b.x - tx - 10.0f;
            Text(dl, fs, ImVec2(tx, a.y + 7.0f), selected ? Ui::Col::Gold : Ui::Col::Brass, slotTitle);
            if (hotkey && *hotkey) {
                const float hw = fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, hotkey).x + 12.0f;
                const ImVec2 ha(b.x - hw - 8.0f, a.y + 6.0f), hb(b.x - 8.0f, a.y + 8.0f + fs->FontSize);
                dl->AddRect(ha, hb, Ui::U32(Ui::Col::Steel), 3.0f);
                Text(dl, fs, ImVec2(ha.x + 6.0f, ha.y + 1.0f), Ui::Col::Ash, hotkey);
            }
            if (empty) Text(dl, fv, ImVec2(tx, a.y + 9.0f + fs->FontSize), emptyCol, emptyText);
            else {
                Text(dl, fv, ImVec2(tx, a.y + 9.0f + fs->FontSize), nameCol, Fit(fv, name, tw));
                DrawStats(dl, ImVec2(tx, a.y + 13.0f + fs->FontSize + fv->FontSize), tw, stats, false);
            }
            return clicked;
        }
    }

    // ---------------------------------------------------------------------------------------------- arsenale
    // Ordine delle voci: quello in uso, poi quello che si puo' mettere subito, poi da creare, infine da ricercare
    static void SortChoices(std::vector<GameLayer::SlotChoice>& v) {
        auto rank = [](const GameLayer::SlotChoice& c) {
            if (c.inUse) return 0;
            if (c.kind == GameLayer::SlotChoice::Base || (c.kind == GameLayer::SlotChoice::Owned && !c.broken)) return 1;
            if (c.kind == GameLayer::SlotChoice::Create) return 2;
            return 3;
        };
        std::stable_sort(v.begin(), v.end(), [&](const auto& a, const auto& b) { return rank(a) < rank(b); });
    }

    // Riga dell'arsenale: icona, nome, stato a destra, confronto sotto. Ritorna true se cliccata (e cliccabile).
    static bool ArsenalRow(const char* id, float width, unsigned int tex, const std::string& name, const ImVec4& nameCol, const char* badge,
                           const ImVec4& badgeCol, const std::vector<Stat>& stats, bool compare, bool enabled, bool inUse) {
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const float h = 66.0f;
        const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + width, a.y + h);
        ImGui::BeginDisabled(!enabled);
        const bool clicked = ImGui::InvisibleButton(id, ImVec2(width, h));
        ImGui::EndDisabled();
        const bool hov = ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled);
        const ImU32 fill = inUse ? Ui::U32(Ui::Col::Verdigris, 0.10f) : (hov && enabled ? IM_COL32(255, 240, 210, 22) : IM_COL32(255, 240, 210, 6));
        dl->AddRectFilled(a, b, fill, 3.0f);
        dl->AddRectFilled(a, ImVec2(a.x + 3.0f, b.y), Ui::U32(inUse ? Ui::Col::Verdigris : (enabled ? nameCol : Ui::Col::Steel), enabled ? 0.9f : 0.5f));
        if (hov && enabled) dl->AddRect(a, b, Ui::U32(Ui::Col::Gold, 0.7f), 3.0f);
        IconBox(dl, ImVec2(a.x + 12.0f, a.y + 7.0f), h - 14.0f, tex, nameCol, !enabled && !inUse);
        ImFont* fs = Ui::FontSmall(); ImFont* fb = Ui::FontBody();
        const float bw = fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, badge).x + 16.0f;
        const float tx = a.x + 12.0f + h - 14.0f + 12.0f, tw = b.x - tx - bw - 18.0f;
        Text(dl, fb, ImVec2(tx, a.y + 8.0f), enabled ? nameCol : Ui::Col::Ash, Fit(fb, name, tw));
        DrawStats(dl, ImVec2(tx, a.y + 14.0f + fb->FontSize), b.x - tx - 10.0f, stats, compare);
        const ImVec2 ba(b.x - bw - 10.0f, a.y + 9.0f), bb(b.x - 10.0f, a.y + 13.0f + fs->FontSize);
        Ui::ChamferRect(dl, ba, bb, 5.0f, Ui::U32(badgeCol, 0.14f), Ui::U32(badgeCol, 0.85f), 1.0f);
        Text(dl, fs, ImVec2(ba.x + 8.0f, ba.y + 2.0f), badgeCol, badge);
        ImGui::Dummy(ImVec2(0.0f, 4.0f));
        return clicked && enabled;
    }

    // ---------------------------------------------------------------------------------------------- Equipaggiamento
    void GameLayer::DrawCustomizeEquipment(TrainedUnit& unit, float width) {
        auto& bpm = BlueprintManager::Get();
        CollectLooks();
        const auto* ubp = bpm.GetUnit(unit.blueprintId);
        const bool noMelee = ubp && ubp->no_melee;
        if (noMelee) unit.meleeWeaponId.clear();
        std::string* refs[6] = { &unit.primaryWeaponId, &unit.secondaryWeaponId, &unit.meleeWeaponId, &unit.equipmentSlots[0], &unit.equipmentSlots[1], &unit.equipmentSlots[2] };
        static const char* titles[6] = { "PRIMARIA", "SECONDARIA", "MISCHIA", "OGGETTO 1", "OGGETTO 2", "OGGETTO 3" };
        static const char* keys[6] = { "1", "2", "3", "4", "5", "6" };
        m_CustomizeSlot = std::clamp(m_CustomizeSlot, 0, 5);

        auto nameColOf = [&](const std::string& ref) { return InstanceUidOf(ref) ? Rarity(ParseItemRef(ref).rarity).color : Ui::Col::Bone; };
        auto nameOf = [&](const std::string& ref) -> std::string {
            const auto* w = bpm.GetWeapon(BlueprintManager::BaseId(ref));
            return w ? ItemLabel(ref, w->displayName) : std::string();
        };

        // schede degli slot: 2 colonne x 3 righe
        const float gap = 10.0f, cw = (width - gap) * 0.5f, ch = 92.0f;
        for (int i = 0; i < 6; ++i) {
            if (i % 2) ImGui::SameLine(0.0f, gap);
            const std::string& ref = *refs[i];
            const WeaponBlueprint* w = ref.empty() ? nullptr : bpm.GetWeapon(ref);
            const bool empty = !w || (i == 2 && noMelee);
            const char* emptyText = (i == 2 && noMelee) ? "Non usa armi da mischia" : (i < 3 ? "Nessuna arma" : "Slot vuoto");
            ImGui::PushID(i);
            if (SlotCard("##slot", ImVec2(cw, ch), titles[i], i >= 3 ? keys[i] : nullptr, w ? IconTexture("Items/" + BlueprintManager::BaseId(ref)) : 0u,
                         nameOf(ref), nameColOf(ref), WeaponStats(w, nullptr), m_CustomizeSlot == i, empty, emptyText, Ui::Col::Ash))
                m_CustomizeSlot = i;
            ImGui::PopID();
            if (i % 2 == 1) ImGui::Dummy(ImVec2(0.0f, 2.0f));
        }

        // arsenale dello slot scelto
        const int s = m_CustomizeSlot;
        std::string& slotRef = *refs[s];
        const WeaponBlueprint* cur = slotRef.empty() ? nullptr : bpm.GetWeapon(slotRef);
        ImGui::Dummy(ImVec2(0.0f, 6.0f));
        char head[96]; std::snprintf(head, sizeof(head), "ARSENALE  -  %s", titles[s]);
        Ui::Heading(head);
        ImGui::Checkbox("Mostra anche quello da ricercare", &m_CustomizeShowLocked);

        if (s == 2 && noMelee) {
            ImGui::TextColored(Ui::Col::Ash, "Questa unita' non usa armi da mischia: in corpo a corpo colpisce con quello che ha in mano.");
            return;
        }
        std::vector<std::pair<std::string, const WeaponBlueprint*>> items;
        for (const auto& [wId, wBP] : bpm.GetWeapons()) {
            const bool fits = s == 0 ? (wBP.slot_type == WeaponSlotType::Primary && !wBP.is_equipment)
                            : s == 1 ? (wBP.slot_type == WeaponSlotType::Secondary && !wBP.is_equipment)
                            : s == 2 ? (wBP.slot_type == WeaponSlotType::Melee || wBP.is_melee)
                            : wBP.is_equipment;
            if (fits && bpm.CanEquip(wBP, unit.blueprintId)) items.push_back({ wId, &wBP });
        }
        std::sort(items.begin(), items.end(), [](const auto& x, const auto& y) { return x.second->displayName < y.second->displayName; });

        bool changed = false;
        ImGui::BeginChild("##arsenale", ImVec2(width, std::max(ImGui::GetContentRegionAvail().y, 320.0f)), false);
        const float rw = ImGui::GetContentRegionAvail().x - 4.0f;
        // togliere l'oggetto dallo slot
        {
            const bool none = slotRef.empty() || slotRef == "none";
            if (ArsenalRow("##nessuno", rw, 0u, s < 3 ? "Nessuna arma" : "Slot vuoto", Ui::Col::Ash, none ? "IN USO" : "TOGLI",
                           none ? Ui::Col::Verdigris : Ui::Col::Ash, {}, false, !none, none)) { slotRef.clear(); changed = true; }
        }
        std::vector<SlotChoice> choices;
        for (const auto& [wId, wBP] : items) GatherSlotChoices(unit, slotRef, wId, wBP->displayName, false, choices);
        SortChoices(choices);
        {
            for (size_t k = 0; k < choices.size(); ++k) {
                const SlotChoice& c = choices[k];
                const std::string& wId = c.itemId;
                if (c.kind == SlotChoice::Locked && !m_CustomizeShowLocked) continue;
                const WeaponBlueprint* w = bpm.GetWeapon(c.kind == SlotChoice::Owned ? c.ref : wId);
                char badge[64]; ImVec4 bc = Ui::Col::Ash; bool enabled = true;
                switch (c.kind) {
                case SlotChoice::Base: std::snprintf(badge, sizeof(badge), "%s", c.inUse ? "IN USO" : "DOTAZIONE"); bc = c.inUse ? Ui::Col::Verdigris : Ui::Col::Bone; break;
                case SlotChoice::Owned:
                    if (c.broken) { std::snprintf(badge, sizeof(badge), "ROTTO"); bc = Ui::Col::Ember; enabled = false; }
                    else if (c.inUse) { std::snprintf(badge, sizeof(badge), "IN USO"); bc = Ui::Col::Verdigris; }
                    else { std::snprintf(badge, sizeof(badge), "%s %d%%", Rarity(c.rarity).name, static_cast<int>(std::lround(c.condition))); bc = Rarity(c.rarity).color; }
                    break;
                case SlotChoice::Create: std::snprintf(badge, sizeof(badge), "CREA  %lld", static_cast<long long>(c.cost)); bc = m_Profile.energy >= c.cost ? Ui::Col::Gold : Ui::Col::Ember; break;
                case SlotChoice::Locked: std::snprintf(badge, sizeof(badge), "DA RICERCARE"); bc = Ui::Col::Steel; enabled = false; break;
                }
                if (c.inUse) enabled = false;
                const ImVec4 nc = c.kind == SlotChoice::Owned ? Rarity(c.rarity).color : Ui::Col::Bone;
                ImGui::PushID(wId.c_str()); ImGui::PushID(static_cast<int>(k));
                if (ArsenalRow("##voce", rw, IconTexture("Items/" + wId), c.name, nc, badge, bc, WeaponStats(w, cur), cur != nullptr && !c.inUse, enabled, c.inUse)
                    && ApplySlotChoice(unit, slotRef, c)) changed = true;
                if (ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled) && w) {
                    ImGui::BeginTooltip();
                    Ui::TextIn(Ui::FontStrong(), nc, c.name.c_str());
                    ImGui::TextColored(Ui::Col::Ash, "Danno: %s", w->damage.Text().c_str());
                    if (!w->is_melee && !w->is_equipment)
                        ImGui::TextColored(Ui::Col::Ash, "Caricatore %d  |  ricarica %.1f s  |  portata %.0f m", w->magazine_size, w->reload_time_sec, w->range_effective);
                    if (w->is_equipment && w->equipment_uses > 0) ImGui::TextColored(Ui::Col::Ash, "%d usi per partita", w->equipment_uses);
                    ImGui::TextColored(Ui::Col::Ash, "Peso %.1f kg  |  %d punti di battaglia", w->weight_kg, w->point_cost);
                    if (c.kind == SlotChoice::Owned) for (const auto& it : m_Inventory) if (it.uid == c.uid)
                        for (const auto& t : it.traits) if (const ItemTrait* tr = FindTrait(t)) ImGui::TextColored(Rarity(c.rarity).color, "%s: %s", tr->name, tr->effect);
                    if (c.kind == SlotChoice::Locked) ImGui::TextColored(Ui::Col::Rust, "Si sblocca nella Ricerca, sotto questa unita'.");
                    if (c.kind == SlotChoice::Create) ImGui::TextColored(Ui::Col::Gold, "Click: crea un esemplare comune con %lld di energia e lo equipaggia.", static_cast<long long>(c.cost));
                    ImGui::EndTooltip();
                }
                ImGui::PopID(); ImGui::PopID();
            }
        }
        ImGui::Dummy(ImVec2(0.0f, 6.0f));
        if (DrawLookCombo(unit, s)) changed = true;
        ImGui::EndChild();
        if (changed) ApplyUnitVisuals(unit);
    }

    // ---------------------------------------------------------------------------------------------- Armatura
    void GameLayer::DrawCustomizeArmor(TrainedUnit& unit, float width) {
        auto& bpm = BlueprintManager::Get();
        CollectLooks();
        // sei zone del corpo come un manichino (testa e busto, braccia, gambe), poi i pezzi in piu'
        static const int bodySlots[6] = { kSlotHead, kSlotTorso, kSlotArmL, kSlotArmR, kSlotLegL, kSlotLegR };
        static const int extraSlots[5] = { kSlotWaist, kSlotBack, kSlotBackDeco, kSlotHeadDeco, kSlotFace };
        auto cardFor = [&](int slot, ImVec2 size) {
            const std::string& ref = unit.ArmorSlotId(slot);
            const ArmorBlueprint* a = (ref.empty() || ref == "none") ? nullptr : bpm.GetArmorPiece(ref);
            const ImVec4 nc = InstanceUidOf(ref) ? Rarity(ParseItemRef(ref).rarity).color : Ui::Col::Bone;
            const std::string nm = a ? ItemLabel(ref, a->displayName) : std::string();
            const bool body = slot < 6;
            ImGui::PushID(slot);
            if (SlotCard("##zona", size, ArmorSlotLabel(slot), nullptr, a ? IconTexture("Items/" + BlueprintManager::BaseId(ref)) : 0u, nm, nc,
                         ArmorStats(a, nullptr), m_CustomizeArmorSlot == slot, a == nullptr, body ? "SCOPERTO" : "Vuoto", body ? Ui::Col::Ember : Ui::Col::Ash))
                m_CustomizeArmorSlot = slot;
            ImGui::PopID();
        };
        const float gap = 10.0f, cw = (width - gap) * 0.5f;
        for (int i = 0; i < 6; ++i) {
            if (i % 2) ImGui::SameLine(0.0f, gap);
            cardFor(bodySlots[i], ImVec2(cw, 84.0f));
            if (i % 2 == 1) ImGui::Dummy(ImVec2(0.0f, 2.0f));
        }
        ImGui::Dummy(ImVec2(0.0f, 2.0f));
        ImGui::TextColored(Ui::Col::Brass, "PEZZI IN PIU'");
        const float ew = (width - gap * 4.0f) / 5.0f;
        for (int i = 0; i < 5; ++i) {
            if (i) ImGui::SameLine(0.0f, gap);
            const int slot = extraSlots[i];
            const std::string& ref = unit.ArmorSlotId(slot);
            const ArmorBlueprint* a = (ref.empty() || ref == "none") ? nullptr : bpm.GetArmorPiece(ref);
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 p = ImGui::GetCursorScreenPos(), q(p.x + ew, p.y + 64.0f);
            ImGui::PushID(100 + slot);
            if (ImGui::InvisibleButton("##extra", ImVec2(ew, 64.0f))) m_CustomizeArmorSlot = slot;
            const bool sel = m_CustomizeArmorSlot == slot, hov = ImGui::IsItemHovered();
            Ui::ChamferRect(dl, p, q, 7.0f, sel ? Ui::U32(Ui::Col::Gold, 0.12f) : (hov ? IM_COL32(255, 240, 210, 16) : IM_COL32(255, 240, 210, 7)),
                            Ui::U32(sel ? Ui::Col::Gold : Ui::Col::Steel, 0.8f), sel ? 1.6f : 1.0f);
            IconBox(dl, ImVec2(p.x + 6.0f, p.y + 12.0f), 40.0f, a ? IconTexture("Items/" + BlueprintManager::BaseId(ref)) : 0u, Ui::Col::Steel, !a);
            ImFont* fs = Ui::FontSmall();
            Text(dl, fs, ImVec2(p.x + 52.0f, p.y + 8.0f), sel ? Ui::Col::Gold : Ui::Col::Brass, Fit(fs, ArmorSlotLabel(slot), ew - 56.0f));
            Text(dl, fs, ImVec2(p.x + 52.0f, p.y + 12.0f + fs->FontSize), a ? Ui::Col::Bone : Ui::Col::Ash, Fit(fs, a ? a->displayName : std::string("vuoto"), ew - 56.0f));
            if (hov && a) ImGui::SetTooltip("%s", a->displayName.c_str());
            ImGui::PopID();
        }

        // arsenale del posto scelto
        const int slot = m_CustomizeArmorSlot;
        std::string& slotRef = *unit.ArmorSlotRef(slot);
        const ArmorBlueprint* cur = (slotRef.empty() || slotRef == "none") ? nullptr : bpm.GetArmorPiece(slotRef);
        ImGui::Dummy(ImVec2(0.0f, 6.0f));
        char head[96]; std::snprintf(head, sizeof(head), "ARMERIA  -  %s", ArmorSlotLabel(slot));
        Ui::Heading(head);
        ImGui::Checkbox("Mostra anche quello da ricercare", &m_CustomizeShowLocked);
        std::vector<std::pair<std::string, const ArmorBlueprint*>> items;
        for (const auto& [aId, aBp] : bpm.GetArmorPieces())
            if (aBp.slot == slot && bpm.CanEquip(aBp, unit.blueprintId)) items.push_back({ aId, &aBp });
        std::sort(items.begin(), items.end(), [](const auto& x, const auto& y) { return x.second->displayName < y.second->displayName; });

        bool changed = false;
        ImGui::BeginChild("##armeria", ImVec2(width, std::max(ImGui::GetContentRegionAvail().y, 320.0f)), false);
        const float rw = ImGui::GetContentRegionAvail().x - 4.0f;
        {
            const bool none = !cur;
            const char* nm = slot < 6 ? "Scoperto: nessuna protezione" : "Nessun pezzo";
            if (ArsenalRow("##nessuno", rw, 0u, nm, slot < 6 ? Ui::Col::Ember : Ui::Col::Ash, none ? "IN USO" : "TOGLI",
                           none ? Ui::Col::Verdigris : Ui::Col::Ash, {}, false, !none, none)) { slotRef = "none"; changed = true; }
            if (ImGui::IsItemHovered() && slot < 6) ImGui::SetTooltip("Qui i colpi arrivano pieni, letali.");
        }
        std::vector<SlotChoice> choices;
        for (const auto& [aId, aBp] : items) GatherSlotChoices(unit, slotRef, aId, aBp->displayName, true, choices);
        SortChoices(choices);
        {
            for (size_t k = 0; k < choices.size(); ++k) {
                const SlotChoice& c = choices[k];
                const std::string& aId = c.itemId;
                if (c.kind == SlotChoice::Locked && !m_CustomizeShowLocked) continue;
                const ArmorBlueprint* a = bpm.GetArmorPiece(c.kind == SlotChoice::Owned ? c.ref : aId);
                char badge[64]; ImVec4 bc = Ui::Col::Ash; bool enabled = true;
                switch (c.kind) {
                case SlotChoice::Base: std::snprintf(badge, sizeof(badge), "%s", c.inUse ? "IN USO" : "DOTAZIONE"); bc = c.inUse ? Ui::Col::Verdigris : Ui::Col::Bone; break;
                case SlotChoice::Owned:
                    if (c.broken) { std::snprintf(badge, sizeof(badge), "ROTTO"); bc = Ui::Col::Ember; enabled = false; }
                    else if (c.inUse) { std::snprintf(badge, sizeof(badge), "IN USO"); bc = Ui::Col::Verdigris; }
                    else { std::snprintf(badge, sizeof(badge), "%s %d%%", Rarity(c.rarity).name, static_cast<int>(std::lround(c.condition))); bc = Rarity(c.rarity).color; }
                    break;
                case SlotChoice::Create: std::snprintf(badge, sizeof(badge), "CREA  %lld", static_cast<long long>(c.cost)); bc = m_Profile.energy >= c.cost ? Ui::Col::Gold : Ui::Col::Ember; break;
                case SlotChoice::Locked: std::snprintf(badge, sizeof(badge), "DA RICERCARE"); bc = Ui::Col::Steel; enabled = false; break;
                }
                if (c.inUse) enabled = false;
                const ImVec4 nc = c.kind == SlotChoice::Owned ? Rarity(c.rarity).color : Ui::Col::Bone;
                ImGui::PushID(aId.c_str()); ImGui::PushID(static_cast<int>(k));
                if (ArsenalRow("##voce", rw, IconTexture("Items/" + aId), c.name, nc, badge, bc, ArmorStats(a, cur), !c.inUse, enabled, c.inUse)
                    && ApplySlotChoice(unit, slotRef, c)) changed = true;
                if (ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled) && a) {
                    ImGui::BeginTooltip();
                    Ui::TextIn(Ui::FontStrong(), nc, c.name.c_str());
                    ImGui::TextColored(Ui::Col::Ash, "Potere d'arresto %d  |  integrita' %.0f  |  copertura %.0f%%", a->armorRating, a->maxDurability, a->coverage * 100.0f);
                    ImGui::TextColored(Ui::Col::Ash, "Peso %.1f kg  |  %d punti di battaglia", a->weight, a->pointCost);
                    ImGui::PushTextWrapPos(ImGui::GetFontSize() * 30.0f);
                    ImGui::TextColored(Ui::Col::Ash, "Difese: %s", ResistText(a->resist).c_str());
                    ImGui::PopTextWrapPos();
                    if (c.kind == SlotChoice::Owned) for (const auto& it : m_Inventory) if (it.uid == c.uid)
                        for (const auto& t : it.traits) if (const ItemTrait* tr = FindTrait(t)) ImGui::TextColored(Rarity(c.rarity).color, "%s: %s", tr->name, tr->effect);
                    if (c.kind == SlotChoice::Locked) ImGui::TextColored(Ui::Col::Rust, "Si sblocca nella Ricerca, sotto questa unita'.");
                    if (c.kind == SlotChoice::Create) ImGui::TextColored(Ui::Col::Gold, "Click: crea un esemplare comune con %lld di energia e lo equipaggia.", static_cast<long long>(c.cost));
                    ImGui::EndTooltip();
                }
                ImGui::PopID(); ImGui::PopID();
            }
        }
        ImGui::Dummy(ImVec2(0.0f, 6.0f));
        if (DrawLookCombo(unit, 6 + slot)) changed = true;
        ImGui::EndChild();
        if (changed) ApplyUnitVisuals(unit);
    }

    // ---------------------------------------------------------------------------------------------- Aspetto
    void GameLayer::DrawCustomizeAppearance(TrainedUnit& unit, float width) {
        const int bodyKind = static_cast<int>(BodyKindForUnit(unit.blueprintId));
        const std::string lb = BodyLabelOf(bodyKind);
        Ui::Heading("NOME");
        char nameBuf[64];
        std::snprintf(nameBuf, sizeof(nameBuf), "%s", unit.customName.c_str());
        ImGui::PushFont(Ui::FontStrong());
        ImGui::SetNextItemWidth(width);
        if (ImGui::InputText("##nome", nameBuf, IM_ARRAYSIZE(nameBuf))) unit.customName = nameBuf;
        ImGui::PopFont();
        ImGui::TextColored(Ui::Col::Ash, "Il nome con cui compare in squadra e nel riepilogo di fine partita.");

        ImGui::Dummy(ImVec2(0.0f, 10.0f));
        Ui::Heading("CARNAGIONE");
        std::vector<glm::vec3> tones;
        if (lb == "vrepigh") tones.assign(std::begin(kVrepighSkin), std::end(kVrepighSkin));
        else if (lb == "pighcib") tones = { kPighcibSkin, glm::vec3(0.44f, 0.41f, 0.43f), kVrepighSkin[0], kVrepighSkin[1], glm::vec3(0.34f, 0.30f, 0.33f), kVrepighSkin[2] };
        else tones = { glm::vec3(0.86f, 0.68f, 0.58f), glm::vec3(0.80f, 0.62f, 0.52f), glm::vec3(0.70f, 0.52f, 0.40f), glm::vec3(0.56f, 0.40f, 0.30f), glm::vec3(0.42f, 0.29f, 0.21f), glm::vec3(0.30f, 0.20f, 0.15f) };
        const float sw = std::min(72.0f, (width - 10.0f * (tones.size() - 1)) / tones.size());
        ImDrawList* dl = ImGui::GetWindowDrawList();
        for (size_t i = 0; i < tones.size(); ++i) {
            if (i) ImGui::SameLine(0.0f, 10.0f);
            const ImVec2 p = ImGui::GetCursorScreenPos(), q(p.x + sw, p.y + sw);
            ImGui::PushID(static_cast<int>(i));
            if (ImGui::InvisibleButton("##tono", ImVec2(sw, sw))) { unit.armorColor = glm::vec4(tones[i], 1.0f); ApplyUnitVisuals(unit); }
            const bool hov = ImGui::IsItemHovered();
            const bool sel = glm::length(glm::vec3(unit.armorColor) - tones[i]) < 0.01f;
            dl->AddRectFilled(p, q, ImGui::GetColorU32(ImVec4(tones[i].r, tones[i].g, tones[i].b, 1.0f)), 4.0f);
            if (sel) { dl->AddRect(ImVec2(p.x - 4, p.y - 4), ImVec2(q.x + 4, q.y + 4), Ui::U32(Ui::Col::Gold), 5.0f, 0, 2.5f); }
            else if (hov) dl->AddRect(ImVec2(p.x - 2, p.y - 2), ImVec2(q.x + 2, q.y + 2), Ui::U32(Ui::Col::Bone, 0.7f), 5.0f, 0, 1.5f);
            ImGui::PopID();
        }
        ImGui::Dummy(ImVec2(0.0f, 6.0f));
        ImGui::SetNextItemWidth(width * 0.6f);
        if (ImGui::ColorEdit3("Tinta libera", glm::value_ptr(unit.armorColor), ImGuiColorEditFlags_NoInputs | ImGuiColorEditFlags_PickerHueWheel)) ApplyUnitVisuals(unit);
        ImGui::TextColored(Ui::Col::Ash, "La pelle ha gia' i muscoli, le vene e le chiazze della razza: la tinta li colora.");
        ImGui::Dummy(ImVec2(0.0f, 10.0f));
        Ui::Heading("ANTEPRIMA");
        ImGui::TextWrapped("Trascina col tasto sinistro sul personaggio per girarlo, rotellina per avvicinarti. In basso: posa, rotazione, centra.");
    }

    // ---------------------------------------------------------------------------------------------- finestra
    void GameLayer::RenderCustomizeModal() {
        if (!m_ShowCustomizeModal) return;
        ImGuiIO& io = ImGui::GetIO();
        const float panelW = std::min(820.0f, io.DisplaySize.x * 0.46f);
        ImGui::SetNextWindowPos(ImVec2(0.0f, 0.0f), ImGuiCond_Always);
        ImGui::SetNextWindowSize(ImVec2(panelW, io.DisplaySize.y), ImGuiCond_Always);
        ImGui::SetNextWindowBgAlpha(0.92f);
        if (ImGui::Begin("##PersonalizzaUnita", nullptr, ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoScrollbar)) {
            if (m_PlayerRoster.empty() || m_SelectedVaultIndex >= m_PlayerRoster.size()) {
                m_ShowCustomizeModal = false;
                ImGui::End();
                return;
            }
            TrainedUnit& unit = m_PlayerRoster[m_SelectedVaultIndex];
            if (!m_CustomizeHasBackup) { m_CustomizeBackup = unit; m_CustomizeHasBackup = true; }
            const auto* ubp = BlueprintManager::Get().GetUnit(unit.blueprintId);
            const float innerW = panelW - ImGui::GetStyle().WindowPadding.x * 2.0f;

            // intestazione: nome grande, classe, numeri dell'unita'
            Ui::TextIn(Ui::FontSmall(), Ui::Col::Brass, "PERSONALIZZA");
            Ui::TextIn(Ui::FontTitle(), Ui::Col::Bone, unit.customName.c_str());
            ImGui::SameLine();
            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + 8.0f);
            Ui::Chip(ubp ? ubp->displayName.c_str() : unit.blueprintId.c_str(), Ui::Col::Gold);
            {
                const float maxW = ubp ? ubp->weight_capacity : 60.0f, w = unit.CalculateTotalWeight();
                int ar = 0;
                for (int sl = 0; sl < 6; ++sl) if (const auto* a = BlueprintManager::Get().GetArmorPiece(unit.ArmorSlotId(sl))) ar += a->armorRating;
                char pts[32], hp[32], arb[32], kg[48];
                std::snprintf(pts, sizeof(pts), "%d", unit.CalculateBattlePoints());
                std::snprintf(hp, sizeof(hp), "%.0f", ubp ? ubp->health : 0.0f);
                std::snprintf(arb, sizeof(arb), "%d", ar);
                std::snprintf(kg, sizeof(kg), "%.1f / %.0f kg", w, maxW);
                const float tw = (innerW - 30.0f) / 4.0f;
                Ui::StatTile("PUNTI SQUADRA", pts, tw, Ui::Col::Gold); ImGui::SameLine(0.0f, 10.0f);
                Ui::StatTile("SALUTE", hp, tw); ImGui::SameLine(0.0f, 10.0f);
                Ui::StatTile("ARMATURA (AR)", arb, tw); ImGui::SameLine(0.0f, 10.0f);
                Ui::StatTile("CARICO", kg, tw, w > maxW ? Ui::Col::Ember : Ui::Col::Bone);
                Ui::Meter(maxW > 0.0f ? w / maxW : 0.0f, ImVec2(innerW, 5.0f), w > maxW ? Ui::Col::Ember : Ui::Col::Brass);
                if (w > maxW) ImGui::TextColored(Ui::Col::Ember, "Sovraccarico: l'unita' si muove piu' lenta.");
            }
            ImGui::Dummy(ImVec2(0.0f, 4.0f));

            const char* tabNames[3] = { "ASPETTO", "EQUIPAGGIAMENTO", "ARMATURA" };
            const float tabW = (innerW - 16.0f) / 3.0f;
            for (int i = 0; i < 3; ++i) {
                if (i > 0) ImGui::SameLine(0.0f, 8.0f);
                if (Ui::NavTab(tabNames[i], tabW, 40.0f, m_CustomizeMainTab == i)) m_CustomizeMainTab = i;
            }
            ImGui::Dummy(ImVec2(0.0f, 6.0f));

            const float footerH = 62.0f + (m_ResearchMessageTimer > 0.0f ? 24.0f : 0.0f);
            // a risoluzioni basse il contenuto scorre tutto insieme (l'arsenale tiene almeno 320 punti di altezza)
            ImGui::BeginChild("##contenuto", ImVec2(innerW, ImGui::GetContentRegionAvail().y - footerH), false);
            const float cw = ImGui::GetContentRegionAvail().x;
            if (m_CustomizeMainTab == 0) DrawCustomizeAppearance(unit, cw);
            else if (m_CustomizeMainTab == 1) DrawCustomizeEquipment(unit, cw);
            else DrawCustomizeArmor(unit, cw);
            ImGui::EndChild();

            // esito dell'ultimo acquisto
            if (m_ResearchMessageTimer > 0.0f && !m_ResearchMessage.empty()) {
                m_ResearchMessageTimer -= io.DeltaTime;
                const bool bad = m_ResearchMessage.find("insufficiente") != std::string::npos;
                ImGui::TextColored(bad ? Ui::Col::Ember : Ui::Col::Verdigris, "%s", m_ResearchMessage.c_str());
            }
            // fondo: ripristina (secondo la scheda), annulla, salva
            ImGui::Dummy(ImVec2(0.0f, 4.0f));
            const float bw = (innerW - 20.0f) / 3.0f;
            const char* resetLabel = m_CustomizeMainTab == 2 ? "ARMATURA BASE" : (m_CustomizeMainTab == 1 ? "DOTAZIONE BASE" : "COLORE BASE");
            if (Ui::Button(resetLabel, ImVec2(bw, 44.0f), Ui::Btn::Ghost)) {
                if (m_CustomizeMainTab == 2) unit.ApplyDefaultArmor();
                else if (m_CustomizeMainTab == 1) { auto keepArmor = unit; unit.ApplyDefaultLoadout(); for (int sl = 0; sl < kArmorSlotCount; ++sl) *unit.ArmorSlotRef(sl) = keepArmor.ArmorSlotId(sl); }
                else unit.armorColor = m_CustomizeBackup.armorColor;
                ApplyUnitVisuals(unit);
            }
            ImGui::SameLine(0.0f, 10.0f);
            if (Ui::Button("ANNULLA", ImVec2(bw, 44.0f), Ui::Btn::Ghost)) {
                if (m_CustomizeHasBackup) { unit = m_CustomizeBackup; ApplyUnitVisuals(unit); }
                m_ShowCustomizeModal = false;
                m_CustomizeHasBackup = false;
            }
            ImGui::SameLine(0.0f, 10.0f);
            if (Ui::Button("SALVA E CHIUDI", ImVec2(bw, 44.0f), Ui::Btn::Primary)) {
                m_ShowCustomizeModal = false;
                m_CustomizeHasBackup = false;
                SaveProfileIfChanged();
            }
        }
        ImGui::End();

        // barra dell'anteprima (in basso, sopra la scena)
        if (m_ShowCustomizeModal) {
            const float barW = 560.0f;
            ImGui::SetNextWindowPos(ImVec2(panelW + (io.DisplaySize.x - panelW - barW) * 0.5f, io.DisplaySize.y - 72.0f), ImGuiCond_Always);
            ImGui::SetNextWindowSize(ImVec2(barW, 58.0f), ImGuiCond_Always);
            ImGui::SetNextWindowBgAlpha(0.75f);
            ImGui::Begin("##AnteprimaBarra", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove);
            static const char* anims[4] = { "Fermo", "Mira", "Cammina", "Corre" };
            for (int i = 0; i < 4; ++i) {
                if (i > 0) ImGui::SameLine(0.0f, 6.0f);
                if (Ui::NavTab(anims[i], 88.0f, 32.0f, m_CustomizePreviewAnim == i)) m_CustomizePreviewAnim = i;
            }
            ImGui::SameLine(0.0f, 12.0f);
            ImGui::SetCursorPosY(ImGui::GetCursorPosY() + 4.0f);
            ImGui::Checkbox("Ruota", &m_CustomizeAutoRotate);
            ImGui::SameLine();
            if (Ui::PlainButton("Centra")) { m_CustomizeYaw = 200.0f; m_CustomizeZoom = 1.0f; }
            ImGui::End();
        }
    }

}
