# EFES core — v0.7.0

## Meaning and boundaries

EFES means **Emotion and Feeling Emulator System** in the HEA project. In this release it is a deterministic computation over explicit, normalized appraisal signals. It does not sense, feel, experience or possess consciousness. The output is a numerical control-state representation only.

EFES does not receive raw conversation text, decide what the user feels, grant capabilities, schedule external actions or initiate communication. The host/application must derive numeric appraisal inputs from observable task events and provide safe opaque event identifiers.

## Appraisal input

`AppraisalInput` contains:

- `event_id`: safe opaque identifier (ASCII letters, digits, dot, underscore, colon or hyphen).
- `source`: safe subsystem label, not raw user text.
- `relevance`: [0, 1].
- `novelty`: [0, 1].
- `goal_congruence`: [-1, 1].
- `controllability`: [0, 1].
- `certainty`: [0, 1].
- `prediction_error`: [-1, 1].

Booleans, NaN, infinities, out-of-range values and free-form identifiers are rejected.

## Deterministic appraisal mapping

Prototype coefficient mapping (not validated psychological constants):

```text
signed_signal   = 0.65 * goal_congruence + 0.35 * prediction_error
confidence_gate = 0.25 + 0.75 * certainty
relevance_gate  = 0.20 + 0.80 * relevance
valence         = clamp(signed_signal * confidence_gate * relevance_gate, -1, 1)
arousal         = clamp(0.45*relevance + 0.30*novelty + 0.25*abs(prediction_error), 0, 1)
dominance       = clamp(0.65*(2*controllability - 1) + 0.35*goal_congruence, -1, 1)
```

These coefficients are exposed in source and tracked by `ALGORITHM_VERSION`. Any coefficient change must increment the algorithm version and update the tests. They are engineering heuristics, not evidence-based measures of human emotion.

## State update

The state vector is:

- valence: [-1, 1]
- arousal: [0, 1]
- dominance: [-1, 1]

Each update first interpolates toward the event's appraisal target using `alpha = 1 - exp(-dt / response_tau)`, then relaxes toward the configured reference baseline using `beta = 1 - exp(-dt / baseline_tau)`. The baseline time constant must exceed the response time constant. Both stages are convex interpolations, so all axes remain within their declared ranges.

`AffectEngine.update()` requires an explicit elapsed time (default 1 second); `decay()` relaxes the state toward baseline in the absence of a new event. The elapsed interval must be finite and within (0, 86400] seconds.

## Persistence

Persistence is **disabled by default**. To enable it, a caller must explicitly construct `EncryptedMemoryAffectPersistence` with an unlocked `EncryptedMemoryStore` and pass that adapter to `AffectEngine`.

Only a small numerical snapshot is persisted, as an `INTERNAL` encrypted episodic record. The adapter updates one record ID, retaining encrypted versions through the memory store's version history. It does not persist raw task text, user messages or event payloads. If persistence fails, the engine does not commit the proposed new in-memory state.

The encrypted memory store continues to be responsible for encryption and backup. This adapter is not a separate cryptographic implementation.

P10 adds a separate, optional `EFESStatePersistence` adapter for allowlisted
modern state families (core affect, mood, emotion graph and credential-free
proposal inbox snapshots) plus an explicit copy of the legacy affect snapshot.
It reuses the same encrypted store and keeps this legacy adapter unchanged.
See [EFES P10 — Persistence and Lifecycle Management](EFES-PERSISTENCE.md).

## Limitations

- The coefficients and time constants are initial engineering defaults; no scientific calibration is claimed.
- The current engine exposes only a three-axis vector. It does not model complex feelings or identity.
- It does not adapt its baseline over time or learn a user's emotional state.
- It is not connected to GS, avatar, voice, ACP or automatic event perception.
- Persistence opt-in does not make the state a real feeling; it only records numerical state history.

## EFES P10 — Persistence and Lifecycle Management (HEA 1.16.0)

