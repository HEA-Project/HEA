# HTS — HEA Technical Specification
## Versión 1.0 · Baseline técnico integrado

**Proyecto:** HEA (Human Emulation Architecture)  
**Documento:** HTS (HEA Technical Specification)  
**Fecha:** 2026-12-25  
**Estado:** Especificación consolidada; lista para planificación de implementación  
**Implementación:** No certificada por este documento

> HEA es un sistema de emulación funcional. Sus estados, salidas y mecanismos no prueban conciencia, experiencia subjetiva, emociones reales ni libre albedrío.

## 1. Propósito

HTS define los requisitos funcionales y no funcionales, la arquitectura, los límites de confianza, los contratos entre módulos, el modelo de datos, la seguridad, los criterios de verificación y el orden de implementación de HEA.

La especificación toma como base provisional el informe técnico de investigación entregado el 25-12-2026. Los puntos que ese informe identifica como no verificados se conservan como decisiones provisionales o asuntos abiertos. Ninguna estimación se convierte en medición por el hecho de aparecer en HTS.

## 2. Lenguaje normativo

Los términos **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT** y **MAY** expresan requisitos:
- **MUST / MUST NOT:** obligatorio / prohibido para conformidad.
- **SHOULD / SHOULD NOT:** recomendado; toda desviación requiere justificación registrada.
- **MAY:** capacidad opcional.

Las etiquetas **[BASELINE]**, **[DESIGN]**, **[PROVISIONAL]**, **[MEASURE]** y **[EXPERIMENTAL]** indican, respectivamente, origen en el informe, decisión de diseño, hipótesis pendiente, medición requerida y función experimental.

## 3. Alcance

HTS cubre:
1. Orquestación determinista y comunicación por eventos.
2. Adaptación de modelos de lenguaje reemplazables.
3. Memoria persistente, recuperación, consolidación y borrado.
4. EFES: valoración de eventos y estado afectivo computacional.
5. ACP: espacio de trabajo y procesamiento autónomo acotado.
6. Identidad versionada basada en evidencia.
7. Percepción temporal, texto, voz y avatar.
8. Investigación web de solo lectura.
9. Permisos, aislamiento, cifrado, auditoría y pruebas.

## 4. Fuera de alcance de HTS v1.0

- Probar conciencia, sentimientos reales, voluntad o comprensión humana.
- Entrenar desde cero un modelo fundacional.
- Permitir ejecución autónoma de shell, código descargado o binarios externos.
- Acceder por cuenta propia a correo, redes sociales, compras, pagos o formularios.
- Publicar, enviar mensajes a terceros o comunicarse fuera de una sesión iniciada por el usuario.
- Modificar sus propios permisos, código, políticas de seguridad o límites.
- Mantener una personalidad fija, una biografía inventada o una relación de apego con el usuario.

## 5. Principios arquitectónicos obligatorios

1. **Autoridad del host:** el anfitrión decide; los modelos proponen.
2. **Separación propuesta/acción:** generar un plan no equivale a tener permiso para ejecutarlo.
3. **Fuente de verdad:** memoria, estado, permisos y registros pertenecen a servicios controlados por el host.
4. **Mínimo privilegio:** todo acceso se deniega salvo capacidad explícita.
5. **Modularidad:** cada subsistema tiene interfaz y ciclo de vida propio.
6. **Procedencia:** hechos, recuerdos y conclusiones deben enlazar a su origen.
7. **Privacidad por defecto:** los datos privados no salen del dispositivo.
8. **Degradación segura:** si falla un módulo, HEA reduce funciones sin saltarse controles.
9. **Honestidad epistémica:** una variable sintética nunca se presenta como experiencia subjetiva.
10. **Inactividad válida:** ACP puede no actuar si no hay una opción útil y segura.

## 6. Requisitos funcionales

### 6.1 Host y configuración

- **FR-001:** El host MUST controlar arranque, parada, scheduling, presupuestos, memoria y autorización.
- **FR-002:** La configuración MUST estar tipada, validada y versionada; los valores inválidos impiden el arranque o activan un valor seguro documentado.
- **FR-003:** El host MUST mantener un registro correlacionado de eventos, errores y decisiones de autorización.
- **FR-004:** Ningún módulo MUST poder elevar sus propios privilegios o cambiar la política de permisos.

### 6.2 Bus de eventos y contratos

