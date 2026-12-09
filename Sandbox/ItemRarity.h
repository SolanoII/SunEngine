#pragma once
// Rarita' degli oggetti (armi, armi bianche, equipaggiamento, armature).
//
//   0 Comune      grigio          appena creato in officina
//   1 Non comune  verde
//   2 Raro        blu             + 1 tratto
//   3 Epico       viola           + 2 tratti
//   4 Eroico      rosa            + 2 tratti
//   5 Celestiale  rame            + 3 tratti
//   6 Artefatto   argento         + 3 tratti
//   7 Leggendario oro             + 3 tratti
//   8 Demoniaco   rosso cremisi   + 4 tratti
//   9 Divino      arancione       + 4 tratti   (la piu' alta; le armi Solano sono solo divine)
//
// I salvataggi di prima (5 livelli, Leggendario = 4) passano a Leggendario = 7 (InventoryFromProfile, "rv").
//
// Ogni oggetto del magazzino e' un esemplare (ItemInstance) con la sua rarita', i suoi tratti e la sua condizione.
// Si sale di rarita' potenziandolo nel magazzino (energia), trovandolo come bottino alla fine delle missioni o, in
// futuro, prendendolo agli avversari. Morire con l'oggetto addosso lo consuma, lo rompe o lo fa perdere, secondo la
// modalita' (DeathRule).
//
// In partita l'esemplare viaggia come id del blueprint con un suffisso, "fucile#u12#r3#c80#tdmg.mag": u = numero
// dell'esemplare, r = rarita', c = condizione (0-100), t = tratti. BlueprintManager costruisce la copia modificata
// del blueprint da quel testo (ApplyWeaponRarity / ApplyArmorRarity), cosi' tutto il gioco (danno, ricarica, armatura,
// peso, rete) usa le statistiche giuste senza sapere niente della rarita'.
#include "Engine/AssetManager/BlueprintManager.h"
#include <imgui.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <random>
#include <string>
#include <vector>

namespace SunEngine {

    enum class ItemRarity : int { Common = 0, Uncommon, Rare, Epic, Heroic, Celestial, Artifact, Legendary, Demonic, Divine, Count };
    constexpr int kRarityCount = static_cast<int>(ItemRarity::Count);
    constexpr int kMaxRarity = kRarityCount - 1;
    constexpr int kRarityFormatVersion = 2;   // 1: 5 livelli (Leggendario = 4); 2: 10 livelli

    struct RarityInfo { const char* name; ImVec4 color; float statMult; int traits; };
    inline const RarityInfo& Rarity(int r) {
        static const RarityInfo k[kRarityCount] = {
            { "Comune",      ImVec4(0.66f, 0.66f, 0.64f, 1.0f), 1.00f, 0 },
            { "Non comune",  ImVec4(0.38f, 0.80f, 0.36f, 1.0f), 1.05f, 0 },
            { "Raro",        ImVec4(0.32f, 0.58f, 1.00f, 1.0f), 1.10f, 1 },
            { "Epico",       ImVec4(0.70f, 0.40f, 0.98f, 1.0f), 1.16f, 2 },
            { "Eroico",      ImVec4(1.00f, 0.45f, 0.75f, 1.0f), 1.20f, 2 },
            { "Celestiale",  ImVec4(0.85f, 0.50f, 0.27f, 1.0f), 1.24f, 3 },
            { "Artefatto",   ImVec4(0.80f, 0.84f, 0.90f, 1.0f), 1.28f, 3 },
            { "Leggendario", ImVec4(1.00f, 0.80f, 0.20f, 1.0f), 1.32f, 3 },
            { "Demoniaco",   ImVec4(0.78f, 0.06f, 0.18f, 1.0f), 1.38f, 4 },
            { "Divino",      ImVec4(1.00f, 0.50f, 0.05f, 1.0f), 1.45f, 4 },
        };
        return k[std::clamp(r, 0, kMaxRarity)];
    }
    // Passo della rarita' per le statistiche che crescono a ogni livello (ricarica, dispersione, portata, armatura...):
    // mezzo passo a livello, cosi' coi 10 livelli il Leggendario resta vicino a com'era coi 5 (3,5 contro 4).
    inline float RarityStep(int r) { return 0.5f * static_cast<float>(std::clamp(r, 0, kMaxRarity)); }
    // Rarita' minima di un oggetto per il suo produttore: le armi Solano sono solo divine
    inline int MinRarityFor(const std::string& itemId) {
        if (const auto* w = BlueprintManager::Get().GetWeapon(itemId); w && w->manufacturer == "solano") return kMaxRarity;
        return 0;
    }

