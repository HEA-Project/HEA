# FC4-02 — Verificación de especificación

**Versión:** 0.1.0
**Fecha:** 2026-12-28
**Tipo:** verificación de documentación y contratos; no es verificación de entrenamiento

## Resultados

| Comprobación | Resultado |
|---|---|
| Parseo de ambos esquemas JSON | PASS |
| Validación estructural Draft 2020-12 | PASS |
| Ejemplo de episodio contra su schema | PASS |
| Registro de crítica contra su schema | PASS |
| Registro de adjudicación contra su schema | PASS |
| Rechazo de propiedad desconocida | PASS |
| Rechazo de estado no permitido | PASS |
| `git diff --check` | PASS |

La validación se ejecutó con `jsonschema` en un directorio temporal de `/tmp`; no se añadió una dependencia al proyecto ni se modificó el entorno Python de HEA.

## Artefactos verificados

- `README.md`
- `FC4-02-TEACHER-SYSTEM-v0.1.md`
- `schema/behavioral-episode-v0.1.schema.json`
- `schema/teacher-review-v0.1.schema.json`
- `examples/behavioral-episode.example.json`

## Alcance no verificado

- No se invocó ningún modelo docente.
- No se generó un dataset real.
- No se descargaron pesos.
- No se ejecutó QLoRA.
- No se probó Google Colab ni una GPU T4.
- No se validó aún el orden cronológico, el balance de clases, las referencias entre episodios ni los presupuestos agregados con un validador semántico de corpus. Esas verificaciones pertenecen a FC4-03.
- No se verificó que el modelo objetivo esté legalmente disponible para descarga/uso; esa es una puerta previa independiente.

## Conclusión

FC4-02 queda **especificado y validado a nivel de contratos JSON y documentación**. No debe describirse como sistema de profesores implementado: faltan la selección elegible de modelos docentes, sus adaptadores de ejecución, la generación piloto y la validación semántica de corpus.