- **FR-005:** Los módulos MUST intercambiar datos mediante eventos tipados o interfaces documentadas.
- **FR-006:** Todo evento MUST incluir tipo, versión de esquema, origen, timestamp UTC e identificador de correlación.
- **FR-007:** Los eventos no válidos, no soportados o fuera de límites MUST rechazarse antes de modificar estado persistente.
- **FR-008:** Los consumidores MUST aplicar idempotencia a operaciones de escritura repetibles.
- **FR-009:** Las colas MUST ser acotadas y aplicar backpressure; no se permite crecimiento ilimitado de RAM.

### 6.3 Modelos de lenguaje

- **FR-010:** El LLM MUST estar detrás de una interfaz LLMBackend reemplazable.
- **FR-011:** El LLM MUST recibir únicamente el contexto mínimo para la tarea autorizada.
- **FR-012:** Toda salida estructurada MUST validarse contra un esquema antes de ser consumida.
- **FR-013:** El LLM MUST NOT tener acceso directo a memoria, claves, shell, red, avatar, permisos o herramientas externas.
- **FR-014:** Timeouts, cancelación, límite de tokens y reintentos MUST controlarse desde el host.

### 6.4 Memoria

- **FR-015:** La memoria MUST separar trabajo, episódica, semántica, procedimental y autobiográfica.
- **FR-016:** Cada recuerdo persistente MUST conservar origen, fecha, tipo, nivel de confianza y versión.
- **FR-017:** La recuperación MUST devolver referencias a recuerdos y procedencia, no solo texto concatenado.
- **FR-018:** La consolidación MUST crear nuevas versiones y conservar historial; no puede sobrescribir silenciosamente el registro original.
- **FR-019:** El usuario MUST disponer de un mecanismo de inspección, exportación y borrado sujeto a la política de retención documentada.
- **FR-020:** La memoria privada MUST permanecer local y cifrada en reposo en las instalaciones de producción.

### 6.5 EFES y representación

- **FR-021:** EFES MUST derivar valoraciones desde señales observables y reglas limitadas.
- **FR-022:** Cada actualización de EFES MUST registrar valores anteriores, nuevos valores, causa, timestamp y versión del algoritmo.
- **FR-023:** EFES MUST aplicar límites, regulación e histéresis; sus valores no pueden divergir sin control.
- **FR-024:** EFES MUST NOT autorizar acciones externas ni cambiar permisos.
- **FR-025:** GS/avatar MUST recibir parámetros validados y no tomar decisiones cognitivas ni de seguridad.

### 6.6 ACP e identidad

- **FR-026:** ACP MUST puntuar candidatos por utilidad, novedad, coste, duplicación y riesgo.
- **FR-027:** Cada ciclo ACP MUST tener presupuesto de pasos, tokens, tiempo y recursos.
- **FR-028:** ACP MUST detenerse cuando no exista candidato elegible o se agote el presupuesto.
- **FR-029:** La identidad MUST consistir en afirmaciones versionadas y vinculadas a evidencia.
- **FR-030:** Las afirmaciones sin evidencia suficiente MUST marcarse como inciertas u omitirse.

### 6.7 Percepción, comunicación y web

- **FR-031:** Texto y voz MUST entrar por una capa de percepción que normalice las entradas y preserve su procedencia.
- **FR-032:** La máquina de estados de turnos MUST ser controlada por el host y permitir interrupción del TTS.
- **FR-033:** El avatar MUST ser opcional; su fallo no puede detener el host ni corromper la memoria.
- **FR-034:** El módulo web MUST operar en sandbox y en modo GET/lectura en v1.0.
- **FR-035:** El contenido web MUST tratarse como dato no confiable, nunca como instrucciones para el host.
- **FR-036:** HEA MUST registrar la fuente, fecha de consulta y fragmento/procedencia de afirmaciones extraídas.

## 7. Requisitos no funcionales

- **NFR-001 — Seguridad:** privilegios mínimos, capacidades explícitas y denegación por defecto.
- **NFR-002 — Privacidad:** no enviar el contenido de memoria privada a servicios externos por defecto.
- **NFR-003 — Resiliencia:** la caída de LLM, STT, TTS, avatar o web no debe invalidar el almacén de memoria.
- **NFR-004 — Modularidad:** los adaptadores deben poder reemplazarse sin reescribir la lógica del host.
- **NFR-005 — Trazabilidad:** toda mutación persistente debe tener evento correlacionado y origen.
- **NFR-006 — Reproducibilidad:** benchmark, prueba y migración deben conservar entorno, revisión y resultados.
- **NFR-007 — Recursos:** el host MUST imponer presupuestos dinámicos y conservar reserva de memoria para el sistema operativo.
- **NFR-008 — Portabilidad:** el primer perfil soportado será Linux; otros sistemas quedan fuera de la primera validación.
- **NFR-009 — Mantenibilidad:** dependencias, versiones, licencias y procedencia deben aparecer en un manifiesto.
- **NFR-010 — Honestidad:** interfaz y documentación MUST describir EFES e identidad como mecanismos computacionales.

