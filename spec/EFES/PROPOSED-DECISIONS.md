# EFES — Decisiones propuestas pendientes de aprobación

Este documento contiene recomendaciones derivadas de COMPARATIVE-REVIEW-v0.1.md. No son decisiones aceptadas todavía. Al aprobarse, cada entrada deberá trasladarse a DECISIONS.md con fecha y estado.

## P-ADR-011 — Modelo componencial appraisal-driven

**Propuesta:** utilizar evaluación de acontecimientos como núcleo de diferenciación, arquitectura de proceso y componentes inspirada en CPM y dinámica de red para las interacciones.  
**Justificación:** permite separar causas evaluadas, componentes y evolución temporal.  
**Riesgo:** appraisal no es una explicación completa de emoción y las relaciones son probabilísticas.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-012 — Afecto dimensional como estado auxiliar

**Propuesta:** conservar valencia y activación como dimensiones auxiliares del estado afectivo. Mantener la dominancia actual como campo experimental/legado relacionado con control percibido.  
**Justificación:** el modelo de afecto nuclear de Russell utiliza valencia y activación; la dominancia no debe suponerse tercera dimensión universal.  
**Riesgo:** incluso el modelo dimensional no explica por sí solo la generación, diferenciación o coexistencia de episodios.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-013 — Episodios como componentes y relaciones superpuestas

**Propuesta:** representar episodios mediante nodos y relaciones tipadas, con posibilidad de componentes compartidos y estados concurrentes. La topología inicial será versionada y revisada.  
**Justificación:** evita la exclusividad categórica y refleja las propuestas de redes causales superpuestas.  
**Riesgo:** una red de software es una hipótesis de ingeniería y no demuestra causalidad psicológica.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-014 — Categorías emocionales como perfiles, no programas universales

**Propuesta:** las categorías como miedo, alegría o ira se representarán mediante perfiles descriptivos revisables. No activarán por sí mismas una secuencia biológica universal.  
**Justificación:** las teorías de emociones básicas son útiles para vocabulario y prototipos, pero existe variabilidad, solapamiento y debate acerca de firmas específicas.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-015 — Modificadores de appraisal independientes

**Propuesta:** añadir factores influyentes como módulos autónomos con contratos explícitos, capacidades limitadas y pruebas de ablación.  
**Justificación:** coincide con las directrices ACME-IFSG publicadas en 2026 para formalizar e integrar factores moduladores.  
**Riesgo:** cada modulador debe tener fundamento; no se añadirá solo por analogía humana.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-016 — Unknown como estado explícito

**Propuesta:** un valor desconocido o no disponible permanecerá diferenciado de cero, neutralidad o falsedad.  
**Justificación:** evita fabricar evaluaciones ante datos insuficientes y permite propagar incertidumbre.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-017 — Tendencias motivacionales no ejecutables

**Propuesta:** la motivación generará propuestas internas tipadas; solo el Host decide si cualquier acción asociada puede ejecutarse.  
**Justificación:** mantiene la separación de autoridad establecida por HTS.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-018 — No equivalencia de telemetría y fisiología

**Propuesta:** CPU, RAM, batería, temperatura y otras métricas de hardware no se denominarán hambre, dolor, estrés o fatiga humana. Si se usan, pertenecerán a un modelo separado de recursos operativos.  
**Justificación:** una analogía funcional no establece equivalencia biológica ni subjetiva.  
**Estado:** recomendada; pendiente de aprobación.

## P-ADR-019 — No entrenar QLoRA para sustituir EFES

**Propuesta:** el adaptador de LLM podrá aprender estilo, interpretación y tareas lingüísticas, pero no será la fuente de verdad de los estados afectivos persistentes ni sustituirá los mecanismos Python.  
**Justificación:** estado, procedencia, temporalidad y reglas deben seguir siendo explícitos, inspectables y probables mediante pruebas.  
**Estado:** recomendada; pendiente de aprobación.


## Cierre de propuestas P-ADR-011 a P-ADR-019 — 2026-12-27

Las nueve propuestas de este documento se revisaron y promovieron a decisiones aceptadas durante P14. Este archivo queda conservado como historial de propuestas, no como lista de decisiones pendientes.

| Propuesta | Resultado |
|---|---|
| P-ADR-011 | Incorporada en EFES-ADR-013 |
| P-ADR-012 | Incorporada en EFES-ADR-013; valencia/activación auxiliares, dominance legado separado |
| P-ADR-013 | Incorporada en EFES-ADR-013 |
| P-ADR-014 | Incorporada en EFES-ADR-014 |
| P-ADR-015 | Incorporada en EFES-ADR-015 |
| P-ADR-016 | Incorporada en EFES-ADR-016 |
| P-ADR-017 | Incorporada en EFES-ADR-020 |
| P-ADR-018 | Incorporada en EFES-ADR-017 |
| P-ADR-019 | Incorporada en EFES-ADR-019 |

Las decisiones EFES-ADR-018, EFES-ADR-021 y EFES-ADR-022 se añadieron para cerrar el alcance de SentimentDisposition, AffectiveRepresentation y Regulation Engine. Consultar DECISIONS.md para el texto normativo vigente.
