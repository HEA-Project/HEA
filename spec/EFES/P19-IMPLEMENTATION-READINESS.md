# EFES P19 — Implementation Readiness

**Fecha:** 2026-12-27
**Estado:** CERRADA — preparado para iniciar implementación modular
**Base:** HEA 1.19.0 / P14–P18
**Alcance:** readiness de ingeniería; no es una certificación científica ni de producción

## 1. Decisión de preparación

P14–P19 completan el diseño previo necesario para empezar a implementar los emuladores nuevos. No es necesario volver a construir Host, seguridad, cifrado, contratos básicos, appraisal, episodios, grafo, afecto, ánimo, motivación, arbitraje, persistencia o concurrencia.

Se autoriza iniciar una fase posterior de implementación por módulos, manteniendo el principio de que cada pieza debe poder probarse de forma aislada.

## 2. Estructura de código objetivo

La estructura es una propuesta; los módulos existentes no se mueven ni renombran durante el primer incremento.

~~~text
src/hea/efes/
├── core/
│   ├── contracts.py
│   ├── appraisal.py
│   ├── episodes.py
│   ├── graph.py
│   ├── affect.py
│   ├── mood.py
│   ├── motivation.py
│   ├── profiles.py          # nuevo
│   ├── episode_manager.py   # nuevo
│   ├── dispositions.py      # nuevo
│   ├── representation.py    # nuevo
│   ├── regulation.py        # nuevo
│   └── needs.py             # nuevo
├── host.py
└── persistence.py
~~~

El nombre y ubicación definitivos se confirman en el primer incremento de implementación. No crear carpetas vacías ni archivos placeholder como sustituto de módulos funcionales.

## 3. Orden recomendado de implementación

| Incremento | Resultado | Dependencias |
|---|---|---|
| I1 | Contratos ProfileDefinition, ProfileMatch y validadores | P0 contracts |
| I2 | EmotionProfileEngine determinista | I1 + AppraisalProfile |
| I3 | EpisodeManager con idempotencia y ciclo de vida | I2 + P2/P3 |
| I4 | SentimentDisposition contracts + engine/store opcional | P0/P10 |
| I5 | AffectiveRepresentation y builder de solo lectura | P2/P3/P4/P5/P6 |
| I6 | RegulationProposal y RegulationEngine | I1–I5 |
| I7 | OperationalNeed contracts/providers | Host budgets y fuentes tipadas |
| I8 | Integración opcional, persistencia allowlisted y eventos | Host/P10/P11/P13 |

No se debe implementar todos los módulos de una vez. Cada incremento debe acabar con pruebas, revisión de contratos y actualización documental antes de iniciar el siguiente.

## 4. Matriz de pruebas obligatoria

### Contratos y datos
- round-trip serialize/deserialize;
- inmutabilidad profunda;
- campos desconocidos, NaN/Infinity y límites de tamaño;
- UNKNOWN e INFERRED;
- procedencia requerida;
- versiones incompatibles.

### Modelado
- MATCH, NO_MATCH e INDETERMINATE;
- coincidencias simultáneas y patrones en conflicto;
- idempotencia de evento/perfil;
- episodios concurrentes y resolución legal;
- cambios de perfil versionados;
- ausencia de etiquetas por defecto cuando no hay evidencia.

### Disposiciones y representación
- target_ref permitido y rechazo de targets personales;
- revisiones inmutables, contradicción, expiración y retractación;
- representación sin texto crudo;
- referencias rotas, componentes stale y esquemas mezclados;
- determinismo para las mismas referencias/configuración.

### Regulación e integración
- propuesta interna sin ejecución;
- target y revisión exacta;
- rechazo de ciclos y reevaluación repetida;
- límites de transformación;
- cancelación, timeout y fallo parcial;
- persistencia opt-in, recuperación y borrado;
- estrés en un único Host y en conexiones SQLite independientes.

### Regresión
Toda la suite P0–P13 debe permanecer verde. No se permiten cambios silenciosos en efes-affect-v1, P10 snapshots o P13 authorization boundary.

## 5. Criterios de calidad de salida