    // Che tipo di oggetto e' (decide i tratti possibili e cosa migliora la rarita')
    enum class ItemKind { Ranged, Melee, Equipment, Armor };

    // mode: 0 = tratto normale; tratti dei tipi di danno (DamageTypes.h), uno per tipo:
    //   's' arma: aggiunge il tipo (+20% del danno come quel tipo; non sulle armi "pure", al massimo due)
    //   'b' arma: rinforza un tipo che l'arma ha gia' (+15% della sua parte)
    //   'n' armatura: aggiunge la difesa da quel tipo (+15%; non sulle armature "pure", al massimo due)
    //   'r' armatura: rinforza una difesa che c'e' gia' (+10%)
    struct ItemTrait { const char* code; const char* name; const char* effect; ItemKind kind; char mode = 0; int dmgType = -1; };
    constexpr float kSplitTraitShare = 0.20f, kBoostTraitShare = 0.15f, kArmorNewResist = 0.15f, kArmorBoostResist = 0.10f;
    inline const std::vector<ItemTrait>& ItemTraits() {
        static std::vector<std::string> store;   // testi dei tratti generati (restano vivi: i puntatori puntano qui)
        static const std::vector<ItemTrait> k = [] {
        std::vector<ItemTrait> k = {
            { "dmg",   "Canna rinforzata",    "+8% danno",                 ItemKind::Ranged },
            { "mag",   "Caricatore maggiorato","+25% caricatore",          ItemKind::Ranged },
            { "rld",   "Mani svelte",         "-15% tempo di ricarica",    ItemKind::Ranged },
            { "acc",   "Mira salda",          "-15% dispersione",          ItemKind::Ranged },
            { "ap",    "Perforante",          "+1 perforazione",           ItemKind::Ranged },
            { "rng",   "Lunga gittata",       "+20% portata",              ItemKind::Ranged },
            { "sup",   "Terrore",             "+30% soppressione",         ItemKind::Ranged },
            { "rec",   "Rinculo domato",      "-25% rinculo",              ItemKind::Ranged },
            { "edge",  "Filo affilato",       "+10% danno",                ItemKind::Melee },
            { "map",   "Punta temprata",      "+1 perforazione",           ItemKind::Melee },
            { "reach", "Lunga",               "+0,25 m di portata",        ItemKind::Melee },
            { "lunge", "Slancio",             "+0,5 m di affondo pesante", ItemKind::Melee },
            { "boom",  "Carica potenziata",   "+15% danno",                ItemKind::Equipment },
            { "wide",  "Raggio ampio",        "+20% raggio",               ItemKind::Equipment },
            { "spare", "Scorta",              "+1 uso",                    ItemKind::Equipment },
            { "fast",  "Rapido",              "-20% tempo d'uso",          ItemKind::Equipment },
            { "thick", "Piastre spesse",      "+2 armatura",               ItemKind::Armor },
            { "pad",   "Imbottitura",         "+15% resistenza",           ItemKind::Armor },
            { "light", "Leggera",             "-25% peso",                 ItemKind::Armor },
            { "cover", "Copertura ampia",     "+5% copertura",             ItemKind::Armor },
        };
        store.reserve(kDamageTypeCount * 12);
        auto keep = [](std::string x) { store.push_back(std::move(x)); return store.back().c_str(); };
        for (int t = 0; t < kDamageTypeCount; ++t) {
            const DamageTypeInfo& d = DamageInfo(t);
            const std::string c = d.code, n = d.name;
            const char* sc = keep("s" + c); const char* se = keep("+20% del danno come " + n);
            const char* bc = keep("b" + c); const char* be = keep("+15% al danno da " + n);
            for (ItemKind kind : { ItemKind::Ranged, ItemKind::Melee }) {
                k.push_back({ sc, d.splitTrait, se, kind, 's', t });
                k.push_back({ bc, d.boostTrait, be, kind, 'b', t });
            }
            k.push_back({ keep("n" + c), d.armorNew, keep("+15% di difesa da " + n), ItemKind::Armor, 'n', t });
            k.push_back({ keep("r" + c), d.armorBoost, keep("+10% di difesa da " + n), ItemKind::Armor, 'r', t });
        }
        return k;
        }();
        return k;
    }
    inline const ItemTrait* FindTrait(const std::string& code) {
        for (const auto& t : ItemTraits()) if (code == t.code) return &t;
        return nullptr;
    }

