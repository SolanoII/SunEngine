#pragma once
#include "Scene.h"
#include "../Navigation/NavMeshBuilder.h"   // <-- ASSICURATI che ci sia
#include "../ECS/Components.h"           // MapBlockKind
#include <string>
#include <vector>
#include <glm/glm.hpp>

class dtNavMesh; // Forward declaration per Recast/Detour

namespace SunEngine {

    // Manichino del campo da tiro: scheletro (= id unita') in T-pose, posizione della BASE e direzione.
    struct TrainingDummySpawn {
        std::string unitId;
        glm::vec3 position{ 0.0f };
        float yawDegrees = 0.0f;
    };

    // Oggetto solo da vedere scritto nel JSON della mappa ("type": "prop"): modello di Models/Props/<id>.glb
    class NavMeshBuilder;

    struct MapPropSpawn {
        std::string id;
        glm::vec3 position{ 0.0f };   // base del modello
        float yawDegrees = 0.0f;
        glm::vec3 scale{ 1.0f };
        bool decor = false;           // detrito da vedere (si spegne con l'opzione "Detriti sparsi")
    };

    // Blocco di collisione che fa da controfigura a un prop ("stand_in": "<modello>" nel JSON): nascosto se il modello
    // c'e', disegnato al suo posto se manca (i pezzi presi da Fab non stanno nel repository: niente muri invisibili)
    struct MapStandIn {
        entt::entity block = entt::null;
        std::string model;
    };

    struct MapData {
        std::string id;
        std::string name;
        std::vector<glm::vec3> playerSpawnPoints;
        std::vector<glm::vec3> enemySpawnPoints;
        std::vector<TrainingDummySpawn> trainingDummies;   // opzionale: "training_dummies" nel JSON
        std::vector<MapPropSpawn> props;                   // opzionale: strutture "type": "prop" (crateri, passerelle...)
        glm::vec3 terrainSize{ 0.0f };                     // dimensioni del terreno (0 = nessun terreno): confini per l'IA
        std::vector<MapStandIn> standIns;                  // blocchi con "stand_in" (GameLayer::DressMap li mostra se il prop manca)
        bool scatterProps = true;                          // "scatter_props": false = niente filo/frisia/croci a caso (sparsi qui, con la collisione)
        // Ownership esclusiva: quando MapData muore, la mesh viene liberata
        NavMeshPtr navMesh;
    };

    class MapLoader {
    public:
        static MapData LoadFromFile(Scene& scene, const std::string& filepath);

    private:
        struct DecorSource { glm::vec3 center; glm::vec3 scale; int material; };
        struct HollowSpec { float wall = 0.3f, doorW = 1.4f, doorH = 2.2f; bool roof = true; std::vector<std::string> doors; };
        static MapBlockKind BlockKindOf(const std::string& name, bool hidden, float height);
        static void CreateHollowBlock(Scene& scene, const glm::vec3& base, const glm::vec3& size, const glm::vec4& color, int material,
                                      const HollowSpec& hs, NavMeshBuilder& nav, std::vector<DecorSource>& decor);
        static void ScatterDecor(Scene& scene, const std::string& mapId, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks);
        // reticolati, cavalli di frisia e croci sparsi sul terreno libero: prop + blocco nascosto (collisione e navmesh)
        static void ScatterSolidProps(Scene& scene, MapData& data, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks, NavMeshBuilder& nav);
        // oggetti scansionati (Models/Props/scatter.json, Tools/AssetImport): tronchi, casse, sassi... sul terreno libero o al
        // piede di muri e strutture; quelli solidi con il blocco nascosto dell'ingombro (collisione e navmesh)
        static void ScatterAssets(Scene& scene, MapData& data, const std::string& mapPath, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks, NavMeshBuilder& nav);
        static entt::entity CreateBlock(Scene& scene, const glm::vec3& pos, const glm::vec3& scale,
            const glm::vec4& color,
            const glm::vec3& rotEuler = glm::vec3(0.0f));
        static entt::entity CreateRamp(Scene& scene, const glm::vec3& startPos, const glm::vec3& endPos,
            float width, const glm::vec4& color);
        static void CreateBuilding(Scene& scene, const glm::vec3& centerPos, float width, float depth,
            float floorHeight, const glm::vec4& color);
    };

}