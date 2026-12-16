#pragma once
// Forma vera del terreno di una mappa: un piano alla quota 'top' con i crateri (buca, orlo di terra rigettata e
// raccordo), con la stessa curva della mesh del cratere (Tools/ModelForge/props/build.py, build_crater, senza il
// rumore). Il terreno a blocchi (tasselli e gradini nascosti sotto le buche) resta per navmesh, proiettili e Jolt;
// per appoggiare i piedi, i segni a terra e i detriti conta questa: niente piu' unita' sospese sopra la buca o
// sepolte nell'orlo.
//
// Sta nel contesto del registro (MapLoader la scrive a ogni mappa): reg.ctx().find<TerrainShape>().
#include <glm/glm.hpp>
#include <entt/entt.hpp>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <vector>

namespace SunEngine {

    // Pezzi del terreno a blocchi (tasselli, gradini delle buche, bordo esterno): l'appoggio usa TerrainShape
    struct TerrainPieceTag {};

    struct TerrainCrater {
        glm::vec2 c{ 0.0f };
        float s = 1.0f, sy = 1.0f;   // scala del prop: raggi * s, altezze * sy
        bool hole = true;            // false = cratere disegnato sul terreno pieno: solo l'orlo
    };

    // Quote del terreno ricavate dalle mesh dei prop di terra (Sandbox: GameLayer::BuildGroundGrid), una cella ogni
    // 20 cm. carve = superfici che sostituiscono il piano (conche dei crateri: anche sotto); add = superfici che ci si
    // appoggiano sopra (argini, passerelle). NaN = nessuna superficie in quella cella.
    struct GroundGrid {
        glm::vec2 origin{ 0.0f };
        float cell = 0.2f;
        int w = 0, h = 0;
        std::vector<float> carve, add;
        bool Valid() const { return w > 0 && h > 0; }
        // riquadri di 20x20 celle (4 m) con la quota piu' alta che il campionamento puo' dare li' dentro: i raggi
        // saltano i riquadri che passano piu' in alto e marciano fitti solo dove possono toccare terra
        static constexpr int kTile = 20;
        int tw = 0, th = 0;
        std::vector<float> tileMax;
        void BuildTiles(float planeTop) {
            tw = (w + kTile - 1) / kTile; th = (h + kTile - 1) / kTile;
            tileMax.assign(static_cast<size_t>(tw) * th, planeTop);
            for (int tz = 0; tz < th; ++tz) for (int tx = 0; tx < tw; ++tx) {
                float m = planeTop;
                for (int z = std::max(0, tz * kTile - 1); z < std::min(h, (tz + 1) * kTile + 1); ++z)
                    for (int x = std::max(0, tx * kTile - 1); x < std::min(w, (tx + 1) * kTile + 1); ++x) {
                        const size_t i = static_cast<size_t>(z) * w + x;
                        if (!std::isnan(add[i])) m = std::max(m, add[i]);
                        if (!std::isnan(carve[i])) m = std::max(m, carve[i]);
                    }
                tileMax[static_cast<size_t>(tz) * tw + tx] = m;
            }
        }
        // media pesata delle celle vicine che hanno una superficie; serve che la cella piu' vicina ce l'abbia
        static bool Sample(const std::vector<float>& ch, int w, int h, glm::vec2 origin, float cell, float x, float z, float& out) {
            const float fx = (x - origin.x) / cell - 0.5f, fz = (z - origin.y) / cell - 0.5f;
            const int nx = static_cast<int>(std::lround(fx)), nz = static_cast<int>(std::lround(fz));
            if (nx < 0 || nz < 0 || nx >= w || nz >= h || std::isnan(ch[static_cast<size_t>(nz) * w + nx])) return false;
            const int x0 = static_cast<int>(std::floor(fx)), z0 = static_cast<int>(std::floor(fz));
            const float tx = fx - x0, tz = fz - z0;
            float sum = 0.0f, wsum = 0.0f;
            for (int dz = 0; dz < 2; ++dz) for (int dx = 0; dx < 2; ++dx) {
                const int cx = x0 + dx, cz = z0 + dz;
                if (cx < 0 || cz < 0 || cx >= w || cz >= h) continue;
                const float v = ch[static_cast<size_t>(cz) * w + cx];
                if (std::isnan(v)) continue;
                const float wt = (dx ? tx : 1.0f - tx) * (dz ? tz : 1.0f - tz) + 1e-6f;
                sum += v * wt; wsum += wt;
            }
            out = sum / wsum;
            return true;
        }
    };
    // ingombro in pianta di un prop di terra che sale sopra il piano (per i raggi: li' si cammina sulla griglia)
    struct GroundBox { glm::vec2 mn{ 0.0f }, mx{ 0.0f }; float top = 0.0f; };