P10 añade persistencia cifrada opcional y explícita de un conjunto acotado de estados EFES: snapshot afectivo legado, core affect, mood, grafo de emociones y bandeja de propuestas sin credenciales. Reutiliza `EncryptedMemoryStore` (AES-256-GCM, Argon2id, WAL y transacciones SQLite) con un sobre versionado, retención configurable, borrado explícito y comprobación de integridad y compatibilidad. La persistencia está desactivada por defecto. El Host puede restaurar y escribir de forma sincronizada la instantánea de la bandeja; un fallo de escritura revierte la mutación en memoria. Las credenciales de revisión nunca se persisten y deben reemitirse tras un reinicio. El formato `efes-affect-v1` y su adaptador existente permanecen intactos. Véase [EFES P10 — Persistence and Lifecycle Management](EFES-PERSISTENCE.md), [matriz v1.16](INTEGRATION-MATRIX-v1.16.md) y [verificación v1.16](VERIFICATION-v1.16.md).

## EFES P9 — Synthetic Evaluation (HEA 1.15.0)

P9 añade una matriz de regresión sintética para comprobar repetibilidad funcional, propagación de UNKNOWN, inmutabilidad del grafo, estabilidad acotada del estado de ánimo, ablación de parámetros, expiración TTL y semántica de revisión no ejecutiva. Ejecuta scripts/evaluate_efes.py para generar logs/efes-evaluation-v1.15.json. Estos escenarios prueban invariantes de software; no son validación psicológica empírica ni evidencian experiencia subjetiva. Véase [EFES P9 — Synthetic Evaluation](EFES-EVALUATION-v1.15.md), [matriz v1.15](INTEGRATION-MATRIX-v1.15.md) y [verificación v1.15](VERIFICATION-v1.15.md).

## EFES P8 — Host Integration (HEA 1.14.0)

P8 registra ProposalInbox como módulo opcional del Host, vinculado a ModuleManager y HEARuntime. El Host controla el tiempo de envío, revisión y expiración; emite eventos con metadatos y exige credenciales bearer de corta duración vinculadas a capacidades PermissionGate de alcance exacto. La aplicación anfitriona debe autenticar a sus cuentas y entregar el token de forma segura; no se incluye un proveedor OIDC/SSO/MFA. La bandeja es RAM-only por defecto; P10 añade persistencia opcional cifrada de su instantánea sin credenciales. La revisión no aprueba ni ejecuta acciones. Véase [EFES P8 — Host Integration](EFES-HOST-INTEGRATION.md), [EFES P10 — Persistence](EFES-PERSISTENCE.md), [matriz v1.14](INTEGRATION-MATRIX-v1.14.md) y [verificación v1.14](VERIFICATION-v1.14.md).

## EFES P7 — Proposal Review Inbox (HEA 1.13.0)

P7 añade una bandeja efímera en RAM que recibe únicamente ArbitrationResult de políticas incluidas en una lista blanca. Comprueba linaje, caducidad, duplicados y capacidad. Un revisor puede registrar ACKNOWLEDGED, DISMISSED o DEFERRED; esos estados describen inspección y no autorizan acciones. No hay persistencia ni timers autónomos. La integración de ciclo de vida y el adaptador de revisión se añadieron en P8. Véase [EFES P7 — Proposal Review Inbox](EFES-PROPOSALS.md).

## EFES P6 — Motivational Proposal Arbitration (HEA 1.12.0)

P6 añade TendencyConflictRule, ArbitrationPolicy y TendencyArbitrator. Una política versionada declara pares incompatibles y puede elegir un tipo preferido; en ausencia de preferencia se usan prioridad, urgencia e ID estable. ArbitrationResult separa propuestas seleccionadas, suprimidas y caducadas. El algoritmo es greedy y local a un único MotivationRunResult; no es un solucionador global óptimo. P6 no integra Host, ACP, herramientas, memoria ni ejecución. Véase [EFES P6 — Motivational Proposal Arbitration](EFES-ARBITRATION.md), [matriz v1.12](INTEGRATION-MATRIX-v1.12.md) y [verificación v1.12](VERIFICATION-v1.12.md).

## EFES P5 — Motivational Tendencies (HEA 1.11.0)

P5 añade reglas tipadas y versionadas que evalúan condiciones numéricas sobre AppraisalProfile vinculado a un EmotionEpisode activo. Las coincidencias producen MotivationalTendency con prioridad, urgencia, procedencia y TTL; varias propuestas pueden coexistir y se ordenan de forma determinista. UNKNOWN no coincide, e INFERRED se propaga. Estas propuestas no contienen comandos, funciones de ejecución ni destinos de herramienta. No hay reglas predeterminadas, arbitraje, planificación, conexión ACP ni persistencia. Véase [EFES P5 — Motivational Tendencies](EFES-MOTIVATION.md), [matriz v1.11](INTEGRATION-MATRIX-v1.11.md) y [verificación v1.11](VERIFICATION-v1.11.md).