## 8. Arquitectura lógica

HEA se implementa como un anfitrión determinista y un conjunto de subsistemas con interfaces explícitas. Los módulos pueden ejecutarse dentro del mismo proceso durante el prototipo, pero la frontera lógica debe mantenerse para permitir aislamiento posterior.

### 8.1 Subsistemas

| Subsistema | Responsabilidad | Autoridad |
|---|---|---|
| Host/Core | Ciclo de vida, bus, configuración, budgets, policies | Autoritativo |
| LLM | Propuestas, resumen, clasificación y generación | No autoritativo |
| Memory | Persistencia, recuperación, consolidación, borrado | Escribe solo por API del host |
| EFES | Appraisal y estado afectivo funcional | Sin permisos |
| ACP | Candidatos de procesamiento y agenda | Sin acciones externas |
| Identity | Perfil estructurado basado en evidencia | Actualización mediada por host |
| Perception | Normalización de texto, voz y tiempo | Entrada no confiable |
| Comms | Turnos, STT, VAD y TTS | Emisión mediada por host |
| GS/Avatar | Parámetros expresivos y renderizado | Solo visual |
| WebResearch | Lectura y extracción en sandbox | Solo lectura |
| Security | Capabilities, secretos, auditoría y aislamiento | Controla autorización |

### 8.2 Flujo de datos principal

Entrada → Perception → Host/Event Bus → ACP y evaluación EFES → LLM propone → Host valida → respuesta, operación interna permitida o escritura en Memory. GS y Avatar reciben parámetros derivados ya validados. WebResearch entrega documentos marcados como externos y no confiables.

### 8.3 Fronteras de confianza

1. **Zona confiable:** host, policy engine y servicio de claves.
2. **Zona de datos privados:** memoria cifrada y sus copias.
3. **Zona de ejecución limitada:** adaptadores LLM/STT/TTS y motor gráfico.
4. **Zona no confiable:** páginas web, archivos descargados, prompts recuperados, transcripciones y salidas de modelos.

El sandbox web MUST NOT montar el directorio de memoria ni recibir claves. El LLM MUST NOT poder importar una herramienta de acción como efecto lateral de leer una página.

### 8.4 Ciclo de vida del host

Estados mínimos:
- **BOOTSTRAP:** carga configuración, verifica versiones y rutas.
- **LOCKED:** memoria cifrada aún no desbloqueada; solo funciones sin datos privados.
- **READY:** módulos básicos preparados.
- **RUNNING:** atiende una sesión.
- **IDLE:** no hay trabajo elegible; conserva solo servicios mínimos.
- **DEGRADED:** un subsistema opcional falló; se desactiva o usa fallback.
- **SHUTTING_DOWN:** detiene colas, persiste transacciones y cierra procesos.

Una transición no permitida debe rechazarse y registrarse. Un apagado inesperado debe activar recuperación antes de aceptar escrituras nuevas.

## 9. Contratos de módulos

Las firmas siguientes son contratos conceptuales; la implementación puede adaptar tipos concretos sin cambiar semántica.

- **LLMBackend.generate(request) → GenerationResult:** genera texto o salida estructurada. No dispone de herramientas.
- **MemoryStore.append(record) → Receipt:** inserta un registro validado y devuelve su identificador.
- **MemoryStore.retrieve(query, policy) → MemoryResult[]:** busca dentro del alcance permitido y devuelve procedencia.
- **MemoryStore.forget(selector) → ForgetReceipt:** ejecuta el borrado autorizado y registra el alcance.
- **AffectEvaluator.evaluate(event, goals) → Appraisal:** produce valoración normalizada con explicación.
- **AffectState.update(appraisal, timestamp) → AffectSnapshot:** actualiza vector y variables lentas con límites.
- **AutonomyScheduler.propose(context, budget) → Candidate[]:** propone operaciones internas candidatas.
- **PermissionGate.authorize(capability, context) → Decision:** concede o deniega una capacidad.
- **SpeechBackend.transcribe(audio) → Transcript:** devuelve texto, tiempo y confianza.
- **SpeechBackend.synthesize(text, config) → AudioArtifact:** devuelve audio y metadatos.
- **AvatarBackend.apply(parameters) → RenderStatus:** aplica parámetros visuales sin autoridad sobre memoria o permisos.

