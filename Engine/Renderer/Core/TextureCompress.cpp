#include "TextureCompress.h"
#include "../../Core/Logger/Log.h"

#define STB_DXT_IMPLEMENTATION
#include <stb_dxt.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

namespace fs = std::filesystem;

namespace SunEngine {

    namespace {
        // Formati compressi (estensioni EXT_texture_compression_s3tc / EXT_texture_sRGB: GLAD non li definisce)
        constexpr GLenum kBC1 = 0x83F0;        // GL_COMPRESSED_RGB_S3TC_DXT1_EXT
        constexpr GLenum kBC3 = 0x83F3;        // GL_COMPRESSED_RGBA_S3TC_DXT5_EXT
        constexpr GLenum kBC1_sRGB = 0x8C4C;   // GL_COMPRESSED_SRGB_S3TC_DXT1_EXT
        constexpr GLenum kBC3_sRGB = 0x8C4F;   // GL_COMPRESSED_SRGB_ALPHA_S3TC_DXT5_EXT
        constexpr GLenum kBC5 = GL_COMPRESSED_RG_RGTC2;

        std::string s_CacheDir;
        int s_MaxSize = 0;
        bool s_Enabled = true;
        std::atomic<size_t> s_Bytes{ 0 };
        std::atomic<int> s_Hits{ 0 }, s_Misses{ 0 };

        struct Caps { bool checked = false, s3tc = false, srgb = false; };
        Caps& GetCaps() {
            static Caps c;
            if (c.checked) return c;
            c.checked = true;
            GLint n = 0;
            glGetIntegerv(GL_NUM_EXTENSIONS, &n);
            for (GLint i = 0; i < n; ++i) {
                const char* e = reinterpret_cast<const char*>(glGetStringi(GL_EXTENSIONS, static_cast<GLuint>(i)));
                if (!e) continue;
                if (!std::strcmp(e, "GL_EXT_texture_compression_s3tc")) c.s3tc = true;
                if (!std::strcmp(e, "GL_EXT_texture_sRGB") || !std::strcmp(e, "GL_EXT_texture_compression_s3tc_srgb")) c.srgb = true;
            }
            SUN_CORE_INFO("Texture compresse: S3TC {0}, S3TC sRGB {1}, BC5 si'", c.s3tc ? "si'" : "no", c.srgb ? "si'" : "no");
            return c;
        }

        struct Level { int w = 0, h = 0; std::vector<unsigned char> data; };

        // media 2x2 (immagine RGBA)
        std::vector<unsigned char> Half(const std::vector<unsigned char>& src, int w, int h, int& nw, int& nh) {
            nw = std::max(1, w / 2); nh = std::max(1, h / 2);
            std::vector<unsigned char> out(static_cast<size_t>(nw) * nh * 4);
            for (int y = 0; y < nh; ++y)
                for (int x = 0; x < nw; ++x) {
                    const int x0 = std::min(w - 1, x * 2), x1 = std::min(w - 1, x * 2 + 1);
                    const int y0 = std::min(h - 1, y * 2), y1 = std::min(h - 1, y * 2 + 1);
                    for (int c = 0; c < 4; ++c) {
                        const int s = src[(static_cast<size_t>(y0) * w + x0) * 4 + c] + src[(static_cast<size_t>(y0) * w + x1) * 4 + c]
                            + src[(static_cast<size_t>(y1) * w + x0) * 4 + c] + src[(static_cast<size_t>(y1) * w + x1) * 4 + c];
                        out[(static_cast<size_t>(y) * nw + x) * 4 + c] = static_cast<unsigned char>((s + 2) / 4);
                    }
                }
            return out;
        }

        void ParallelRows(int rows, const std::function<void(int, int)>& job) {
            const int threads = std::clamp(static_cast<int>(std::thread::hardware_concurrency()) - 1, 1, 8);
            if (rows < 8 || threads <= 1) { job(0, rows); return; }
            std::vector<std::thread> pool;
            const int per = (rows + threads - 1) / threads;
            for (int t = 0; t < threads; ++t) {
                const int a = t * per, b = std::min(rows, a + per);
                if (a < b) pool.emplace_back(job, a, b);
            }
            for (auto& th : pool) th.join();
        }

