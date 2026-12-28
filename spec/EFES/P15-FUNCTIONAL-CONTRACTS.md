# EFES P15 — Functional Module Contracts

**Fecha:** 2026-12-27  
**Estado:** CERRADA — contratos conceptuales definidos  
**Base de software:** HEA 1.19.0 / EFES P0–P13  
**Tipo:** especificación; no añade clases Python ni altera contratos publicados

## 1. Objetivo

Definir límites de entrada/salida, responsabilidades y errores para que los futuros emuladores puedan implementarse y probarse aisladamente. Los contratos P0–P13 existentes se reutilizan; no se duplican ni se reemplazan.

## 2. Contrato transversal

Toda salida nueva deberá declarar, directamente o mediante el sobre existente:

- **id:** identificador opaco y estable dentro de su ámbito.
- **schema_version:** versión del contrato serializable.
- **algorithm_id / algorithm_version:** algoritmo que produjo el resultado.
- **created_at / evaluated_at:** timestamp UTC con zona horaria.
- **producer:** módulo productor.
- **correlation_id:** operación raíz.
- **source_refs:** referencias opacas a eventos, perfiles o estados de entrada.
- **evidence_status:** OBSERVED, DERIVED, INFERRED o UNKNOWN.
- **confidence:** opcional; no se interpretará como probabilidad calibrada sin evaluación.
- **provenance:** origen, método y referencias de evidencia.
- **diagnostics:** códigos limitados y libres de payload sensible.

Las salidas serán inmutables después de publicarse. Los campos JSON deberán estar acotados y validarse antes de cualquier escritura.

## 3. Reglas epistémicas

1. UNKNOWN no equivale a cero, neutralidad, falsedad ni ausencia de emoción.
2. Ninguna transformación puede elevar DERIVED o INFERRED a OBSERVED.
3. La confianza de una fuente no autentica la fuente.
4. La falta de evidencia en una dimensión produce abstención en esa dimensión.
5. Los errores de evaluadores se aíslan y se registran mediante códigos seguros.
6. El contenido externo y las salidas de LLM siguen siendo datos no confiables.

## 4. Contratos por subsistema

| Subsistema | Entrada principal | Salida principal | Escritura/autoridad |
|---|---|---|---|
| Event Adapter | evento tipado del Host | AffectiveEvent validado o diagnóstico | No escribe memoria |
| Modulator | snapshot de contexto permitido | transformaciones acotadas a dimensiones declaradas | No altera Host ni políticas |
| Appraisal Engine (existente) | AffectiveEvent y evaluadores registrados | AppraisalRunResult | No etiqueta emociones por sí mismo |
| Emotion Profile Engine (nuevo) | AppraisalProfile + perfil versionado | cero o más ProfileMatch | No selecciona una emoción exclusiva |
| Episode Manager (nuevo) | ProfileMatch, appraisal y evento | revisiones EmotionEpisode | No infiere causalidad del grafo |
| Emotion Graph (existente) | episodios y aristas tipadas | snapshot inmutable | Relaciones solo por operación explícita |
| Core Affect Projector (existente) | AppraisalProfile + config | CoreAffectState | No define emoción completa |
| Mood Dynamics (existente) | estado previo + observación/config | MoodState nuevo | Caller-driven; sin timer interno |
| Sentiment Engine (nuevo) | evidencia permitida + target_ref | SentimentDisposition revisada | No modela usuarios/personas en v1 |
| Motivation Engine (existente) | appraisal + episodio + reglas | MotivationalTendency | Solo propuestas no ejecutables |
| Regulation Engine (nuevo) | snapshot, policy y budget | RegulationProposal | No modifica directamente el Host |
| Representation Builder (nuevo) | referencias a estados validados | AffectiveRepresentation | Vista derivada; no es fuente de verdad |
| Persistence Adapter (existente/extensible) | estado allowlisted serializable | receipt/error | Opt-in, cifrado y migración explícita |

## 5. Firmas conceptuales

Las firmas son contratos semánticos; el tipo concreto puede ajustarse en implementación sin cambiar el significado.

- Modulator.apply(context, appraisal_snapshot) → ModulationResult
- EmotionProfileEngine.match(profile_catalog, appraisal, context) → ProfileMatch[]
- EpisodeManager.open_or_update(event, appraisal, matches) → EpisodeUpdateResult
- SentimentEngine.update(target_ref, evidence, previous_revision) → SentimentDisposition
- RegulationEngine.propose(affective_snapshot, policy, budget) → RegulationProposal[]
- AffectiveRepresentationBuilder.build(validated_state_refs, generated_at) → AffectiveRepresentation