## EFES P4 — Core Affect & Mood Dynamics (HEA 1.10.0)

P4 introduce CoreAffectState con valencia [-1,1] y activación [0,1], manteniendo dominance únicamente en AffectVector del motor legado. CoreAffectProjector convierte AppraisalProfile a esos dos ejes mediante una configuración explícita y versionada de pesos; normaliza según las escalas de cada entrada, propaga UNKNOWN y conserva INFERRED cuando alguna fuente lo sea. No existen pesos psicológicos por defecto ni confidence de salida sin calibrar. MoodDynamics mantiene un estado de fondo separado usando baseline y constantes temporales independientes por eje. Las actualizaciones y la relajación al baseline son invocaciones explícitas; no hay hilos, timers ni estado de ánimo autónomo en segundo plano. Véase [Core Affect & Mood Dynamics](EFES-CORE-AFFECT-MOOD.md), [matriz de integración v1.10](INTEGRATION-MATRIX-v1.10.md) y [verificación v1.10](VERIFICATION-v1.10.md).

## Ampliación conceptual — EFES v0.1

La especificación conceptual del subsistema se encuentra en [spec/EFES/EFES-v0.1.md](../spec/EFES/EFES-v0.1.md). Define los constructos afectivos, la separación entre emoción, sentimiento, estado de ánimo y sentimiento-disposición, así como la arquitectura modular prevista en Python 3.

Esta especificación no cambia el alcance del motor implementado en HEA 1.5.0. El motor actual sigue siendo el prototipo de afecto dimensional descrito en este documento; los módulos adicionales son trabajo de investigación y desarrollo futuro.

## EFES P0 — Contratos (HEA 1.6.0)

HEA 1.6.0 incorpora contratos tipados para eventos, dimensiones de appraisal, perfiles y moduladores. Los contratos viven en `src/hea/efes/core/contracts.py`, usan únicamente la biblioteca estándar y se exportan desde `hea.efes`. UNKNOWN se conserva como un estado explícito, distinto de cero o neutralidad. Los moduladores declaran sus claves de entrada y dimensiones objetivo; las salidas se validan por alcance, trazabilidad y encadenamiento.

P0 no implementa todavía el motor de appraisal ni conecta estos contratos al runtime. El motor afectivo anterior y `efes-affect-v1` permanecen intactos. Véase [EFES P0 — Contratos](EFES-CONTRACTS.md), [integración v1.6](INTEGRATION-MATRIX-v1.6.md) y [verificación v1.6](VERIFICATION-v1.6.md).

## EFES P1 — Appraisal Engine (HEA 1.7.0)

P1 implementa AppraisalEngine, un motor de orquestación para eventos AffectiveEvent y evaluadores registrados por dimensión. El esquema predeterminado contiene diez dimensiones numéricas, categóricas y estructuradas. La integración de referencia lee únicamente campos estructurados en eventos appraisal.observation; no analiza conversaciones ni interpreta texto libre. Los datos faltantes o inválidos se conservan como UNKNOWN y producen diagnósticos sin contenido del payload. Cada ejecución registra schema_id y schema_version. Véase [EFES P1 — Appraisal Engine](EFES-APPRAISAL.md), [matriz de integración v1.7](INTEGRATION-MATRIX-v1.7.md) y [verificación v1.7](VERIFICATION-v1.7.md).

P1 no está conectado aún al Host/runtime, LLM, memoria, GS, avatar o ACP. No se modificó el algoritmo heredado efes-affect-v1.

## EFES P2 — Emotion Episode Core (HEA 1.8.0)

P2 añade EmotionEpisode, EpisodeComponent y EpisodeTransition. Un episodio se crea a partir de AppraisalRunResult y conserva event_id, perfil de origen, versión de esquema, componentes, procedencia y estado. Sus transiciones ACTIVE -> RESOLVED / SUPERSEDED generan historial inmutable y exigen timestamps monotónicos. I3 añade la coordinación concurrente e idempotente en EpisodeManager sin cambiar el contrato P2. Véase [EFES P2 — Emotion Episode Core](EFES-EPISODES.md) e [I3 — EpisodeManager](EFES-EPISODE-MANAGER.md).