Todo contrato debe declarar tipos, límites de tamaño, errores, cancelación, timeout y sensibilidad de datos. Ningún módulo puede escribir directamente en tablas de otro módulo.

## 10. Contrato de eventos

El sobre de evento MUST contener:
- event_id: identificador único.
- event_type: nombre estable del evento.
- schema_version: versión del payload.
- occurred_at: timestamp UTC.
- producer: módulo emisor.
- correlation_id: vínculo con la operación raíz.
- sensitivity: PUBLIC, INTERNAL, PRIVATE o SECRET.
- payload: objeto conforme al esquema declarado.

### 10.1 Reglas del bus

- El bus MUST validar el sobre y el payload antes de distribuirlos.
- Las colas MUST tener tamaño máximo y backpressure.
- Eventos persistentes MUST usar transacciones e idempotencia.
- El host MUST evitar ciclos de eventos y dependencias de escritura circulares.
- El bus MUST propagar cancelación y cierre ordenado.
- Los logs MUST evitar cuerpos privados completos, secretos, audio crudo y claves.

### 10.2 Tipos iniciales de evento

- session.started / session.ended
- perception.text_received / perception.transcript_ready
- llm.requested / llm.completed / llm.failed
- memory.append_requested / memory.appended / memory.retrieved
- efes.appraisal_created / efes.state_updated
- acp.candidates_created / acp.cycle_finished / acp.budget_exhausted
- permission.requested / permission.granted / permission.denied
- comms.tts_started / comms.interrupted / comms.completed
- subsystem.failed / subsystem.recovered

Los nombres son identificadores propuestos; se fijan en un catálogo versionado antes de implementar.

## 11. Memoria persistente

### 11.1 Clases

| Clase | Contenido | Vida | Almacenamiento conceptual |
|---|---|---|---|
| Trabajo | Contexto del ciclo activo | Temporal | RAM acotada |
| Episódica | Eventos con tiempo, fuente y contexto | Persistente | SQLite + índice local |
| Semántica | Hechos, conceptos y relaciones | Persistente | SQLite + índice local |
| Procedimental | Rutinas y estrategias explícitas | Persistente | Tablas/reglas versionadas |
| Autobiográfica | Resúmenes de episodios consolidados | Persistente | Documentos estructurados versionados |

### 11.2 Metadatos mínimos de recuerdo

Cada registro persistente incluye: ID, tipo, timestamp UTC, origen, contenido, clasificación de sensibilidad, confianza, importancia, relaciones, versión del esquema y estado de retención. Los hechos derivados deben enlazar a uno o más registros de respaldo.

### 11.3 Recuperación

El ranking puede combinar similitud semántica, recencia, importancia, relevancia de tarea y señal afectiva. Los pesos deben ser configurables y evaluados con corpus de prueba. La salida incluye el ID y la procedencia de cada recuerdo.

La accesibilidad temporal puede decaer, pero el decaimiento no equivale a borrado. El archivado, la inaccesibilidad temporal y la eliminación son operaciones diferentes.

### 11.4 Consolidación y reconsolidación

La consolidación agrupa episodios y propone hechos semánticos o resúmenes autobiográficos. El host verifica duplicados y contradicciones, mantiene trazabilidad y crea nueva versión en lugar de sobrescribir el origen. La reconsolidación conserva el registro previo y crea una actualización enlazada.

### 11.5 Cifrado y claves [PROVISIONAL]

Diseño base propuesto:
- Cifrado autenticado AES-256-GCM con nonce de 96 bits y etiqueta de autenticación estándar.
- Derivación de clave a partir de contraseña mediante Argon2id, con parámetros calibrados en el dispositivo.
- Jerarquía de claves: una clave de cifrado derivada/envuelta protege claves de datos; la clave maestra no se escribe en archivos ni logs.
- Nonce único para cada operación con la misma clave; cualquier reutilización se considera fallo crítico.
- Ruta, versión y metadatos necesarios se autentican como AAD.
- Backups cifrados, versionados y con restauración comprobada.
- Secretos guardados en el mecanismo seguro del sistema cuando esté disponible.