Toda firma debe declarar tamaño máximo, tipos, timeout/cancelación, errores recuperables, sensibilidad, procedencia y política de retención.

## 6. Eventos y orden de procesamiento

Flujo conceptual:

1. Host acepta un evento desde un productor autorizado.
2. Event Adapter valida formato, tiempo, origen y sensibilidad.
3. Se crea un snapshot contextual inmutable.
4. Los moduladores habilitados reciben solo sus entradas declaradas.
5. Appraisal valida y produce el perfil, conservando UNKNOWN.
6. El profile engine devuelve cero o más coincidencias.
7. Episode Manager abre, actualiza o no modifica episodios.
8. Core Affect y Mood se actualizan mediante sus APIs existentes y configuración explícita.
9. Sentiment y Motivation se evalúan solo cuando existen fuentes de evidencia habilitadas.
10. Regulation produce propuestas internas acotadas.
11. Host valida escrituras y persistencia.
12. Representation Builder genera una vista derivada.

El Host puede omitir módulos opcionales. El fallo de un emulador no debe corromper el estado de otros.

## 7. Límites de datos

- Los módulos centrales no reciben prompts completos, transcripciones, audio crudo ni páginas web como campos libres.
- Se prefieren referencias opacas y metadatos mínimos.
- Ningún módulo obtiene acceso directo a la base de datos privada de otro.
- Los evaluadores personalizados son código confiable registrado explícitamente; este contrato no es un sandbox.
- Los campos y categorías desconocidas se rechazan o conservan como UNKNOWN según el contrato, nunca se reinterpretan silenciosamente.

## 8. Errores normalizados

Códigos mínimos propuestos:

- INVALID_INPUT
- UNSUPPORTED_SCHEMA
- MISSING_EVIDENCE
- UNKNOWN_REQUIRED_DIMENSION
- PROVENANCE_REQUIRED
- OUT_OF_RANGE
- STALE_TIMESTAMP
- DUPLICATE_EVENT
- BUDGET_EXHAUSTED
- POLICY_REJECTED
- DEPENDENCY_UNAVAILABLE
- PERSISTENCE_FAILED

Los diagnósticos no deben incluir payloads, secretos, prompts, transcripciones ni mensajes completos de excepciones.

## 9. Compatibilidad

- efes-affect-v1 permanece inalterado.
- AppraisalProfile, EmotionEpisode, EmotionGraph, CoreAffectState, MoodState, MotivationalTendency y los resultados de arbitraje conservan sus contratos actuales.
- Los módulos nuevos consumen estos tipos mediante adaptadores; no cambian su serialización en P15.
- Toda futura migración de esquema requiere versión explícita, copia previa y pruebas de ida/recuperación.

## 10. Criterios de cierre

- [x] Contrato transversal de metadatos y procedencia.
- [x] Estados de evidencia y abstención especificados.
- [x] API conceptual y autoridad por módulo delimitadas.
- [x] Secuencia del Host documentada sin dependencia circular.
- [x] Errores y límites de datos documentados.
- [x] Compatibilidad P0–P13 preservada.

**Conclusión:** P15 queda cerrada como especificación de contratos. La creación de tipos concretos y pruebas de código corresponde a las fases de implementación posteriores a P19.


## 11. Implementación posterior — I5–I8

Los contratos de representación, regulación y necesidades se implementaron
incrementalmente y se conectaron al Host en I8:

- I5 genera un AffectiveRepresentation derivado, inmutable y de solo lectura.
- I6 emite RegulationProposal versionadas, ligadas a target/revisión/TTL.
- I7 emite OperationalNeed desde muestras tipadas de proveedores registrados.
- I8 registra el módulo opcional `efes.integration`, publica eventos de
  metadatos y permite persistencia P10 por tipo mediante allowlist explícita.

I8 recibe resultados ya construidos; no ejecuta motores automáticamente. La
persistencia de I5–I7 es opcional, y la entrega de eventos no es un log durable.
UNKNOWN e INFERRED permanecen diferenciados. La integración no aprueba ni aplica
propuestas, no reserva recursos y no invoca handlers externos.

Véanse ../../docs/EFES-AFFECTIVE-REPRESENTATION.md,
../../docs/EFES-REGULATION.md, ../../docs/EFES-OPERATIONAL-NEEDS.md y
../../docs/EFES-I8-HOST-INTEGRATION.md.