    // Il tratto si puo' dare a questo oggetto? (i tratti dei tipi di danno dipendono dall'arma o dall'armatura)
    inline bool TraitAllowed(const ItemTrait& t, const std::string& itemId, const std::vector<std::string>& have) {
        if (t.mode == 0) return true;
        auto& bpm = BlueprintManager::Get();
        auto hasCode = [&](char mode) { return std::find(have.begin(), have.end(), std::string(1, mode) + DamageInfo(t.dmgType).code) != have.end(); };
        auto countMode = [&](char mode) {
            int n = 0;
            for (const auto& h : have) if (const ItemTrait* x = FindTrait(h); x && x->mode == mode) ++n;
            return n;
        };
        if (t.mode == 's' || t.mode == 'b') {
            const WeaponBlueprint* w = bpm.GetWeapon(itemId);
            if (!w) return false;
            if (t.mode == 'b') return w->damage.share[t.dmgType] >= 0.1f || hasCode('s');
            return !w->damage_pure && !w->damage.Has(t.dmgType) && countMode('s') < 2;
        }
        const ArmorBlueprint* a = bpm.GetArmorPiece(itemId);
        if (!a) return false;
        if (t.mode == 'r') return a->resist[t.dmgType] > 0.001f || hasCode('n');
        return !a->resist_pure && a->resist[t.dmgType] <= 0.001f && countMode('n') < 2;
    }

    inline ItemKind KindOfItem(const std::string& itemId) {
        auto& bpm = BlueprintManager::Get();
        if (bpm.GetArmorPiece(itemId)) return ItemKind::Armor;
        if (const auto* w = bpm.GetWeapon(itemId)) {
            if (w->is_equipment) return ItemKind::Equipment;
            if (w->is_melee) return ItemKind::Melee;
        }
        return ItemKind::Ranged;
    }

    // ------------------------------------------------------------------------------------ esemplare
    struct ItemInstance {
        uint64_t uid = 0;
        std::string itemId;               // id del blueprint (arma o armatura)
        int rarity = 0;
        float condition = 100.0f;         // 0 = rotto (non si equipaggia finche' non si ripara)
        std::vector<std::string> traits;
        int insured = 0;                  // partite PvP in cui e' ancora assicurato (non si perde nel bottino della battaglia)
        bool Broken() const { return condition <= 0.0f; }
        // id da mettere nello slot dell'unita' (e nei componenti in partita)
        std::string Ref() const {
            std::string s = itemId + "#u" + std::to_string(uid) + "#r" + std::to_string(rarity) + "#c" + std::to_string(static_cast<int>(std::lround(condition)));
            if (!traits.empty()) {
                s += "#t";
                for (size_t i = 0; i < traits.size(); ++i) s += (i ? "." : "") + traits[i];
            }
            if (insured > 0) s += "#i1";   // gli altri giocatori sanno che non lo possono prendere
            return s;
        }
    };

