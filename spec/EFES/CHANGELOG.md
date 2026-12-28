# EFES — Historial de especificación

## HEA 1.27.0 — HEA I8 Host Integration
- Integrado I5–I7 con el ciclo de vida real del Host mediante el módulo opcional `efes.integration`.
- Añadidos eventos internos de metadatos para representación, resultados de regulación y necesidades operativas.
- Ampliado P10 con tres tipos de estado allowlisted y restauración cifrada para AffectiveRepresentation, RegulationRunResult y OperationalNeedRunResult.
- Añadidos métodos explícitos de Host y HEARuntime. La integración/persistencia no se habilita por defecto.
- Añadidas 31 pruebas de integración Host/Runtime. Las propuestas y señales no se aplican ni ejecutan automáticamente.


## HEA 1.26.0 — HEA I7 OperationalNeed
- Implementados contratos tipados de métricas operativas, proveedores registrados, snapshots, políticas y OperationalNeed.
- Añadidos métricas de recursos/tareas, unidades y rangos fijos, frescura, procedencia, TTL y límites.
- UNKNOWN puede emitirse como señal explícita sin valor inventado; INFERRED conserva su estado y requiere permiso de política.
- Añadidas 49 pruebas sintéticas. No hay colector de telemetría, reservas, scheduler, persistencia ni acciones automáticas.


## HEA 1.25.0 — EFES I6
- Implementados contratos y RegulationEngine de propuestas únicamente.
- Añadidas operaciones BOUND, DECAY_TO_BASELINE, ABSTAIN, REQUEST_REASSESSMENT y HOLD con esquemas de parámetros cerrados.
- Añadidas validaciones de revisión objetivo, TTL, evidencia UNKNOWN/INFERRED, datos stale/future y presupuesto de reevaluación.
- Añadidas 42 pruebas sintéticas de I6. La aplicación de propuestas permanece bajo autoridad exclusiva del Host y del módulo propietario.


## HEA 1.24.0 — EFES I5
- Implementada AffectiveRepresentation como instantánea integrada, derivada y de solo lectura sobre referencias P1–P6/I4 explícitas.
- Añadidos estados de disponibilidad, evidencia UNKNOWN/INFERRED, diagnóstico stale, compatibilidad estricta de esquemas y snapshots inmutables con ID determinista.
- Añadidas 25 pruebas de aceptación para fuentes completas/ausentes, integridad, expiración, límites, serialización y ausencia de copia de payloads.
- Sin persistencia, integración Host/LLM ni mutación de fuentes; I6 continúa con RegulationEngine.


## HEA 1.23.0 — EFES I4
- Implementados NonPersonalTargetRegistry, SentimentEvidence, SentimentEvaluationPolicy, SentimentDisposition, SentimentEngine y SentimentStore.
- Añadidos estados POSITIVE/NEGATIVE/AMBIVALENT/UNRESOLVED, ventanas de evidencia, revisiones inmutables, caducidad y retractación explícitas.
- Añadido SENTIMENT_DISPOSITIONS a P10 como tipo independiente opt-in, sin activar persistencia en instalaciones existentes.
- Añadidas pruebas de contratos, motor, historial y P10 cifrado.

## HEA 1.22.0 — EFES I3
- Implementado EpisodeManager como gestor bounded, in-memory y thread-safe sobre las instantáneas P2 e I2 ProfileMatch.
- Añadidos índices de idempotencia, historial, revisión por reappraisal, supersession, resolución y protección frente a actualizaciones tardías.
- Añadida verificación de lotes atómicos, límites de capacidad, coexistencia y duplicados concurrentes.
- No se añadió persistencia ni actualización automática de EmotionGraph.

## HEA 1.21.0 — EFES I2
- Implementado EmotionProfileEngine para evaluar ProfileDefinition contra AppraisalProfile estructurado.
- Se respetan valid_event_types, perfiles habilitados, evidencia UNKNOWN/INFERRED, EvidencePolicy, procedencia, escalas y resultados múltiples sin ganador forzado.
- I2 no crea episodios ni integra Host/LLM/memoria/persistencia. I3 queda como siguiente incremento.

## 0.1.16 — 2026-12-27 — I1 Profile Contracts
- Implementados ProfileDefinition / EmotionProfile, ProfileCondition, EvidencePolicy, ConditionEvaluation y ProfileMatch como contratos inmutables y versionados.
- Añadidos operadores declarativos tipados, serialización estricta, límites JSON, validación de catálogos y propagación de UNKNOWN.
- Se conservan los contratos P0–P13; el enum de P5 ConditionOperator mantiene su exportación y el enum nuevo se expone como ProfileConditionOperator.
- Añadidas 68 pruebas sintéticas del incremento I1 y documentación de API/verificación.
- HEA pasa a 1.20.0. I1 no incluye EmotionProfileEngine, EpisodeManager, persistencia ni integración con Host.


