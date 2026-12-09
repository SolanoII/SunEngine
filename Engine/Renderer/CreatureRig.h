#pragma once
// Creature dello Sciame (e ogni altra creatura non umana con un modello d'autore): modello a pezzi rigidi su ossa
// proprie e animazione tutta procedurale, senza clip.
//
//   Models/Creatures/<id>/model.glb   mesh, armatura, texture (Tools/ModelForge/sciame/build.py)
//   Models/Creatures/<id>/rig.json    ossa (testa e coda di ogni osso nella posa di riposo), zampe, braccia, hitbox
//
// Coordinate del rig: metri, Y su, muso verso -Z, origine a terra fra le zampe (quelle dell'entita').
// Ogni osso ha la posa di riposo senza rotazione: la sua matrice di pelle e' Frame * T(-testa a riposo).
//
// Zampe procedurali: ogni zampa ha un punto di casa sotto il corpo (il piede a riposo); quando il piede appoggiato
// resta troppo indietro rispetto alla casa (piu' la velocita'), la zampa fa un passo verso dove sara' la casa.
// Le zampe sono in due gruppi alterni (aracnidi: L1 R2 L3 R4 contro R1 L2 R3 L4; bipede: sinistra contro destra):
// un gruppo si alza solo quando l'altro e' tutto a terra. IK a due ossa con il ginocchio verso l'alto e in fuori
// (aracnidi) o in avanti (bipede digitigrado: coscia, stinco e metatarso; il metatarso resta con l'inclinazione di
// riposo e l'IK porta l'anca al garretto).
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/quaternion.hpp>
#include <nlohmann/json.hpp>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <functional>
#include <string>
#include <vector>

namespace SunEngine {

    struct CreatureRigBone {
        std::string name;
        int parent = -1;
        glm::vec3 head{ 0.0f }, tail{ 0.0f };
        int leg = -1, legSeg = -1;     // osso di una zampa (indice zampa, segmento 0..2)
        int arm = -1, armSeg = -1;     // osso di un braccio (falce, uncino, artiglio)
    };
    struct CreatureRigLeg {
        std::vector<int> bones;        // 2 (aracnide) o 3 (digitigrado)
        glm::vec3 foot{ 0.0f };        // punta a riposo (casa del piede)
        int group = 0;
        float side = 1.0f;
        bool digitigrade = false;
        float len[3]{ 0, 0, 0 };
        glm::vec3 restNormal{ 1, 0, 0 };   // normale del piano della zampa a riposo
    };
    struct CreatureRigArm { std::vector<int> bones; float side = 1.0f; std::string kind; };
    struct CreatureRigHit { std::string name; int bone = -1; glm::vec3 center{ 0.0f }, size{ 0.1f }; };

    struct CreatureRigData {
        std::string id;
        std::vector<CreatureRigBone> bones;
        std::vector<CreatureRigLeg> legs;
        std::vector<CreatureRigArm> arms;
        std::vector<CreatureRigHit> hits;
        int root = 0, head = -1, abdomen = -1, siphon = -1, mandL = -1, mandR = -1;
        std::vector<int> tail;
        bool hasMuzzle = false;
        glm::vec3 muzzle{ 0.0f };
        float stride = 0.5f, stepHeight = 0.1f, stepTime = 0.2f, bodyHeight = 0.5f;
        bool biped = false;

        int Find(const std::string& n) const { for (size_t i = 0; i < bones.size(); ++i) if (bones[i].name == n) return static_cast<int>(i); return -1; }