Cada incremento requiere:
- API pública pequeña y documentada;
- datos inmutables y schemas versionados;
- algoritmo determinista cuando la entrada/configuración lo permita;
- pruebas unitarias, integración y regresión;
- changelog y matriz de integración;
- informe reproducible con entorno, revisión, hashes y limitaciones;
- dependencia externa solo si existe necesidad demostrada y licencia revisada.

No se declara validez psicológica por aprobar pruebas sintéticas. Los parámetros siguen siendo parámetros de ingeniería hasta un estudio de nivel B adecuado.

## 6. Rendimiento y hardware

El objetivo local es el perfil documentado del equipo Arch Linux. No se fija un presupuesto de CPU/RAM/FPS sin medirlo. El benchmark de rendimiento se realizará cuando existan rutas ejecutables.

El LLM no será residente por obligación ni será la fuente persistente de estados afectivos. La inferencia debe tener timeout, límite de tokens, cancelación y CPU fallback donde corresponda.

## 7. Versionado

P14–P19 son hitos documentales; no incrementan VERSION y no cambian HEA 1.19.0.

La primera versión que incorpore código nuevo deberá:
- seleccionar la siguiente versión según SemVer;
- definir el alcance de un solo incremento;
- añadir migraciones solo si cambia almacenamiento;
- registrar compatibilidad con la API anterior;
- emitir wheel y artefactos con hashes;
- verificar imports del wheel y pruebas contra el paquete instalado.

## 8. Fuera de alcance de la autorización

P19 no autoriza:
- entrenamiento QLoRA para sustituir motores explícitos;
- inferir estados afectivos privados de personas usuarias;
- simular fisiología humana con telemetría de hardware;
- activar acciones externas desde motivación o regulación;
- descargar o redistribuir datasets sin revisar licencias;
- introducir procesos autónomos o servicios en segundo plano sin una fase de seguridad específica;
- afirmar que HEA siente, tiene conciencia o posee experiencia subjetiva.

## 9. Checklist de readiness

- [x] P14 — vocabulario y decisiones conceptuales.
- [x] P15 — contratos y fronteras modulares.
- [x] P16 — perfiles y episodios.
- [x] P17 — disposiciones y representación.
- [x] P18 — regulación, necesidades e integración.
- [x] P19 — estructura, orden, matriz de pruebas y versionado.
- [x] Backup previo a los cambios y hash registrado.
- [x] P0–P13 identificados como baseline; no se reescriben.
- [x] Sin cambios de código ni versión de paquete.

**Conclusión original de P19:** la fase cerró el diseño y autorizó la implementación modular posterior. El estado incremental actualizado se registra en las secciones 10 (I1) y 11 (I2).


## 10. Estado posterior a P19 — I1

**HEA 1.20.0 — I1 implementado.** Se añadieron ProfileDefinition / EmotionProfile, ProfileCondition, EvidencePolicy, ConditionEvaluation y ProfileMatch, junto con validadores de definición, resultados y catálogo. La implementación está en src/hea/efes/core/profiles.py y sus regresiones en tests/test_efes_profiles.py.

I1 mantuvo P0–P13 intactos y añadió solo contratos. I2 implementa ahora EmotionProfileEngine en un módulo separado; no conecta LLM, Host, memoria ni persistencia. I3 está implementado; el estado vigente se describe en la sección 12.


## 11. Estado posterior a P19 — I2

**HEA 1.21.0 — I2 implementado.** EmotionProfileEngine evalúa perfiles declarativos I1 contra AppraisalProfile. El evento se filtra mediante event_type explícito, los perfiles habilitados y aplicables se procesan por separado, y la salida es ProfileMatch versionado. Se probaron UNKNOWN, EvidencePolicy, procedencia mínima, operadores, múltiples coincidencias, incompatibilidad de escalas, determinismo y límites.

I2 no crea episodios, no selecciona una coincidencia ganadora, no accede a texto libre ni a Host/LLM/memoria/persistencia. I3 implementó la siguiente unidad según el alcance de P16/P19.


## 12. Estado posterior a P19 — I3

