// Garage (scheda GARAGE del menu), sul modello del garage di World of Tanks: l'unita' scelta sta al centro, in piedi
// sul campo; intorno, in finestre trasparenti (il trascinamento sul personaggio resta libero):
//   - in alto a sinistra la TESTATA: grado nel rombo, nome grande, classe e fazione, punti studio verso l'unita' che
//     sblocca, i comandi (personalizza, equipaggia, congeda);
//   - sotto la DOTAZIONE a caselle (icona, nome del colore della rarita'; un click apre la personalizzazione su quello
//     slot) e la riga dei pezzi d'armatura;
//   - a destra le STATISTICHE: quattro numeri grandi, le barre, le difese della razza a griglia (verde difesa, rosso
//     debolezza);
//   - in basso la CASERMA: una scheda per unita' del garage (grado, nome, classe, stemma, punti, in squadra o in
//     riserva) e la scheda per comprarne di nuove;
//   - sopra la caserma, a destra, il grande IN BATTAGLIA (porta allo schieramento, come GIOCA) con la coda in cui
//     entra la squadra e le riparazioni se cadessero tutti.
#include "GameLayer.h"
#include "UiTheme.h"
#include "ItemRarity.h"
#include "VsBotMatchmaker.h"
#include "Engine/AssetManager/DamageTypes.h"
#include <imgui.h>
#include <imgui_internal.h>
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace SunEngine {

    namespace {
        constexpr ImGuiWindowFlags kGarageWin = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoBackground |
                                                ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse;
        const ImU32 kPanel = IM_COL32(14, 12, 10, 200);

        ImVec4 Fade(const ImVec4& c, float a) { return ImVec4(c.x, c.y, c.z, c.w * a); }
        float TextW(ImFont* f, const char* s) { return f->CalcTextSizeA(f->FontSize, FLT_MAX, 0.0f, s).x; }
        void Txt(ImDrawList* dl, ImFont* f, ImVec2 p, const ImVec4& c, const char* s) { dl->AddText(f, f->FontSize, p, Ui::U32(c), s); }
        std::string FitText(ImFont* f, const std::string& s, float w) {
            if (TextW(f, s.c_str()) <= w) return s;
            std::string t = s;
            while (!t.empty() && TextW(f, (t + "...").c_str()) > w) t.pop_back();
            return t + "...";
        }
        std::string Upper(std::string s) { for (auto& ch : s) ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch))); return s; }
        std::string Thousands(long long v) {
            std::string s = std::to_string(v < 0 ? -v : v), o;
            for (size_t i = 0; i < s.size(); ++i) { if (i && (s.size() - i) % 3 == 0) o += '.'; o += s[i]; }
            return (v < 0 ? "-" : "") + o;
        }
        void Img(ImDrawList* dl, unsigned int tex, ImVec2 a, ImVec2 b, float alpha) {
            if (tex) dl->AddImage(reinterpret_cast<ImTextureID>(static_cast<intptr_t>(tex)), a, b, ImVec2(0, 0), ImVec2(1, 1), IM_COL32(255, 255, 255, static_cast<int>(255 * alpha)));
        }
        // titoletto di sezione: lettere spaziate d'oro e un filo
        void Label(ImDrawList* dl, ImVec2 p, const char* s, float lineW = 120.0f) {
            ImFont* f = Ui::FontSmall();
            Txt(dl, f, p, Ui::Col::Gold, s);
            const float w = TextW(f, s);
            dl->AddLine(ImVec2(p.x + w + 10.0f, p.y + f->FontSize * 0.55f), ImVec2(p.x + w + 10.0f + lineW, p.y + f->FontSize * 0.55f), Ui::U32(Ui::Col::Brass, 0.5f));
        }
        // rombo col grado romano
        void TierDiamond(ImDrawList* dl, ImVec2 c, float r, int tier, const ImVec4& col) {
            const ImVec2 pts[4] = { ImVec2(c.x, c.y - r), ImVec2(c.x + r, c.y), ImVec2(c.x, c.y + r), ImVec2(c.x - r, c.y) };
            dl->AddConvexPolyFilled(pts, 4, IM_COL32(14, 12, 10, 170));
            dl->AddPolyline(pts, 4, Ui::U32(col), ImDrawFlags_Closed, 1.5f);
            ImFont* f = Ui::FontHeading();
            const char* t = Ui::Roman(std::max(1, tier));
            const float w = TextW(f, t);
            Txt(dl, f, ImVec2(c.x - w * 0.5f, c.y - f->FontSize * 0.5f), col, t);
        }
        // barra sottile oro
        void Bar(ImDrawList* dl, ImVec2 a, float w, float h, float frac, const ImVec4& col) {
            dl->AddRectFilled(a, ImVec2(a.x + w, a.y + h), IM_COL32(255, 240, 210, 22));
            dl->AddRectFilled(a, ImVec2(a.x + w * std::clamp(frac, 0.0f, 1.0f), a.y + h), Ui::U32(col));
        }
        // pulsante piatto a lettere spaziate (comandi secondari della testata)
        bool SmallButton(const char* id, const char* label, ImVec2 size, const ImVec4& col, bool enabled = true) {
            const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
            const bool clicked = ImGui::InvisibleButton(id, size) && enabled;
            const bool hov = ImGui::IsItemHovered() && enabled;
            ImDrawList* dl = ImGui::GetWindowDrawList();
            dl->AddRectFilled(a, b, hov ? IM_COL32(40, 34, 24, 220) : IM_COL32(14, 12, 10, 190));
            dl->AddRect(a, b, Ui::U32(col, enabled ? (hov ? 0.9f : 0.45f) : 0.2f));
            ImFont* f = Ui::FontSmall();
            const float w = TextW(f, label);
            Txt(dl, f, ImVec2(a.x + (size.x - w) * 0.5f, a.y + (size.y - f->FontSize) * 0.5f), enabled ? (hov ? Ui::Col::Gold : col) : Fade(Ui::Col::Ash, 0.5f), label);
            return clicked;
        }
    }

    void GameLayer::RenderStasisVaultUI() {
        ImGuiIO& io = ImGui::GetIO();
        const float W = io.DisplaySize.x, H = io.DisplaySize.y;
        auto& bpm = BlueprintManager::Get();
        if (m_PlayerRoster.empty()) { RenderDismissModal(); return; }
        m_SelectedVaultIndex = std::clamp(m_SelectedVaultIndex, 0, static_cast<int>(m_PlayerRoster.size()) - 1);
        TrainedUnit& unit = m_PlayerRoster[m_SelectedVaultIndex];
        const UnitBlueprint* bp = bpm.GetUnit(unit.blueprintId);
        const ResearchNode* node = m_ResearchTree.FindNodeByUnit(unit.blueprintId);
        const ResearchFaction* fac = node ? m_ResearchTree.FactionOf(node->id) : nullptr;
        const int special = SpecialTierOf(unit);
        const int tier = special > 0 ? special : (node ? node->tier : 1);
        const bool premium = special > 0 || (node && node->premium);
        const ImVec4 tierCol = premium ? ImVec4(0.93f, 0.74f, 0.36f, 1.0f) : Ui::Col::Gold;
        auto openCustomize = [&](int tab) {
            m_ShowCustomizeModal = true; m_CustomizeMainTab = tab; m_CustomizeHasBackup = false; m_CustomizeZoom = 1.0f;
        };

        const float margin = 40.0f, top = 88.0f, dockH = 214.0f;
        ImFont* fS = Ui::FontSmall(); ImFont* fB = Ui::FontBody(); ImFont* fSt = Ui::FontStrong();
        {   // ombre sui bordi dello schermo, sotto i pannelli: le scritte si leggono anche sul cielo chiaro (finestra che
            // non prende il mouse: il trascinamento sul personaggio resta libero)
            ImGui::SetNextWindowPos(ImVec2(0.0f, 60.0f));
            ImGui::SetNextWindowSize(ImVec2(W, H - 60.0f));
            ImGui::Begin("##garage_ombra", nullptr, kGarageWin | ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoFocusOnAppearing);
            ImDrawList* bg = ImGui::GetWindowDrawList();
            const ImU32 dark = IM_COL32(6, 5, 4, 190), clear = IM_COL32(6, 5, 4, 0);
            bg->AddRectFilledMultiColor(ImVec2(0.0f, 60.0f), ImVec2(640.0f, H), dark, clear, clear, dark);
            bg->AddRectFilledMultiColor(ImVec2(W - 560.0f, 60.0f), ImVec2(W, H), clear, IM_COL32(6, 5, 4, 130), IM_COL32(6, 5, 4, 130), clear);
            ImGui::End();
        }

        // ------------------------------------------------------------------ testata
        ImGui::SetNextWindowPos(ImVec2(margin, top));
        ImGui::SetNextWindowSize(ImVec2(560.0f, 210.0f));
        ImGui::Begin("##garage_testata", nullptr, kGarageWin);
        {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 o = ImGui::GetWindowPos();
            TierDiamond(dl, ImVec2(o.x + 30.0f, o.y + 34.0f), 26.0f, tier, tierCol);
            ImFont* fN = Ui::FontName();
            const std::string nm = FitText(fN, unit.customName, 470.0f);
            dl->AddText(fN, fN->FontSize, ImVec2(o.x + 76.0f, o.y + 9.0f), IM_COL32(0, 0, 0, 150), nm.c_str());   // ombra
            Txt(dl, fN, ImVec2(o.x + 74.0f, o.y + 7.0f), Ui::Col::Bone, nm.c_str());
            float cx = o.x + 76.0f;
            const float cy = o.y + 14.0f + fN->FontSize;
            if (fac) {
                Img(dl, IconTexture("Factions/" + fac->id), ImVec2(cx, cy), ImVec2(cx + 20.0f, cy + 20.0f), 0.85f);
                cx += 28.0f;
            }
            std::string cls = Upper(bp ? bp->displayName : std::string("Unita'"));
            if (fac) cls += "  -  " + Upper(fac->name);
            if (premium) cls += "  -  ELITE";
            Txt(dl, fS, ImVec2(cx, cy + 1.0f), Ui::Col::Ash, FitText(fS, cls, 470.0f - (cx - o.x - 76.0f)).c_str());

            // punti studio verso la prossima unita' del ramo (quella piu' vicina da sbloccare)
            const int64_t sp = [&] { auto it = m_Profile.studyPoints.find(unit.blueprintId); return it != m_Profile.studyPoints.end() ? it->second : int64_t(0); }();
            const ResearchNode* next = nullptr;
            if (node) {
                for (const auto& f : m_ResearchTree.GetFactions())
                    for (const auto& n : f.nodes) {
                        if (n.unitId.empty() || n.premium || m_ResearchTree.IsResearched(m_Profile, n)) continue;
                        if (m_ResearchTree.FindStudySource(n) != node) continue;
                        if (!next || n.researchCost < next->researchCost) next = &n;
                    }
            }
            const float by = cy + 36.0f;
            char line[160];
            Txt(dl, fS, ImVec2(o.x, by), Ui::Col::Ash, "PUNTI STUDIO");
            if (next) std::snprintf(line, sizeof(line), "%s / %s  ->  %s", Thousands(sp).c_str(), Thousands(next->researchCost).c_str(), next->name.c_str());
            else std::snprintf(line, sizeof(line), "%s  -  ramo completo", Thousands(sp).c_str());
            Txt(dl, fS, ImVec2(o.x + 440.0f - TextW(fS, line), by), Ui::Col::Bone, line);
            Bar(dl, ImVec2(o.x, by + fS->FontSize + 5.0f), 440.0f, 5.0f, next ? static_cast<float>(sp) / std::max<int64_t>(1, next->researchCost) : 1.0f,
                next && sp >= next->researchCost ? Ui::Col::Verdigris : Ui::Col::Gold);
            if (const int64_t left = RebuildSecondsLeft(unit); left > 0) {
                std::snprintf(line, sizeof(line), "IN RICOSTRUZIONE  %lld:%02lld", static_cast<long long>(left / 60), static_cast<long long>(left % 60));
                Txt(dl, fS, ImVec2(o.x + 460.0f, by), Ui::Col::Ember, line);
            }

            ImGui::SetCursorScreenPos(ImVec2(o.x, by + fS->FontSize + 22.0f));
            if (SmallButton("##pers", "PERSONALIZZA", ImVec2(150.0f, 36.0f), Ui::Col::Bone)) openCustomize(0);
            Ui::Tip("Aspetto, colori e nome dell'unita'.");
            ImGui::SameLine(0.0f, 10.0f);
            if (SmallButton("##equip", "EQUIPAGGIA", ImVec2(140.0f, 36.0f), Ui::Col::Bone)) openCustomize(1);
            Ui::Tip("Armi, oggetti e armature.");
            ImGui::SameLine(0.0f, 10.0f);
            const bool canDismiss = m_PlayerRoster.size() > 1 && !m_Story.active;
            if (SmallButton("##congeda", "CONGEDA", ImVec2(120.0f, 36.0f), ImVec4(0.83f, 0.52f, 0.45f, 1.0f), canDismiss)) m_DismissIndex = m_SelectedVaultIndex;
            Ui::Tip(canDismiss ? "Toglie l'unita' dal garage: quello che ha addosso torna nel magazzino."
                               : (m_Story.active ? "Non durante un capitolo della PVE-STORY." : "Nel garage deve restare almeno un'unita'."));
        }
        ImGui::End();

        // ------------------------------------------------------------------ dotazione
        const float loadY = top + 222.0f;
        ImGui::SetNextWindowPos(ImVec2(margin, loadY));
        ImGui::SetNextWindowSize(ImVec2(380.0f, std::max(300.0f, H - dockH - loadY - 10.0f)));
        ImGui::Begin("##garage_dotazione", nullptr, kGarageWin);
        {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 o = ImGui::GetWindowPos();
            Label(dl, o, "DOTAZIONE");
            const bool noMelee = bp && bp->no_melee;
            std::string* refs[6] = { &unit.primaryWeaponId, &unit.secondaryWeaponId, &unit.meleeWeaponId, &unit.equipmentSlots[0], &unit.equipmentSlots[1], &unit.equipmentSlots[2] };
            static const char* titles[6] = { "PRIMARIA", "SECONDARIA", "CORPO A CORPO", "OGGETTO 1", "OGGETTO 2", "OGGETTO 3" };
            const float gap = 8.0f, colW = 176.0f, y0 = o.y + 30.0f;
            // primaria larga, secondaria e mischia affiancate, i tre oggetti in fila
            const ImVec2 pos[6] = { ImVec2(o.x, y0), ImVec2(o.x, y0 + 98.0f), ImVec2(o.x + colW + gap, y0 + 98.0f),
                                    ImVec2(o.x, y0 + 206.0f), ImVec2(o.x + 120.0f, y0 + 206.0f), ImVec2(o.x + 240.0f, y0 + 206.0f) };
            const ImVec2 size[6] = { ImVec2(2 * colW + gap, 90.0f), ImVec2(colW, 100.0f), ImVec2(colW, 100.0f),
                                     ImVec2(112.0f, 100.0f), ImVec2(112.0f, 100.0f), ImVec2(112.0f, 100.0f) };
            for (int i = 0; i < 6; ++i) {
                const std::string& ref = *refs[i];
                const WeaponBlueprint* w = ref.empty() ? nullptr : bpm.GetWeapon(ref);
                const bool none = !w || (i == 2 && noMelee);
                const ImVec2 a = pos[i], b(a.x + size[i].x, a.y + size[i].y);
                ImGui::SetCursorScreenPos(a);
                ImGui::PushID(i);
                const bool clicked = ImGui::InvisibleButton("##slot", size[i]);
                const bool hov = ImGui::IsItemHovered();
                ImGui::PopID();
                const ImVec4 rc = none ? Ui::Col::Steel : (InstanceUidOf(ref) ? Rarity(ParseItemRef(ref).rarity).color : ImVec4(0.55f, 0.55f, 0.55f, 1.0f));
                if (none) {
                    dl->AddRectFilled(a, b, IM_COL32(14, 12, 10, hov ? 170 : 110));
                    for (float x = a.x; x < b.x; x += 10.0f) { dl->AddLine(ImVec2(x, a.y), ImVec2(std::min(x + 5.0f, b.x), a.y), Ui::U32(Ui::Col::Steel, 0.8f)); dl->AddLine(ImVec2(x, b.y), ImVec2(std::min(x + 5.0f, b.x), b.y), Ui::U32(Ui::Col::Steel, 0.8f)); }
                    dl->AddLine(a, ImVec2(a.x, b.y), Ui::U32(Ui::Col::Steel, 0.6f)); dl->AddLine(ImVec2(b.x, a.y), b, Ui::U32(Ui::Col::Steel, 0.6f));
                }
                else {
                    dl->AddRectFilled(a, b, hov ? IM_COL32(34, 29, 21, 225) : kPanel);
                    dl->AddRect(a, b, hov ? Ui::U32(Ui::Col::Gold, 0.7f) : IM_COL32(255, 255, 255, 18));
                    dl->AddRectFilled(a, ImVec2(a.x + 3.0f, b.y), Ui::U32(rc));
                    const float isz = size[i].x > 200.0f ? 70.0f : (size[i].x > 150.0f ? 60.0f : 46.0f);
                    Img(dl, IconTexture("Items/" + BlueprintManager::BaseId(ref)), ImVec2(b.x - isz - 8.0f, a.y + 8.0f), ImVec2(b.x - 8.0f, a.y + 8.0f + isz), 0.92f);
                }
                Txt(dl, fS, ImVec2(a.x + 10.0f, a.y + 6.0f), Ui::Col::Ash, size[i].x < 150.0f ? titles[i] + (i >= 3 ? 0 : 0) : titles[i]);
                std::string nm = none ? ((i == 2 && noMelee) ? std::string("non usa armi da mischia") : std::string("+ vuoto")) : ItemLabel(ref, w->displayName);
                const ImVec4 nc = none ? Ui::Col::Ash : (InstanceUidOf(ref) ? rc : Ui::Col::Bone);
                const float tw = size[i].x - 20.0f;
                ImFont* fn = size[i].x < 150.0f ? fS : fB;
                // nome su due righe se serve (in basso nella casella)
                std::string l1 = nm, l2;
                if (TextW(fn, nm.c_str()) > tw) {
                    const size_t cut = nm.rfind(' ', nm.size() / 2 + 4);
                    if (cut != std::string::npos) { l1 = nm.substr(0, cut); l2 = nm.substr(cut + 1); }
                }
                l1 = FitText(fn, l1, tw); if (!l2.empty()) l2 = FitText(fn, l2, tw);
                const float ly = b.y - 8.0f - fn->FontSize * (l2.empty() ? 1.0f : 2.0f);
                Txt(dl, fn, ImVec2(a.x + 10.0f, ly), nc, l1.c_str());
                if (!l2.empty()) Txt(dl, fn, ImVec2(a.x + 10.0f, ly + fn->FontSize), nc, l2.c_str());
                if (hov && w) ImGui::SetTooltip("%s\nDanno %.0f  -  Perforazione %d%s\nTipo di danno: %s\n\nClick: cambia in PERSONALIZZA", w->displayName.c_str(),
                                                w->base_damage, w->armor_penetration, w->magazine_size > 0 ? ("  -  Caricatore " + std::to_string(w->magazine_size)).c_str() : "",
                                                w->damage.Text().c_str());
                else if (hov) ImGui::SetTooltip("Slot libero: click per scegliere cosa metterci.");
                if (clicked && !(i == 2 && noMelee)) { openCustomize(1); m_CustomizeSlot = i; }
            }

            // armatura: le sei zone del corpo
            const float ay = y0 + 318.0f;
            Label(dl, ImVec2(o.x, ay), "ARMATURA");
            static const int body[6] = { kSlotHead, kSlotTorso, kSlotArmL, kSlotArmR, kSlotLegL, kSlotLegR };
            for (int k = 0; k < 6; ++k) {
                const std::string& ref = unit.ArmorSlotId(body[k]);
                const ArmorBlueprint* ar = (ref.empty() || ref == "none") ? nullptr : bpm.GetArmorPiece(ref);
                const ImVec2 a(o.x + k * 60.0f, ay + 28.0f), b(a.x + 54.0f, a.y + 54.0f);
                ImGui::SetCursorScreenPos(a);
                ImGui::PushID(100 + k);
                const bool clicked = ImGui::InvisibleButton("##zona", ImVec2(54.0f, 54.0f));
                const bool hov = ImGui::IsItemHovered();
                ImGui::PopID();
                dl->AddRectFilled(a, b, hov ? IM_COL32(34, 29, 21, 225) : kPanel);
                dl->AddRect(a, b, hov ? Ui::U32(Ui::Col::Gold, 0.7f) : (ar ? IM_COL32(255, 255, 255, 18) : Ui::U32(Ui::Col::Ember, 0.6f)));
                const ImVec4 rc = ar ? (InstanceUidOf(ref) ? Rarity(ParseItemRef(ref).rarity).color : ImVec4(0.55f, 0.55f, 0.55f, 1.0f)) : Ui::Col::Ember;
                dl->AddRectFilled(ImVec2(a.x, b.y - 2.0f), b, Ui::U32(rc, ar ? 1.0f : 0.6f));
                if (ar) Img(dl, IconTexture("Items/" + BlueprintManager::BaseId(ref)), ImVec2(a.x + 8.0f, a.y + 6.0f), ImVec2(b.x - 8.0f, b.y - 10.0f), 0.88f);
                else { const char* t = "--"; Txt(dl, fS, ImVec2(a.x + (54.0f - TextW(fS, t)) * 0.5f, a.y + 16.0f), Ui::Col::Ember, t); }
                if (hov) {
                    if (ar) ImGui::SetTooltip("%s: %s\nArmatura %d  -  Copertura %.0f%%\n\nClick: cambia in PERSONALIZZA", ArmorSlotLabel(body[k]),
                                              ItemLabel(ref, ar->displayName).c_str(), ar->armorRating, ar->coverage * 100.0f);
                    else ImGui::SetTooltip("%s: scoperto\nClick: scegli un pezzo", ArmorSlotLabel(body[k]));
                }
                if (clicked) { openCustomize(2); m_CustomizeArmorSlot = body[k]; }
            }
        }
        ImGui::End();

        // ------------------------------------------------------------------ statistiche
        const float statW = 400.0f, statX = W - margin - statW;
        ImGui::SetNextWindowPos(ImVec2(statX, top));
        ImGui::SetNextWindowSize(ImVec2(statW, std::max(260.0f, H - dockH - top - 170.0f)));
        ImGui::Begin("##garage_statistiche", nullptr, kGarageWin & ~ImGuiWindowFlags_NoScrollWithMouse);
        if (bp) {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 o = ImGui::GetWindowPos();
            const float pad = 20.0f, iw = statW - 2.0f * pad;
            // il pannello si allunga quanto il contenuto: si disegna il fondo alla fine (canale sotto)
            dl->ChannelsSplit(2);
            dl->ChannelsSetCurrent(1);
            float y = o.y + 16.0f;
            Label(dl, ImVec2(o.x + pad, y), "IN BATTAGLIA");
            y += 28.0f;
            int avgArmor = 0;
            if (m_Scene.GetRegistry().valid(m_PlayerEntity) && m_Scene.GetRegistry().all_of<UnitStatsComponent>(m_PlayerEntity))
                avgArmor = m_Scene.GetRegistry().get<UnitStatsComponent>(m_PlayerEntity).armorSet.GetAverageRating();
            char v[4][16];
            std::snprintf(v[0], 16, "%.0f", bp->health); std::snprintf(v[1], 16, "%d", avgArmor);
            std::snprintf(v[2], 16, "%.1f", bp->base_speed); std::snprintf(v[3], 16, "%.0f", bp->strength);
            static const char* bigL[4] = { "SALUTE", "ARMATURA", "PASSO m/s", "FORZA" };
            ImFont* fBig = Ui::FontStrong();
            for (int k = 0; k < 4; ++k) {
                const float x = o.x + pad + k * (iw / 4.0f);
                dl->AddLine(ImVec2(x, y), ImVec2(x, y + 52.0f), Ui::U32(Ui::Col::Brass, 0.45f));
                dl->AddText(fBig, fBig->FontSize * 1.25f, ImVec2(x + 10.0f, y - 2.0f), Ui::U32(Ui::Col::Bone), v[k]);
                Txt(dl, fS, ImVec2(x + 10.0f, y + 32.0f), Ui::Col::Ash, bigL[k]);
            }
            y += 66.0f;
            struct Row { const char* name; float value; float max; const char* tip; };
            const float mor = std::clamp(bp->morale, 0.0f, 100.0f);
            const Row rows[5] = {
                { "Tempra", static_cast<float>(bp->toughness), 100.0f, "Quanto incassa prima di essere ferito gravemente." },
                { "Morale", mor, 100.0f, "Cala vedendo cadere i compagni, quando sei soppresso e per le ferite gravi e rapide; risale fuori dal combattimento.\n"
                                         "Alto (60%+) nessun effetto | Medio -5% | Basso -15% | In rotta (sotto 20%) -50%, +30% velocita' in fuga." },
                { "Mira", bp->accuracy_skill, 100.0f, "Precisione con le armi a distanza." },
                { "Mischia", bp->melee_skill, 100.0f, "Abilita' in corpo a corpo: velocita' dei colpi da -20% (0) a +20% (100)." },
                { "Soppressione", static_cast<float>(bp->suppression_threshold), 200.0f, "Soppressione che puoi subire prima di rallentare e perdere morale." },
            };
            for (const Row& r : rows) {
                Txt(dl, fB, ImVec2(o.x + pad, y), Ui::Col::Ash, r.name);
                Bar(dl, ImVec2(o.x + pad + 130.0f, y + fB->FontSize * 0.5f - 2.0f), iw - 130.0f - 50.0f, 5.0f, r.value / r.max, Ui::Col::Gold);
                char n[16]; std::snprintf(n, sizeof(n), "%.0f", r.value);
                Txt(dl, fB, ImVec2(o.x + pad + iw - TextW(fB, n), y), Ui::Col::Bone, n);
                ImGui::SetCursorScreenPos(ImVec2(o.x + pad, y));
                ImGui::PushID(r.name);
                ImGui::InvisibleButton("##riga", ImVec2(iw, fB->FontSize + 2.0f));
                if (ImGui::IsItemHovered()) ImGui::SetTooltip("%s", r.tip);
                ImGui::PopID();
                y += fB->FontSize + 9.0f;
            }
            // difese della razza (e dei pezzi d'armatura nella personalizzazione)
            y += 8.0f;
            const RaceInfo* race = bpm.GetRace(bp->race);
            const std::string head = "DIFESE  -  " + Upper(race ? race->name : std::string("razza"));
            Label(dl, ImVec2(o.x + pad, y), FitText(fS, head, iw - 20.0f).c_str(), 40.0f);
            y += 28.0f;
            std::vector<int> types;
            for (int i = 0; i < kDamageTypeCount; ++i) if (std::fabs(bp->resist[i]) >= 0.005f) types.push_back(i);
            std::stable_sort(types.begin(), types.end(), [&](int a, int b) { return bp->resist[a] > bp->resist[b]; });
            if (types.empty()) { Txt(dl, fB, ImVec2(o.x + pad, y), Ui::Col::Ash, "Nessuna difesa ne' debolezza particolare."); y += fB->FontSize + 6.0f; }
            const float cw = (iw - 12.0f) / 3.0f, chh = fS->FontSize + 10.0f;
            for (size_t k = 0; k < types.size(); ++k) {
                const int t = types[k];
                const ImVec2 a(o.x + pad + (k % 3) * (cw + 6.0f), y + (k / 3) * (chh + 6.0f)), b(a.x + cw, a.y + chh);
                dl->AddRectFilled(a, b, IM_COL32(255, 240, 210, 9));
                const float r = bp->resist[t];
                char pc[16]; std::snprintf(pc, sizeof(pc), "%s%d%%", r > 0 ? "+" : "-", static_cast<int>(std::lround(std::fabs(r) * 100.0f)));
                const float pw = TextW(fS, pc);
                Txt(dl, fS, ImVec2(a.x + 8.0f, a.y + 5.0f), Ui::Col::Bone, FitText(fS, DamageInfo(t).name, cw - pw - 20.0f).c_str());
                Txt(dl, fS, ImVec2(b.x - pw - 8.0f, a.y + 5.0f), r > 0 ? Ui::Col::Verdigris : ImVec4(0.85f, 0.47f, 0.38f, 1.0f), pc);
            }
            if (!types.empty()) y += ((types.size() + 2) / 3) * (chh + 6.0f);
            y += 10.0f;
            dl->ChannelsSetCurrent(0);
            dl->AddRectFilled(o, ImVec2(o.x + statW, y), kPanel);
            dl->AddRect(o, ImVec2(o.x + statW, y), IM_COL32(255, 255, 255, 16));
            dl->ChannelsMerge();
            // ricostruzione del personaggio speciale caduto (pannello di sempre, sotto le statistiche)
            ImGui::SetCursorScreenPos(ImVec2(o.x + pad, y + 10.0f));
            ImGui::BeginGroup();
            ImGui::PushItemWidth(iw);
            RenderRebuildPanel(m_SelectedVaultIndex);
            ImGui::PopItemWidth();
            ImGui::EndGroup();
        }
        ImGui::End();

        // ------------------------------------------------------------------ IN BATTAGLIA
        {
            const float bw = 400.0f, bh = 150.0f;
            ImGui::SetNextWindowPos(ImVec2(W - margin - bw, H - dockH - bh - 8.0f));
            ImGui::SetNextWindowSize(ImVec2(bw, bh));
            ImGui::Begin("##garage_battaglia", nullptr, kGarageWin);
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 o = ImGui::GetWindowPos();
            const int pts = CalculateSquadPoints(), n = static_cast<int>(m_SelectedSquadIndices.size());
            const char* queue = nullptr;
            for (const auto& t : kVsBotTiers) if (VsBotEligible(pts, n, t)) { queue = t.name; break; }
            char line[96];
            Txt(dl, fS, o, Ui::Col::Ash, "VS BOT");
            if (queue) std::snprintf(line, sizeof(line), "%s  -  %d PUNTI", queue, pts);
            else std::snprintf(line, sizeof(line), n < 1 ? "NESSUNA UNITA' IN SQUADRA" : "%d PUNTI: FUORI DALLE CODE", pts);
            Txt(dl, fS, ImVec2(o.x + bw - TextW(fS, line), o.y), queue ? Ui::Col::Bone : Ui::Col::Rust, line);
            // il pulsante grande: oro pieno, angoli tagliati
            const ImVec2 a(o.x, o.y + 26.0f), b(o.x + bw, o.y + 26.0f + 76.0f);
            ImGui::SetCursorScreenPos(a);
            const bool clicked = ImGui::InvisibleButton("##inbattaglia", ImVec2(bw, 76.0f));
            const bool hov = ImGui::IsItemHovered();
            const float pulse = m_Profile.playedOnce ? 0.0f : 0.5f + 0.5f * std::sin(static_cast<float>(ImGui::GetTime()) * 3.0f);
            dl->AddRectFilled(ImVec2(a.x - 6.0f, a.y - 6.0f), ImVec2(b.x + 6.0f, b.y + 6.0f), Ui::U32(Ui::Col::Gold, 0.06f + 0.10f * pulse + (hov ? 0.08f : 0.0f)));
            Ui::ChamferRect(dl, a, b, 14.0f, Ui::U32(hov ? ImVec4(0.98f, 0.82f, 0.42f, 1.0f) : ImVec4(0.86f, 0.67f, 0.27f, 1.0f)), Ui::U32(ImVec4(1.0f, 0.9f, 0.6f, 1.0f), 0.6f), 1.0f);
            dl->AddRectFilledMultiColor(ImVec2(a.x + 2.0f, a.y + 2.0f), ImVec2(b.x - 2.0f, a.y + 30.0f), IM_COL32(255, 255, 255, 40), IM_COL32(255, 255, 255, 40), IM_COL32(255, 255, 255, 0), IM_COL32(255, 255, 255, 0));
            ImFont* fT = Ui::FontName();
            const char* lab = "IN BATTAGLIA";
            const float fsz = fT->FontSize * 0.72f;
            const float lw = fT->CalcTextSizeA(fsz, FLT_MAX, 0.0f, lab).x;
            dl->AddText(fT, fsz, ImVec2(a.x + (bw - lw) * 0.5f, a.y + (76.0f - fsz) * 0.5f), IM_COL32(26, 20, 8, 255), lab);
            if (hov) ImGui::SetTooltip("Allo schieramento: modalita', squadra e mappa (come GIOCA in alto).");
            if (queue) {
                std::snprintf(line, sizeof(line), "Riparazioni se cadono tutti: %s energia", Thousands(SquadServiceMax()).c_str());
                Txt(dl, fS, ImVec2(o.x, b.y + 8.0f), Ui::Col::Ash, line);
            }
            if (clicked) {
                m_CurrentTab = MenuTab::Deployment;
                m_DeployStep = 0;
                m_DeployMessage.clear();
                if (!m_SelectedSquadIndices.empty() && m_SelectedSquadIndices[0] < static_cast<int>(m_PlayerRoster.size()))
                    ApplyUnitVisuals(m_PlayerRoster[m_SelectedSquadIndices[0]]);
            }
            ImGui::End();
        }

        // ------------------------------------------------------------------ caserma
        ImGui::SetNextWindowPos(ImVec2(0.0f, H - dockH));
        ImGui::SetNextWindowSize(ImVec2(W, dockH));
        ImGui::Begin("##garage_caserma", nullptr, kGarageWin);
        {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            const ImVec2 o = ImGui::GetWindowPos();
            dl->AddRectFilledMultiColor(o, ImVec2(o.x + W, o.y + 60.0f), IM_COL32(8, 7, 6, 0), IM_COL32(8, 7, 6, 0), IM_COL32(8, 7, 6, 225), IM_COL32(8, 7, 6, 225));
            dl->AddRectFilled(ImVec2(o.x, o.y + 60.0f), ImVec2(o.x + W, o.y + dockH), IM_COL32(8, 7, 6, 225));
            const int pts = CalculateSquadPoints();
            char line[128];
            std::snprintf(line, sizeof(line), "%d in squadra  -  %d punti", static_cast<int>(m_SelectedSquadIndices.size()), pts);
            Txt(dl, fS, ImVec2(o.x + margin, o.y + 16.0f), Ui::Col::Ash, "SQUADRA");
            Txt(dl, fSt, ImVec2(o.x + margin + TextW(fS, "SQUADRA") + 12.0f, o.y + 12.0f), Ui::Col::Bone, line);
            std::snprintf(line, sizeof(line), "GARAGE %d / %d", static_cast<int>(m_PlayerRoster.size()), MaxRosterSize());
            Txt(dl, fS, ImVec2(o.x + W - margin - TextW(fS, line), o.y + 16.0f), Ui::Col::Ash, line);
            if (!m_Profile.playedOnce)
                Txt(dl, fS, ImVec2(o.x + W * 0.5f - TextW(fS, "La squadra si sceglie in IN BATTAGLIA: qui scegli l'unita' da guardare.") * 0.5f, o.y + 16.0f),
                    Ui::Col::Gold, "La squadra si sceglie in IN BATTAGLIA: qui scegli l'unita' da guardare.");

            // le schede scorrono di lato se non ci stanno
            ImGui::SetCursorScreenPos(ImVec2(o.x + margin, o.y + 46.0f));
            ImGui::BeginChild("##schede", ImVec2(W - 2.0f * margin, 160.0f), false, ImGuiWindowFlags_HorizontalScrollbar | ImGuiWindowFlags_NoBackground);
            const float cw = 236.0f, ch = 142.0f, gap = 12.0f;
            ImDrawList* cl = ImGui::GetWindowDrawList();
            const int count = static_cast<int>(m_PlayerRoster.size());
            int clickedCard = -1;
            for (int i = 0; i <= count; ++i) {
                if (i > 0) ImGui::SameLine(0.0f, gap);
                const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + cw, a.y + ch);
                ImGui::PushID(1000 + i);
                const bool clicked = ImGui::InvisibleButton("##scheda", ImVec2(cw, ch));
                const bool hov = ImGui::IsItemHovered();
                ImGui::PopID();
                if (i == count) {   // comprare un'unita' nuova: nella Ricerca
                    if (count >= MaxRosterSize()) break;
                    cl->AddRectFilled(a, b, IM_COL32(14, 12, 10, hov ? 200 : 120));
                    for (float x = a.x; x < b.x; x += 10.0f) { cl->AddLine(ImVec2(x, a.y), ImVec2(std::min(x + 5.0f, b.x), a.y), Ui::U32(Ui::Col::Steel)); cl->AddLine(ImVec2(x, b.y), ImVec2(std::min(x + 5.0f, b.x), b.y), Ui::U32(Ui::Col::Steel)); }
                    const char* t = "+  NUOVA UNITA'";
                    Txt(cl, fB, ImVec2(a.x + (cw - TextW(fB, t)) * 0.5f, a.y + ch * 0.5f - fB->FontSize * 0.5f), hov ? Ui::Col::Gold : Ui::Col::Ash, t);
                    if (hov) ImGui::SetTooltip("Le unita' nuove si sbloccano e si comprano nella RICERCA.");
                    if (clicked) m_CurrentTab = MenuTab::Research;
                    break;
                }
                const TrainedUnit& u = m_PlayerRoster[i];
                const UnitBlueprint* ub = bpm.GetUnit(u.blueprintId);
                const ResearchNode* un = m_ResearchTree.FindNodeByUnit(u.blueprintId);
                const ResearchFaction* uf = un ? m_ResearchTree.FactionOf(un->id) : nullptr;
                const int sp = SpecialTierOf(u);
                const bool prem = sp > 0 || (un && un->premium);
                const int ut = sp > 0 ? sp : (un ? un->tier : 1);
                const bool sel = i == m_SelectedVaultIndex;
                const bool inSquad = std::find(m_SelectedSquadIndices.begin(), m_SelectedSquadIndices.end(), i) != m_SelectedSquadIndices.end();
                const int64_t rebuild = RebuildSecondsLeft(u);
                if (prem) cl->AddRectFilledMultiColor(a, b, IM_COL32(64, 46, 16, 235), IM_COL32(30, 24, 14, 235), IM_COL32(20, 17, 14, 235), IM_COL32(44, 33, 14, 235));
                else cl->AddRectFilled(a, b, hov ? IM_COL32(30, 26, 20, 240) : IM_COL32(20, 17, 14, 235));
                const unsigned int ficon = uf ? IconTexture("Factions/" + uf->id) : 0u;
                cl->PushClipRect(a, b, true);
                Img(cl, ficon, ImVec2(b.x - 110.0f, b.y - 100.0f), ImVec2(b.x + 14.0f, b.y + 24.0f), 0.07f);   // stemma in filigrana
                cl->PopClipRect();
                // ritratto: l'elmo che porta, o lo stemma
                const std::string& headRef = u.ArmorSlotId(kSlotHead);
                const unsigned int htex = (!headRef.empty() && headRef != "none") ? IconTexture("Items/" + BlueprintManager::BaseId(headRef)) : 0u;
                Img(cl, htex ? htex : ficon, ImVec2(b.x - 66.0f, a.y + 12.0f), ImVec2(b.x - 12.0f, a.y + 66.0f), htex ? 0.85f : 0.55f);
                ImFont* fH = Ui::FontHeading();
                char tl[24]; std::snprintf(tl, sizeof(tl), "%s%s", Ui::Roman(std::max(1, ut)), prem ? "  *" : "");
                Txt(cl, fH, ImVec2(a.x + 14.0f, a.y + 10.0f), prem ? ImVec4(0.93f, 0.74f, 0.36f, 1.0f) : Ui::Col::Gold, tl);
                Txt(cl, fSt, ImVec2(a.x + 14.0f, a.y + 14.0f + fH->FontSize), Ui::Col::Bone, FitText(fSt, u.customName, cw - 90.0f).c_str());
                Txt(cl, fS, ImVec2(a.x + 14.0f, a.y + 16.0f + fH->FontSize + fSt->FontSize), Ui::Col::Ash, FitText(fS, Upper(ub ? ub->displayName : u.blueprintId), cw - 90.0f).c_str());
                if (rebuild > 0) std::snprintf(line, sizeof(line), "RICOSTRUZIONE %lld:%02lld", static_cast<long long>(rebuild / 60), static_cast<long long>(rebuild % 60));
                else std::snprintf(line, sizeof(line), "%s", inSquad ? "IN SQUADRA" : "IN RISERVA");
                Txt(cl, fS, ImVec2(a.x + 14.0f, b.y - fS->FontSize - 10.0f), rebuild > 0 ? Ui::Col::Ember : (inSquad ? Ui::Col::Gold : Ui::Col::Ash), line);
                std::snprintf(line, sizeof(line), "%d PT", u.CalculateBattlePoints());
                Txt(cl, fS, ImVec2(b.x - TextW(fS, line) - 12.0f, b.y - fS->FontSize - 10.0f), Ui::Col::Ash, line);
                if (sel) {
                    cl->AddRect(a, b, Ui::U32(Ui::Col::Gold), 0.0f, 0, 1.5f);
                    cl->AddRectFilled(a, ImVec2(b.x, a.y + 3.0f), Ui::U32(Ui::Col::Gold));
                }
                else cl->AddRect(a, b, hov ? Ui::U32(Ui::Col::Gold, 0.5f) : IM_COL32(255, 255, 255, 20));
                if (hov) ImGui::SetTooltip("%s  -  %s\nEXP %d%s", u.customName.c_str(), ub ? ub->displayName.c_str() : u.blueprintId.c_str(), u.exp,
                                           inSquad ? "\nIn squadra (la squadra si cambia in IN BATTAGLIA)" : "");
                if (clicked) clickedCard = i;
            }
            ImGui::EndChild();
            if (clickedCard >= 0 && clickedCard != m_SelectedVaultIndex) {
                m_SelectedVaultIndex = clickedCard;
                ApplyUnitVisuals(m_PlayerRoster[clickedCard]);
            }
        }
        ImGui::End();

        RenderDismissModal();
    }

}
