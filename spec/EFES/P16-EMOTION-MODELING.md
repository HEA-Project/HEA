# EFES P16 — Emotion Modeling Design

**Fecha:** 2026-12-27
**Estado:** CERRADA — diseño funcional del modelado emocional
**Base:** P14 conceptual + P15 contracts + P0–P13

## 1. Objetivo

Especificar cómo una evaluación puede contribuir a uno o varios perfiles emocionales descriptivos y cómo esos resultados se convierten en episodios versionados sin colapsar estados mixtos en una única etiqueta.

P16 no añade un clasificador ni declara que exista un conjunto universal de firmas emocionales.

## 2. Emotion Profile

Un perfil es una definición de software versionada que describe un patrón posible de componentes y condiciones. No es una secuencia biológica, ni una categoría universal, ni una certeza sobre una persona.

Campos obligatorios del perfil:

- profile_id, name, version, schema_version.
- description: explicación operativa breve.
- required_dimensions: dimensiones que deben ser conocidas para emitir una coincidencia.
- conditions: predicados tipados sobre dimensiones numéricas, categóricas o estructuradas.
- optional_dimensions: señales informativas que no bloquean una coincidencia.
- component_template: componentes que se proponen adjuntar al episodio.
- valid_event_types: tipos de evento para los que se diseñó el perfil.
- evidence_policy: mínimo de procedencia y tratamiento de INFERRED.
- enabled, created_by, reviewed_by y referencias de fundamento.

Toda condición declara escala, operador, umbral, versión y procedencia. No se permiten expresiones Python arbitrarias, código dinámico ni fórmulas ejecutables provenientes de configuración no confiable.

## 3. ProfileMatch

La salida de evaluación contiene:

- profile_id y versión exacta.
- event_id y appraisal_profile_id.
- dimensiones requeridas evaluadas y dimensiones UNKNOWN.
- condiciones satisfechas/no satisfechas.
- coverage: fracción de dimensiones aplicables que poseen evidencia utilizable.
- match_status: MATCH, NO_MATCH o INDETERMINATE.
- evidence_status y procedencia.
- diagnósticos seguros.

coverage es una medida de completitud de entrada, no una probabilidad de que una emoción humana esté presente. No se expondrá confidence calibrada mientras no exista un benchmark B apropiado.

## 4. Reglas de coincidencia

1. Si falta o es UNKNOWN una dimensión requerida, el resultado es INDETERMINATE, no NO_MATCH.
2. Una condición fallida con todas las entradas requeridas conocidas produce NO_MATCH.
3. Todas las condiciones obligatorias deben cumplirse para MATCH.
4. Los campos opcionales nunca pueden convertir por sí solos un NO_MATCH en MATCH.
5. INFERRED se conserva en la salida y se muestra como tal.
6. Las coincidencias simultáneas se conservan; no hay ganador único por defecto.
7. La ausencia de coincidencias no genera una categoría neutral automática.
8. Una categoría textual no puede activar gestos, voz o acciones sin un adaptador separado.

## 5. Catálogo inicial

P16 define el formato del catálogo, no afirma que deban existir perfiles de miedo, ira, alegría u otras emociones con umbrales universales.

El primer catálogo de desarrollo debe usar perfiles experimentales identificados como experimental.*, con condiciones explícitas y trazabilidad. Los ejemplos iniciales pueden describir patrones operativos como:

- cambio inesperado con evidencia de novedad;
- progreso hacia un objetivo declarado;
- obstrucción de un objetivo declarado;
- incertidumbre elevada sobre consecuencias.

Estos perfiles describen patrones de evaluación. Solo podrán recibir una etiqueta emocional convencional cuando una revisión conceptual y una evaluación de nivel B justifiquen esa denominación.

No se incorporan pesos, umbrales o duraciones predeterminados en P16.

## 6. Emotion Episode Manager

El modelo actual ya permite crear episodios inmutables y transiciones ACTIVE → RESOLVED / SUPERSEDED. P16 define el comportamiento que deberá implementar un gestor futuro:

- mantener un índice acotado de episodios activos;
- impedir duplicados para un mismo evento/perfil/versión;
- admitir varios episodios activos en paralelo;
- asociar ProfileMatch y AppraisalRunResult mediante componentes tipados;
- cerrar un episodio cuando la regla explícita de resolución se cumpla;
- crear una nueva revisión en vez de mutar una instantánea histórica;
- actualizar el grafo solo mediante operaciones explícitas;
- respetar presupuesto y límites del grafo existente.

Un mismo evento podrá originar más de un episodio. Un mismo episodio no debe duplicarse por cada reintento de entrega del evento.

## 7. Reassessment y tiempo

La reevaluación requiere una nueva evidencia o una política de reappraisal explícita. El paso del tiempo por sí solo no fabrica evidencia.

- Un episodio puede permanecer ACTIVE hasta que una regla versionada lo resuelva o expire.
- expires_at y resolution_policy_id son explícitos; no se copian duraciones humanas.
- Un evento tardío no puede sobrescribir una revisión posterior.
- Timestamps futuros, fuera de orden o sin zona horaria se rechazan.
- La caducidad no equivale a borrar el historial.

## 8. Pruebas de aceptación futuras

- Coincidencia exacta, no coincidencia e indeterminación por UNKNOWN.
- Dos o más perfiles compatibles simultáneamente.
- Perfiles en conflicto sin elección forzada.
- Reintentos idempotentes para el mismo evento/perfil/versión.
- Actualización y resolución de episodios con timestamps monotónicos.
- Reappraisal al llegar evidencia nueva.
- Rechazo de perfiles con escalas o dimensiones incompatibles.
- Límite de tamaño, número de perfiles y número de episodios activos.
- Ninguna coincidencia puede conceder capacidades ni ejecutar acciones.

## 9. Criterios de cierre

- [x] Esquema versionado de EmotionProfile.
- [x] Resultado MATCH / NO_MATCH / INDETERMINATE.
- [x] UNKNOWN y varias coincidencias definidos.
- [x] Gestor de episodios y reglas idempotentes especificados.
- [x] Tiempo, reappraisal y resolución delimitados.
- [x] Pruebas de aceptación propuestas.

**Conclusión:** P16 queda cerrada como diseño. El catálogo real y sus parámetros se aprobarán experimentalmente; no se insertan etiquetas o coeficientes supuestamente universales.


## 10. Estado de implementación — I2 e I3

HEA 1.21.0 implementa la evaluación determinista de perfiles mediante EmotionProfileEngine. El llamador proporciona el event_type porque AppraisalProfile v1 no lo incluye. Cada perfil habilitado que acepta el evento se evalúa de forma independiente; el motor no elige una etiqueta ganadora. Se conserva la precedencia de INDETERMINATE ante datos requeridos incompletos, y los resultados mantienen referencias de evidencia.

HEA 1.22.0 implementa EpisodeManager. El gestor coordina los resultados de I2 con las instantáneas inmutables P2, evita duplicados, permite episodios paralelos, rechaza revisiones tardías y mantiene el ciclo de vida explícito. Un MATCH nuevo supersede la revisión previa, NO_MATCH reciente la resuelve e INDETERMINATE no la cierra. La gestión es en memoria y no añade timers ni persistencia. Véase ../../docs/EFES-PROFILE-ENGINE.md y ../../docs/EFES-EPISODE-MANAGER.md.

Los perfiles y episodios continúan siendo estados de ingeniería. Las pruebas sintéticas no constituyen validación psicológica.


## 11. Verificación de aceptación de I3

Los criterios de idempotencia event/profile/version/appraisal, coexistencia de perfiles, transiciones monotónicas, reappraisal con nueva evidencia, rechazo de eventos tardíos y límites activos/históricos se implementan en EpisodeManager y se verifican en tests/test_efes_episode_manager.py. La documentación de API y límites está en ../../docs/EFES-EPISODE-MANAGER.md.