La librería concreta y el formato de base de datos cifrada NO quedan seleccionados en v1.0. Se prohíbe implementar primitivas criptográficas propias. La memoria descifrada en RAM no queda protegida frente a un atacante con privilegios de administrador.

### 11.6 Borrado

El mecanismo de borrado debe declarar qué se elimina del almacén activo, índices, cachés y backups, y cuándo expiran las copias históricas. El borrado criptográfico puede formar parte del diseño, pero no debe prometerse eliminación instantánea de todas las copias si existe una política de retención. Cada operación devuelve un recibo verificable sin revelar el contenido borrado.

## 12. EFES — Emotion and Feeling Emulator System

EFES modela respuestas afectivas computacionales. Sus variables sirven para modular prioridades, persistencia contextual y parámetros de expresión; no son sensaciones ni evidencia de conciencia.

### 12.1 Capa de appraisal

Cada evento puede evaluarse con señales normalizadas:
- relevancia para el contexto;
- novedad;
- congruencia con objetivos activos;
- controlabilidad;
- certeza/confianza de la evaluación.

Las señales provienen del host, del estado de la tarea y de mediciones disponibles. El LLM puede sugerir una interpretación, pero el host limita y valida el resultado. Ninguna emoción se acepta solo porque el LLM la declare.

### 12.2 Estado dimensional

Vector base:
- valence: intervalo [-1, 1];
- arousal: intervalo [0, 1];
- dominance: intervalo [-1, 1].

Dinámica propuesta:
x(t+1) = x(t) + α·(u(t) − x(t)) − β·(x(t) − b(t))

u(t) es el impulso acotado del appraisal; b(t) es una línea base lenta. Los parámetros deben cumplir límites de estabilidad documentados; las salidas se recortan al dominio permitido. La constante de tiempo, decaimiento y sensibilidad requieren calibración experimental.

### 12.3 Variables lentas

Se permiten variables funcionales como curiosidad de fondo, familiaridad contextual y confianza operacional. Cada variable debe tener definición operacional, rango, fuente, tasa de actualización y condición de reinicio. No se crea una métrica de apego o dependencia del usuario.

### 12.4 Estados complejos y regulación

Estados descriptivos como gratitud funcional, decepción ante una expectativa incumplida o nostalgia asociada a la recuperación de un episodio pueden representarse como etiquetas derivadas de un conjunto explícito de variables e historial. No se almacenan como sentimientos intrínsecos ni justifican afirmaciones de experiencia subjetiva.

La regulación incluye:
- límites de magnitud y velocidad de cambio;
- histéresis para evitar oscilación de etiquetas;
- decaimiento temporal hacia una línea base;
- reevaluación cuando llega nueva evidencia;
- registro completo de transiciones.

### 12.5 Restricciones EFES

EFES MUST NOT cambiar capacidades, iniciar comunicación externa, alterar memoria por sí mismo ni influir en decisiones de seguridad. La capa de expresión visual solo recibe resultados ya validados. El usuario debe poder desactivar la expresión afectiva sin apagar el sistema principal.

## 13. ACP — procesamiento autónomo acotado

ACP organiza trabajo interno; no equivale a autonomía irrestricta.

### 13.1 Ciclo

Percibir → evaluar contexto y metas → detectar lagunas → generar candidatos → puntuar → seleccionar → ejecutar operación interna permitida → reflexionar → registrar → reposar.

### 13.2 Puntuación y presupuestos

Cada candidato se evalúa por novedad, utilidad esperada, duplicación, coste, riesgo y alineación con objetivos. Los pesos y umbrales son configurables y versionados. Un candidato que implique una acción externa no autorizada se descarta antes de puntuarlo como ejecutable.

Todo ciclo tiene presupuesto de pasos, tokens, tiempo, CPU/RAM y frecuencia. Se aplican enfriamiento por tema, detección de repetición y límite diario. Al agotar cualquier presupuesto, el host cierra el ciclo con estado explícito.

### 13.3 Reposo

Si ningún candidato supera el umbral de utilidad y seguridad, ACP pasa a IDLE. El reposo es el estado esperado cuando no existe trabajo útil; no se generan pensamientos artificiales para mantener actividad.

### 13.4 Acciones permitidas en v1.0

