# EFES P17 — Sentiment Disposition & Affective Representation

**Fecha:** 2026-12-27
**Estado:** CERRADA — modelos de datos y límites definidos
**Base:** P14–P16 / HEA 1.19.0

## 1. Objetivo

Definir dos estructuras aún no implementadas: una disposición evaluativa dirigida a un objeto y una vista integrada de los estados afectivos computacionales.

## 2. SentimentDisposition

En P17, sentiment significa una disposición evaluativa relativamente persistente hacia un objeto. La literatura utiliza el término con matices; esta es una definición operativa de HEA y no una equivalencia completa con el constructo humano.

### 2.1 Alcance permitido

En la primera versión, los objetivos deben ser referencias opacas a objetos no personales del entorno de HEA, por ejemplo:

- un concepto o tema;
- un proyecto o componente de software;
- una tarea o meta declarada;
- un artefacto o recurso técnico.

No se admiten perfiles de personas, relaciones afectivas con usuarios, inferencias de apego ni atributos privados de terceros. No se deriva una disposición hacia un objeto simplemente porque aparezca mencionado en texto.

### 2.2 Campos del contrato

- disposition_id, target_ref, target_kind.
- stance: POSITIVE, NEGATIVE, AMBIVALENT o UNRESOLVED.
- valence opcional en [-1,1], solo si la política que la produce está declarada.
- importance opcional en [0,1], como prioridad de software y no intensidad humana.
- evidence_status, confidence opcional y provenance.
- supporting_event_refs: IDs opacos, sin copiar el texto de origen.
- created_at, updated_at, valid_until.
- revision, algorithm_version, schema_version.
- status: ACTIVE, SUPERSEDED, EXPIRED o RETRACTED.

UNRESOLVED es distinto de AMBIVALENT: el primero carece de evidencia suficiente; el segundo representa evidencia conocida en direcciones opuestas según una política declarada.

### 2.3 Actualización

- Cada cambio produce una nueva revisión inmutable.
- Evidencia nueva puede reforzar, debilitar, contradecir o retirar una disposición.
- La política debe declarar ventana temporal, caducidad, resolución de contradicciones y fuentes permitidas.
- No hay persistencia implícita ni acumulación indefinida.
- No se usa frecuencia de mención como evidencia de preferencia.
- La disposición no altera permisos, objetivos de seguridad ni la prioridad de un handler externo.

## 3. AffectiveRepresentation

AffectiveRepresentation es una instantánea derivada que permite consultar el estado integrado de EFES en un instante concreto. Se elige este nombre frente a FeelingRepresentation para evitar sugerir experiencia subjetiva.

### 3.1 Campos propuestos

- representation_id, schema_version, generated_at.
- referencias a AppraisalProfile y eventos relevantes, si están disponibles;
- IDs y revisiones de episodios activos;
- referencia a CoreAffectState;
- referencia a MoodState;
- referencias a SentimentDisposition activas;
- referencias a tendencias motivacionales y resultados de arbitraje;
- señales de regulación aplicadas/propuestas;
- estado de evidencia e incertidumbre por componente;
- procedencia, versiones algorítmicas y configuración;
- diagnóstico de componentes ausentes o desactualizados.

La representación guarda referencias y resúmenes mínimos, no copias de conversaciones, prompts, audio, texto web ni payloads privados completos.

### 3.2 Reglas de consistencia

1. Es una vista de lectura; no modifica módulos fuente.
2. Todas las referencias deben resolver a una revisión existente.
3. Los timestamps deben ser monotónicos y expresar la antigüedad de cada componente.
4. Un componente ausente se marca UNKNOWN/UNAVAILABLE; no se inventa un valor neutral.
5. Las fuentes INFERRED mantienen ese estado.
6. Una instantánea no puede mezclar silenciosamente versiones incompatibles de esquemas.
7. El builder debe producir salida determinista para las mismas referencias, configuración y hora de evaluación.
8. Una representación antigua debe identificarse como stale, no actualizarse sin evidencia.

## 4. Persistencia y retención