        bool Load(const std::string& path) {
            std::ifstream in(path);
            if (!in) return false;
            nlohmann::json j;
            try { j = nlohmann::json::parse(in); } catch (...) { return false; }
            auto v3 = [](const nlohmann::json& a) { return glm::vec3(a[0].get<float>(), a[1].get<float>(), a[2].get<float>()); };
            id = j.value("id", std::string());
            for (const auto& b : j["bones"]) {
                CreatureRigBone bb; bb.name = b["name"].get<std::string>(); bb.head = v3(b["head"]); bb.tail = v3(b["tail"]);
                bones.push_back(bb);
            }
            for (size_t i = 0; i < bones.size(); ++i) {
                const std::string p = j["bones"][i].value("parent", std::string());
                bones[i].parent = p.empty() ? -1 : Find(p);
            }
            for (const auto& l : j.value("legs", nlohmann::json::array())) {
                CreatureRigLeg L;
                for (const auto& n : l["bones"]) L.bones.push_back(Find(n.get<std::string>()));
                if (std::any_of(L.bones.begin(), L.bones.end(), [](int x) { return x < 0; }) || L.bones.size() < 2) continue;
                L.foot = v3(l["foot"]); L.group = l.value("group", 0); L.side = l.value("side", 1.0f);
                L.digitigrade = l.value("kind", std::string()) == "digitigrade" && L.bones.size() >= 3;
                for (size_t s = 0; s < L.bones.size() && s < 3; ++s) {
                    const auto& bb = bones[L.bones[s]];
                    L.len[s] = glm::length(bb.tail - bb.head);
                    bones[L.bones[s]].leg = static_cast<int>(legs.size()); bones[L.bones[s]].legSeg = static_cast<int>(s);
                }
                const auto& f = bones[L.bones[0]]; const auto& t = bones[L.bones[1]];
                glm::vec3 n = glm::cross(f.tail - f.head, t.tail - t.head);
                L.restNormal = glm::length(n) > 1e-6f ? glm::normalize(n) : glm::vec3(1, 0, 0);
                legs.push_back(L);
            }
            for (const auto& a : j.value("arms", nlohmann::json::array())) {
                CreatureRigArm A;
                for (const auto& n : a["bones"]) A.bones.push_back(Find(n.get<std::string>()));
                if (std::any_of(A.bones.begin(), A.bones.end(), [](int x) { return x < 0; })) continue;
                A.side = a.value("side", 1.0f); A.kind = a.value("kind", std::string());
                for (size_t s = 0; s < A.bones.size(); ++s) { bones[A.bones[s]].arm = static_cast<int>(arms.size()); bones[A.bones[s]].armSeg = static_cast<int>(s); }
                arms.push_back(A);
            }
            for (const auto& h : j.value("hitboxes", nlohmann::json::array())) {
                CreatureRigHit H; H.name = h["name"].get<std::string>(); H.bone = Find(h.value("bone", std::string()));
                H.center = v3(h["center"]); H.size = v3(h["size"]);
                if (H.bone < 0) H.bone = 0;
                hits.push_back(H);
            }
            root = std::max(0, Find(j.value("root", std::string())));
            head = Find(j.value("head", std::string("Head")));
            abdomen = Find(j.value("abdomen", std::string()));
            siphon = Find(j.value("siphon", std::string()));
            mandL = Find("MandL"); mandR = Find("MandR");
            for (const auto& n : j.value("tail", nlohmann::json::array())) { const int t = Find(n.get<std::string>()); if (t >= 0) tail.push_back(t); }
            if (j.contains("muzzle")) { muzzle = v3(j["muzzle"]); hasMuzzle = true; }
            stride = j.value("stride", stride); stepHeight = j.value("step_height", stepHeight);
            stepTime = j.value("step_time", stepTime); bodyHeight = j.value("body_height", bodyHeight);
            biped = j.value("biped", false);
            return !bones.empty();
        }
    };

    // Ingressi dell'animazione per un fotogramma
    struct CreatureInput {
        glm::vec3 position{ 0.0f };   // piedi dell'entita' (terra)
        float yaw = 0.0f;             // gradi, verso del corpo
        float aimYaw = 0.0f, aimPitch = 0.0f;
        int meleePhase = 0;           // 0 niente, 1 caricamento, 2 colpo, 3 ritorno (MeleePhase)
        bool heavy = false, low = false;
        std::string meleeNode;
        bool firing = false;          // sputo/colpo a distanza in questo fotogramma
        float dt = 0.0f;
        float scale = 1.0f;
        std::function<float(const glm::vec3&, float)> ground;   // altezza del terreno in un punto (con quota di riferimento)
    };

