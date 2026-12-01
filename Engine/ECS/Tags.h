#pragma once

namespace SunEngine {
    struct PlayerTag {};
    // Il giocatore non spara e non ricarica col mouse (Incursione Profonda: l'arma in mano e' solo da vedere, colpiscono
    // le armi automatiche della corsa)
    struct ManualFireLockedTag {};
    // Nasconde il disegno dei cubi procedurali (SkeletonComponent) di un'entity, lasciandoli come
// hitbox invisibili. Usato quando il giocatore e' mostrato col modello animato FBX.
    struct HideProceduralVisualTag {};
}