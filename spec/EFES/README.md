# EFES — Especificación

Esta carpeta contiene la especificación conceptual, la investigación y las decisiones de diseño del Emotion and Feeling Emulator System de HEA.

## Documentos vigentes

- **P14-CONCEPTUAL-FINALIZATION.md:** vocabulario, arquitectura híbrida y decisiones conceptuales cerradas.
- **P15-FUNCTIONAL-CONTRACTS.md:** contratos funcionales y límites entre módulos.
- **P16-EMOTION-MODELING.md:** perfiles emocionales, coincidencias, episodios y reevaluación.
- **P17-DISPOSITION-REPRESENTATION.md:** SentimentDisposition y AffectiveRepresentation.
- **P18-REGULATION-INTEGRATION.md:** regulación, necesidades operativas, moduladores e integración.
- **P19-IMPLEMENTATION-READINESS.md:** orden de implementación y matriz de pruebas.
- **DECISIONS.md:** decisiones aceptadas vigentes.
- **OPEN-QUESTIONS.md:** asuntos que aún requieren medición, benchmark o decisión de despliegue.
- **PROPOSED-DECISIONS.md:** historial de propuestas P-ADR-011–019, ya promovidas a decisiones.
- **RESEARCH-BASELINE.md:** base bibliográfica y fuentes revisadas.
- **RESEARCH-REVIEW-P12.md:** revisión científica de P12 y protocolo por niveles.
- **DATASET-REGISTER-P12.md:** GoEmotions, EmoBank, MELD e IEMOCAP y sus límites de uso/licencia.
- **EFES-v0.1.md / MODEL-FOUNDATION-v0.1.md:** fundamentos conceptuales e históricos previos; leer junto con P14–P19.
- **CHANGELOG.md:** historial de la especificación.

## Implementación existente — HEA 1.20.0

- **P0–P1:** contratos, evidencia, Appraisal Engine y UNKNOWN.
- **P2–P3:** EmotionEpisode y EmotionGraph.
- **P4:** Core Affect y Mood Dynamics.
- **P5–P6:** tendencias motivacionales y arbitraje.
- **P7–P8:** Proposal Review Inbox e integración controlada con Host.
- **P9:** evaluación sintética.
- **P10:** persistencia cifrada allowlisted.
- **P11:** concurrencia y stress verification.
- **P12:** revisión científica y protocolo A/B/C; no se ejecutó benchmark público ni estudio humano.
- **P13:** frontera de autorización/ejecución propiedad del Host, solo con handlers confiables registrados.
- **I1:** contratos ProfileDefinition / EmotionProfile, condiciones declarativas, EvidencePolicy, ProfileMatch, validadores y catálogo acotado.

## Estado de P14–P19

| Fase | Resultado | Naturaleza |
|---|---|---|
| P14 | Cerrada | Decisiones conceptuales |
| P15 | Cerrada | Contratos funcionales |
| P16 | Cerrada | Diseño del modelado emocional |
| P17 | Cerrada | Disposiciones y representación integrada |
| P18 | Cerrada | Regulación e integración |
| P19 | Cerrada | Preparación para implementación |

P14–P19 fueron hitos documentales y no modificaron el paquete ni la versión HEA 1.19.0. La implementación posterior avanzó con I1 (HEA 1.20.0), I2 (HEA 1.21.0), I3 (HEA 1.22.0), I4 (HEA 1.23.0), I5 (HEA 1.24.0), I6 (HEA 1.25.0), I7 (HEA 1.26.0) e I8 (HEA 1.27.0).

## Siguiente fase de implementación

P19 recomienda implementar por incrementos pequeños:

1. Contratos y validadores EmotionProfile — I1 implementado en HEA 1.20.0.
2. EmotionProfileEngine — I2 implementado en HEA 1.21.0; véase ../../docs/EFES-PROFILE-ENGINE.md.
3. EpisodeManager — I3 implementado en HEA 1.22.0; véase ../../docs/EFES-EPISODE-MANAGER.md.
4. SentimentDisposition — I4 implementado en HEA 1.23.0; véase ../../docs/EFES-SENTIMENT-DISPOSITION.md.
5. AffectiveRepresentation — I5 implementado en HEA 1.24.0; véase ../../docs/EFES-AFFECTIVE-REPRESENTATION.md.
6. Regulation Engine — I6 implementado en HEA 1.25.0; véase ../../docs/EFES-REGULATION.md.
7. OperationalNeed — I7 implementado en HEA 1.26.0; véase ../../docs/EFES-OPERATIONAL-NEEDS.md.
8. Host Integration — I8 implementado en HEA 1.27.0; véase ../../docs/EFES-I8-HOST-INTEGRATION.md.

Los incrementos I1–I8 están implementados, probados y documentados. El siguiente trabajo puede abordar integración de modelo/entrenamiento en una fase separada; el LLM no sustituye estos motores ni constituye su fuente de verdad afectiva.

## Límites permanentes

EFES representa variables y procesos computacionales. No afirma experiencia subjetiva, conciencia ni sentimientos reales; no diagnostica ni infiere estados privados de personas; no convierte telemetría en fisiología; no concede permisos ni ejecuta acciones. El Host conserva autoridad sobre ciclo de vida, memoria, seguridad y presupuestos.

- **P14-P19-VERIFICATION.md:** informe de cierre y verificación de la preparación para implementación.
- **docs/EFES-PROFILES.md:** API de contratos I1; matriz y verificación de release en docs/INTEGRATION-MATRIX-v1.20.md y docs/VERIFICATION-v1.20.md.


## Implementación posterior — I11 (HEA 1.31.0)

I11 amplía EpisodeManager sin alterar las decisiones P14 ni los contratos de los incrementos previos. Materializa de forma optativa el component_template de la versión exacta de ProfileDefinition y permite adjuntar CoreAffectState, MoodState y MotivationalTendency ya validados. La composición es inmutable, acotada y transaccional; los fingerprints de idempotencia incluyen las fuentes añadidas.

La materialización conserva UNKNOWN/INFERRED, valida cronología y referencias, y almacena los templates únicamente como datos declarativos. Las tendencias siguen siendo propuestas no ejecutables. No se integra todavía LM/VisionService ni se realiza inferencia sobre el estado emocional de personas. Consulte ../../docs/EFES-EPISODE-ENRICHMENT.md, ../../docs/INTEGRATION-MATRIX-v1.31.md y ../../docs/VERIFICATION-v1.31.md.


## I12 — Esquema extendido de appraisal (HEA 1.31.0)

I12 añade un schema opt-in separado, efes.appraisal.extended v1, sin cambiar efes.appraisal.default v1. Las seis dimensiones nuevas son opcionales y solo admiten observaciones estructuradas suministradas por el productor. La ausencia o invalidez conserva UNKNOWN. No son métricas fisiológicas ni escalas psicológicas humanas calibradas. Consulte ../../docs/EFES-APPRAISAL-EXTENDED.md.


## I13 — LM Workspace Perception Bridge (HEA 1.32.0)

I13 define una conexión optativa y explícita LM → VisionService → EFES. El adaptador consume exactamente un frame de un área asignada por invocación, valida una estructura JSON cerrada de indicadores no personales y emite eventos tipados con estado INFERRED y trazabilidad de frame. Las reglas de appraisal son configuradas por el llamador; la ausencia de datos conserva UNKNOWN. No se infieren sentimientos de personas ni se activa observación en segundo plano. Consulte ../../docs/WORKSPACE-EFES-BRIDGE.md.