## EFES P3 — Emotion Graph (HEA 1.9.0)

P3 añade EmotionGraph, EmotionGraphEdge y GraphEndpoint. El grafo puede contener hasta 128 episodios (64 activos) y 512 aristas. Admite relaciones estructurales tipadas a nivel de episodio o componente, con validación de referencias, procedencia, valores y estados de evidencia. Las actualizaciones devuelven nuevas revisiones inmutables. No hay aprendizaje automático de topología, inferencia desde conversaciones, almacenamiento persistente ni modelo causal implementado. Véase [EFES P3 — Emotion Graph](EFES-GRAPH.md), [matriz de integración v1.9](INTEGRATION-MATRIX-v1.9.md) y [verificación v1.9](VERIFICATION-v1.9.md).

## Investigación y modelo conceptual (2026-12-27)

La revisión comparativa de teorías y la propuesta de fundamentos del primer modelo se documentan en:
- [Revisión comparativa de teorías (EFES v0.1)](../spec/EFES/COMPARATIVE-REVIEW-v0.1.md).
- [Fundamento del primer modelo computacional](../spec/EFES/MODEL-FOUNDATION-v0.1.md).
- [Decisiones propuestas pendientes de aprobación](../spec/EFES/PROPOSED-DECISIONS.md).

Recomendación provisional: modelo componencial basado en appraisal, dinámica de red y estado dimensional auxiliar. Esta recomendación no está implementada. El motor 1.5.0 no se modificó.


## EFES — Preparación para los emuladores (P14–P19)

P14–P19 completan la fase de diseño previo a la implementación de los emuladores nuevos:

- [P14 — Conceptual Finalization](../spec/EFES/P14-CONCEPTUAL-FINALIZATION.md): vocabulario, arquitectura híbrida y decisiones EFES-ADR-013 a EFES-ADR-022.
- [P15 — Functional Module Contracts](../spec/EFES/P15-FUNCTIONAL-CONTRACTS.md): contratos transversales, límites de confianza, APIs y flujo del Host.
- [P16 — Emotion Modeling Design](../spec/EFES/P16-EMOTION-MODELING.md): perfiles descriptivos, coincidencias múltiples, UNKNOWN y gestión futura de episodios.
- [P17 — Sentiment Disposition & Affective Representation](../spec/EFES/P17-DISPOSITION-REPRESENTATION.md): disposiciones dirigidas a objetos no personales y vista afectiva integrada de solo lectura.
- [P18 — Regulation, Needs & Integration](../spec/EFES/P18-REGULATION-INTEGRATION.md): propuestas regulatorias, necesidades operativas, moduladores y prevención de ciclos.
- [P19 — Implementation Readiness](../spec/EFES/P19-IMPLEMENTATION-READINESS.md): estructura objetivo, orden incremental de construcción y matriz de pruebas.

P14–P19 fueron hitos documentales y no reescribieron P0–P13. Después se implementaron I1 (contratos, HEA 1.20.0), I2 (EmotionProfileEngine, HEA 1.21.0), I3 (EpisodeManager, HEA 1.22.0) e I4 (SentimentDisposition, HEA 1.23.0). El siguiente incremento es I5: AffectiveRepresentation.

La representación integrada se denomina AffectiveRepresentation, no FeelingRepresentation. SentimentDisposition solo admite objetivos no personales registrados explícitamente en v1. Regulation y Motivation solo emiten propuestas internas; la autoridad permanece en Host.


## EFES I1 — Profile Contracts (HEA 1.20.0)

I1 añade los contratos inmutables ProfileDefinition / EmotionProfile, ProfileCondition, EvidencePolicy, ConditionEvaluation y ProfileMatch en src/hea/efes/core/profiles.py. Las condiciones son declarativas y tipadas; los operadores numéricos exigen NumericScale, los valores JSON están acotados y la deserialización rechaza campos desconocidos y versiones no soportadas. El resultado distingue MATCH, NO_MATCH e INDETERMINATE, conserva UNKNOWN y requiere procedencia verificable.

