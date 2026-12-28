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

**Conclusión:** P19 quedó cerrada y autorizó la implementación modular posterior. I1 implementó los contratos y validadores de EmotionProfile; véase la sección 10 para el estado actual. El siguiente incremento es I2.


## 10. Estado posterior a P19 — I1

**HEA 1.20.0 — I1 implementado.** Se añadieron ProfileDefinition / EmotionProfile, ProfileCondition, EvidencePolicy, ConditionEvaluation y ProfileMatch, junto con validadores de definición, resultados y catálogo. La implementación está en src/hea/efes/core/profiles.py y sus regresiones en tests/test_efes_profiles.py.

I1 mantiene P0–P13 intactos, no añade dependencias y no conecta el LLM, Host, memoria ni persistencia. La siguiente unidad es I2: EmotionProfileEngine determinista.