        // Un livello RGBA compresso a blocchi 4x4
        std::vector<unsigned char> Compress(const std::vector<unsigned char>& px, int w, int h, GLenum fmt) {
            const int bw = (w + 3) / 4, bh = (h + 3) / 4;
            const size_t blockBytes = (fmt == kBC1 || fmt == kBC1_sRGB) ? 8 : 16;
            std::vector<unsigned char> out(static_cast<size_t>(bw) * bh * blockBytes);
            ParallelRows(bh, [&](int r0, int r1) {
                unsigned char block[64], rg[32];
                for (int by = r0; by < r1; ++by)
                    for (int bx = 0; bx < bw; ++bx) {
                        for (int y = 0; y < 4; ++y)
                            for (int x = 0; x < 4; ++x) {
                                const int sx = std::min(w - 1, bx * 4 + x), sy = std::min(h - 1, by * 4 + y);
                                const unsigned char* s = &px[(static_cast<size_t>(sy) * w + sx) * 4];
                                std::memcpy(&block[(y * 4 + x) * 4], s, 4);
                                rg[(y * 4 + x) * 2 + 0] = s[0]; rg[(y * 4 + x) * 2 + 1] = s[1];
                            }
                        unsigned char* dst = &out[(static_cast<size_t>(by) * bw + bx) * blockBytes];
                        if (fmt == kBC5) stb_compress_bc5_block(dst, rg);
                        else stb_compress_dxt_block(dst, block, blockBytes == 16 ? 1 : 0, STB_DXT_NORMAL);
                    }
            });
            return out;
        }

        std::shared_ptr<GpuTexture> Make(GLenum fmt, const std::vector<Level>& levels) {
            auto t = std::make_shared<GpuTexture>();
            std::vector<const unsigned char*> ptrs; std::vector<int> sizes;
            for (const auto& l : levels) { ptrs.push_back(l.data.data()); sizes.push_back(static_cast<int>(l.data.size())); s_Bytes += l.data.size(); }
            t->CreateCompressed(levels[0].w, levels[0].h, fmt, static_cast<int>(levels.size()), ptrs.data(), sizes.data());
            return t;
        }

        std::string CachePath(const std::string& key) {
            if (s_CacheDir.empty() || key.empty()) return {};
            const size_t h = std::hash<std::string>{}(key + "|" + std::to_string(s_MaxSize));
            char name[40];
            std::snprintf(name, sizeof(name), "%016llx.stx", static_cast<unsigned long long>(h));
            return (fs::path(s_CacheDir) / name).string();
        }

        constexpr char kMagic[8] = { 'S', 'U', 'N', 'T', 'X', '0', '0', '1' };

        bool ReadCache(const std::string& path, const std::string& key, GLenum& fmt, std::vector<Level>& levels) {
            std::ifstream f(path, std::ios::binary);
            if (!f) return false;
            char magic[8]; f.read(magic, 8);
            if (!f || std::memcmp(magic, kMagic, 8) != 0) return false;
            uint32_t keyLen = 0; f.read(reinterpret_cast<char*>(&keyLen), 4);
            if (!f || keyLen > 4096) return false;
            std::string k(keyLen, '\0'); f.read(k.data(), keyLen);
            if (k != key) return false;   // stesso nome, chiave diversa: si rifa'
            uint32_t ufmt = 0, n = 0; f.read(reinterpret_cast<char*>(&ufmt), 4); f.read(reinterpret_cast<char*>(&n), 4);
            if (!f || n == 0 || n > 16) return false;
            fmt = ufmt;
            levels.resize(n);
            for (auto& l : levels) {
                uint32_t w = 0, h = 0, sz = 0;
                f.read(reinterpret_cast<char*>(&w), 4); f.read(reinterpret_cast<char*>(&h), 4); f.read(reinterpret_cast<char*>(&sz), 4);
                if (!f || sz > (1u << 26)) return false;
                l.w = static_cast<int>(w); l.h = static_cast<int>(h); l.data.resize(sz);
                f.read(reinterpret_cast<char*>(l.data.data()), sz);
                if (!f) return false;
            }
            return true;
        }