La API pública exporta ProfileConditionOperator para no sobrescribir el ConditionOperator existente de P5. I1 es la capa de contratos; I2 implementa el motor de coincidencia en un módulo separado. Véase [referencia de contratos I1](EFES-PROFILES.md), [referencia del motor I2](EFES-PROFILE-ENGINE.md) y [verificación v1.21](VERIFICATION-v1.21.md).


## EFES I2 — Deterministic Emotion Profile Engine (HEA 1.21.0)

I2 añade EmotionProfileEngine en src/hea/efes/core/profile_engine.py. Recibe un AppraisalProfile y el event_type explícito (P0 AppraisalProfile v1 no almacena ese campo), evalúa de manera independiente cada perfil habilitado y aplicable, y devuelve ProfileMatch con resultados MATCH, NO_MATCH o INDETERMINATE. Los perfiles simultáneos se conservan sin elegir un ganador. UNKNOWN, evidencia no permitida y procedencia insuficiente producen indeterminación; las incompatibilidades de escala se rechazan explícitamente. Las condiciones opcionales se registran pero no deciden el resultado.

El motor no consume texto de conversación, no crea episodios, no ejecuta component_template, no se integra con Host/LLM/memoria/persistencia y no asigna confidence calibrada. I3 coordina sus resultados mediante EpisodeManager. Véase [referencia del motor I2](EFES-PROFILE-ENGINE.md), [matriz v1.21](INTEGRATION-MATRIX-v1.21.md) y [verificación v1.21](VERIFICATION-v1.21.md).


## EFES I3 — Bounded Episode Manager (HEA 1.22.0)

I3 incorpora EpisodeManager en src/hea/efes/core/episode_manager.py. Coordina AppraisalRunResult con ProfileMatch de I2 y las instantáneas inmutables de P2. MATCH abre episodios, NO_MATCH más reciente resuelve el activo, un MATCH nuevo supersede la revisión previa y crea otra, e INDETERMINATE no cierra episodios. La identidad event/profile/version/appraisal evita duplicados; las revisiones tardías se rechazan.

El gestor admite perfiles paralelos, conserva historial en memoria con límites P3 (128 episodios, 64 activos) y 1.024 resultados idempotentes. Los lotes son atómicos y están protegidos por lock. I3 no persiste, no programa expiraciones, no actualiza automáticamente EmotionGraph, no conecta Host/LLM/memoria ni ejecuta acciones. Véase [referencia I3](EFES-EPISODE-MANAGER.md), [matriz v1.22](INTEGRATION-MATRIX-v1.22.md) y [verificación v1.22](VERIFICATION-v1.22.md).


## EFES I4 — SentimentDisposition (HEA 1.23.0)

I4 añade SentimentDisposition como disposición evaluativa computacional dirigida exclusivamente a objetos no personales declarados. NonPersonalTargetRegistry exige el registro explícito del target; conceptos, proyectos, tareas, componentes, artefactos y recursos técnicos son los tipos permitidos. Namespaces personales, de cuentas y relaciones se rechazan.

SentimentEngine evalúa evidencia estructurada con política versionada: ventana temporal, estados de evidencia admitidos, cantidad mínima/máxima, caducidad y tratamiento de contradicciones. Distingue UNRESOLVED de AMBIVALENT; valence e importance son campos opcionales controlados por política y confidence no se inventa ni calibra. SentimentStore conserva revisiones inmutables, comprueba actualizaciones stale, y expone retractación, caducidad y exportación explícitas.

P10 admite el estado SENTIMENT_DISPOSITIONS mediante una nueva entrada allowlist; la persistencia sigue desactivada por defecto y reutiliza EncryptedMemoryStore. I4 no analiza conversaciones, no modela personas ni apego, no se integra con Host/LLM y no ejecuta acciones. Véase [referencia I4](EFES-SENTIMENT-DISPOSITION.md), [matriz v1.23](INTEGRATION-MATRIX-v1.23.md) y [verificación v1.23](VERIFICATION-v1.23.md). La siguiente etapa es I5 — AffectiveRepresentation.


## Modern EFES modules
The I1–I5 incremental modules are documented separately:
- [I4 SentimentDisposition](EFES-SENTIMENT-DISPOSITION.md)
- [I5 AffectiveRepresentation](EFES-AFFECTIVE-REPRESENTATION.md)

- [I6 Regulation Engine](EFES-REGULATION.md)

- [I7 OperationalNeed](EFES-OPERATIONAL-NEEDS.md)