    // Legge "#u12#r3#c80#tdmg.mag" (i pezzi mancanti restano ai valori base)
    struct ItemRefInfo { uint64_t uid = 0; int rarity = 0; float condition = 100.0f; std::vector<std::string> traits; bool isInstance = false; bool insured = false; };
    inline ItemRefInfo ParseItemRef(const std::string& id) {
        ItemRefInfo r;
        size_t p = id.find('#');
        while (p != std::string::npos) {
            const size_t q = id.find('#', p + 1);
            const std::string part = id.substr(p + 1, q == std::string::npos ? std::string::npos : q - p - 1);
            if (!part.empty()) {
                const std::string v = part.substr(1);
                switch (part[0]) {
                case 'u': r.uid = std::strtoull(v.c_str(), nullptr, 10); r.isInstance = true; break;
                case 'r': r.rarity = std::clamp(std::atoi(v.c_str()), 0, kMaxRarity); break;
                case 'i': r.insured = v != "0"; break;
                case 'c': r.condition = std::clamp(static_cast<float>(std::atof(v.c_str())), 0.0f, 100.0f); break;
                case 't': { size_t a = 0; while (a <= v.size()) { size_t b = v.find('.', a); if (b == std::string::npos) b = v.size(); if (b > a) r.traits.push_back(v.substr(a, b - a)); a = b + 1; } break; }
                default: break;
                }
            }
            p = q;
        }
        return r;
    }
    inline uint64_t InstanceUidOf(const std::string& slotId) { return slotId.find("#u") == std::string::npos ? 0 : ParseItemRef(slotId).uid; }

    // ------------------------------------------------------------------------------------ statistiche
    // Rarita': danno x statMult (1,05 ... 1,45); per passo di rarita' (mezzo livello) ricarica -5%, dispersione -7%,
    // portata +4%; caricatore +10% dal raro, +15% dall'epico, +25% dal leggendario, +30% dal demoniaco. Condizione: sotto il 100% il danno cala fino a -20% e la
    // dispersione sale fino a +30%.
    inline void ApplyWeaponRarityStats(WeaponBlueprint& w, const std::string& suffix) {
        const ItemRefInfo r = ParseItemRef(suffix);
        const float m = Rarity(r.rarity).statMult;
        const float lv = RarityStep(r.rarity);
        const float cond = r.condition / 100.0f;
        auto has = [&](const char* c) { return std::find(r.traits.begin(), r.traits.end(), std::string(c)) != r.traits.end(); };
        const float wear = 0.8f + 0.2f * cond;
        if (w.is_equipment) {
            w.explosion_damage *= m * (has("boom") ? 1.15f : 1.0f) * wear;
            w.base_damage *= m * (has("boom") ? 1.15f : 1.0f) * wear;
            w.explosion_radius *= (1.0f + 0.05f * lv) * (has("wide") ? 1.2f : 1.0f);
            w.heal_amount *= m;
            w.equipment_uses += (r.rarity >= 8 ? 2 : r.rarity >= 3 ? 1 : 0) + (has("spare") ? 1 : 0);
            w.equipment_use_time *= has("fast") ? 0.8f : 1.0f;
            return;
        }
        w.base_damage *= m * wear;
        {   // tipi di danno: prima i tratti che aggiungono un tipo, poi quelli che rinforzano
            float total = 1.0f;
            for (const auto& c : r.traits) if (const ItemTrait* t = FindTrait(c); t && t->mode == 's' && !w.damage_pure) { w.damage.share[t->dmgType] += kSplitTraitShare; total += kSplitTraitShare; }
            for (const auto& c : r.traits) if (const ItemTrait* t = FindTrait(c); t && t->mode == 'b' && w.damage.share[t->dmgType] > 0.0f) {
                total += w.damage.share[t->dmgType] * kBoostTraitShare;
                w.damage.share[t->dmgType] *= 1.0f + kBoostTraitShare;
            }
            if (total != 1.0f) { w.damage.Normalize(); w.base_damage *= total; w.explosion_damage *= total; }
        }
        if (w.is_melee) {
            if (has("edge")) w.base_damage *= 1.10f;
            if (has("map")) w.armor_penetration += 1;
            if (has("reach")) w.melee_reach += 0.25f;
            if (has("lunge")) w.heavy_lunge_distance += 0.5f;
            return;
        }
        if (has("dmg")) w.base_damage *= 1.08f;
        w.reload_time_sec *= (1.0f - 0.05f * lv) * (has("rld") ? 0.85f : 1.0f);
        w.spread_base *= (1.0f - 0.07f * lv) * (has("acc") ? 0.85f : 1.0f) * (1.0f + 0.3f * (1.0f - cond));
        w.range_effective *= (1.0f + 0.04f * lv) * (has("rng") ? 1.2f : 1.0f);
        w.damage_falloff_start *= (1.0f + 0.04f * lv) * (has("rng") ? 1.2f : 1.0f);
        w.damage_falloff_end *= (1.0f + 0.04f * lv) * (has("rng") ? 1.2f : 1.0f);
        const float magBonus = r.rarity >= 8 ? 0.30f : r.rarity >= 7 ? 0.25f : r.rarity >= 3 ? 0.15f : r.rarity >= 2 ? 0.10f : 0.0f;
        if (w.magazine_size > 1) w.magazine_size = static_cast<int>(std::lround(static_cast<float>(w.magazine_size) * (1.0f + magBonus) * (has("mag") ? 1.25f : 1.0f)));
        if (has("ap")) w.armor_penetration += 1;
        if (has("sup")) w.suppression_value = static_cast<int>(std::lround(static_cast<float>(w.suppression_value) * 1.3f));
        if (has("rec")) w.recoil_force *= 0.75f;
        if (has("dmg") && w.explosion_damage > 0.0f) w.explosion_damage *= 1.08f;
        w.explosion_damage *= m;
    }

