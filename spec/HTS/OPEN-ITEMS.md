# HTS — Registro de asuntos abiertos

Este registro separa lo que el diseño ya decide de lo que requiere evidencia adicional. Un asunto abierto no bloquea la especificación base si existe una regla segura de degradación.

| ID | Asunto | Estado | Cierre requerido |
|---|---|---|---|
| OI-001 | Benchmark de modelos LLM de 1–4B en el equipo objetivo | Abierto | Tokens/s, TTFT, RSS, calidad en español y licencia por candidato |
| OI-002 | llama.cpp en Vega 8: Vulkan frente a CPU | Abierto | Build reproducible y benchmark comparativo; CPU fallback |
| OI-003 | Licencias exactas de los modelos elegidos | Abierto | Revisar tarjeta y licencia del modelo original, no solo el GGUF |
| OI-004 | Backend de memoria/vectorial | Abierto | Comparar SQLite + extensión, índice externo o búsqueda local |
| OI-005 | Cifrado de base de datos y registros | Abierto | Seleccionar biblioteca/formato mantenido y auditar parámetros |
| OI-006 | Argon2id: parámetros de derivación | Abierto | Calibrar memoria/iteraciones en el equipo y definir recuperación |
| OI-007 | Silero VAD: licencia y distribución | Abierto | Revisar el LICENSE del repositorio exacto y la versión fijada |
| OI-008 | Piper/OHF-Voice: licencia del fork seleccionado | Abierto | Revisar repositorio, commit, modelo de voz y licencia del modelo |
| OI-009 | Kokoro/openWakeWord: viabilidad y licencias | Abierto | Verificación primaria, idioma, memoria y latencia |
| OI-010 | Godot + importador VRM | Abierto | Versión compatible, licencia, pruebas de importación y FPS |
| OI-011 | Transporte concreto del event bus | Abierto | Medir cola en proceso frente a IPC; no elegir por anticipado |
| OI-012 | Parámetros científicos de EFES | Abierto | Bibliografía primaria, rango, calibración y pruebas de estabilidad |
| OI-013 | Definición exacta del acrónimo ACP | Abierto | Confirmar nombre expandido; HTS usa ACP como identificador provisional |
| OI-014 | Voz en español y variedad regional | Abierto | Evaluar calidad, licencia y latencia de voces disponibles |
| OI-015 | Políticas de retención y borrado | Abierto | Definir periodos de backup, borrado criptográfico y controles de usuario |
| OI-016 | Medición térmica y límites de recursos | Abierto | Sesión sostenida con métricas del sistema y sin throttling inaceptable |

## Reglas de cierre
1. Cada cierre debe adjuntar fuente primaria, medición o prueba reproducible.
2. No se sustituye un estado "Abierto" por una suposición.
3. Una dependencia sin licencia clara no se distribuye en un paquete de HEA.
4. Una optimización específica de Vulkan nunca elimina la ruta CPU.
5. Si una prueba excede los recursos disponibles, el host reduce carga o desactiva el módulo; no compromete estabilidad.

## Decisiones que no están abiertas
- El host conserva toda autoridad.
- Las salidas del LLM son propuestas no confiables.
- Las capacidades externas se deniegan por defecto.
- EFES representa variables funcionales, no experiencia subjetiva.
- La memoria de experiencias vive fuera de los pesos del LLM.
- HTS v1.0 es una especificación, no evidencia de implementación.