**HEA 1.22.0 — I3 implementado.** EpisodeManager coordina AppraisalRunResult e I2 ProfileMatch con las instantáneas P2. Mantiene una identidad activa por event/profile/version y una clave idempotente por appraisal-profile. Las revisiones más recientes pueden superseder o resolver; INDETERMINATE conserva el episodio. Las operaciones por lote se protegen con lock y commit staged atómico.

El gestor es process-local, bounded, in-memory y no tiene persistencia/timers ni actualiza automáticamente EmotionGraph. Los límites por defecto coinciden con P3 (128 total, 64 activos) y el registro de idempotencia admite 1.024 resultados. I3 quedó cerrado; I4 se describe en la sección 13.


## 13. Estado posterior a P19 — I4

**HEA 1.23.0 — I4 implementado.** SentimentDisposition v1 admite únicamente referencias opacas a objetos no personales que el llamador haya registrado explícitamente. SentimentEngine evalúa evidencia estructurada bajo políticas versionadas y produce POSITIVE, NEGATIVE, AMBIVALENT o UNRESOLVED. La evidencia UNKNOWN/insuficiente permanece UNRESOLVED; confidence no se fabrica.

SentimentStore mantiene revisiones inmutables, idempotencia, control de revisiones stale, caducidad/retractación explícitas y límites. P10 añade SENTIMENT_DISPOSITIONS como tipo de estado independiente, pero no se agrega automáticamente a ninguna allowlist. La persistencia permanece opt-in y reutiliza el almacén cifrado existente. No hay texto libre, objetivos personales, apego, Host/LLM ni ejecución de acciones.

I5 — AffectiveRepresentation (HEA 1.24.0), I6 — RegulationProposal y RegulationEngine (HEA 1.25.0), I7 — OperationalNeed (HEA 1.26.0) e I8 — integración Host/P10 (HEA 1.27.0) están implementados. Los ocho incrementos I1–I8 quedan cerrados.


## 14. Estado posterior a P19 — I5

**HEA 1.24.0 — I5 implementado.** AffectiveRepresentation integra referencias y resúmenes mínimos para ocho familias de fuentes P1–P6/I4. El builder es puro y no modifica episodios, grafo, afecto, ánimo, disposiciones, tendencias o arbitraje. La matriz de pruebas I5 está en tests/test_efes_representation.py (25 pruebas). I6 queda como siguiente incremento.


## 15. Estado posterior a P19 — I6

**HEA 1.25.0 — I6 implementado.** RegulationEngine acepta RegulationTargetSnapshot y RegulationPolicy y devuelve RegulationRunResult con propuestas/diagnósticos. Las propuestas son inmutables, versionadas, ligadas a target_state_ref y expected_revision, con parámetros por operación, TTL y SHA-256 de contenido. No ejecutan operaciones. La suite específica consta de 42 pruebas en tests/test_efes_regulation.py. I7 queda como siguiente incremento.


## 16. Estado posterior a P19 — I7

**HEA 1.26.0 — I7 implementado.** OperationalNeed ofrece ocho familias de métricas con unidades/rangos controlados, proveedores registrados explícitamente, snapshots inmutables, políticas con rangos/TTL/frescura/evidencia y resultados de scheduling. El motor no recoge métricas ni ejecuta acciones. La suite específica consta de 49 pruebas en tests/test_efes_needs.py.


## 17. Estado posterior a P19 — I8

**HEA 1.27.0 — I8 implementado.** El módulo `efes.integration` se registra
antes de iniciar el Host, restaura snapshots P10 allowlisted y expone los
métodos de recepción de AffectiveRepresentation, RegulationRunResult y
OperationalNeedRunResult. HEARuntime ofrece el mismo camino mediante
`efes_integration=True`. Los eventos son internos y solo contienen IDs,
contadores y timestamps; no incluyen payloads de métricas ni parámetros de
propuestas. La persistencia es opt-in por clase de estado y reutiliza el
almacén cifrado P10. No se crea ejecución automática.

I8 tiene 31 pruebas específicas en tests/test_efes_integration.py y
tests/test_efes_runtime_integration.py. La verificación completa está en
../../docs/VERIFICATION-v1.27.md.