    // Armature: armatura +6% per passo di rarita' (+1 dal raro), resistenza +10% per passo; condizione: resistenza fino a -40%
    inline void ApplyArmorRarityStats(ArmorBlueprint& a, const std::string& suffix) {
        const ItemRefInfo r = ParseItemRef(suffix);
        const float lv = RarityStep(r.rarity);
        const float cond = r.condition / 100.0f;
        auto has = [&](const char* c) { return std::find(r.traits.begin(), r.traits.end(), std::string(c)) != r.traits.end(); };
        a.armorRating = static_cast<int>(std::lround(static_cast<float>(a.armorRating) * (1.0f + 0.06f * lv))) + (r.rarity >= 2 ? 1 : 0) + (has("thick") ? 2 : 0);
        a.maxDurability *= (1.0f + 0.10f * lv) * (has("pad") ? 1.15f : 1.0f) * (0.6f + 0.4f * cond);
        if (has("light")) a.weight *= 0.75f;
        if (has("cover")) a.coverage = std::min(1.0f, a.coverage + 0.05f);
        // difese per tipo: tratti, poi rarita' (+5% per livello) e condizione (fino a -20%)
        for (const auto& c : r.traits) if (const ItemTrait* t = FindTrait(c); t && t->mode == 'n' && !a.resist_pure) a.resist[t->dmgType] += kArmorNewResist;
        for (const auto& c : r.traits) if (const ItemTrait* t = FindTrait(c); t && t->mode == 'r' && a.resist[t->dmgType] > 0.0f) a.resist[t->dmgType] += kArmorBoostResist;
        for (float& v : a.resist) if (v > 0.0f) v = std::min(0.9f, v * (1.0f + 0.05f * lv) * (0.8f + 0.2f * cond));
    }