    struct CreatureLegState {
        glm::vec3 planted{ 0.0f }, from{ 0.0f }, to{ 0.0f };
        float t = 0.0f;
        bool stepping = false, init = false;
    };

    struct CreatureAnimState {
        std::vector<CreatureLegState> legs;
        std::vector<glm::mat4> frames;      // per osso: posa nel mondo (rigida)
        std::vector<glm::vec2> arms;        // per braccio: angolo del braccio e dell'avambraccio (gradi)
        glm::vec3 lastPos{ 0.0f };
        bool hasLast = false;
        glm::vec3 vel{ 0.0f };
        float bodyYaw = 0.0f, yawRate = 0.0f;
        float time = 0.0f, headYaw = 0.0f, headPitch = 0.0f;
        float bob = 0.0f, pitch = 0.0f, roll = 0.0f, mand = 0.0f, spit = 0.0f, idle = 0.0f;
        int strikeArm = 0;
        std::string lastNode;
        bool init = false;
    };

    namespace CreatureMath {
        inline float Smooth(float x) { x = glm::clamp(x, 0.0f, 1.0f); return x * x * (3.0f - 2.0f * x); }
        // base ortonormale con x lungo dir e y lungo la parte di 'up' perpendicolare
        inline glm::mat3 Basis(const glm::vec3& dir, const glm::vec3& up) {
            const glm::vec3 x = glm::normalize(dir);
            glm::vec3 y = up - x * glm::dot(up, x);
            if (glm::length(y) < 1e-5f) { y = glm::cross(x, glm::vec3(0, 0, 1)); if (glm::length(y) < 1e-5f) y = glm::cross(x, glm::vec3(1, 0, 0)); }
            y = glm::normalize(y);
            return glm::mat3(x, y, glm::cross(x, y));
        }
        // rotazione che porta (restDir, restUp) su (curDir, curUp)
        inline glm::mat4 Align(const glm::vec3& restDir, const glm::vec3& restUp, const glm::vec3& curDir, const glm::vec3& curUp) {
            return glm::mat4(Basis(curDir, curUp) * glm::transpose(Basis(restDir, restUp)));
        }
        // IK a due ossa: ginocchio da anca, bersaglio, lunghezze e direzione del polo
        inline glm::vec3 TwoBone(const glm::vec3& hip, glm::vec3& target, float a, float b, const glm::vec3& pole) {
            glm::vec3 d = target - hip;
            float dist = glm::length(d);
            if (dist < 1e-5f) { d = glm::vec3(0, -1, 0); dist = 1e-5f; }
            const glm::vec3 dir = d / dist;
            const float dmax = (a + b) * 0.999f, dmin = std::abs(a - b) + 1e-3f;
            const float dc = glm::clamp(dist, dmin, dmax);
            if (dist > dmax) target = hip + dir * dc;   // troppo lontano: il piede scivola verso l'anca
            const float along = (a * a + dc * dc - b * b) / (2.0f * dc);
            const float h = std::sqrt(std::max(0.0f, a * a - along * along));
            glm::vec3 p = pole - dir * glm::dot(pole, dir);
            p = glm::length(p) > 1e-5f ? glm::normalize(p) : glm::vec3(0, 1, 0);
            return hip + dir * along + p * h;
        }
        inline glm::mat4 Rx(float deg) { return glm::rotate(glm::mat4(1.0f), glm::radians(deg), glm::vec3(1, 0, 0)); }
        inline glm::mat4 Ry(float deg) { return glm::rotate(glm::mat4(1.0f), glm::radians(deg), glm::vec3(0, 1, 0)); }
        inline glm::mat4 Rz(float deg) { return glm::rotate(glm::mat4(1.0f), glm::radians(deg), glm::vec3(0, 0, 1)); }
        inline float WrapDeg(float a) { while (a > 180.0f) a -= 360.0f; while (a < -180.0f) a += 360.0f; return a; }
    }