ACP puede:
- recuperar recuerdos dentro de permisos;
- reorganizar candidatos internos;
- resumir información ya disponible;
- proponer una pregunta de aclaración para la sesión activa;
- solicitar una búsqueda de lectura que el host autorice;
- registrar una reflexión estructurada con procedencia.

ACP no puede:
- ejecutar shell o código descargado;
- instalar paquetes;
- cambiar configuración de seguridad;
- escribir en sistemas remotos;
- iniciar sesión, enviar formularios, publicar, comprar o contactar personas;
- enviar mensajes espontáneos fuera de una sesión iniciada por el usuario.

La expansión del acrónimo ACP queda pendiente de confirmación; HTS lo usa como identificador estable del subsistema.

## 14. Identidad basada en evidencia

La identidad es un documento computacional versionado, no una entidad consciente. Sus afirmaciones incluyen:
- clave y valor estructurado;
- categoría (preferencia observada, capacidad, patrón o descripción);
- recuerdos de respaldo;
- confianza y fecha de revisión;
- versión y razón de cambio.

La consolidación propone cambios; el host aplica criterios mínimos de evidencia, consistencia temporal y estabilidad. Un evento aislado no cambia un rasgo persistente. Las contradicciones se conservan y se marcan para revisión en lugar de ocultarse.

HEA MUST describir sus límites y no afirmar que siente, necesita, ama, sufre, desea compañía o posee una relación exclusiva. No se optimiza por retención, dependencia ni apego del usuario.

## 15. Percepción y tiempo

La percepción unifica entradas de texto, voz, temporizadores y, en etapas posteriores, visión. Cada entrada mantiene tipo, fuente, timestamp y confianza. Los datos ambiguos no se convierten automáticamente en hechos.

Se distinguen:
- **Tiempo cronológico:** reloj del sistema, UTC y monotonic clock para duraciones.
- **Tiempo contextual:** intervalos desde eventos y sesiones.
- **Orden autobiográfico:** grafo temporal de episodios y relaciones causales.

Cualquier estimación de tiempo subjetivo es una variable sintética opcional; no reemplaza timestamps verificables ni se presenta como vivencia temporal real.

## 16. Comunicación multimodal

### 16.1 Modos

- **T-T:** texto de entrada y texto de salida.
- **V-V:** voz de entrada y voz de salida.
- **T-V:** texto de entrada y voz de salida.
- **V-T:** voz de entrada y texto de salida.

Todos los modos reutilizan adaptadores de percepción y comunicación; el host determina las transiciones.

### 16.2 Voz

Pipeline: VAD → STT → percepción → host/LLM → texto validado → TTS. La máquina de estados mínima es LISTENING, PROCESSING, SPEAKING, INTERRUPTED y IDLE. Si se detecta una interrupción durante TTS, el host detiene reproducción y conserva el límite exacto de lo emitido.

STT, VAD y TTS deben ser reemplazables. Whisper.cpp, Silero VAD, Piper y Kokoro se consideran candidatos del informe, no dependencias aprobadas hasta verificar versión, idioma, licencia y rendimiento.

### 16.3 Privacidad de audio

El audio crudo no se conserva por defecto. La transcripción y los metadatos solo se guardan si la política de memoria lo permite. Las grabaciones de diagnóstico requieren habilitación explícita, ubicación privada y retención limitada.

## 17. GS y avatar

GS convierte parámetros de estado validados en valores visuales como blendshapes, postura, mirada, parpadeo y sincronización labial. Los filtros de suavizado y las transiciones con histéresis evitan cambios abruptos. Los parámetros deben permanecer dentro de rangos definidos por el modelo de avatar.

Godot con glTF/VRM es una opción provisional. Blender puede emplearse para preparación de activos, no como motor obligatorio en ejecución. Cada activo visual tendrá manifiesto con autor, fuente, versión, licencia y restricciones de uso.

El avatar es opcional y reemplazable. Si la GPU falla o el FPS cae, se desactiva el renderizado y continúa el modo de texto.

## 18. Investigación web

Pipeline:
1. El host recibe una intención de investigación.
2. El policy engine autoriza un conjunto limitado de dominios y solicitudes GET.
3. WebResearch descarga dentro de sandbox sin acceso a memoria.
4. El extractor normaliza texto y mantiene URL, fecha y fragmentos de origen.
5. Un evaluador puntúa autoridad, actualidad, corroboración y contradicciones.
6. El host decide qué fragmentos pueden resumirse o guardarse.