## 0.1.15 — 2026-12-27 — P14–P19 Preparation Design
- P14 cerró vocabulario, límites conceptuales, arquitectura híbrida y decisiones EFES-ADR-013 a EFES-ADR-022.
- P15 definió contratos transversales, entradas/salidas, responsabilidades, flujo Host, errores y compatibilidad para los emuladores.
- P16 especificó EmotionProfile, ProfileMatch, coincidencias simultáneas, UNKNOWN, idempotencia, gestión de episodios y reevaluación.
- P17 especificó SentimentDisposition dirigida a objetos no personales en v1 y AffectiveRepresentation como vista derivada de solo lectura.
- P18 especificó RegulationProposal, OperationalNeed, moduladores, prevención de ciclos, expresión opcional y degradación segura.
- P19 cerró el orden de implementación, la matriz de pruebas, criterios de calidad, versionado y límites de alcance.
- Las propuestas P-ADR-011–019 se promovieron a decisiones aceptadas y OPEN-QUESTIONS.md se actualizó.
- Hito exclusivamente documental: no se cambió el código fuente, no se añadieron dependencias y HEA permanece en 1.19.0.
- P14–P19 habilitan el inicio de la implementación modular posterior; no declaran validación psicológica ni certificación de producción.

## 0.1.14 — 2026-12-27
- Se completó P13: frontera de autorización/ejecución propiedad del Host.
- Se añadieron ExecutionRequest inmutable con payload JSON acotado, handlers de confianza pre-registrados, aprobación explícita desde la aplicación, capacidades exactas, credenciales de un solo uso, expiración, revocación y auditoría obligatoria.
- La ejecución nunca se deriva automáticamente de una tendencia motivacional o del estado ACKNOWLEDGED; el Host despacha únicamente código de aplicación previamente registrado. Los despachos se serializan por Host y el apagado espera a los handlers en curso.
- No se añade shell/eval, carga dinámica de handlers, autenticación de cuentas, MFA, UI de confirmación ni aislamiento de procesos.
- Se añadieron 26 regresiones P13.

## 0.1.13 — 2026-12-27
- Se completó P12 como revisión de investigación y definición del protocolo científico.
- Se documentó evidencia de appraisal, proceso componencial, afecto dimensional y redes superpuestas.
- Se registraron GoEmotions, EmoBank, MELD e IEMOCAP y sus restricciones.
- Se definieron niveles A/B/C para separar verificación del software, comportamiento computacional y validación empírica humana.
- No se descargaron datasets ni se realizó investigación con participantes; no hay validación psicológica empírica del modelo HEA.

## 0.1.12 — 2026-12-27
- Se completó P11 Concurrency and Stress Verification en HEA 1.17.0.
- Se protegieron las operaciones compuestas de ProposalInbox, el ciclo de vida y mutaciones del adaptador Host, la tabla de credenciales y el motor afectivo legado.
- Se añadieron regresiones multihilo/asíncronas para deduplicación, capacidad, transición única de revisión, snapshots consistentes y persistencia cifrada concurrente.
- Se incorporó scripts/stress_efes.py para repetir escenarios de estrés locales y generar informes JSON atómicos.
- No se añadió coordinación distribuida, fusión multi-Host, aislamiento de procesos ni ejecución de acciones.

## 0.1.11 — 2026-12-27
- Se completó P10 Persistence and Lifecycle Management en HEA 1.16.0.
- Se añadió persistencia cifrada opt-in para cinco familias EFES, reutilizando el almacén AES-256-GCM/Argon2id existente.
- Se añadieron sobres versionados, allowlist, retención acotada, expiración, borrado y migración explícita del estado afectivo legado.
- La bandeja de propuestas se restaura y escribe desde el ciclo de vida del Host sin persistir credenciales de revisión.
- Las escrituras usan IDs opacos derivados con HMAC y upsert transaccional; se conserva el ID de registros P10 preliminares.
- Las pruebas sintéticas no constituyen validación psicológica empírica ni certificación de seguridad.

## 0.1.10 — 2026-12-27
- Se completó P9 Synthetic Evaluation en HEA 1.15.0.
- Se añadieron nueve escenarios sintéticos reproducibles y un runner que produce un informe JSON versionado.
- Se documentó la distinción entre regresión de software y validación psicológica empírica.
- No se añaden datos humanos, auto-calibración ni afirmaciones de experiencia subjetiva.