    // Un fotogramma di animazione: aggiorna lo stato e le pose delle ossa (st.frames, nel mondo)
    inline void AnimateCreature(const CreatureRigData& rig, CreatureAnimState& st, const CreatureInput& in) {
        using namespace CreatureMath;
        const float dt = std::max(0.0f, std::min(in.dt, 0.1f));
        const float S = in.scale;
        const size_t nb = rig.bones.size();
        st.frames.resize(nb, glm::mat4(1.0f));
        if (st.legs.size() != rig.legs.size()) { st.legs.assign(rig.legs.size(), CreatureLegState{}); st.init = false; }
        if (st.arms.size() != rig.arms.size()) st.arms.assign(rig.arms.size(), glm::vec2(0.0f));
        st.time += dt;

        // velocita' lisciata (teletrasporto: niente)
        if (st.hasLast && dt > 0.0f) {
            glm::vec3 v = (in.position - st.lastPos) / dt; v.y = 0.0f;
            if (glm::length(v) > 20.0f) { v = glm::vec3(0.0f); st.init = false; }
            st.vel += (v - st.vel) * std::min(1.0f, dt * 10.0f);
        }
        st.lastPos = in.position; st.hasLast = true;
        const float speed = glm::length(st.vel);

        // verso del corpo: segue quello dell'entita' (gira in fretta ma non di scatto)
        if (!st.init) st.bodyYaw = in.yaw;
        const float dyaw = WrapDeg(in.yaw - st.bodyYaw);
        const float turn = glm::clamp(dyaw, -540.0f * dt, 540.0f * dt);
        st.bodyYaw = WrapDeg(st.bodyYaw + turn);
        st.yawRate += ((dt > 0.0f ? turn / dt : 0.0f) - st.yawRate) * std::min(1.0f, dt * 6.0f);

        const glm::mat4 E = glm::rotate(glm::translate(glm::mat4(1.0f), in.position), glm::radians(st.bodyYaw), glm::vec3(0, 1, 0));
        const glm::vec3 fwd = glm::vec3(E * glm::vec4(0, 0, -1, 0)), up(0, 1, 0);
        auto groundAt = [&](const glm::vec3& p) { return in.ground ? in.ground(p, in.position.y) : in.position.y; };

        // ---------------- zampe: passi
        const float stride = rig.stride * S;
        const float stepTime = rig.stepTime * glm::clamp(1.25f - speed * 0.08f, 0.55f, 1.25f);
        bool groupUp[2] = { false, false };
        for (size_t i = 0; i < rig.legs.size(); ++i) if (st.legs[i].stepping) groupUp[rig.legs[i].group & 1] = true;
        const bool moving = speed > 0.15f || std::abs(st.yawRate) > 25.0f;
        if (moving) st.idle = 0.0f; else st.idle += dt;
        for (size_t i = 0; i < rig.legs.size(); ++i) {
            const CreatureRigLeg& L = rig.legs[i];
            CreatureLegState& ls = st.legs[i];
            glm::vec3 home = glm::vec3(E * glm::vec4(L.foot * S, 1.0f));
            const glm::vec3 lead = st.vel * stepTime * (rig.biped ? 0.9f : 0.7f);
            glm::vec3 want = home + lead;
            if (!st.init || !ls.init) { ls.planted = home; ls.planted.y = groundAt(home); ls.stepping = false; ls.init = true; continue; }
            if (!ls.stepping) {
                const float off = glm::length(glm::vec2(ls.planted.x - want.x, ls.planted.z - want.z));
                const float limit = moving ? stride * 0.5f : stride * 0.12f;
                const bool otherDown = !groupUp[(L.group + 1) & 1];
                if (off > limit && otherDown && (moving || st.idle > 0.15f)) {
                    ls.stepping = true; ls.t = 0.0f; ls.from = ls.planted; groupUp[L.group & 1] = true;
                }
            }
            if (ls.stepping) {
                ls.t += dt / std::max(0.05f, stepTime);
                ls.to = want; ls.to.y = groundAt(want);
                if (ls.t >= 1.0f) { ls.stepping = false; ls.planted = ls.to; }
            }
        }
        st.init = true;

        // ---------------- corpo: molleggio, beccheggio, rollio
        float lifted = 0.0f;
        for (size_t i = 0; i < rig.legs.size(); ++i) if (st.legs[i].stepping) lifted += std::sin(glm::pi<float>() * glm::clamp(st.legs[i].t, 0.0f, 1.0f));
        if (!rig.legs.empty()) lifted /= static_cast<float>(rig.legs.size());
        const float breath = std::sin(st.time * 2.2f) * 0.006f * S;
        const float bobTarget = (rig.biped ? lifted * 0.12f : lifted * 0.05f) * rig.bodyHeight * S + breath - (moving ? 0.0f : 0.0f);
        st.bob += (bobTarget - st.bob) * std::min(1.0f, dt * 12.0f);
        const float fwdSpeed = glm::dot(st.vel, fwd);
        const float pitchTarget = rig.biped ? -6.0f - glm::clamp(fwdSpeed * 2.0f, -4.0f, 12.0f) : -glm::clamp(fwdSpeed * 1.2f, -5.0f, 6.0f);
        st.pitch += (pitchTarget - st.pitch) * std::min(1.0f, dt * 5.0f);
        const float rollTarget = glm::clamp(-st.yawRate * 0.04f, -10.0f, 10.0f) + (rig.biped ? std::sin(st.time * 6.0f) * lifted * 4.0f : 0.0f);
        st.roll += (rollTarget - st.roll) * std::min(1.0f, dt * 6.0f);
        // terreno sotto il corpo: media dei piedi appoggiati
        float gy = 0.0f; int gn = 0;
        for (const auto& ls : st.legs) if (ls.init) { gy += ls.stepping ? ls.from.y : ls.planted.y; ++gn; }
        const float bodyGround = gn ? gy / gn : in.position.y;
        const float lift = bodyGround - in.position.y;

        // ---------------- testa, mandibole, braccia
        const float wantHeadYaw = glm::clamp(WrapDeg(in.aimYaw - st.bodyYaw), -70.0f, 70.0f);
        st.headYaw += (wantHeadYaw - st.headYaw) * std::min(1.0f, dt * 8.0f);
        st.headPitch += (glm::clamp(in.aimPitch, -35.0f, 35.0f) - st.headPitch) * std::min(1.0f, dt * 8.0f);
        if (in.meleeNode != st.lastNode) { if (!in.meleeNode.empty()) st.strikeArm ^= 1; st.lastNode = in.meleeNode; }
        const float mandTarget = in.meleePhase == 2 ? -8.0f : in.meleePhase == 1 ? 32.0f : 6.0f + 6.0f * std::sin(st.time * 9.0f) * std::sin(st.time * 1.3f);
        st.mand += (mandTarget - st.mand) * std::min(1.0f, dt * 18.0f);
        st.spit = std::max(0.0f, st.spit - dt * 4.0f);
        if (in.firing) st.spit = 1.0f;
        for (size_t a = 0; a < rig.arms.size(); ++a) {
            const auto& A = rig.arms[a];
            const bool mine = in.heavy || rig.arms.size() == 1 || static_cast<int>((A.side > 0.0f) ? 1 : 0) == st.strikeArm || (A.kind == "claw");
            glm::vec2 target(std::sin(st.time * 1.7f + a) * 3.0f, std::sin(st.time * 2.1f + a * 1.3f) * 4.0f);
            if (moving && !rig.biped) target += glm::vec2(std::sin(st.time * 9.0f + a * 3.0f) * 6.0f, 0.0f);
            if (in.meleePhase != 0 && mine) {
                const float big = in.heavy ? 1.3f : 1.0f;
                if (in.meleePhase == 1) target = glm::vec2(45.0f, 55.0f) * big;
                else if (in.meleePhase == 2) target = in.low ? glm::vec2(-45.0f, -25.0f) : glm::vec2(-35.0f, -45.0f) * big;
                else target = glm::vec2(-10.0f, -10.0f);
            }
            const float rate = in.meleePhase == 2 ? 30.0f : 14.0f;
            st.arms[a] += (target - st.arms[a]) * std::min(1.0f, dt * rate);
        }

        // ---------------- pose delle ossa
        std::vector<char> done(nb, 0);
        const CreatureRigBone& R = rig.bones[rig.root];
        st.frames[rig.root] = glm::translate(E, glm::vec3(0.0f, lift + st.bob, 0.0f) + R.head * S) * Rx(st.pitch) * Rz(st.roll);
        done[rig.root] = 1;
        auto local = [&](int b) -> glm::mat4 {
            const CreatureRigBone& B = rig.bones[b];
            if (b == rig.head) return Ry(st.headYaw * 0.8f) * Rx(st.headPitch * 0.7f);
            if (b == rig.abdomen) return Rx(std::sin(st.time * 2.2f) * 2.0f - st.pitch * 0.5f - st.spit * 6.0f) * Ry(-st.yawRate * 0.03f);
            if (b == rig.mandL) return Ry(st.mand);
            if (b == rig.mandR) return Ry(-st.mand);
            if (b == rig.siphon) return Rx(glm::clamp(in.aimPitch, -25.0f, 40.0f) * 0.6f + st.spit * 10.0f);
            for (size_t k = 0; k < rig.tail.size(); ++k) if (rig.tail[k] == b)
                return Ry(std::sin(st.time * 1.8f - k * 0.7f) * (6.0f + 4.0f * k) - st.yawRate * 0.05f * (k + 1)) * Rx(std::sin(st.time * 2.4f - k) * 3.0f);
            if (B.arm >= 0) {
                const glm::vec2 an = st.arms[B.arm];
                const float sgn = rig.arms[B.arm].side;
                return B.armSeg == 0 ? Rx(an.x) * Ry(-sgn * an.x * 0.15f) : Rx(an.y);
            }
            return glm::mat4(1.0f);
        };
        for (int pass = 0; pass < 4; ++pass)
            for (size_t b = 0; b < nb; ++b) {
                if (done[b]) continue;
                const CreatureRigBone& B = rig.bones[b];
                if (B.leg >= 0) continue;
                if (B.parent < 0 || !done[B.parent]) { if (B.parent < 0) { st.frames[b] = glm::translate(E, B.head * S); done[b] = 1; } continue; }
                const CreatureRigBone& P = rig.bones[B.parent];
                st.frames[b] = st.frames[B.parent] * glm::translate(glm::mat4(1.0f), (B.head - P.head) * S) * local(static_cast<int>(b));
                done[b] = 1;
            }

        // ---------------- zampe: IK
        for (size_t i = 0; i < rig.legs.size(); ++i) {
            const CreatureRigLeg& L = rig.legs[i];
            const CreatureLegState& ls = st.legs[i];
            glm::vec3 foot = ls.planted;
            if (ls.stepping) {
                const float t = Smooth(ls.t);
                foot = glm::mix(ls.from, ls.to, t) + up * (std::sin(glm::pi<float>() * glm::clamp(ls.t, 0.0f, 1.0f)) * rig.stepHeight * S);
            }
            const CreatureRigBone& F = rig.bones[L.bones[0]];
            const int parent = F.parent >= 0 ? F.parent : rig.root;
            const glm::mat4& PF = st.frames[parent];
            const glm::vec3 hip = glm::vec3(PF * glm::vec4((F.head - rig.bones[parent].head) * S, 1.0f));
            const glm::mat3 bodyRot = glm::mat3(PF);
            if (!L.digitigrade) {
                const glm::vec3 out = glm::normalize(glm::vec3(foot.x - hip.x, 0.0f, foot.z - hip.z) + glm::vec3(1e-4f, 0, 0));
                const glm::vec3 pole = up * 1.0f + out * 0.25f;
                glm::vec3 tgt = foot;
                const glm::vec3 knee = TwoBone(hip, tgt, L.len[0] * S, L.len[1] * S, pole);
                glm::vec3 n = glm::cross(knee - hip, tgt - knee);
                if (glm::length(n) < 1e-6f) n = bodyRot * L.restNormal;
                const CreatureRigBone& T = rig.bones[L.bones[1]];
                const glm::vec3 restN = L.restNormal;
                st.frames[L.bones[0]] = glm::translate(glm::mat4(1.0f), hip) * Align(F.tail - F.head, restN, knee - hip, n);
                st.frames[L.bones[1]] = glm::translate(glm::mat4(1.0f), knee) * Align(T.tail - T.head, restN, tgt - knee, n);
            }
            else {
                const CreatureRigBone& Sh = rig.bones[L.bones[1]];
                const CreatureRigBone& Mt = rig.bones[L.bones[2]];
                const glm::mat3 yawRot = glm::mat3(E);
                const glm::vec3 metaRest = (Mt.head - Mt.tail) * S;     // dalla punta al garretto
                const glm::vec3 hock = foot + yawRot * metaRest;
                glm::vec3 tgt = hock;
                const glm::vec3 knee = TwoBone(hip, tgt, L.len[0] * S, L.len[1] * S, fwd);
                glm::vec3 n = glm::cross(knee - hip, tgt - knee);
                if (glm::length(n) < 1e-6f) n = yawRot * L.restNormal;
                const glm::vec3 restN = L.restNormal;
                st.frames[L.bones[0]] = glm::translate(glm::mat4(1.0f), hip) * Align(F.tail - F.head, restN, knee - hip, n);
                st.frames[L.bones[1]] = glm::translate(glm::mat4(1.0f), knee) * Align(Sh.tail - Sh.head, restN, tgt - knee, n);
                st.frames[L.bones[2]] = glm::translate(glm::mat4(1.0f), tgt) * glm::mat4(yawRot);
            }
            for (int b : L.bones) done[b] = 1;
        }
        // ossa figlie di una zampa (nessuna, di solito): seguono la zampa
        for (size_t b = 0; b < nb; ++b) if (!done[b]) {
            const auto& B = rig.bones[b];
            const int p = B.parent >= 0 ? B.parent : rig.root;
            st.frames[b] = st.frames[p] * glm::translate(glm::mat4(1.0f), (B.head - rig.bones[p].head) * S);
        }
    }

    // Matrice di pelle di un osso (dalla posa nel mondo, rigida): porta i vertici del modello (a riposo) nel mondo
    inline glm::mat4 CreatureSkinMatrix(const CreatureRigData& rig, const CreatureAnimState& st, int b, float scale = 1.0f) {
        return st.frames[b] * glm::scale(glm::mat4(1.0f), glm::vec3(scale)) * glm::translate(glm::mat4(1.0f), -rig.bones[b].head);
    }
    // Posa nel mondo di una hitbox (con la misura del blocco come scala), dalla posa del suo osso
    inline glm::mat4 CreatureHitboxWorld(const CreatureRigData& rig, const CreatureAnimState& st, size_t h, float scale = 1.0f) {
        const CreatureRigHit& H = rig.hits[h];
        const glm::mat4 c = st.frames[H.bone] * glm::translate(glm::mat4(1.0f), (H.center - rig.bones[H.bone].head) * scale);
        return glm::scale(c, H.size * scale);
    }
}
