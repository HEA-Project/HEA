# HTS v0.4 — Memoria y EFES

**Estado:** modelo de datos funcional definido  
**Depende de:** v0.1–v0.3

## Clases de memoria
- Trabajo: contexto temporal en RAM, limitado por presupuesto.
- Episódica: experiencias con tiempo, fuente, participantes y contexto.
- Semántica: hechos/conceptos con procedencia y confianza.
- Procedimental: estrategias y rutinas explícitas.
- Autobiográfica: resúmenes derivados, versionados y trazables.

## Recuperación
El ranking combina similitud semántica, recencia, importancia y relación con la tarea. El resultado debe incluir identificadores de recuerdos y procedencia; el LLM no puede inventar recuerdos ni escribirlos por sí mismo.

## Consolidación
La consolidación propone resúmenes y hechos nuevos. El host valida, detecta contradicciones y crea versiones; nunca sobrescribe silenciosamente el dato original.

## EFES
EFES se divide en:
1. Appraisal: relevancia, novedad, congruencia con metas, control y certeza.
2. Estado dimensional: vector `[valence, arousal, dominance]` con límites y dinámica estable.
3. Variables lentas: tendencias computacionales como curiosidad de fondo, familiaridad contextual y confianza operacional.

Las variables deben tener rango, unidad, línea base, origen, timestamp y explicación de actualización. Los estados complejos son configuraciones derivadas, no etiquetas de experiencia real.

## Estabilidad
Se aplican límites, histéresis, decaimiento temporal y registro de cada transición. EFES no puede cambiar permisos ni ejecutar acciones.

## Criterio de salida
Modelo de memoria y contrato EFES documentados; motor vectorial, librería criptográfica y parámetros dinámicos sujetos a pruebas.
