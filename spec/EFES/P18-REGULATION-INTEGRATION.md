# EFES P18 — Regulation, Needs & Integration Design

**Fecha:** 2026-12-27  
**Estado:** CERRADA — reglas de integración y regulación definidas  
**Base:** P14–P17 / HEA 1.19.0

## 1. Objetivo

Definir cómo los módulos pueden interactuar sin ciclos de realimentación ilimitados, y cómo representar necesidades operativas sin confundirlas con necesidades fisiológicas humanas.

## 2. Regulation Engine

Regulation Engine produce propuestas internas para mantener estados dentro de límites, gestionar incertidumbre o solicitar reevaluación. No es una réplica del sistema nervioso ni un módulo terapéutico.

### 2.1 RegulationProposal

Campos mínimos:

- proposal_id, policy_id, policy_version.
- target_module, target_state_ref, expected_revision.
- operation: BOUND, DECAY_TO_BASELINE, ABSTAIN, REQUEST_REASSESSMENT o HOLD.
- parameters: JSON validado, limitado al esquema de la operación.
- reason_code, evidence_status, provenance.
- created_at, expires_at, schema_version.

No contiene código, callbacks, nombres de herramientas ni acciones externas.

### 2.2 Operaciones permitidas en v1

- **BOUND:** aplicar límites declarados de una dimensión numérica.
- **DECAY_TO_BASELINE:** invocar una relajación ya definida con su configuración versionada.
- **ABSTAIN:** no modificar estado ante evidencia insuficiente.
- **REQUEST_REASSESSMENT:** solicitar evaluación nueva únicamente si existe evidencia nueva disponible; no repetir el mismo evento indefinidamente.
- **HOLD:** mantener el snapshot actual.

No se implementa regulación de conducta humana, manipulación del usuario ni ocultación de estados al usuario.

### 2.3 Aplicación

1. Regulation Engine recibe snapshots inmutables.
2. Evalúa una política explícita y versionada.
3. Emite cero o más propuestas.
4. Host valida target, revisión esperada, límites, TTL y presupuesto.
5. El módulo propietario aplica la operación atómica o la rechaza por stale.
6. Se registra un recibo de metadatos.

Regulation Engine no escribe directamente en MoodDynamics, CoreAffectProjector, MemoryStore, ACP o Security.

## 3. Needs & Drives — necesidades operativas

Una necesidad computacional describe una condición entre un estado medido y un objetivo/budget declarado.

### 3.1 OperationalNeed

Campos:

- need_id, source, target_ref.
- metric_id, current_value, desired_range.
- priority, urgency, ambos acotados a [0,1] y tratados como parámetros de scheduling.
- evidence_status, provenance.
- created_at, expires_at, policy_id, version.

Ejemplos permitidos: presupuesto de memoria disponible, una tarea activa incompleta, una entrada requerida ausente o una contradicción pendiente de revisión.

### 3.2 Límites

- RAM, CPU, batería, temperatura y espacio en disco pertenecen a telemetría y gestión de recursos, no a estados emocionales.
- Una necesidad operativa no se etiqueta como hambre, sed, dolor, sueño o fatiga humana.
- El proveedor de métricas debe ser explícito y validado por el Host.
- OperationalNeed produce señales de planificación; no reserva recursos ni ejecuta acciones por sí misma.
- Las prioridades no son intensidades emocionales ni probabilidades.

## 4. Moduladores y contexto

Todo modulador declara inputs, target_dimensions, transformation, uncertainty_effect, provenance, version y enabled.

Los candidatos iniciales deben ser pocos:
- ActiveGoalsModulator: metas activas explícitas.
- ContextModulator: tipo de tarea y contexto técnico declarado.
- ExpectationModulator: expectativa estructurada con procedencia.
- MoodContextModulator: MoodState validado, como contexto y no como verdad sobre una emoción.
- NormsModulator: políticas y compromisos explícitos de HEA.

No se incorporarán moduladores de personalidad humana, cultura, fatiga cognitiva o estados fisiológicos en v1 sin una tarea, evidencia, datos y justificación independiente. Cada modulador requiere ablación.

## 5. Grafo de dependencias y prevención de ciclos

Regla principal: el flujo de datos por ciclo debe ser acíclico. La retroalimentación solo puede entrar mediante un nuevo evento o una nueva revisión del Host.

