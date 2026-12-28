# HTS v0.2 — Arquitectura global

**Estado:** arquitectura lógica definida  
**Depende de:** v0.1

## Componentes de primer nivel
- **Host/Core:** ciclo de vida, event bus, scheduling, budgets, configuración y políticas.
- **LLM:** motor de propuestas; sin permisos directos.
- **Memory:** almacenes de trabajo, episódico, semántico, procedimental y autobiográfico.
- **EFES:** appraisal, vector afectivo y variables lentas.
- **ACP:** espacio de trabajo y ciclo de procesamiento autónomo acotado.
- **Identity:** autorrepresentación versionada con evidencia.
- **Perception:** entradas, reloj y normalización de señales.
- **Comms:** turnos, STT, TTS y modos de interacción.
- **GS/Avatar:** conversión de variables en parámetros de expresión y renderizado.
- **WebResearch:** descarga y lectura aislada de fuentes.
- **Security:** capacidades, secretos, auditoría y aislamiento.

## Flujo lógico
Entrada → percepción → espacio de trabajo/ACP → propuestas del LLM y appraisal EFES → validación del host → respuesta o registro en memoria. GS y avatar reciben solo parámetros ya validados.

## Fronteras de confianza
Los modelos, archivos externos, páginas web y salidas STT se tratan como datos no confiables. Solo el host puede promover datos a memoria o invocar capacidades autorizadas.

## Decisión de arquitectura
Los módulos se conectan por interfaces y eventos tipados. No se permite que un subsistema invoque directamente las funciones internas de otro fuera de su contrato.

## Criterio de salida
Cada módulo tiene responsabilidad única, entradas/salidas definidas y un límite de confianza documentado.

## Resultado
Arquitectura global aceptada; transporte del bus y despliegue de procesos siguen siendo provisionales.
