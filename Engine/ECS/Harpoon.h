#pragma once

// Arpione ("harpoon": true nei dati dell'arma, es. vrepigh_harpoon).
//
// Il colpo che prende un'unita' le resta infilzato, legato alla cima che torna alla canna. Chi spara:
//   - tiene premuto il grilletto: riavvolge, e il bersaglio viene trascinato verso di lui (sbilanciato, non
//     attacca mentre lo tirano); arrivato a portata di mischia l'arpione si sfila e resta lo stordimento;
//   - lascia il grilletto: la cima resta tesa alla lunghezza raggiunta, il bersaglio non si puo' allontanare;
//   - preme R o cambia arma: molla la cima (e ricarica).
// La cima si strappa se il bersaglio finisce oltre harpoon_max_length (es. spinto da un'esplosione) e la punta si
// sfila da sola dopo un po'. I bersagli grossi vengono a meno velocita'. I muri fermano il trascinamento.
//
// Il componente sta su chi spara (una cima per volta). Lo crea WeaponSystem::ResolveShot, lo aggiorna
// WeaponSystem::UpdateHarpoons, lo disegna ParticleSystem (cima e asta infilzata).

#include <cmath>
#include <entt/entt.hpp>
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>

namespace SunEngine {

    struct HarpoonTetherComponent {
        entt::entity target = entt::null;
        glm::vec3 anchorLocal{ 0.0f };   // dove e' infilzato: spazio del bersaglio (posizione + rotazione del corpo)
        glm::vec3 dirLocal{ 0.0f, 0.0f, -1.0f };   // da dove e' entrato (stesso spazio)
        glm::vec3 muzzleLocal{ 0.0f, 1.3f, -0.9f };   // bocca dell'arma: spazio di chi spara (posizione + mira)
        float length = 0.0f;             // cima srotolata adesso, metri (in piano)
        float maxLength = 26.0f;
        float reelSpeed = 4.5f;
        float age = 0.0f;
        bool reeling = false;            // si sta riavvolgendo (grilletto premuto)
    };

    namespace Harpoon {
        inline constexpr float kArriveDist = 1.6f;    // a portata di mischia: la punta si sfila
        inline constexpr float kMaxAge = 18.0f;       // poi la punta si sfila da sola
        inline constexpr float kStagger = 0.2f;       // stordimento rinnovato mentre lo trascinano (e all'arrivo)

        // Rotazione attorno all'asse verticale come glm::rotate(yaw) (yaw in gradi): avanti = (-sin, 0, -cos)
        inline glm::mat3 Yaw(float yawDeg) {
            return glm::mat3(glm::rotate(glm::mat4(1.0f), glm::radians(yawDeg), glm::vec3(0.0f, 1.0f, 0.0f)));
        }
        inline glm::vec3 ToLocal(const glm::vec3& world, const glm::vec3& origin, float yawDeg) {
            return glm::transpose(Yaw(yawDeg)) * (world - origin);
        }
        inline glm::vec3 ToWorld(const glm::vec3& local, const glm::vec3& origin, float yawDeg) {
            return origin + Yaw(yawDeg) * local;
        }
    }

}