- Memory y Security no reciben llamadas de EFES; sus APIs son mediadas por Host.
- AffectiveRepresentation es de lectura y no alimenta sus propios inputs.
- Regulation propone; el Host valida; el propietario aplica.
- MoodDynamics es caller-driven.
- Motivation no activa Regulation directamente con permisos; ambas capas emiten datos tipados al Host.
- Un evento solo puede generar una reevaluación adicional si existe evidencia nueva y un reassessment_budget explícito.
- Duplicados se rechazan por event_id, correlation_id y revisión.
- Los límites de pasos, tokens, tiempo y tamaño pertenecen al Host/ACP.

Una regla de regulación que vuelve a producir el mismo cambio sin información nueva se detecta como repetición y se suprime.

## 6. Integración de expresión

GS, TTS y Avatar son consumidores opcionales de salidas de expresión. No leen ni escriben directamente memoria, disposiciones o permisos. La falta de renderer no bloquea EFES. Una expresión puede omitirse incluso cuando existe un estado computacional.

## 7. Seguridad y degradación

- Fallo de un modulador: conservar UNKNOWN o configuración segura; no asumir cero.
- Fallo de Regulation: no aplicar cambios regulatorios.
- Fallo de Memory: no perder estado en RAM ni continuar una escritura parcial.
- Fallo de representación: conservar las fuentes y reportar componente no disponible.
- Fallo de un módulo de expresión: desactivar solo la salida visual/voz.
- Ninguna degradación permite elevar permisos ni llamar herramientas.

## 8. Pruebas futuras

- Detección de loops y repetición del mismo evento.
- Límites de transformaciones y monotonicidad temporal.
- Rechazo de estado stale y policy/version mismatch.
- Ablación de cada modulador.
- Invariancia ante orden de módulos no dependientes.
- Backpressure, timeout, cancelación y fallo parcial.
- Confirmación de que regulación solo cambia campos autorizados.
- Separación entre telemetría, OperationalNeed y CoreAffect.
- Garantía de que propuestas no ejecutan acciones.

## 9. Criterios de cierre

- [x] Contrato de regulación y operaciones permitidas.
- [x] Necesidades operativas separadas de fisiología.
- [x] Moduladores con contratos y límites.
- [x] Grafo acíclico y presupuesto de reevaluación.
- [x] Integración expresiva opcional.
- [x] Degradación segura y pruebas futuras especificadas.

**Conclusión:** P18 queda cerrada como diseño de integración. La regulación no se activa autónomamente y todas las transiciones persistentes permanecen bajo el Host.


## 10. Estado de implementación — I6

**HEA 1.25.0 — I6 implementado.** RegulationEngine y sus contratos se encuentran en src/hea/efes/core/regulation.py. El motor evalúa políticas explícitas y emite propuestas tipadas para BOUND, DECAY_TO_BASELINE, ABSTAIN, REQUEST_REASSESSMENT y HOLD. No aplica propuestas, cambia estados, ejecuta handlers ni llama herramientas.

La reevaluación requiere eventos nuevos y presupuesto explícito; una evaluación emite como máximo una propuesta de reevaluación. El Host deberá validar de nuevo target, revisión, límites, TTL y presupuesto antes de cualquier aplicación. Véase ../../docs/EFES-REGULATION.md.


## 11. Estado de implementación — I7

**HEA 1.26.0 — I7 implementado.** OperationalMetricProviderRegistry mantiene descriptores explícitos y autorizaciones de métricas; OperationalMetricSnapshot transporta muestras tipadas y OperationalNeedEngine las compara con políticas versionadas para producir señales de scheduling. Métricas incluidas: RAM disponible, CPU, almacenamiento, batería, temperatura, tareas incompletas, entradas faltantes y revisiones pendientes.

Las prioridades y urgencias son parámetros de planificación, no intensidades afectivas. UNKNOWN puede emitirse sin valor ni procedencia; INFERRED no se convierte a DERIVED/OBSERVED. I7 no colecta telemetría, consulta el SO, reserva recursos ni ejecuta tareas. Véase ../../docs/EFES-OPERATIONAL-NEEDS.md.


## 12. Estado de implementación — I8

**HEA 1.27.0 — I8 implementado.** El módulo Host `efes.integration` acepta
los resultados tipados de I5–I7, los conserva en memoria mientras el Host
funciona, publica eventos de metadatos y persiste únicamente los tipos
allowlisted por P10. Al reiniciar, restaura las instantáneas permitidas antes
de pasar a RUNNING. Un estado incompatible/corrupto falla el arranque; un fallo
de escritura no actualiza el estado en memoria ni emite el evento.

No se aplica ninguna RegulationProposal ni se ejecuta OperationalNeed. Véase
../../docs/EFES-I8-HOST-INTEGRATION.md.
