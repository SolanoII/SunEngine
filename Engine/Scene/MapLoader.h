#pragma once
#include "Scene.h"
#include "../Navigation/NavMeshBuilder.h"   // <-- ASSICURATI che ci sia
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
    };

    struct MapData {
        std::string id;
        std::string name;
        std::vector<glm::vec3> playerSpawnPoints;
        std::vector<glm::vec3> enemySpawnPoints;
        std::vector<TrainingDummySpawn> trainingDummies;   // opzionale: "training_dummies" nel JSON
        std::vector<MapPropSpawn> props;                   // opzionale: strutture "type": "prop" (crateri, passerelle...)
        bool scatterProps = true;                          // "scatter_props": false = niente filo/frisia/croci a caso (sparsi qui, con la collisione)
        // Ownership esclusiva: quando MapData muore, la mesh viene liberata
        NavMeshPtr navMesh;
    };

    class MapLoader {
    public:
        static MapData LoadFromFile(Scene& scene, const std::string& filepath);

    private:
        struct DecorSource { glm::vec3 center; glm::vec3 scale; int material; };
        static void ScatterDecor(Scene& scene, const std::string& mapId, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks);
        // reticolati, cavalli di frisia e croci sparsi sul terreno libero: prop + blocco nascosto (collisione e navmesh)
        static void ScatterSolidProps(Scene& scene, MapData& data, const glm::vec3& terrainSize, const std::vector<DecorSource>& blocks, NavMeshBuilder& nav);
        static entt::entity CreateBlock(Scene& scene, const glm::vec3& pos, const glm::vec3& scale,
            const glm::vec4& color,
            const glm::vec3& rotEuler = glm::vec3(0.0f));
        static entt::entity CreateRamp(Scene& scene, const glm::vec3& startPos, const glm::vec3& endPos,
            float width, const glm::vec4& color);
        static void CreateBuilding(Scene& scene, const glm::vec3& centerPos, float width, float depth,
            float floorHeight, const glm::vec4& color);
    };

}