## 0.1.9 — 2026-12-27
- Se completó P8 Host Integration en HEA 1.14.0.
- La bandeja P7 se registra como módulo opcional del Host y se expone por HEARuntime.
- Se añadieron credenciales de portador de corta duración, capacidades de alcance exacto, revocación y reloj de Host.
- El token acredita posesión; la aplicación anfitriona sigue siendo responsable de autenticar usuarios y proteger su entrega.
- No se añadió persistencia de la bandeja, proveedor de identidad externo, ACP ni ejecución de acciones.

## 0.1.8 — 2026-12-27
- Se implementó P7 Proposal Review Inbox en HEA 1.13.0.
- Se añadió lista blanca de políticas de arbitraje, deduplicación, límites RAM y expiración explícita.
- Los estados ACKNOWLEDGED/DISMISSED/DEFERRED registran inspección, no autorización de acciones.
- La integración con Host quedó para P8.

## 0.1.7 — 2026-12-27
- Se implementó P6 Motivational Proposal Arbitration en HEA 1.12.0.
- Se añadieron reglas explícitas de conflicto, preferencias de tipo y desempates deterministas.
- El resultado separa propuestas seleccionadas, suprimidas y caducadas.
- Se mantuvo la arbitraje como operación de datos sin integración con Host, ACP o ejecución.

## 0.1.6 — 2026-12-27
- Se implementó P5 Motivational Tendencies en HEA 1.11.0.
- Se añadieron condiciones numéricas versionadas, reglas tipadas, prioridad, urgencia y TTL.
- Las propuestas mantienen trazabilidad de episodio/perfil y propagan estado INFERRED.
- No se añadió ejecución, arbitraje, planificación, conexión ACP ni persistencia.

## 0.1.5 — 2026-12-27
- Se implementó P4 Core Affect & Mood Dynamics en HEA 1.10.0.
- Se fijó Core Affect como dos ejes (valencia y activación) en un algoritmo nuevo y separado del vector legado.
- Se añadió CoreAffectProjector con coeficientes explícitos, versionados y sin pesos psicológicos por defecto.
- Se añadió MoodDynamics como filtro temporal caller-driven con baseline y constantes configurables.
- Se documentó que los parámetros son convenciones de ingeniería y requieren calibración independiente.

## 0.1.4 — 2026-12-27
- Se implementó P3 Emotion Graph en HEA 1.9.0.
- Se documentaron relaciones simétricas y dirigidas entre episodios/componentes.
- Se añadieron límites de tamaño, referencias tipadas y validación de solapamiento/conflicto.
- Se mantuvo fuera de alcance la inferencia automática y las afirmaciones causales.

## 0.1.3 — 2026-12-27
- Se implementó P2 Emotion Episode Core en HEA 1.8.0.
- Se definieron componentes de episodio tipados, referencias al perfil de appraisal y serialización versionada.
- Se definieron las transiciones ACTIVE -> RESOLVED y ACTIVE -> SUPERSEDED con historial inmutable.
- Se mantuvo fuera de alcance la gestión concurrente de episodios y el grafo de componentes.

## 0.1.2 — 2026-12-27
- Se implementó y documentó P1 Appraisal Engine en HEA 1.7.0.
- Se actualizó la secuencia de prototipado para situar Appraisal Engine tras los contratos P0.
- Se documentó el esquema inicial de diez dimensiones, evaluadores y diagnósticos.
- No se añadieron coeficientes psicológicos ni etiquetas emocionales automáticas.

## 0.1.1 — 2026-12-27
- Comparación de las familias principales de teorías de emoción.
- Recomendación de arquitectura componencial, appraisal-driven, dinámica de red y afecto dimensional auxiliar.
- Especificación propuesta del pipeline, eventos, appraisal, moduladores, episodios, disposiciones, estado de ánimo y tendencias motivacionales.
- Registro de propuestas pendientes de aprobación.
- Sin cambios al software ni al algoritmo de HEA 1.5.0.

## 0.1.0 — 2026-12-27
- Primera especificación conceptual del subsistema EFES.
- Definición operativa provisional de afecto, afecto nuclear, emoción, sentimiento/feeling, estado de ánimo, sentimiento-disposición, motivación, necesidad y regulación.
- Separación explícita entre representación computacional y experiencia subjetiva.
- Arquitectura modular propuesta para Python 3 bajo src/hea/efes/.
- Documentación del alcance real y las limitaciones del motor afectivo incluido en HEA 1.5.0.
- No se modificó código fuente ni la versión del paquete HEA.