- Persistencia desactivada por defecto.
- Solo se podrá persistir el tipo explícitamente incluido en una allowlist.
- Las disposiciones deben tener una política de retención, caducidad, revisión y borrado definida.
- AffectiveRepresentation se considera snapshot derivado y opcional; no debe duplicar indiscriminadamente todo el estado origen.
- No almacenar texto de usuario ni etiquetas inferidas sobre personas.
- Reutilizar EncryptedMemoryStore y los patrones P10; no crear una segunda implementación criptográfica.
- La pérdida de contraseña, los backups y los límites del borrado deben seguir documentados.

## 5. APIs conceptuales

- SentimentEngine.propose_update(target_ref, evidence, previous_revision) → DispositionUpdate
- SentimentStore.append_revision(update) → Receipt
- SentimentStore.retrieve(target_ref, policy) → SentimentDisposition[]
- SentimentStore.retract(disposition_id, reason_code) → Receipt
- AffectiveRepresentationBuilder.build(state_refs, generated_at) → AffectiveRepresentation

El Host conserva el control de escritura, autorización, persistencia y retención.

## 6. Pruebas de aceptación futuras

- Rechazar targets personales y referencias no autorizadas.
- Diferenciar UNRESOLVED de AMBIVALENT.
- Mantener revisiones inmutables y procedencia.
- Resolver contradicciones sin borrar evidencia original.
- Comprobar caducidad y reactivación solo con evidencia nueva.
- Representation sin referencias rotas, valores inventados ni contenido sensible.
- Detectar snapshots stale y esquemas incompatibles.
- Exportar y borrar según política explícita.
- Confirmar que ninguna disposición o representación ejecuta una acción.

## 7. Criterios de cierre

- [x] Definición operacional de SentimentDisposition.
- [x] Targets no personales en v1.
- [x] Esquema y estados de disposición.
- [x] AffectiveRepresentation de solo lectura.
- [x] Referencias, UNKNOWN, versiones y procedencia.
- [x] Retención, cifrado y borrado delimitados.
- [x] Pruebas futuras enumeradas.

**Conclusión:** P17 queda cerrada como especificación. No se implementa apego, perfilado de personas ni sentimiento subjetivo; la estructura integrada es una vista de software.


## 8. Estado de implementación — I4

**HEA 1.23.0 — I4 implementado.** SentimentDisposition, NonPersonalTarget, SentimentEvidence y SentimentEvaluationPolicy se implementan en src/hea/efes/core/sentiment.py. Los targets deben registrarse explícitamente como objetos no personales y se rechazan namespaces personales, de cuentas y relaciones. El motor usa evidencia estructurada con procedencia, ventana temporal, estados permitidos y política explícita para contradicciones. UNRESOLVED y AMBIVALENT siguen siendo estados distintos.

SentimentStore conserva revisiones inmutables, permite retractación y caducidad explícitas y limita el historial. El adaptador P10 acepta SENTIMENT_DISPOSITIONS solo cuando se añade expresamente a la allowlist; la persistencia permanece desactivada por defecto. No se incorpora texto libre, perfiles de personas, apego, confidence calibrada ni integración automática con Host. Véase ../../docs/EFES-SENTIMENT-DISPOSITION.md.

AffectiveRepresentation pasó a implementación en I5. La vista sigue siendo derivada y de solo lectura; véase ../../docs/EFES-AFFECTIVE-REPRESENTATION.md.


## 9. Estado de implementación — I5

**HEA 1.24.0 — I5 implementado.** AffectiveRepresentationBuilder compone snapshots tipados explícitos de appraisal, episodios activos, EmotionGraph, CoreAffectState, MoodState, SentimentDisposition activas, tendencias motivacionales vigentes y ArbitrationResult. La API está en src/hea/efes/core/representation.py.

La representación es determinista, bounded, inmutable y de solo lectura. Las fuentes ausentes se marcan UNAVAILABLE; las fuentes obsoletas se marcan STALE; UNKNOWN e INFERRED se conservan sin fabricar valores neutrales. Los esquemas no compatibles y las fechas futuras se rechazan. No se copian payloads de origen ni se introduce persistencia o integración Host.
