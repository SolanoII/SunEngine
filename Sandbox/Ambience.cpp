#include "Ambience.h"
#include "Engine/Core/Random.h"
#include <algorithm>
#include <cmath>

namespace SunEngine {

    // Miscela per mappa: letti (vento, ronzio) e ogni quanti secondi arriva un suono lontano, con il suo volume.
    const Ambience::MapMix& Ambience::MixFor(const std::string& mapId) {
        //                                        vento  ronzio | artiglieria    mitragliatrice  lamiere         gocce      | volumi
        static const MapMix kTrincee  = { { 0.55f, 0.0f },  { { 9, 22 }, { 7, 16 }, { 0, 0 }, { 0, 0 } },   { 0.9f, 0.6f, 0.0f, 0.0f } };
        static const MapMix kPiana    = { { 0.65f, 0.0f },  { { 12, 28 }, { 10, 22 }, { 0, 0 }, { 0, 0 } }, { 0.8f, 0.5f, 0.0f, 0.0f } };
        static const MapMix kFonderia = { { 0.25f, 0.35f }, { { 16, 34 }, { 0, 0 }, { 6, 14 }, { 0, 0 } },   { 0.6f, 0.0f, 0.55f, 0.0f } };
        static const MapMix kMetro    = { { 0.12f, 0.45f }, { { 22, 40 }, { 0, 0 }, { 12, 24 }, { 3, 7 } }, { 0.45f, 0.0f, 0.5f, 0.45f } };
        static const MapMix kDefault  = { { 0.45f, 0.0f },  { { 14, 30 }, { 0, 0 }, { 0, 0 }, { 0, 0 } },   { 0.6f, 0.0f, 0.0f, 0.0f } };
        if (mapId.find("trincee") != std::string::npos) return kTrincee;
        if (mapId.find("piana") != std::string::npos) return kPiana;
        if (mapId.find("fonderia") != std::string::npos) return kFonderia;
        if (mapId.find("metro") != std::string::npos) return kMetro;
        return kDefault;
    }

    void Ambience::Init(ma_engine* engine, ma_sound_group* group, const std::string& audioDir) {
        m_Engine = engine;
        if (!engine) return;
        std::string dir = audioDir.empty() ? std::string("GameData/Audio/") : audioDir;
        if (dir.back() != '/' && dir.back() != '\\') dir += "/";
        dir += "Ambient/";
        static const char* beds[kBedCount] = { "amb_wind", "amb_rumble" };
        for (int i = 0; i < kBedCount; ++i) {
            m_Beds[i] = std::make_unique<Bed>();
            const std::string file = dir + beds[i] + ".wav";
            ma_sound_config cfg = ma_sound_config_init();
            cfg.pFilePath = file.c_str();
            cfg.flags = MA_SOUND_FLAG_DECODE;
            cfg.pInitialAttachment = group;
            if (ma_sound_init_ex(engine, &cfg, &m_Beds[i]->sound) == MA_SUCCESS) {
                m_Beds[i]->loaded = true;
                ma_sound_set_looping(&m_Beds[i]->sound, MA_TRUE);
                ma_sound_set_spatialization_enabled(&m_Beds[i]->sound, MA_FALSE);
                ma_sound_set_volume(&m_Beds[i]->sound, 0.0f);
            }
        }
        m_Bank.Init(engine, group, dir);
        m_One[kArtillery] = m_Bank.Load("far_artillery", 2);
        m_One[kMg] = m_Bank.Load("far_mg", 2);
        m_One[kCreak] = m_Bank.Load("creak", 2);
        m_One[kDrip] = m_Bank.Load("drip", 2);
    }

    void Ambience::Shutdown() {
        for (auto& b : m_Beds) {
            if (b && b->loaded) { ma_sound_stop(&b->sound); ma_sound_uninit(&b->sound); b->loaded = false; }
        }
        m_Bank.Shutdown();
    }

    void Ambience::Update(float dt, bool inMatch, const std::string& mapId, const glm::vec3& camPos, float combat) {
        if (!m_Engine) return;
        dt = std::clamp(dt, 0.0f, 0.1f);
        m_Fade = std::clamp(m_Fade + (inMatch ? dt / 2.5f : -dt / 0.8f), 0.0f, 1.0f);   // entra piano, esce svelto
        const MapMix& mix = MixFor(mapId);
        const float duck = 1.0f - 0.55f * std::clamp(combat, 0.0f, 1.0f);
        for (int i = 0; i < kBedCount; ++i) {
            Bed* b = m_Beds[i].get();
            if (!b || !b->loaded) continue;
            const float target = mix.bed[i] * m_Fade * duck * volume;
            b->level += (target - b->level) * std::min(1.0f, dt * 2.0f);
            const bool playing = ma_sound_is_playing(&b->sound);
            if (b->level > 0.002f && !playing) ma_sound_start(&b->sound);
            else if (b->level <= 0.002f && playing && target <= 0.0f) ma_sound_stop(&b->sound);
            ma_sound_set_volume(&b->sound, b->level);
        }
        m_Bank.Update(dt);
        if (m_Fade < 0.5f) return;
        for (int k = 0; k < kOneCount; ++k) {
            if (mix.every[k][1] <= 0.0f || m_One[k] < 0) continue;
            m_Timer[k] -= dt;
            if (m_Timer[k] > 0.0f) continue;
            m_Timer[k] = Random::Range(mix.every[k][0], mix.every[k][1]);
            if (combat > 0.6f && k != kDrip) continue;   // nello scontro i suoni lontani non si sentono
            // da una direzione a caso: le gocce vicine, il resto lontano sull'orizzonte (si sente da che parte viene)
            const float a = Random::Range(0.0f, 6.2832f);
            const float d = k == kDrip ? Random::Range(3.0f, 9.0f) : (k == kCreak ? Random::Range(8.0f, 20.0f) : 40.0f);
            const glm::vec3 at = camPos + glm::vec3(std::cos(a) * d, k == kDrip ? 2.0f : 0.0f, std::sin(a) * d);
            const float pitch = Random::Range(0.85f, 1.12f);
            m_Bank.PlayAt(m_One[k], at, mix.vol[k] * volume * (0.7f + 0.3f * duck), d * 2.5f, pitch);
        }
    }
}
