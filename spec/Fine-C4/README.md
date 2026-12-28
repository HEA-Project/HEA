# Fine-C4 — Especificación de la etapa

**Estado:** FC4-02 especificado; FC4-03 pendiente
**Versión de especificación:** 0.1.0
**Fecha:** 2026-12-28

Fine-C4 prepara el ajuste del núcleo lingüístico de HEA para producir y continuar episodios de comportamiento autónomo dentro de la arquitectura HEA. No pretende convertir HEA en un chatbot convencional.

## Decisiones vigentes

- Modelo objetivo seleccionado por el proyecto: **Llama 3.1 8B Base**. La revisión de elegibilidad/licencia y la fijación del identificador y revisión exactos del modelo son una puerta previa a descargar pesos o entrenar.
- Método previsto: QLoRA. El modelo se cargará en una representación de entrenamiento de 4 bits apropiada para QLoRA (NF4 como configuración inicial a validar), y el resultado de inferencia podrá exportarse a GGUF Q4_0.
- Los datos se organizan como **episodios de interacción y trayectorias de comportamiento**, no como una colección centrada en pares pregunta-respuesta.
- El runtime de HEA —scheduler, memoria, EFES, necesidades, regulación, árbitro, Host y límites de ejecución— conserva la responsabilidad de iniciar ciclos, mantener estado y autorizar efectos externos. El ajuste fino no sustituye esos componentes.
- La autonomía operativa es un objetivo verificable de ingeniería. El ajuste fino por sí solo no demuestra libre albedrío ni experiencia subjetiva.

## Documentos

- [FC4-02 — Arquitectura del sistema de profesores](FC4-02-TEACHER-SYSTEM-v0.1.md)
- [Esquema JSON de episodios de comportamiento](schema/behavioral-episode-v0.1.schema.json)
- [Esquema JSON de revisiones docentes](schema/teacher-review-v0.1.schema.json)
- [Verificación de FC4-02](FC4-02-VERIFICATION-v0.1.md)
- [Ejemplo de episodio](examples/behavioral-episode.example.json)

## Orden de trabajo

| Hito | Alcance | Estado |
|---|---|---|
| FC4-01 | Selección del modelo y viabilidad técnica | Selección provisional completada; revisión legal pendiente |
| FC4-02 | Roles docentes, flujo de generación, criterios y contrato de datos | Especificado |
| FC4-03 | Selección de modelos docentes, fuentes autorizadas y dataset inicial | Pendiente |
| FC4-04 | Prueba de memoria/QLoRA en entorno Colab | Pendiente |
| FC4-05 | Entrenamiento, evaluación y exportación | Pendiente |
| FC4-06 | Integración local con HEA y pruebas de autonomía operativa | Pendiente |

## Reglas de versionado

La especificación y el dataset versionan independientemente del paquete Python HEA. Los cambios de schema que rompan compatibilidad requieren un incremento de versión mayor del schema. No se debe presentar una etapa como implementada hasta que existan artefactos y verificaciones reproducibles.
