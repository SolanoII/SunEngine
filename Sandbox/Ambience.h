#pragma once
// Ambiente sonoro delle mappe: quello che si sente fra un colpo e l'altro (GameData/Audio/Ambient, fatti da
// Tools/AudioForge/ambience.py).
//   - un letto continuo per mappa (vento sul campo aperto, ronzio di macchine nelle gallerie e nella fonderia)
//   - suoni lontani ogni tanto, da una direzione a caso: artiglieria sull'orizzonte, raffiche di mitragliatrice,
//     lamiere che gemono, gocce
//   - quando si combatte vicino il letto si abbassa e i suoni lontani tacciono: si sente lo scontro
#include "Engine/Audio/SfxBank.h"
#include <glm/glm.hpp>
#include <memory>
#include <string>

namespace SunEngine {

    class Ambience {
    public:
        void Init(ma_engine* engine, ma_sound_group* group, const std::string& audioDir);
        void Shutdown();
        // mapId vuoto o fuori partita: tutto sfuma. combat 0..1 = quanto si sta sparando vicino.
        void Update(float dt, bool inMatch, const std::string& mapId, const glm::vec3& camPos, float combat);
        float volume = 1.0f;   // opzione

    private:
        struct Bed { ma_sound sound{}; bool loaded = false; float level = 0.0f; };
        enum { kWind, kRumble, kBedCount };
        enum { kArtillery, kMg, kCreak, kDrip, kOneCount };
        struct MapMix { float bed[kBedCount]; float every[kOneCount][2]; float vol[kOneCount]; };   // every: da..a secondi (0 = mai)
        static const MapMix& MixFor(const std::string& mapId);

        ma_engine* m_Engine = nullptr;
        std::unique_ptr<Bed> m_Beds[kBedCount];
        SfxBank m_Bank;
        int m_One[kOneCount] = { -1, -1, -1, -1 };
        float m_Timer[kOneCount] = { 3.0f, 5.0f, 4.0f, 2.0f };
        float m_Fade = 0.0f;   // 0..1 dentro la partita
    };
}