    struct TerrainShape {
        // misure della mesh del cratere a scala 1 (build_crater)
        static constexpr float kR0 = 2.2f, kDepth = 0.8f, kRimR = 2.75f, kOuterR = 4.6f, kRimH = 0.5f;

        float top = 0.0f;
        glm::vec2 halfSize{ 0.0f };   // terreno vero (senza il bordo esterno)
        float skirt = 0.0f;           // anello di terreno attorno, solo da vedere
        std::vector<TerrainCrater> craters;
        GroundGrid grid;                     // se c'e', comanda lei (forma esatta delle mesh, con le zolle)
        std::vector<GroundBox> groundBoxes;
        entt::entity groundEntity = entt::null;   // un pezzo del terreno: i colpi a terra prendono il suo materiale (fango)

        bool Contains(float x, float z) const {
            return std::abs(x) <= halfSize.x + skirt && std::abs(z) <= halfSize.y + skirt;
        }

        // altezza sopra (o sotto) il piano, a distanza r dal centro del cratere
        static float CraterProfile(float r, float s, float sy, bool hole) {
            const float r0 = kR0 * s;
            if (r <= r0) {
                if (!hole) return 0.0f;
                const float t = r / r0;
                return -kDepth * sy * std::pow(std::max(0.0f, 1.0f - t * t), 1.2f);
            }
            const float rim = kRimH * sy, R = kOuterR * s;
            if (r >= R) return 0.0f;
            if (r < kRimR * s) return rim * std::sin((r - r0) / (kRimR * s - r0) * 1.5707963f);
            const float e = (r - kRimR * s) / (0.9f * s);
            const float fade = std::min(1.0f, (R - r) / (0.4f * s));
            return std::max(rim * std::exp(-e * e), 0.02f * sy) * fade;
        }

        // quota del terreno in (x, z): dalla griglia delle mesh se c'e'; altrimenti dalla curva dei crateri (dentro una
        // buca vince la piu' profonda, altrove l'orlo piu' alto)
        float HeightAt(float x, float z) const {
            if (grid.Valid()) {
                float c, a;
                float base = GroundGrid::Sample(grid.carve, grid.w, grid.h, grid.origin, grid.cell, x, z, c) ? c : top;
                if (GroundGrid::Sample(grid.add, grid.w, grid.h, grid.origin, grid.cell, x, z, a)) base = std::max(base, a);
                return base;
            }
            return AnalyticHeightAt(x, z);
        }
        float AnalyticHeightAt(float x, float z) const {
            float lo = 0.0f, hi = 0.0f;
            for (const auto& c : craters) {
                const float dx = x - c.c.x, dz = z - c.c.y;
                const float R = kOuterR * c.s;
                if (dx * dx + dz * dz >= R * R) continue;
                const float h = CraterProfile(std::sqrt(dx * dx + dz * dz), c.s, c.sy, c.hole);
                if (h < 0.0f) lo = std::min(lo, h); else hi = std::max(hi, h);
            }
            return top + (lo < 0.0f ? lo : hi);
        }

        glm::vec3 NormalAt(float x, float z) const {
            const float e = 0.15f;
            const float hx = HeightAt(x + e, z) - HeightAt(x - e, z);
            const float hz = HeightAt(x, z + e) - HeightAt(x, z - e);
            return glm::normalize(glm::vec3(-hx, 2.0f * e, -hz));
        }

