#pragma once
// Texture compresse per i modelli d'autore (personaggi, armi, prop): meno memoria video e meno RAM.
//
//  - colore e mappe dati (ORM, emissiva): BC1 (DXT1, mezzo byte a pixel; BC3 se c'e' trasparenza);
//  - normal map: BC5 (RGTC2, due canali: lo shader ricostruisce la Z);
//  - prima di comprimere l'immagine si rimpicciolisce al lato massimo scelto dalla qualita' grafica;
//  - i mip si fanno qui (media 2x2), poi ogni livello si comprime a blocchi 4x4 (stb_dxt) su piu' thread;
//  - il risultato si salva in una cache su disco (cartella del profilo): dal secondo avvio si legge e basta.
//
// Senza le estensioni S3TC (schede molto vecchie) il colore resta non compresso; BC5 e' nel core di OpenGL 3.
#include "Texture.h"
#include <memory>
#include <string>

namespace SunEngine {

    enum class TexKind { Color, Normal, Data };

    namespace TextureCompress {
        // Cartella della cache (vuota = nessuna cache). La imposta il gioco all'avvio.
        void SetCacheDir(const std::string& dir);
        // Lato massimo delle texture dei modelli (0 = nessun limite). Vale per quelle caricate dopo.
        void SetMaxSize(int maxSize);
        int MaxSize();
        // Accesa per default; spenta = come prima (RGBA8 non compresso).
        void SetEnabled(bool on);

        // rgba: w*h*4 byte. cacheKey: identifica l'immagine sorgente (percorso, data, ruolo); vuota = niente cache.
        std::shared_ptr<GpuTexture> Upload(const unsigned char* rgba, int w, int h, TexKind kind, bool srgb, const std::string& cacheKey);
        // Si puo' evitare di decodificare l'immagine: texture gia' nella cache?
        std::shared_ptr<GpuTexture> FromCache(TexKind kind, bool srgb, const std::string& cacheKey);

        // Statistiche (log)
        size_t BytesUploaded();
        int CacheHits();
        int CacheMisses();
    }
}
