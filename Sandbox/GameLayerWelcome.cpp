// Benvenuto del primo avvio (e Opzioni -> GUIDA RAPIDA E COMANDI): a chi apre il gioco per la prima volta dice in un
// colpo d'occhio cosa fare per giocare, i comandi e cosa vogliono dire i colori dei pulsanti.
//
//   1  GIOCA (in alto a sinistra, oro pieno, da qualsiasi schermata)
//   2  la modalita': SANDBOX per provare, VS BOT per combattere, INCURSIONE PROFONDA per sopravvivere
//   3  squadra e mappa, poi AVVIA LA PARTITA
//
// Si chiude con GIOCA ORA (porta allo schieramento) o PRIMA DO UN'OCCHIATA; in tutti e due i casi non si riapre da
// solo (m_Profile.welcomeSeen). Nelle riprese si mostra con welcome=1.
#include "GameLayer.h"
#include <algorithm>
#include <cmath>

namespace SunEngine {

    void GameLayer::RenderWelcome() {
        if (m_GameState != GameState::MainMenu || m_ShowCustomizeModal) return;
        const bool forced = m_Capture.active && CaptureKey("welcome", "0") == "1";
        if (!m_ShowWelcome && !forced && (m_Profile.welcomeSeen || m_Capture.active)) return;

        ImGuiIO& io = ImGui::GetIO();
        const float W = std::min(1100.0f, io.DisplaySize.x - 60.0f), H = std::min(800.0f, io.DisplaySize.y - 90.0f);
        ImGui::OpenPopup("##benvenuto");
        ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f + 20.0f), ImGuiCond_Always, ImVec2(0.5f, 0.5f));
        ImGui::SetNextWindowSize(ImVec2(W, H));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(30.0f, 24.0f));
        if (!ImGui::BeginPopupModal("##benvenuto", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings)) {
            ImGui::PopStyleVar();
            return;
        }
        ImGui::PopStyleVar();
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const float cw = ImGui::GetContentRegionAvail().x;

        // --- titolo ---
        {
            const ImVec2 p = ImGui::GetCursorScreenPos();
            Ui::EclipseSigil(dl, ImVec2(p.x + 22.0f, p.y + 22.0f), 20.0f, Ui::U32(Ui::Col::Gold));
            ImGui::SetCursorScreenPos(ImVec2(p.x + 58.0f, p.y));
            Ui::Title("BENVENUTO, COMANDANTE");
            ImGui::SetCursorScreenPos(ImVec2(p.x + 58.0f, ImGui::GetCursorScreenPos().y - 2.0f));
            ImGui::TextColored(Ui::Col::Ash, "Guidi una squadra di cinque unita': ne controlli una in terza persona, le altre rientrano quando cadi.");
        }
        ImGui::Spacing(); Ui::Divider(); ImGui::Spacing();

        // --- tre passi per giocare ---
        Ui::Heading("PER GIOCARE");
        {
            struct Step { const char* title; const char* text; };
            const Step steps[3] = {
                { "PREMI GIOCA", "Il pulsante d'oro in alto a sinistra. C'e' in ogni schermata del menu." },
                { "SCEGLI LA MODALITA'", "SANDBOX: nessun nemico, per provare movimento e armi.\nVS BOT: tu e 4 alleati contro 5 avversari IA.\nINCURSIONE PROFONDA: sopravvivenza a stanze." },
                { "SQUADRA, MAPPA, AVVIA", "Scegli le unita' che porti e la mappa, poi premi AVVIA LA PARTITA." },
            };
            const float gap = 14.0f, sw = (cw - 2.0f * gap) / 3.0f;
            const ImVec2 o = ImGui::GetCursorScreenPos();
            ImFont* fb = Ui::FontBody(); ImFont* fh = Ui::FontHeading(); ImFont* fst = Ui::FontStrong();
            float sh = 0.0f;   // alta quanto il passo col testo piu' lungo
            for (const auto& st : steps) sh = std::max(sh, 54.0f + fb->CalcTextSizeA(fb->FontSize, FLT_MAX, sw - 30.0f, st.text).y + 16.0f);
            for (int i = 0; i < 3; ++i) {
                const ImVec2 a(o.x + i * (sw + gap), o.y), b(a.x + sw, a.y + sh);
                Ui::ChamferRect(dl, a, b, 10.0f, Ui::U32(ImVec4(0.11f, 0.095f, 0.07f, 1.0f)), Ui::U32(i == 0 ? Ui::Col::Gold : Ui::Col::Brass, 0.9f), i == 0 ? 1.5f : 1.0f);
                const ImVec2 c(a.x + 26.0f, a.y + 28.0f);
                dl->AddCircleFilled(c, 16.0f, Ui::U32(Ui::Col::Gold), 24);
                char n[4]; std::snprintf(n, sizeof(n), "%d", i + 1);
                const ImVec2 ns = fst->CalcTextSizeA(fst->FontSize, FLT_MAX, 0.0f, n);
                dl->AddText(fst, fst->FontSize, ImVec2(c.x - ns.x * 0.5f, c.y - ns.y * 0.5f), IM_COL32(20, 15, 8, 255), n);
                dl->AddText(fh, fh->FontSize, ImVec2(a.x + 52.0f, a.y + 18.0f), Ui::U32(Ui::Col::Bone), steps[i].title);
                dl->AddText(fb, fb->FontSize, ImVec2(a.x + 16.0f, a.y + 54.0f), Ui::U32(Ui::Col::Bone, 0.92f), steps[i].text, nullptr, sw - 30.0f);
                if (i < 2) {   // freccia fra un passo e l'altro
                    const float mx = b.x + gap * 0.5f, my = a.y + sh * 0.5f;
                    dl->AddTriangleFilled(ImVec2(mx - 4.0f, my - 7.0f), ImVec2(mx - 4.0f, my + 7.0f), ImVec2(mx + 5.0f, my), Ui::U32(Ui::Col::Gold));
                }
            }
            ImGui::Dummy(ImVec2(cw, sh + 8.0f));
        }

        // --- comandi, in due colonne ---
        Ui::Heading("COMANDI");
        {
            struct Key { const char* keys; const char* what; };
            const Key left[] = {
                { "W A S D", "muoversi" }, { "SHIFT + W", "correre" }, { "CTRL", "accucciarsi" }, { "SPAZIO + W", "scavalcare" },
                { "TASTO DESTRO", "mirare" }, { "TASTO SINISTRO", "sparare" }, { "R", "ricaricare" }, { "1  2  3", "arma principale, secondaria, mischia" },
            };
            const Key right[] = {
                { "F", "colpo normale (tieni premuto: pesante)" }, { "C", "colpo basso" }, { "Q", "parata" }, { "ALT SINISTRO", "aggancia il nemico in mischia" },
                { "4  5  6", "equipaggiamento" }, { "E", "raccogliere, usare" }, { "TAB", "punteggio (VS BOT)" }, { "ESC", "pausa, uscita" },
            };
            const float colW = (cw - 20.0f) * 0.5f, keyW = 150.0f;
            const ImVec2 o = ImGui::GetCursorScreenPos();
            ImFont* fs = Ui::FontSmall(); ImFont* fb = Ui::FontBody();
            const float row = 25.0f;
            auto drawCol = [&](const Key* ks, int n, float x) {
                for (int i = 0; i < n; ++i) {
                    const float y = o.y + i * row;
                    const ImVec2 ts = fs->CalcTextSizeA(fs->FontSize, FLT_MAX, 0.0f, ks[i].keys);
                    const ImVec2 ka(x, y + 1.0f), kb(x + ts.x + 16.0f, y + row - 3.0f);
                    Ui::ChamferRect(dl, ka, kb, 4.0f, Ui::U32(Ui::Col::IronLight), Ui::U32(ImVec4(0.55f, 0.48f, 0.36f, 1.0f)), 1.0f);   // tasto
                    dl->AddText(fs, fs->FontSize, ImVec2(ka.x + 8.0f, ka.y + (kb.y - ka.y - ts.y) * 0.5f), Ui::U32(Ui::Col::Gold), ks[i].keys);
                    dl->AddText(fb, fb->FontSize, ImVec2(x + keyW, y + 2.0f), Ui::U32(Ui::Col::Bone), ks[i].what);
                }
            };
            drawCol(left, 8, o.x);
            drawCol(right, 8, o.x + colW + 20.0f);
            ImGui::Dummy(ImVec2(cw, row * 8.0f + 6.0f));
        }

        // --- i colori dei pulsanti e il resto del menu ---
        Ui::Heading("NEL MENU");
        {
            ImGui::PushTextWrapPos(0.0f);
            ImGui::TextColored(Ui::Col::Bone, "Il pulsante d'oro pieno e' sempre l'azione della schermata; quelli rossi tolgono qualcosa; quelli col "
                                              "solo bordo tornano indietro o annullano. Le voci scelte hanno la barra d'oro a sinistra. Tieni il mouse "
                                              "su una scheda in alto per sapere cosa contiene.");
            ImGui::TextColored(Ui::Col::Ash, "GARAGE: armi e armature delle tue unita'.   RICERCA: unita' nuove.   PVE-STORY: i racconti da giocare.   "
                                             "CODEX: tutto il gioco.   Questa guida si riapre da OPZIONI.");
            ImGui::PopTextWrapPos();
        }

        // --- in fondo: annulla a sinistra, l'azione a destra ---
        ImGui::SetCursorPosY(std::max(ImGui::GetCursorPosY() + 10.0f, ImGui::GetWindowHeight() - 76.0f));
        const float bw = 260.0f;
        bool close = false;
        if (Ui::Button("PRIMA DO UN'OCCHIATA", ImVec2(bw, 48.0f), Ui::Btn::Ghost)) close = true;
        ImGui::SameLine(cw - bw + ImGui::GetStyle().WindowPadding.x);
        if (Ui::Button("GIOCA ORA", ImVec2(bw, 48.0f), Ui::Btn::Primary)) {
            close = true;
            m_CurrentTab = MenuTab::Deployment;
            m_DeployStep = 0;
            m_DeployMessage.clear();
        }
        if (close && !forced) {
            m_ShowWelcome = false;
            m_Profile.welcomeSeen = true;
            SaveProfileIfChanged();
            ImGui::CloseCurrentPopup();
        }
        ImGui::EndPopup();
    }

}
