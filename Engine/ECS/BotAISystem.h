#pragma once
// IA dei bot della modalita' Vs Bot (5 contro 5). Tre comportamenti, scelti dal ruolo dell'unita' ("ai_role"):
//   Ranged    (tiratore): tiene le distanze; se il bersaglio e' facile spara, se si sente minacciato si
//                         riposiziona (copertura o distanza) e spara quando puo'.
//   Versatile           : valuta dalla sua prospettiva se puo' vincere il corpo a corpo (forze, salute, alleati e
//                         nemici vicini); se si', carica, altrimenti combatte come un tiratore piu' aggressivo.
//   Melee               : carica il bersaglio costi quel che costi, anche prendendo colpi, e mena le mani.
// Ogni bot vede solo cio' che ha davanti (raggio e campo visivo del blueprint, linea di vista libera) e ricorda
// per qualche secondo l'ultima posizione del bersaglio.
// Ricerca: ogni squadra tiene una griglia di blocchi (6 m) con la probabilita' che li' ci sia un nemico. Parte alta
// verso la meta' avversaria; si allarga ai vicini col tempo (il nemico si muove); un blocco che un compagno vede vuoto
// si azzera; un nemico visto, uno che spara a portata d'orecchio o uno che ti colpisce riaccende il suo blocco
// (ultimo contatto). Senza bersaglio un bot va all'ultimo contatto che ricorda, poi al blocco piu' probabile e vicino
// che nessun compagno sta gia' controllando, e si guarda attorno. Spara tramite WeaponTriggerComponent e attacca in
// mischia con lo stesso MeleeStateComponent del giocatore.
#include "Components.h"
#include "../Scene/Scene.h"
#include "../Navigation/NavMeshQuery.h"
#include <glm/glm.hpp>

namespace SunEngine {

    class BotAISystem {
    public:
        // Basi delle due squadre (centro dei punti di partenza): servono per avanzare quando non si vede nessuno.
        void SetTeamBases(const glm::vec3& base0, const glm::vec3& base1) { m_Base[0] = base0; m_Base[1] = base1; m_Search[0].ready = m_Search[1].ready = false; }
        // Dimensioni del terreno della mappa (x, z): confini della griglia di ricerca. 0 = dai punti delle basi
        void SetArena(const glm::vec3& terrainSize) { m_Arena = glm::vec2(terrainSize.x, terrainSize.z); m_Search[0].ready = m_Search[1].ready = false; }
        void Update(Scene& scene, NavMeshQuery& navQuery, float deltaTime);

    private:
        glm::vec3 m_Base[2]{ glm::vec3(0.0f, 0.0f, 50.0f), glm::vec3(0.0f, 0.0f, -50.0f) };
        glm::vec2 m_Arena{ 0.0f };
        struct SearchGrid {
            bool ready = false;
            glm::vec2 origin{ 0.0f };          // angolo (x, z minimi)
            float cell = 6.0f;
            int nx = 0, nz = 0;
            std::vector<float> p, prior;       // probabilita' di un nemico in ogni blocco, e quella di partenza
            std::vector<unsigned char> walk;   // blocco raggiungibile (c'e' navmesh vicino al centro)
            float tick = 0.0f;
        };
        SearchGrid m_Search[2];                // per squadra: dove potrebbero essere i nemici di quella squadra
        void UpdateSearch(Scene& scene, NavMeshQuery& navQuery, float dt);
        void InitSearch(NavMeshQuery& navQuery, int team);
        int CellOf(const SearchGrid& g, const glm::vec3& p) const;
        glm::vec3 CellCenter(const SearchGrid& g, int c) const;
        void MarkContact(int team, const glm::vec3& pos, float strength);   // un nemico della squadra 'team' e' (forse) qui
        bool PickSearchGoal(Scene& scene, NavMeshQuery& navQuery, entt::entity self, BotBrainComponent& brain, int team);

        void Think(Scene& scene, NavMeshQuery& navQuery, entt::entity self, BotBrainComponent& brain);
        void Move(Scene& scene, NavMeshQuery& navQuery, entt::entity self, BotBrainComponent& brain, float dt);
        void AimAndFire(Scene& scene, entt::entity self, BotBrainComponent& brain, float dt);
        void DoMelee(Scene& scene, entt::entity self, BotBrainComponent& brain, float dt);
        void TryParry(Scene& scene, entt::entity self, BotBrainComponent& brain);
        void Resupply(Scene& scene, entt::entity self, BotBrainComponent& brain, float dt);   // scatola di munizioni
        void TryGrenade(Scene& scene, entt::entity self, BotBrainComponent& brain, float dt); // granate (es. nail_grenade)
        bool ShouldHeal(Scene& scene, entt::entity self, BotBrainComponent& brain, const WeaponBlueprint& item);   // curare o attaccare?
        void TryDeploy(Scene& scene, entt::entity self, BotBrainComponent& brain, float dt);  // mine, barricate, muri con feritoia
    };

}