        // Raggio contro il terreno vero (piano + crateri): proiettili e linee di vista. L'orlo dei crateri ripara, la
        // buca si vede dentro. tHit = distanza lungo dir (normalizzato).
        bool Raycast(const glm::vec3& o, const glm::vec3& d, float maxDist, float& tHit) const {
            if (grid.Valid() && !grid.tileMax.empty()) return RaycastGrid(o, d, maxDist, tHit);
            float best = maxDist;
            bool hit = false;
            if (d.y < -1e-6f && o.y > top) {   // il piano, fuori dai crateri
                const float tp = (top - o.y) / d.y;
                if (tp >= 0.0f && tp < best) {
                    const glm::vec3 p = o + d * tp;
                    if (Contains(p.x, p.z) && !NearCrater(p.x, p.z) && HeightAt(p.x, p.z) <= top + 0.01f) { best = tp; hit = true; }
                }
            }
            const glm::vec2 o2(o.x, o.z), d2(d.x, d.z);
            const float a = glm::dot(d2, d2);
            for (const auto& c : craters) {
                const float R = kOuterR * c.s;
                float t0 = 0.0f, t1 = best;
                const glm::vec2 m = o2 - c.c;
                if (a > 1e-8f) {   // tratto del raggio sopra il cerchio del cratere
                    const float b = glm::dot(m, d2), cc = glm::dot(m, m) - R * R;
                    const float disc = b * b - a * cc;
                    if (disc < 0.0f) continue;
                    const float sq = std::sqrt(disc);
                    t0 = std::max(0.0f, (-b - sq) / a); t1 = std::min(best, (-b + sq) / a);
                }
                else if (glm::dot(m, m) > R * R) continue;   // raggio verticale fuori dal cratere
                if (t1 <= t0) continue;
                // il raggio scende fino all'altezza massima dell'orlo (con le zolle della mesh)? altrimenti passa sopra
                const float rimTop = top + kRimH * c.sy + 0.35f;
                if (o.y + d.y * t0 > rimTop && o.y + d.y * t1 > rimTop) continue;
                MarchSegment(o, d, t0, t1, best, hit);
            }
            // argini e passerelle (griglia): tratto del raggio sopra l'ingombro in pianta
            for (const auto& b : groundBoxes) {
                float t0 = 0.0f, t1 = best;
                bool miss = false;
                for (int ax = 0; ax < 2 && !miss; ++ax) {
                    const float oo = ax == 0 ? o.x : o.z, dd = ax == 0 ? d.x : d.z;
                    const float lo = ax == 0 ? b.mn.x : b.mn.y, hi = ax == 0 ? b.mx.x : b.mx.y;
                    if (std::abs(dd) < 1e-8f) { if (oo < lo || oo > hi) miss = true; continue; }
                    float a0 = (lo - oo) / dd, a1 = (hi - oo) / dd;
                    if (a0 > a1) std::swap(a0, a1);
                    t0 = std::max(t0, a0); t1 = std::min(t1, a1);
                    if (t1 <= t0) miss = true;
                }
                if (miss) continue;
                if (o.y + d.y * t0 > b.top + 0.05f && o.y + d.y * t1 > b.top + 0.05f) continue;
                MarchSegment(o, d, t0, t1, best, hit);
            }
            if (hit) tHit = best;
            return hit;
        }

