# EFES P3 — Emotion Graph v1

**Implementación:** HEA 1.9.0  
**Estado:** implementado como grafo inmutable de episodios; no conectado a runtime/memoria  
**Datos de prueba:** sintéticos

## 1. Objetivo

P3 permite mantener varios EmotionEpisode activos y describir relaciones tipadas entre episodios o entre componentes de esos episodios.

El grafo es una representación estructural computacional. Una arista describe una relación elegida por un módulo confiable; no demuestra causalidad psicológica ni una experiencia subjetiva.

## 2. API pública

~~~python
from datetime import datetime, timezone

from hea.efes import (
    AffectiveEvent,
    EventProvenance,
    build_payload_appraisal_engine,
    create_emotion_episode,
    EmotionGraph,
)

now = datetime.now(timezone.utc)
event = AffectiveEvent(
    event_id="event:synthetic-graph-01",
    event_type="appraisal.observation",
    source="fixture.graph",
    occurred_at=now,
    received_at=now,
    payload={"appraisal": {"goal_relevance": 0.7}},
    provenance=EventProvenance(
        "fixture.graph", "synthetic", ("fixture:graph-source-01",)
    ),
)
result = build_payload_appraisal_engine().evaluate(event)
episode_a = create_emotion_episode(result, episode_id="episode:a")
graph = EmotionGraph.create(created_at=now, graph_id="graph:example")
graph = graph.add_episode(episode_a, added_at=now)
~~~

Un segundo episodio independiente puede añadirse al mismo grafo y coexistir con el primero. Las relaciones solo deben añadirse cuando un subsistema confiable tenga una razón explícita para hacerlo.

## 3. EmotionGraph

El grafo contiene:
- graph_id y schema_version;
- revision incremental;
- episodios;
- aristas;
- marcas temporales de creación/actualización.

El objeto es inmutable. Los métodos add_episode y add_edge devuelven nuevas instantáneas y aumentan revision; no modifican el grafo anterior.

Límites actuales:
- máximo 128 episodios totales;
- máximo 64 episodios ACTIVE;
- máximo 512 aristas.

No se implementa almacenamiento persistente ni poda automática. El futuro gestor deberá definir retención y compactación de manera explícita.

## 4. GraphEndpoint

Una arista puede conectar:
- un episodio entero (episode_id);
- un componente concreto de un episodio (episode_id + component_id).

El grafo verifica que el episodio y el componente referenciados existan. Las referencias no se resuelven por nombre libre.

## 5. Relaciones tipadas

| Relación | Dirección | Requisito |
|---|---|---|
| CO_OCCURS_WITH | simétrica | conecta episodios completos |
| SHARES_CONTEXT | simétrica | conecta componentes CONTEXT equivalentes |
| COMPONENT_OVERLAP | simétrica | mismo nombre, mismo valor y estado de evidencia |
| COMPONENT_CONFLICT | simétrica | mismo nombre y valores distintos |
| SUPERSEDES | dirigida | episodio ACTIVE reemplaza episodio SUPERSEDED |
| CONTRASTS_WITH | simétrica | relación descriptiva declarada |
| RELATED_TO | simétrica | relación descriptiva genérica |

Las relaciones simétricas se deduplican independientemente del orden de origen/destino. Las dirigidas conservan la orientación.

Los endpoints de relación de componentes deben apuntar a componentes reales. COMPONENT_OVERLAP exige igualdad del valor y del EvidenceStatus; COMPONENT_CONFLICT exige valores distintos. Estas validaciones describen datos, no interpretan el significado psicológico de los valores.

SUPERSEDES representa una relación de reemplazo de registros; no ordena acciones ni elimina el episodio anterior.

## 6. Evidencia y procedencia

Cada arista incluye:
- edge_id;
- source y target;
- relación;
- EvidenceStatus;
- confidence opcional;
- provenance;
- created_at.

Una arista conocida requiere al menos una referencia de procedencia. UNKNOWN no puede llevar confidence. La procedencia registra el origen declarado, pero no autentica por sí sola la fuente.

Las aristas son propuestas por código confiable explícitamente invocado. El grafo no descubre relaciones por sí mismo ni las infiere desde texto conversacional.

## 7. Serialización y validación

EmotionGraph, EmotionGraphEdge y GraphEndpoint tienen métodos to_dict/from_dict. Se validan:
- campos exactos;
- identificadores seguros;
- endpoints existentes;
- IDs de episodio/arista únicos;
- límites de episodios y aristas;
- componentes existentes;
- relaciones semánticamente compatibles;
- tiempos dentro de la vida del grafo;
- ausencia de relaciones duplicadas.

## 8. Límites de P3

- No hay algoritmo automático de detección de relaciones.
- No hay aprendizaje de topología.
- No hay motor causal.
- No hay gestor de episodios, política de prioridad ni expiración.
- No hay persistencia en memoria.
- No hay sincronización entre procesos.
- No conecta con Host/runtime, LLM, avatar, GS o ACP.
- No concede permisos ni dispara acciones externas.

## 9. Pruebas

Archivo: tests/test_efes_graph.py.

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_graph.py' -v
~~~

Las pruebas usan episodios y relaciones sintéticas. Pasarlas demuestra la corrección de las reglas de estructura codificadas, no que esas relaciones sean verdaderas en psicología humana.