    // ------------------------------------------------------------------------------------ costo in punti (PvP)
    // Un esemplare costa in punti battaglia quanto e' piu' forte della versione base: il rapporto di potenza (danno,
    // caricatore, ricarica, precisione, portata, perforazione...; per le armature armatura, resistenza, copertura,
    // difese per tipo, peso) moltiplica il costo base. Ogni miglioramento costa almeno 1 punto in piu': niente passa
    // inosservato. Un oggetto consumato (meno forte) costa meno.
    inline float SafeRatio(float a, float b) { return (b > 1e-4f && a > 1e-4f) ? a / b : 1.0f; }
    inline float WeaponPowerRatio(const WeaponBlueprint& b, const WeaponBlueprint& v) {
        float k = 1.0f;
        if (v.is_equipment) {
            k *= SafeRatio(std::max(v.explosion_damage, v.base_damage), std::max(b.explosion_damage, b.base_damage));
            k *= std::pow(SafeRatio(v.explosion_radius, b.explosion_radius), 0.5f);
            k *= std::pow(SafeRatio(static_cast<float>(v.equipment_uses), static_cast<float>(b.equipment_uses)), 0.6f);
            k *= std::pow(SafeRatio(b.equipment_use_time, v.equipment_use_time), 0.3f);
            k *= SafeRatio(v.heal_amount, b.heal_amount);
            return k;
        }
        k *= SafeRatio(v.base_damage, b.base_damage);
        k *= 1.0f + 0.05f * static_cast<float>(v.armor_penetration - b.armor_penetration);
        if (v.is_melee) {
            k *= std::pow(SafeRatio(v.melee_reach, b.melee_reach), 0.5f);
            k *= 1.0f + 0.05f * (v.heavy_lunge_distance - b.heavy_lunge_distance);
            return k;
        }
        k *= std::pow(SafeRatio(static_cast<float>(v.magazine_size), static_cast<float>(b.magazine_size)), 0.3f);
        k *= std::pow(SafeRatio(b.reload_time_sec, v.reload_time_sec), 0.3f);
        k *= std::pow(SafeRatio(b.spread_base, v.spread_base), 0.2f);
        k *= std::pow(SafeRatio(v.range_effective, b.range_effective), 0.2f);
        k *= std::pow(SafeRatio(static_cast<float>(v.suppression_value), static_cast<float>(b.suppression_value)), 0.1f);
        k *= std::pow(SafeRatio(b.recoil_force, v.recoil_force), 0.1f);
        k *= SafeRatio(std::max(1.0f, v.explosion_damage), std::max(1.0f, b.explosion_damage));
        return k;
    }
    inline float ArmorPowerRatio(const ArmorBlueprint& b, const ArmorBlueprint& v) {
        float k = std::pow(SafeRatio(static_cast<float>(v.armorRating), static_cast<float>(b.armorRating)), 0.6f);
        if (b.armorRating <= 0 && v.armorRating > 0) k *= 1.0f + 0.05f * static_cast<float>(v.armorRating);
        k *= std::pow(SafeRatio(v.maxDurability, b.maxDurability), 0.4f);
        k *= SafeRatio(v.coverage, b.coverage);
        k *= std::pow(SafeRatio(b.weight, v.weight), 0.1f);
        float res = 0.0f;
        for (int t = 0; t < kDamageTypeCount; ++t) res += v.resist[t] - b.resist[t];
        k *= 1.0f + res;
        return k;
    }
    inline int ScaledPointCost(int base, float ratio) {
        if (std::abs(ratio - 1.0f) < 1e-4f) return base;
        if (base <= 0) return ratio > 1.0f ? static_cast<int>(std::ceil((ratio - 1.0f) * 10.0f)) : 0;
        if (ratio > 1.0f) return std::max(base + 1, static_cast<int>(std::ceil(static_cast<float>(base) * ratio - 1e-3f)));
        return std::max(1, static_cast<int>(std::lround(static_cast<float>(base) * ratio)));
    }
    inline void ApplyWeaponRarity(WeaponBlueprint& w, const std::string& suffix) {
        const WeaponBlueprint base = w;
        ApplyWeaponRarityStats(w, suffix);
        w.point_cost = ScaledPointCost(base.point_cost, WeaponPowerRatio(base, w));
    }
    inline void ApplyArmorRarity(ArmorBlueprint& a, const std::string& suffix) {
        const ArmorBlueprint base = a;
        ApplyArmorRarityStats(a, suffix);
        a.pointCost = ScaledPointCost(base.pointCost, ArmorPowerRatio(base, a));
    }

    // ------------------------------------------------------------------------------------ costi
    // Valore dell'oggetto: il suo prezzo d'acquisto nell'albero di ricerca, o 4000 per la dotazione base
    inline int64_t UpgradeCost(int64_t value, int rarity) {
        static const double k[kMaxRarity] = { 0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0 };   // da r a r+1
        return rarity >= kMaxRarity ? 0 : static_cast<int64_t>(std::llround(static_cast<double>(value) * k[std::clamp(rarity, 0, kMaxRarity - 1)]));
    }
    inline int64_t RepairCost(int64_t value, const ItemInstance& it) {
        return static_cast<int64_t>(std::llround(static_cast<double>(value) * 0.3 * (1.0 - it.condition / 100.0) * (1.0 + 0.5 * it.rarity)));
    }
    inline int64_t DismantleValue(int64_t value, int rarity) { return static_cast<int64_t>(std::llround(static_cast<double>(value) * 0.2 * (1.0 + rarity))); }