- [I8 Host Integration](EFES-I8-HOST-INTEGRATION.md)


## EFES I9–I10 — Context Modulators and Sentiment Trace (HEA 1.29.0)

I9 implements the P0/P15/P18 modulator contract through `ModulatorSignal`,
`ContextAdjustment`, `NumericContextModulator` and `ModulatorPipeline`.
Context is structured, versioned and supplied explicitly by the caller.
UNKNOWN abstains, INFERRED propagates, provenance is extended, and an
out-of-scale adjustment is rejected rather than clamped. No modulator is
enabled automatically. See [EFES Context Modulators](EFES-MODULATORS.md).

I10 adds `SentimentEngine.evaluate_with_trace()`, returning the unchanged
`DispositionUpdate` together with a metadata-only `SentimentEvaluationTrace`.
It reports included evidence contributions and excluded evidence IDs without
copying source text or changing SentimentDisposition decisions. See
[Sentiment Evaluation Trace](EFES-SENTIMENT-TRACE.md).


## EFES I11 — Emotion Episode Component Enrichment (HEA 1.31.0)

I11 extiende EpisodeManager con una ruta opcional para componer episodios a partir de fuentes tipadas ya validadas. Cuando el llamador proporciona el catálogo exacto de ProfileDefinition y event_type, el gestor incorpora component_template como un componente CONTEXT declarativo. El template se almacena como JSON; no se interpreta ni ejecuta.

También pueden adjuntarse CoreAffectState (valencia y activación como componentes separados), MoodState (contexto dimensional de fondo, explícitamente técnico) y MotivationalTendency (propuestas internas no ejecutables). Cada entrada se valida frente a la identidad exacta del evento/episodio y su cronología. UNKNOWN e INFERRED se conservan.

El hash de idempotencia incluye el contexto adjunto: reintentar el mismo resultado con un template, estado afectivo, revisión de ánimo o conjunto de tendencias diferente produce un conflicto en lugar de reutilizar un episodio incompatible. La llamada original de dos argumentos permanece compatible. No se añade persistencia, acciones, captura LM ni inferencia emocional de personas.

Véanse [I11 — Episode Component Enrichment](EFES-EPISODE-ENRICHMENT.md), [matriz de integración 1.31](INTEGRATION-MATRIX-v1.31.md) y [verificación 1.31](VERIFICATION-v1.31.md).


## EFES I12 — Esquema extendido de appraisal (HEA 1.31.0)

I12 añade extended_appraisal_schema(), separado de efes.appraisal.default v1. El esquema opcional extended v1 conserva las diez dimensiones existentes y añade seis campos declarativos: pleasantness_estimate, urgency, outcome_importance, goal_value, social_norm_relevance y responsibility_attribution. Las seis extensiones son opcionales; si no hay observación, se conservan como UNKNOWN.

Los rangos numéricos son contratos de software, no escalas humanas calibradas. pleasantness_estimate describe la valoración declarada de consecuencias esperadas, no un sentimiento; urgency es urgencia operativa y no arousal fisiológico. El motor solo consume campos estructurados de productores autorizados. Véase [I12 — Extended Appraisal Schema](EFES-APPRAISAL-EXTENDED.md).


## EFES I13 — LM Workspace Perception Bridge (HEA 1.32.0)

I13 conecta la salida en memoria de LM y VisionService con el flujo de eventos de EFES. Un llamador invoca explícitamente await bridge.capture_and_evaluate(area_id). El resultado del VLM debe ser JSON estricto con una de seis categorías permitidas de indicadores de interfaz; no se acepta texto libre, OCR, identidad, expresiones de personas ni estados mentales.

Cada indicador aceptado produce un AffectiveEvent con evidencia INFERRED y procedencia ligada al frame. WorkspaceSignalRule permite configurar explícitamente el tipo de evento y valores de appraisal desde las reglas del proyecto; los campos que no se configuran permanecen UNKNOWN. De forma optativa, los eventos pasan por EmotionProfileEngine y EpisodeManager, siempre con un catálogo explícito de perfiles.

La imagen y la prosa del VLM no se incluyen en los resultados públicos ni se guardan en memoria. No se habilita captura automática, acción del Host ni evaluación de sentimientos humanos. Véase [Workspace Perception Bridge](WORKSPACE-EFES-BRIDGE.md).
