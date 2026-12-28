# EFES P2 — Emotion Episode Core v1

**Implementación:** HEA 1.8.0  
**Estado:** implementado como modelo de datos aislado; todavía no existe gestor de episodios concurrentes  
**Datos de prueba:** sintéticos

## 1. Propósito

P2 convierte el resultado de una ejecución de appraisal en un objeto episódico funcional y trazable. Un EmotionEpisode reúne una instantánea de componentes asociados a un AppraisalProfile, conserva el evento de origen y registra su ciclo de vida.

El objeto es una representación computacional. No demuestra que el sistema tenga una experiencia emocional subjetiva.

## 2. Creación de un episodio

~~~python
from datetime import datetime, timezone

from hea.efes import (
    AffectiveEvent,
    EventProvenance,
    build_payload_appraisal_engine,
    create_emotion_episode,
)

now = datetime.now(timezone.utc)
event = AffectiveEvent(
    event_id="event:synthetic-episode-01",
    event_type="appraisal.observation",
    source="fixture.episode",
    occurred_at=now,
    received_at=now,
    payload={"appraisal": {"goal_relevance": 0.7}},
    provenance=EventProvenance(
        "fixture.episode", "synthetic", ("fixture:source-01",)
    ),
)

appraisal = build_payload_appraisal_engine().evaluate(event)
episode = create_emotion_episode(appraisal)
print(episode.episode_id, episode.state)
~~~

La función crea un componente APPRAISAL por cada dimensión del perfil, incluyendo las dimensiones UNKNOWN. No descarta la incertidumbre y no genera una etiqueta como miedo, alegría o tristeza.

## 3. EmotionEpisode

Campos principales:
- episode_id: ID opaco del episodio.
- event_id: evento que originó la evaluación.
- appraisal_profile_id: perfil de appraisal de origen.
- appraisal_schema_id y appraisal_schema_version: esquema exacto de la evaluación.
- components: instantáneas tipadas de componentes.
- created_at y updated_at: marcas temporales UTC.
- state: ACTIVE, RESOLVED o SUPERSEDED.
- transitions: historial de cambios de estado.
- schema_version: versión del contrato de episodio.

El episodio requiere al menos un componente y limita la cantidad a 64.

## 4. EpisodeComponent

Cada componente almacena:
- component_id;
- kind: APPRAISAL, CORE_AFFECT, MOTIVATIONAL_TENDENCY, EXPRESSION, CONTEXT o REGULATION;
- name;
- source_ref al perfil o fuente;
- value como objeto JSON inmutable y acotado;
- EvidenceStatus;
- confidence opcional;
- provenance.

P2 crea solamente componentes APPRAISAL. Los otros tipos preparan contratos futuros, pero no implican que esos subsistemas estén implementados.

## 5. Ciclo de vida

Estados:
- ACTIVE: episodio abierto.
- RESOLVED: episodio cerrado.
- SUPERSEDED: episodio reemplazado por una evaluación o episodio posterior.

Transiciones válidas:
- ACTIVE → RESOLVED.
- ACTIVE → SUPERSEDED.

No se permite reabrir un episodio terminal ni modificar una transición pasada. La función transition_episode devuelve una nueva instancia; el objeto original permanece intacto.

Cada transición exige:
- episodio de origen;
- estado anterior y posterior;
- timestamp timezone-aware;
- reason_code seguro.

Los tiempos deben ser monótonos. El historial debe ser continuo, pertenecer al mismo episodio y corresponder al estado final. El historial queda limitado a 32 transiciones.

## 6. Serialización

EmotionEpisode, EpisodeComponent y EpisodeTransition proporcionan to_dict()/from_dict(). Se rechazan campos adicionales, IDs inválidos, tiempos sin zona horaria, estructuras JSON inválidas, duplicados y cadenas de transición incoherentes.

Los valores de componente se congelan recursivamente. Cada objeto de componente admite hasta 8 KiB y profundidad máxima 8.

## 7. Límites de P2

- No hay gestor de episodios activos ni política de coexistencia.
- No hay grafo de relaciones ni aristas entre componentes.
- No hay clasificación automática de categorías emocionales.
- No hay Core Affect nuevo, Mood Dynamics ni disposiciones.
- No hay persistencia en memoria.
- No está conectado al runtime, LLM, GS, avatar o ACP.
- No ejecuta acciones y no otorga permisos.

## 8. Pruebas

Archivo: tests/test_efes_episodes.py

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_episodes.py' -v
~~~

Se prueban creación desde appraisal, preservación de UNKNOWN, trazabilidad, límites de tamaño, serialización, mutabilidad, estados terminales, transiciones ilegales e historial temporal.

Pasar las pruebas demuestra validez de implementación bajo estos contratos, no validez psicológica de un episodio humano.