    // Assicurazione (PvP): per 'matches' partite l'oggetto non si perde nel bottino della battaglia. A partita costa il
    // 6% del valore, x(1 + rarita'); pacchetti piu' lunghi costano meno a partita.
    inline constexpr int kInsurePacks[4] = { 1, 3, 5, 10 };
    inline int64_t InsureCost(int64_t value, int rarity, int matches) {
        const double perMatch = static_cast<double>(value) * 0.06 * (1.0 + rarity);
        const double discount = matches >= 10 ? 0.70 : matches >= 5 ? 0.80 : matches >= 3 ? 0.90 : 1.0;
        return static_cast<int64_t>(std::llround(perMatch * matches * discount));
    }
    // Valore di un esemplare per il bottino della battaglia (chi ha fatto piu' punti prende di piu')
    inline double LootValue(int64_t value, const ItemRefInfo& r) {
        return static_cast<double>(value) * (1.0 + 0.6 * r.rarity) * (0.5 + 0.5 * r.condition / 100.0) * (1.0 + 0.1 * r.traits.size());
    }

    // Un tratto nuovo a caso, fra quelli del tipo di oggetto non ancora presi. Pesi: ogni tratto normale 1, ogni
    // rinforzo di un tipo 0,6, i tratti che aggiungono un tipo nuovo 2,5 in tutto (cosi' non sommergono gli altri).
    inline void RollTrait(ItemInstance& it, std::mt19937& rng) {
        const ItemKind kind = KindOfItem(it.itemId);
        std::vector<const ItemTrait*> pool;
        int adders = 0;
        for (const auto& t : ItemTraits()) {
            if (t.kind != kind || std::find(it.traits.begin(), it.traits.end(), std::string(t.code)) != it.traits.end()) continue;
            if (!TraitAllowed(t, it.itemId, it.traits)) continue;
            pool.push_back(&t);
            if (t.mode == 's' || t.mode == 'n') ++adders;
        }
        if (pool.empty()) return;
        std::vector<double> wgt;
        for (const ItemTrait* t : pool) wgt.push_back(t->mode == 0 ? 1.0 : (t->mode == 's' || t->mode == 'n') ? 2.5 / std::max(1, adders) : 0.6);
        it.traits.push_back(pool[std::discrete_distribution<size_t>(wgt.begin(), wgt.end())(rng)]->code);
    }
    // Porta l'esemplare alla rarita' r, aggiungendo i tratti che spettano
    inline void SetRarity(ItemInstance& it, int r, std::mt19937& rng) {
        it.rarity = std::clamp(std::max(r, MinRarityFor(it.itemId)), 0, kMaxRarity);
        while (static_cast<int>(it.traits.size()) < Rarity(it.rarity).traits) RollTrait(it, rng);
    }
    // Bottino: rarita' tirata a sorte, per mille: comune 450, non comune 280, raro 140, epico 70, eroico 30,
    // celestiale 15, artefatto 8, leggendario 4, demoniaco 2, divino 1; almeno minRarity
    inline int RollLootRarity(std::mt19937& rng, int minRarity = 0) {
        static const int kWeight[kRarityCount] = { 450, 280, 140, 70, 30, 15, 8, 4, 2, 1 };
        int roll = std::uniform_int_distribution<int>(0, 999)(rng), r = 0;
        while (r < kMaxRarity && roll >= kWeight[r]) { roll -= kWeight[r]; ++r; }
        return std::clamp(std::max(r, minRarity), 0, kMaxRarity);
    }

    // Cosa succede agli oggetti addosso quando l'unita' muore, secondo la modalita'
    enum class DeathRule { None, Wear, Break, Lose };
    constexpr float kWearPerDeath = 34.0f;   // Wear: -34% di condizione a ogni morte (tre morti e si rompe)
    // Consumo con l'uso (5v5 e sopravvivenza, non la storia):
    constexpr float kWearPerShot = 0.03f;       // armi da fuoco: -0,03% a colpo (300 colpi = -9%)
    constexpr float kWearPerMeleeHit = 0.15f;   // armi bianche: -0,15% a colpo a segno (40 colpi = -6%)
    constexpr float kArmorWearPerLife = 25.0f;  // armature: -25% se in una vita la piastra si consuma tutta, in proporzione
}