        void WriteCache(const std::string& path, const std::string& key, GLenum fmt, const std::vector<Level>& levels) {
            std::error_code ec;
            fs::create_directories(fs::path(path).parent_path(), ec);
            const std::string tmp = path + ".tmp";
            {
                std::ofstream f(tmp, std::ios::binary);
                if (!f) return;
                f.write(kMagic, 8);
                const uint32_t keyLen = static_cast<uint32_t>(key.size());
                f.write(reinterpret_cast<const char*>(&keyLen), 4); f.write(key.data(), keyLen);
                const uint32_t ufmt = fmt, n = static_cast<uint32_t>(levels.size());
                f.write(reinterpret_cast<const char*>(&ufmt), 4); f.write(reinterpret_cast<const char*>(&n), 4);
                for (const auto& l : levels) {
                    const uint32_t w = l.w, h = l.h, sz = static_cast<uint32_t>(l.data.size());
                    f.write(reinterpret_cast<const char*>(&w), 4); f.write(reinterpret_cast<const char*>(&h), 4); f.write(reinterpret_cast<const char*>(&sz), 4);
                    f.write(reinterpret_cast<const char*>(l.data.data()), sz);
                }
                if (!f) return;
            }
            fs::rename(tmp, path, ec);
            if (ec) fs::remove(tmp, ec);
        }

        // Formato scelto per il tipo di mappa ( 0 = niente compressione possibile )
        GLenum FormatFor(TexKind kind, bool srgb, bool hasAlpha) {
            const Caps& c = GetCaps();
            if (kind == TexKind::Normal) return kBC5;
            if (!c.s3tc) return 0;
            if (srgb && !c.srgb) return 0;
            if (hasAlpha) return srgb ? kBC3_sRGB : kBC3;
            return srgb ? kBC1_sRGB : kBC1;
        }
    }

    namespace TextureCompress {
        void SetCacheDir(const std::string& dir) { s_CacheDir = dir; }
        void SetMaxSize(int maxSize) { s_MaxSize = std::max(0, maxSize); }
        int MaxSize() { return s_MaxSize; }
        void SetEnabled(bool on) { s_Enabled = on; }
        size_t BytesUploaded() { return s_Bytes; }
        int CacheHits() { return s_Hits; }
        int CacheMisses() { return s_Misses; }

        std::shared_ptr<GpuTexture> FromCache(TexKind kind, bool srgb, const std::string& cacheKey) {
            if (!s_Enabled) return nullptr;
            const std::string path = CachePath(cacheKey + (kind == TexKind::Normal ? "|n" : (kind == TexKind::Data ? "|d" : "|c")) + (srgb ? "|s" : ""));
            if (path.empty()) return nullptr;
            std::error_code ec;
            if (!fs::is_regular_file(path, ec)) return nullptr;
            GLenum fmt = 0; std::vector<Level> levels;
            if (!ReadCache(path, cacheKey, fmt, levels)) return nullptr;
            ++s_Hits;
            return Make(fmt, levels);
        }

        std::shared_ptr<GpuTexture> Upload(const unsigned char* rgba, int w, int h, TexKind kind, bool srgb, const std::string& cacheKey) {
            if (!rgba || w <= 0 || h <= 0) return nullptr;
            std::vector<unsigned char> px(rgba, rgba + static_cast<size_t>(w) * h * 4);
            // lato massimo della qualita' grafica
            while (s_MaxSize > 0 && (w > s_MaxSize || h > s_MaxSize) && w > 4 && h > 4) {
                int nw = 0, nh = 0;
                px = Half(px, w, h, nw, nh);
                w = nw; h = nh;
            }
            bool hasAlpha = false;
            if (kind == TexKind::Color) for (size_t i = 3; i < px.size(); i += 4) if (px[i] < 250) { hasAlpha = true; break; }
            const GLenum fmt = s_Enabled ? FormatFor(kind, srgb, hasAlpha) : 0;
            if (fmt == 0) {   // niente compressione: RGBA8 come prima (ma col lato massimo)
                auto t = std::make_shared<GpuTexture>();
                t->CreateFromData(w, h, 4, px.data(), TextureFilter::LinearMipmapLinear, srgb);
                s_Bytes += static_cast<size_t>(w) * h * 4 * 4 / 3;
                return t;
            }
            ++s_Misses;
            std::vector<Level> levels;
            int lw = w, lh = h;
            while (true) {
                levels.push_back({ lw, lh, Compress(px, lw, lh, fmt) });
                if (lw == 1 && lh == 1) break;
                int nw = 0, nh = 0;
                px = Half(px, lw, lh, nw, nh);
                lw = nw; lh = nh;
            }
            const std::string key = cacheKey.empty() ? std::string() : cacheKey;
            const std::string path = CachePath(key + (kind == TexKind::Normal ? "|n" : (kind == TexKind::Data ? "|d" : "|c")) + (srgb ? "|s" : ""));
            if (!path.empty()) WriteCache(path, key, fmt, levels);
            return Make(fmt, levels);
        }
    }
}