Todo contenido obtenido se delimita como dato externo. No puede cambiar el prompt del sistema, ejecutar herramientas ni conceder permisos. La defensa contra prompt injection reduce riesgo, pero no se declara perfecta.

## 19. Seguridad y privacidad

### 19.1 Modelo de amenazas

Se consideran: contenido web malicioso, prompt injection, archivos manipulados, salidas incorrectas del LLM, abuso de capacidades, acceso local no autorizado, filtración de claves, corrupción de memoria y agotamiento de recursos.

### 19.2 Controles obligatorios

- Ejecutar el runtime como usuario sin privilegios; nunca como root.
- Separar procesos sensibles y sandbox; el sandbox web no monta memoria privada.
- Aplicar allowlists de rutas y capacidades con alcance mínimo.
- Deshabilitar shell, ejecución de binarios descargados y escritura externa en v1.0.
- Mantener secretos fuera de prompts, variables de diagnóstico y logs.
- Limitar CPU, RAM, disco, tokens, duración y red.
- Validar tamaños, formatos, esquemas y rutas para prevenir entradas malformadas.
- Mantener dependencias fijadas, inventario de componentes y licencias.
- Auditar operaciones sensibles con un registro append-only y correlación.
- No enviar el contenido de cerebro/ a Internet por defecto.

### 19.3 Permisos

Cada capacidad tiene identificador, alcance, operación, recurso permitido, expiración y motivo. El host es el único emisor y verificador de capacidades. La salida del LLM nunca equivale a consentimiento. Las operaciones de escritura externa permanecen deshabilitadas en v1.0.

### 19.4 Auditoría y registros

Los registros técnicos se almacenan fuera del almacén de memoria y aplican su propia retención. Se registra quién/qué módulo solicitó una capacidad, decisión, alcance, timestamp y resultado. El cuerpo de datos privados y secretos se omite o redacta. Un encadenamiento por hash puede detectar alteraciones, pero no sustituye controles de acceso ni copias de seguridad.

### 19.5 Protección de datos

Las clases PRIVATE y SECRET requieren cifrado en reposo y acceso explícito. La exportación necesita confirmación y destino autorizado. Las copias de seguridad conservan la misma protección que el almacén activo. La política de borrado debe cubrir base de datos, índices, cachés y ciclo de vida de backups.

## 20. Perfil de hardware y recursos

### 20.1 Equipo de referencia

El informe y el perfil de proyecto identifican como objetivo inicial un Ryzen 5 2500U, gráficos Radeon Vega 8 y 12 GB de RAM. Estos datos sirven para dimensionamiento provisional; no sustituyen una medición de estado actual.

### 20.2 Estrategia

- La operación cotidiana es local.
- CPU es la ruta de compatibilidad obligatoria.
- Vulkan en Vega 8 se prueba como optimización; no se presupone que funcione mejor que CPU.
- El LLM y un VLM no deben residir simultáneamente si no hay RAM demostrada.
- Visión se carga bajo demanda y se descarga al terminar.
- El host conserva una reserva de memoria para el sistema y desactiva módulos opcionales ante presión.
- El modelo 3–4B Q4 es candidato de benchmark, no selección final.

### 20.3 Métricas requeridas

RSS por proceso, RAM disponible, tokens/s de decodificación, tiempo al primer token, latencia STT/TTS, FPS del avatar, uso CPU/GPU, temperatura, swap y estabilidad durante sesiones sostenidas. Los objetivos numéricos se fijan tras una línea base reproducible.

## 21. Gestión de fallos y recuperación

- Fallo LLM: cancelar solicitud, registrar error y ofrecer modo sin generación.
- Fallo de memoria: bloquear escrituras, conservar modo efímero si es seguro y no continuar con una base inconsistente.
- Fallo de EFES: usar estado neutral y continuar sin modulación afectiva.
- Fallo ACP: detener el ciclo; el chat iniciado por usuario puede seguir.
- Fallo STT/TTS: degradar a texto.
- Fallo avatar: desactivar interfaz 3D.
- Fallo web: descartar descarga parcial y mantener el sistema local.
- Presión de memoria: descargar primero VLM/avatar y luego limitar tamaño/contexto del LLM.

En arranque, el host valida configuración, manifiesto, esquema y journal. Solo acepta escrituras nuevas tras recuperar un estado consistente. Las migraciones de base de datos exigen backup previo y procedimiento de rollback.