        // Con la griglia: si attraversano i riquadri da 4 m lungo il raggio; dove il raggio resta sopra la quota massima
        // del riquadro si salta, altrimenti si marcia fitto. Fuori dalla griglia (anello di bordo) solo il piano.
        bool RaycastGrid(const glm::vec3& o, const glm::vec3& d, float maxDist, float& tHit) const {
            const float tileW = grid.cell * GroundGrid::kTile;
            const glm::vec2 lo = grid.origin, hi = grid.origin + glm::vec2(grid.w, grid.h) * grid.cell;
            float t0 = 0.0f, t1 = maxDist;
            const float od[2] = { o.x, o.z }, dd[2] = { d.x, d.z }, lod[2] = { lo.x, lo.y }, hid[2] = { hi.x, hi.y };
            bool inside = true;
            for (int ax = 0; ax < 2 && inside; ++ax) {
                if (std::abs(dd[ax]) < 1e-8f) { if (od[ax] < lod[ax] || od[ax] > hid[ax]) inside = false; continue; }
                float a0 = (lod[ax] - od[ax]) / dd[ax], a1 = (hid[ax] - od[ax]) / dd[ax];
                if (a0 > a1) std::swap(a0, a1);
                t0 = std::max(t0, a0); t1 = std::min(t1, a1);
                if (t1 <= t0) inside = false;
            }
            float best = maxDist;
            bool hit = false;
            if (inside) {
                // un riquadro alla volta (DDA)
                float t = t0;
                int guard = 0;
                while (t < t1 && guard++ < 4096) {
                    const glm::vec3 p = o + d * (t + 1e-4f);
                    const int tx = std::clamp(static_cast<int>((p.x - lo.x) / tileW), 0, grid.tw - 1);
                    const int tz = std::clamp(static_cast<int>((p.z - lo.y) / tileW), 0, grid.th - 1);
                    float tn = t1;   // uscita dal riquadro
                    if (std::abs(d.x) > 1e-8f) tn = std::min(tn, ((lo.x + (tx + (d.x > 0.0f ? 1 : 0)) * tileW) - o.x) / d.x);
                    if (std::abs(d.z) > 1e-8f) tn = std::min(tn, ((lo.y + (tz + (d.z > 0.0f ? 1 : 0)) * tileW) - o.z) / d.z);
                    tn = std::max(tn, t + 1e-3f);
                    const float m = grid.tileMax[static_cast<size_t>(tz) * grid.tw + tx];
                    if (std::min(o.y + d.y * t, o.y + d.y * tn) <= m + 0.01f) {
                        const glm::vec3 q = o + d * t;
                        if (t > 1e-3f && q.y <= HeightAt(q.x, q.z)) { best = t; hit = true; break; }   // entrato gia' sotto: colpo al bordo
                        MarchSegment(o, d, t, std::min(tn, t1), best, hit);
                        if (hit) break;
                    }
                    t = tn;
                }
            }
            if (!hit && d.y < -1e-6f && o.y > top) {   // il piano dell'anello di bordo
                const float tp = (top - o.y) / d.y;
                const glm::vec3 p = o + d * tp;
                if (tp >= 0.0f && tp < best && Contains(p.x, p.z) && (p.x < lo.x || p.z < lo.y || p.x > hi.x || p.z > hi.y)) { best = tp; hit = true; }
            }
            if (hit) tHit = best;
            return hit;
        }

        // il primo punto del tratto [t0, t1] in cui il raggio passa sotto il terreno (prima di 'best')
        void MarchSegment(const glm::vec3& o, const glm::vec3& d, float t0, float t1, float& best, bool& hit) const {
            const int n = std::max(2, static_cast<int>((t1 - t0) / 0.15f) + 1);
            float prevT = t0;
            bool prevAbove = (o.y + d.y * t0) > HeightAt(o.x + d.x * t0, o.z + d.z * t0);
            for (int i = 1; i <= n; ++i) {
                const float t = t0 + (t1 - t0) * static_cast<float>(i) / n;
                const glm::vec3 p = o + d * t;
                const bool above = p.y > HeightAt(p.x, p.z);
                if (prevAbove && !above) {
                    float lo = prevT, hi = t;
                    for (int k = 0; k < 7; ++k) {
                        const float mid = 0.5f * (lo + hi);
                        const glm::vec3 q = o + d * mid;
                        if (q.y > HeightAt(q.x, q.z)) lo = mid; else hi = mid;
                    }
                    if (hi < best) { best = hi; hit = true; }
                    return;
                }
                prevAbove = above; prevT = t;
            }
        }

        // dentro l'ingombro di un cratere (buca o orlo)?
        bool NearCrater(float x, float z, float margin = 0.0f) const {
            for (const auto& c : craters) {
                const float R = kOuterR * c.s + margin;
                if ((x - c.c.x) * (x - c.c.x) + (z - c.c.y) * (z - c.c.y) < R * R) return true;
            }
            return false;
        }
    };

    // SUN_OLD_COLLISION=1: appoggio e collisioni di prima (per confrontare con il banco delle collisioni)
    inline bool CollisionLegacy() {
        static const bool legacy = std::getenv("SUN_OLD_COLLISION") != nullptr;
        return legacy;
    }
}
