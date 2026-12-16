// Ingresso del menu: la prima cosa che vede chi apre il gioco.
//
// A sinistra il nome del gioco, una riga di mondo e il GIOCA grande (oro pieno, lo stesso della barra in alto); sotto,
// la guida rapida. A destra le sezioni del gioco come riquadri, ognuna con una riga che dice a cosa serve: cliccare un
// riquadro e' come cliccare la sua scheda in alto. Dietro resta la scena del garage, scurita da sinistra.
// Stile: vetro nero, filo d'ottone, angoli smussati, numeri a due cifre da strumento, una sola nota di sangue.
#include "GameLayer.h"
#include <cmath>

namespace SunEngine {

    void GameLayer::RenderHomeUI() {
        ImGuiIO& io = ImGui::GetIO();
        const float W = io.DisplaySize.x, H = io.DisplaySize.y, top = 60.0f;
        ImGui::SetNextWindowPos(ImVec2(0.0f, top));
        ImGui::SetNextWindowSize(ImVec2(W, H - top));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0.0f, 0.0f));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0.0f);
        ImGui::Begin("##Ingresso", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoBackground |
                                            ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoSavedSettings);
        ImGui::PopStyleVar(2);
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const ImU32 black = IM_COL32(6, 6, 8, 255), clear = IM_COL32(6, 6, 8, 0);

        // velo: nero pieno a sinistra che sfuma sulla scena, piu' una fascia scura in basso
        const float veil = std::max(560.0f, W * 0.46f);
        dl->AddRectFilled(ImVec2(0.0f, top), ImVec2(veil * 0.55f, H), IM_COL32(6, 6, 8, 235));
        dl->AddRectFilledMultiColor(ImVec2(veil * 0.55f, top), ImVec2(veil * 1.25f, H), IM_COL32(6, 6, 8, 235), clear, clear, IM_COL32(6, 6, 8, 235));
        dl->AddRectFilledMultiColor(ImVec2(0.0f, H - 220.0f), ImVec2(W, H), clear, clear, black, black);
        dl->AddRectFilledMultiColor(ImVec2(W * 0.5f, top), ImVec2(W, H), clear, IM_COL32(6, 6, 8, 150), IM_COL32(6, 6, 8, 150), clear);   // scena scurita anche dietro i riquadri
        // griglia da strumento appena visibile e la linea di sangue verticale
        for (float y = top + 40.0f; y < H; y += 40.0f) dl->AddLine(ImVec2(0.0f, y), ImVec2(veil * 0.8f, y), IM_COL32(255, 235, 200, 7));
        dl->AddRectFilled(ImVec2(48.0f, top + 70.0f), ImVec2(51.0f, top + 300.0f), Ui::U32(Ui::Col::Blood));

        // --- sinistra: nome, mondo, GIOCA ---
        const float lx = 76.0f;
        float y = top + 64.0f;
        {
            ImFont* fs = Ui::FontSmall(); ImFont* ft = Ui::FontTitle(); ImFont* fr = Ui::FontRead();
            dl->AddText(fs, fs->FontSize, ImVec2(lx, y), Ui::U32(Ui::Col::Brass), "T H E   S U N ' S   D A R K E S T   H O U R S");
            y += fs->FontSize + 10.0f;
            const float big = std::min(64.0f, ft->FontSize * 2.1f);
            dl->AddText(ft, big, ImVec2(lx, y), Ui::U32(Ui::Col::Bone), "PROJECT");
            y += big * 0.92f;
            dl->AddText(ft, big, ImVec2(lx, y), Ui::U32(Ui::Col::Gold), "SUNCOLLECTOR");
            y += big + 18.0f;
            const char* lore = "Il sole si spegne. Sui pianeti agricoli del Regno cadono le piattaforme orbitali, i Vrepighs passano i campi "
                               "e lo Sciame sale dal sottosuolo. Tu comandi quello che resta.";
            const float lw = std::min(470.0f, veil - lx - 40.0f);
            dl->AddText(fr, fr->FontSize, ImVec2(lx, y), Ui::U32(Ui::Col::Bone, 0.86f), lore, nullptr, lw);
            y += fr->CalcTextSizeA(fr->FontSize, FLT_MAX, lw, lore).y + 34.0f;
        }
        {
            const float bw = std::min(440.0f, veil - lx - 40.0f), bh = 78.0f;
            ImGui::SetCursorScreenPos(ImVec2(lx, y));
            const ImVec2 pa(lx, y);
            if (!m_Profile.playedOnce) {   // finche' non hai mai giocato: l'alone che pulsa, come in alto
                const float pulse = 0.5f + 0.5f * std::sin(static_cast<float>(ImGui::GetTime()) * 3.2f);
                Ui::ChamferRect(dl, ImVec2(pa.x - 5.0f, pa.y - 5.0f), ImVec2(pa.x + bw + 5.0f, pa.y + bh + 5.0f), 12.0f, 0, Ui::U32(Ui::Col::Gold, 0.25f + 0.55f * pulse), 2.0f);
            }
            ImGui::PushFont(Ui::FontTitle());
            if (Ui::Button("GIOCA##ingresso", ImVec2(bw, bh), Ui::Btn::Primary)) m_PendingNav = "GIOCA";
            ImGui::PopFont();
            y += bh + 12.0f;
            ImFont* fb = Ui::FontBody();
            dl->AddText(fb, fb->FontSize, ImVec2(lx, y), Ui::U32(Ui::Col::Ash), "SANDBOX per provare, VS BOT per combattere, INCURSIONE per sopravvivere.", nullptr, bw);
            y += fb->FontSize * 2.0f + 22.0f;
            ImGui::SetCursorScreenPos(ImVec2(lx, y));
            const float hw = (bw - 12.0f) * 0.5f;
            if (Ui::Button("GUIDA RAPIDA E COMANDI", ImVec2(hw, 40.0f), Ui::Btn::Ghost)) m_ShowWelcome = true;
            Ui::Tip("Come si gioca, i comandi e cosa vogliono dire i colori dei pulsanti.");
            ImGui::SameLine(0.0f, 12.0f);
            if (Ui::Button("OPZIONI##ingresso", ImVec2(hw, 40.0f), Ui::Btn::Ghost)) m_ShowOptionsMenu = true;
            y += 52.0f;
        }
        // in fondo a sinistra: il tuo esercito in una riga
        {
            ImFont* fs = Ui::FontSmall(); ImFont* fv = Ui::FontStrong();
            const float by = H - 78.0f;
            char a[32], b[32], c[32];
            std::snprintf(a, sizeof(a), "%d / %d", static_cast<int>(m_PlayerRoster.size()), MaxRosterSize());
            std::snprintf(b, sizeof(b), "%lld", static_cast<long long>(m_Profile.energy));
            std::snprintf(c, sizeof(c), "%d", static_cast<int>(m_Profile.researchedNodes.size()));
            const char* labels[3] = { "UNITA' NEL GARAGE", "ENERGIA", "RICERCHE FATTE" };
            const char* vals[3] = { a, b, c };
            float x = lx;
            for (int i = 0; i < 3; ++i) {
                dl->AddText(fs, fs->FontSize, ImVec2(x, by), Ui::U32(Ui::Col::Ash), labels[i]);
                dl->AddText(fv, fv->FontSize, ImVec2(x, by + fs->FontSize + 4.0f), Ui::U32(i == 1 ? Ui::Col::Gold : Ui::Col::Bone), vals[i]);
                x += std::max(fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, labels[i]).x, 90.0f) + 34.0f;
            }
        }

        // --- destra: le sezioni del gioco ---
        struct Sec { const char* nav; const char* title; const char* text; ImVec4 accent; };
        const Sec secs[] = {
            { "PVE-STORY", "PVE-STORY", "Le storie del mondo, capitolo per capitolo, coi loro personaggi.", Ui::Col::Amethyst },
            { "GARAGE", "GARAGE", "Le tue unita': armi, armature, aspetto, nome.", Ui::Col::Gold },
            { "RICERCA", "RICERCA", "Unita' nuove e il loro equipaggiamento, coi punti studio.", Ui::Col::Gold },
            { "SERVER", "IN RETE", "Lobby aperte, ingresso col codice, partite con gli amici.", Ui::Col::Phosphor },
            { "MAGAZZINO", "MAGAZZINO", "Oggetti trovati e creati: rarita', condizione, tratti.", Ui::Col::Gold },
            { "CODEX", "CODEX", "Tutto quello che c'e' nel gioco, con le statistiche.", Ui::Col::Phosphor },
            { "VETRINA", "VETRINA", "Le razze e le loro animazioni, da vicino.", Ui::Col::Gold },
            { "NEGOZIO", "NEGOZIO", "Vantaggi e posti nel garage col Vanguardio.", Ui::Col::Amethyst },
        };
        constexpr int kSec = static_cast<int>(sizeof(secs) / sizeof(secs[0]));
        const float rx0 = std::max(veil + 10.0f, W * 0.5f), rx1 = W - 44.0f;
        const int cols = (rx1 - rx0) > 760.0f ? 4 : 2;
        const int rows = (kSec + cols - 1) / cols;
        const float gap = 14.0f, cwid = ((rx1 - rx0) - gap * (cols - 1)) / cols, chei = 128.0f;
        const float ry0 = H - 110.0f - rows * chei - (rows - 1) * gap;
        {
            ImFont* fs = Ui::FontSmall();
            dl->AddText(fs, fs->FontSize, ImVec2(rx0, ry0 - fs->FontSize - 12.0f), Ui::U32(Ui::Col::Brass), "IL RESTO DEL GIOCO");
            dl->AddLine(ImVec2(rx0 + 150.0f, ry0 - fs->FontSize * 0.5f - 12.0f), ImVec2(rx1, ry0 - fs->FontSize * 0.5f - 12.0f), Ui::U32(Ui::Col::Brass, 0.45f), 1.0f);
        }
        for (int i = 0; i < kSec; ++i) {
            const Sec& s = secs[i];
            const ImVec2 a(rx0 + (i % cols) * (cwid + gap), ry0 + (i / cols) * (chei + gap)), b(a.x + cwid, a.y + chei);
            ImGui::SetCursorScreenPos(a);
            char id[24]; std::snprintf(id, sizeof(id), "##sec%d", i);
            if (ImGui::InvisibleButton(id, ImVec2(cwid, chei))) m_PendingNav = s.nav;
            const bool hov = ImGui::IsItemHovered();
            Ui::ChamferRect(dl, a, b, 12.0f, hov ? IM_COL32(30, 25, 18, 245) : IM_COL32(9, 9, 11, 240), Ui::U32(hov ? Ui::Col::Gold : ImVec4(0.42f, 0.35f, 0.24f, 1.0f), hov ? 1.0f : 0.8f), hov ? 1.5f : 1.0f);
            dl->AddRectFilled(ImVec2(a.x + 1.0f, a.y + 1.0f), ImVec2(a.x + (hov ? cwid * 0.6f : 46.0f), a.y + 3.0f), Ui::U32(s.accent));   // filo del colore della sezione
            ImFont* fs = Ui::FontSmall(); ImFont* fh = Ui::FontHeading(); ImFont* fb = Ui::FontBody();
            char num[8]; std::snprintf(num, sizeof(num), "%02d", i + 1);
            dl->AddText(fs, fs->FontSize, ImVec2(b.x - 34.0f, a.y + 14.0f), Ui::U32(Ui::Col::Ash, 0.8f), num);
            dl->AddText(fh, fh->FontSize, ImVec2(a.x + 18.0f, a.y + 16.0f), Ui::U32(hov ? ImVec4(1.0f, 0.93f, 0.76f, 1.0f) : Ui::Col::Bone), s.title);
            dl->AddText(fb, fb->FontSize, ImVec2(a.x + 18.0f, a.y + 22.0f + fh->FontSize), Ui::U32(Ui::Col::Ash), s.text, nullptr, cwid - 36.0f);
            if (hov) dl->AddText(fs, fs->FontSize, ImVec2(a.x + 18.0f, b.y - fs->FontSize - 12.0f), Ui::U32(Ui::Col::Gold), "APRI  >");
        }
        ImGui::End();
    }

}