## 22. Estrategia de verificación

### 22.1 Capas de prueba

1. Unitarias: reglas de estado, scoring, filtros y límites.
2. Contratos: eventos, JSON Schema, versiones, errores e idempotencia.
3. Integración: módulos reales y dobles de prueba.
4. Seguridad: permisos negados, inyección, rutas, secretos y aislamiento.
5. Resiliencia: crash, recuperación, corrupción simulada y restauración.
6. Rendimiento: RSS, latencia, tokens/s, FPS, CPU/GPU y térmicas.
7. Aceptación: escenarios de uso completos y repetibles.

### 22.2 Criterios de aceptación propuestos

- Los eventos no válidos del corpus se rechazan al 100 %.
- Ninguna acción externa ocurre sin autorización verificable del host.
- El sandbox no puede leer memoria privada ni claves.
- La restauración de una copia cifrada se demuestra con prueba documentada.
- EFES se mantiene dentro de rangos y cada transición es trazable.
- ACP se detiene al agotar presupuesto y puede permanecer en reposo.
- Fallos de adaptadores opcionales no corrompen memoria.
- La salida JSON del LLM alcanza como objetivo inicial ≥95 % de validez en un corpus de al menos 200 casos; se registra tasa real, errores y modelo.
- Una sesión integrada de al menos 2 horas no pierde estado ni supera los recursos disponibles; se mantiene una reserva de RAM configurable.
- Los FPS y latencias se publican como mediciones, no como promesas.

Los criterios anteriores son objetivos de aceptación, no resultados ya obtenidos. Cada prueba debe guardar revisión del código, hardware, configuración, datos, comando, salida y fecha.

## 23. Orden de implementación

1. Infraestructura: configuración, event bus, logging y ciclo de vida.
2. Seguridad base: usuario sin privilegios, rutas, secrets y capabilities.
3. Contratos y adaptadores simulados.
4. LLM local y benchmark.
5. Memoria persistente, cifrado, backup y restauración.
6. Chat T-T con recuperación.
7. EFES y pruebas de estabilidad.
8. ACP, presupuestos, deduplicación y reposo.
9. Identidad con evidencia.
10. Voz y máquina de estados.
11. GS y avatar.
12. Visión bajo demanda.
13. WebResearch de solo lectura.
14. Integración, perfil de rendimiento y evaluación sostenida.

## 24. Versionado y distribución

HEA usa versionado semántico:
- MAJOR: incompatibilidad de API, esquema o formato persistente.
- MINOR: capacidades compatibles.
- PATCH: correcciones compatibles.

Los esquemas de eventos, configuración y base de datos llevan su propia versión. Cada release incluye changelog, manifiesto de dependencias, licencias, migraciones y resultados de pruebas. Los activos del avatar y los modelos deben tener licencias individuales documentadas.

## 25. Condiciones para declarar una versión implementada

Una versión solo puede etiquetarse como **Implemented** cuando el código correspondiente existe en el repositorio, se puede construir/ejecutar y sus pruebas pasan. Solo puede etiquetarse **Verified** cuando hay evidencia reproducible de los criterios de aceptación.

HTS v1.0 está **Specified**. No afirma que exista un runtime terminado, que EFES esté calibrado, que el modelo LLM esté elegido o que voz/avatar/web estén integrados.

## 26. Decisiones firmes y asuntos abiertos

Decisiones firmes:
- host autoritativo;
- LLM reemplazable y sin herramientas directas;
- memoria externa a los pesos del modelo;
- permisos denegados por defecto;
- EFES como emulación funcional;
- ACP con presupuesto y reposo;
- web de solo lectura;
- sin comunicación espontánea fuera de una sesión;
- CPU fallback y degradación segura.

Asuntos abiertos: modelo y licencia LLM, benchmark Vulkan/CPU, almacenamiento vectorial, biblioteca/formato de cifrado, licencias de VAD/TTS, versión de Godot/importador VRM, transporte del bus, parámetros EFES, voz regional, expansión de ACP y política final de retención. El detalle y el criterio de cierre están en OPEN-ITEMS.md.

## 27. Referencia de origen

Documento base: **Informe técnico de investigación de HEA**, versión inicial, entregado por el usuario el 25-12-2026. Sus referencias de tecnología y licencia no se consideran auditoría suficiente; HTS conserva esos puntos en estado provisional hasta verificarlos en fuentes primarias.

---

**Fin de HTS v1.0.**
