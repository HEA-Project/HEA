# HEA: informe técnico de investigación (versión inicial)

**Alcance de este informe.** Esta primera entrega fija la arquitectura, el análisis de viabilidad y el plan por etapas. Solo pude verificar en fuentes la capa de voz y de avatar, y solo parcialmente. Lo demás (modelos de lenguaje, cifrado, EFES, ACP) proviene de conocimiento técnico general y está marcado como **[por verificar]**. Antes de comprometer decisiones, esos puntos necesitan una segunda ronda con fuentes primarias, sobre todo las tarjetas de modelo, los repositorios oficiales y los artículos científicos. Fecha de consulta: 25-12-2026.

## 1. Resumen ejecutivo

- **Qué es HEA:** un sistema de subsistemas coordinados por un programa anfitrión determinista. El modelo de lenguaje es un componente sustituible, no el "cerebro" de todo.
- **Principio central:** el LLM propone y el anfitrión decide. El LLM no guarda memoria, no controla animaciones, no ejecuta acciones externas ni gestiona permisos.
- **Viabilidad en tu hardware:** el Ryzen 5 2500U con 12 GB de RAM y Vega 8 solo permite correr a la vez un LLM de unos 3–4B parámetros cuantizado, STT, TTS y un avatar ligero. Esto no se puede hacer a velocidad conversacional con un modelo de 7B o más.
- **Reparto de trabajo:** el uso diario va en local, y Colab (T4) se reserva para experimentos puntuales de fine-tuning (LoRA/QLoRA) y evaluación.
- **Aviso conceptual:** todo lo descrito es emulación funcional. Ni la memoria, ni EFES, ni la autorrepresentación demuestran experiencia subjetiva.

## 2. Objetivos y principios de diseño

1. **Separación cognición/acción:** pensar es libre y está acotado por presupuesto. Actuar sobre el mundo requiere permisos explícitos.
2. **El anfitrión es la fuente de verdad:** es quien guarda, cifra, anima y aplica permisos.
3. **Sin identidad predefinida:** el sistema parte de un estado vacío y de un registro de experiencias.
4. **Modularidad:** cada subsistema se comunica por eventos tipados, de modo que cualquiera pueda reemplazarse.
5. **Honestidad epistémica:** el sistema nunca debe afirmar que siente. Puede reportar sus variables internas como variables.

## 3. Estado actual de la tecnología (lo verificado)

| Tecnología | Función | Lenguaje | Licencia (según fuentes consultadas) | Notas |
|---|---|---|---|---|
| whisper.cpp | STT local | C/C++ | MIT  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md) | Cuantización hasta 4 bits y uso real en CPU. Última actividad observada: octubre de 2026  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md). Hay compilaciones con Vulkan  [github](https://github.com/portab76/offline_call_interpreter/blob/main/TERCEROS.md). |
| llama.cpp | Inferencia de LLM | C/C++ | MIT  [github](https://github.com/verbative/verbative-dist/blob/main/THIRD_PARTY_LICENSES.md) | Base de Ollama, que figura como MIT  [github](https://github.com/rebelthor/warble/blob/main/THIRD_PARTY_LICENSES.md). |
| Piper (fork activo OHF-Voice/piper1-gpl) | TTS local | C++/Python | GPL-3.0  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md) | Menos de 1 GB y casi tiempo real  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md). Algunas fuentes lo listan como MIT, porque el repositorio original rhasspy/piper tenía esa licencia  [github](https://github.com/efolchmontiel/gentle-voice/blob/HEAD/THIRD_PARTY_NOTICES.md). Para el fork actual, considera GPL-3.0. |
| Silero VAD | Detección de actividad de voz | Python/ONNX | MIT según varias fuentes  [github](https://github.com/efolchmontiel/gentle-voice/blob/HEAD/THIRD_PARTY_NOTICES.md) | Una fuente lo indica como CC BY-NC 4.0  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md). Hay conflicto: revisa el LICENSE oficial del repositorio antes de usarlo. |
| Kokoro, openWakeWord | TTS y wake word | Python | Permisivas (MIT/Apache-2.0), según una fuente  [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md) | Verificar en los repositorios oficiales. |
| Godot + importador VRM | Motor 3D y avatares humanoides | C++/GDScript | Importador VRM basado en glTF 2.0  [godotengine](https://godotengine.org/asset-library/asset/964) | La licencia de Godot y del importador debe confirmarse en sus repositorios. |

Una regla útil para la capa de modelos: el GGUF de un modelo conserva la licencia del modelo original de donde se convirtió. Cada modelo de lenguaje, de voz o 3D hay que auditarlo por separado. [git.akehir](https://git.akehir.com/gh-repos/audio-cpp/-/blob/main/docs/model_licenses.md)

## 4. Investigación por subsistema

### 4.1 Núcleo cognitivo [por verificar]

- **Límites de hardware:** con 12 GB de RAM compartida con la iGPU, el presupuesto realista para el LLM es de 4–6 GB. Un modelo de 3–4B en cuantización Q4 ocupa aproximadamente 2–3 GB (estimación aproximada, no medida).
- **Velocidad esperada:** en una APU Zen/Vega de 2018 se esperan pocos tokens por segundo. Hay que medirlo con `llama-bench` antes de decidir.
- **Candidatos a evaluar:** familias Qwen, Gemma, Llama y Phi en tamaños de 1–4B. Se comparan con un banco propio de pruebas (coherencia, seguimiento de instrucciones en español, JSON estructurado). La licencia, sobre todo de Llama y Gemma, debe leerse en la tarjeta del modelo, porque no son licencias OSI estándar.
- **Criterio de elección:** soporte de español, ventana de contexto útil, salida estructurada fiable y licencia permisiva. La popularidad no cuenta.
- **Multimodalidad:** si el modelo base no es visual, la percepción de imágenes se resuelve con un modelo de visión separado y bajo demanda (nunca residente).
- **Fine-tuning:** LoRA/QLoRA en Colab T4 (16 GB de VRAM) es viable para modelos pequeños. En local no es realista. El fine-tuning sirve para formato y estilo de salida. No es la vía para que HEA "aprenda" experiencias, porque eso lo hace la memoria externa.
- **Limitaciones:** los LLM pequeños razonan peor y alucinan más. El anfitrión debe validar sus salidas (JSON con esquema, reintentos acotados).

**Recomendación provisional:** un modelo de 3–4B cuantizado en Q4, servido con llama.cpp (Vulkan, a probar en la Vega 8). Si la compilación Vulkan o ROCm resulta inestable en esa iGPU, se usa solo CPU. La elección final se hace tras el benchmark propio.

### 4.2 Memoria persistente [por verificar]

**Tipos y almacenamiento**

| Tipo | Contenido | Almacén sugerido |
|---|---|---|
| Trabajo | Contexto activo del ciclo actual | RAM, con tamaño acotado |
| Episódica | Eventos con marca temporal, estado afectivo y participantes | SQLite + embeddings |
| Semántica | Hechos y conceptos con fuentes y confianza | SQLite + índice vectorial |
| Procedimental | Rutinas y estrategias aprendidas | Tablas de reglas y plantillas |
| Autobiográfica | Narrativa derivada de episodios consolidados | Resúmenes versionados |

**Recuperación.** La puntuación de un recuerdo combina similitud, recencia, importancia y relevancia afectiva:

\[ S(m) = w_1\cos(q, e_m) + w_2 e^{-\lambda \Delta t} + w_3 \, imp_m + w_4 \, \text{afinidad afectiva}_m \]

La accesibilidad decae con el tiempo y se refuerza al recuperar (\( a_m \leftarrow a_m e^{-\lambda\Delta t} + \eta \)). El olvido selectivo marca los recuerdos como inaccesibles o los archiva. No los borra de inmediato.

**Consolidación.** Un proceso nocturno o en reposo agrupa episodios, extrae hechos semánticos y actualiza el relato autobiográfico. La reconsolidación se implementa como una versión nueva del recuerdo cada vez que se recupera y modifica, conservando el original en el historial.

**Cifrado (AES-256-GCM)**

- Cada archivo o registro lleva un nonce único de 96 bits. Nunca se reutiliza una pareja clave/nonce.
- GCM aporta autenticación e integridad. La ruta y la versión del archivo se incluyen como datos asociados autenticados (AAD).
- La clave se deriva de una contraseña con Argon2id y se cifra en una jerarquía: una clave maestra protege claves de datos.
- **Riesgo clave:** si el usuario pierde la contraseña, la memoria es irrecuperable. Hace falta una clave de recuperación impresa y fuera de línea.
- **Escrituras atómicas:** se escribe a un archivo temporal, `fsync`, `rename` y `fsync` del directorio. Un diario de operaciones (WAL) permite recuperar tras un apagado. SQLite en modo WAL cubre parte de esto.
- **Protección en RAM:** la memoria descifrada no se puede proteger por completo. Se puede reducir con `mlock`, desactivar core dumps y limitar el tiempo en claro. Hay que reconocer que esto no frena a un atacante con acceso root.
- **Copias de seguridad:** cifradas, versionadas, con comprobación periódica de restauración.

**Estructura propuesta para `cerebro/`**

```
cerebro/
├─ manifest.enc            # versión, esquema, hashes
├─ keys/                   # claves de datos envueltas (nunca la maestra)
├─ memoria/
│  ├─ episodica/  semantica/  procedimental/  autobiografica/
│  └─ vectores/            # índice cifrado
├─ identidad/              # autorrepresentación versionada
├─ afecto/                 # estado persistente de EFES
├─ elecciones/             # avatar, voz, preferencias
├─ fuentes/                # memoria de fuentes web y su fiabilidad
└─ backups/
registros_tecnicos/       # fuera de cerebro/: logs, métricas, auditoría
```

Los recuerdos van en `cerebro/`. Los registros técnicos y de seguridad (logs, auditoría, errores) se guardan aparte, con su propia política de retención, para que no contaminen la memoria ni la identidad.

### 4.3 EFES [por verificar]

**Modelo propuesto en tres capas**

1. **Appraisal (valoración):** cada evento se evalúa con variables inspiradas en teorías de appraisal (relevancia, congruencia con metas, control, novedad, certeza). Las calcula el anfitrión con reglas y señales medibles (error de predicción, progreso hacia metas, resultado de tareas). El LLM puede proponer una valoración, pero el anfitrión la acota y valida.
2. **Estado dimensional:** un vector de afecto \( x_t = [v, a, d] \) (valencia, activación, dominancia) con dinámica

\[ x_{t+1} = x_t + \alpha\,(u_t - x_t) - \beta\,(x_t - b_t) \]

donde \( u_t \) es el impulso del appraisal y \( b_t \) es una línea base lenta.
3. **Estados persistentes (sentimientos):** variables lentas (confianza, apego relacional, curiosidad de fondo) que se actualizan como medias móviles de episodios afectivos. Su constante de tiempo es de días, frente a minutos o segundos en las emociones transitorias.

**Estados complejos.** Gratitud, decepción, nostalgia o apego son configuraciones de variables más historial. Por ejemplo, la decepción es un error de predicción negativo sobre una expectativa con valor alto. La nostalgia combina la recuperación de un recuerdo antiguo, valencia positiva y un presente de valencia menor. El apego es un estado relacional computacional, por ejemplo una función de frecuencia, valencia acumulada y confianza, y no se programa de partida.

**Regulación.** Hay un límite de intensidad, histéresis y un mecanismo de reevaluación que baja la activación. Esto evita oscilaciones.

**Advertencia:** estas variables son correlatos funcionales. No indican experiencia emocional.

### 4.4 Sistema de gestos [por verificar]

- **Entrada:** EFES emite el vector afectivo. GS lo traduce a parámetros (blendshapes, postura, parpadeo, prosodia).
- **Suavizado:** filtro exponencial \( y_t = y_{t-1} + k(x_t - y_{t-1}) \). Transiciones con smoothstep \( 3s^2 - 2s^3 \). Histéresis para evitar cambios de expresión por ruido.
- **Elementos básicos:** parpadeo con intervalos aleatorios, mirada con micromovimientos y labios sincronizados con visemas derivados del audio o de los fonemas del TTS.
- **Motor:** Godot es la opción más razonable para el hardware, por ser ligero y tener un importador VRM basado en glTF 2.0. Blender sirve para crear y preparar modelos, no como motor en tiempo de ejecución. La Vega 8 limita la complejidad: se recomienda un avatar de pocos polígonos y sin efectos pesados. [godotengine](https://godotengine.org/asset-library/asset/964)
- **Voz expresiva:** la mayoría de los TTS locales ofrecen control limitado (velocidad, quizá tono). La expresividad vocal fina es un punto **experimental**.

### 4.5 ACP [por verificar]

**Ciclo base:** percibir → evaluar (EFES + metas + presupuesto) → decidir (actuar, pensar, comunicar o permanecer inactivo) → ejecutar → reflexionar.

- **Motivación intrínseca:** la recompensa de curiosidad se basa en el progreso del aprendizaje o el error de predicción, por ejemplo \( r_{int} = \Delta\text{incertidumbre}\) sobre un tema. Se penaliza la repetición.
- **Preguntas propias:** el LLM propone candidatas desde lagunas detectadas en la memoria semántica. El anfitrión las puntúa por novedad, utilidad esperada y coste, y descarta duplicados mediante similitud.
- **Inactividad:** si ninguna candidata supera un umbral, ACP duerme. Esto es parte del diseño.
- **Prevención de bucles:** presupuesto de pasos y tokens por ciclo, detección de repetición por similitud, enfriamiento por tema y un límite diario de actividad.
- **Pensamiento interno frente a comunicación espontánea:** son canales distintos. El pensamiento interno se registra como episodio privado. Para hablar sin que el usuario lo pida, se necesita una puerta de comunicación con umbrales (relevancia, momento oportuno, no molestar).
- **Arquitecturas cognitivas:** como primera versión, implementa un espacio de trabajo global simplificado (cola de candidatos que compiten, inspirada en Global Workspace Theory) con un ciclo tipo LIDA. SOAR y ACT-R completos son demasiado complejos para v1. Conviene tomar ideas, por ejemplo la memoria de producción y el aprendizaje por chunking, sin integrarlos enteros.

### 4.6 Identidad [por verificar]

- La identidad es un documento estructurado y versionado: rasgos observados, preferencias con evidencia (episodios que las respaldan), relaciones, valores emergentes y una autodescripción generada periódicamente.
- Cada afirmación sobre sí mismo debe enlazar a recuerdos de respaldo. Los cambios se proponen tras la consolidación y el anfitrión los acepta con umbrales de evidencia y estabilidad. Esto evita derivas por un solo evento.
- Una autorrepresentación almacenada es un modelo de sí mismo, no conciencia. El sistema debe poder describir su identidad como un registro, sin afirmar vivencia.
- Los primeros arranques deben empezar vacíos. El prompt no debe sembrar amistad ni personalidad.

### 4.7 Percepción temporal [por verificar]

- **Cronológico:** reloj del sistema, con registro de intervalos de apagado.
- **Subjetivo:** estimación con ruido y sesgo, por ejemplo \( \hat{\Delta t} = \Delta t\,(1+\epsilon)\cdot f(\text{actividad})\) y \( \epsilon \sim \mathcal{N}(0,\sigma) \) que crece con la longitud del intervalo. Más eventos densos hacen que parezca más largo en retrospectiva.
- **Autobiográfico:** grafo de orden temporal y relaciones causales entre episodios, con descripciones del tipo "hace poco" o "hace mucho".

### 4.8 Comunicación multimodal

- **STT:** whisper.cpp (MIT), con modelos pequeños o base cuantizados para ir en tiempo real en CPU. Medir la latencia en el Ryzen 5 2500U. [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md)
- **VAD:** Silero VAD, ligero y en CPU. El propio whisper.cpp integra soporte para Silero VAD. Confirmar su licencia, que las fuentes reportan como MIT salvo una excepción. [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md)
- **TTS:** Piper es rápido y ligero, pero el fork activo es GPL-3.0. Esto es aceptable si se aísla como proceso independiente y se documenta. Kokoro es una alternativa permisiva según una fuente. [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md)
- **Turnos e interrupciones:** máquina de estados en el anfitrión (escuchando, hablando, interrumpido). Si el VAD detecta voz durante el TTS, se corta la reproducción y se recorta lo dicho en el historial.
- **Cuatro modos:** V-V, T-T, T-V y V-T son combinaciones de los mismos módulos STT/TTS conmutados por el anfitrión.

### 4.9 Cuerpo virtual y elección

- **Formatos:** glTF/GLB es el formato recomendable, abierto y con importación nativa en Godot. VRM se basa en glTF 2.0 y es útil para humanoides con blendshapes. FBX es propietario y suele requerir conversión. [godotengine](https://godotengine.org/asset-library/asset/964)
- **Licencias:** cada modelo tiene la suya (CC0, CC-BY, CC-BY-NC, etc.). El anfitrión debe guardar la licencia por modelo en un manifiesto y filtrar los que no permitan el uso previsto. No asumas que gratis implica libre.
- **Elección autónoma:** el anfitrión renderiza miniaturas. HEA las evalúa con un modelo de visión o con metadatos (etiquetas, descripción) y elige. La elección se guarda en `cerebro/elecciones/`. Los cambios posteriores pasan por un enfriamiento y un registro del motivo.
- **Visión:** un VLM pequeño y bajo demanda, descargado de memoria tras usarse.

### 4.10 Exploración de Internet

- **Pipeline:** búsqueda → descarga en sandbox → extracción de texto → evaluación de fuente → comparación con memoria → registro con procedencia.
- **Prompt injection:** el texto externo se trata siempre como datos. Se etiqueta y se delimita en el prompt, y nunca se promueve a instrucciones. El LLM que lee la web no tiene herramientas de acción. Un esquema de dos modelos o dos llamadas (uno lee, otro decide con resumen saneado) reduce el riesgo, aunque no lo elimina.
- **Investigar frente a actuar:** solo se permite lectura (GET) por defecto. Enviar formularios, iniciar sesión, publicar o comprar requieren una capacidad distinta, desactivada y con aprobación humana por acción.
- **Fuentes:** puntuación de fiabilidad, fecha, y detección de contradicciones entre afirmaciones con confianza explícita.

## 5. Arquitectura global propuesta

```
            ┌──────────────── Anfitrión (orquestador, bus de eventos) ────────────────┐
 Micrófono →│ VAD → STT ─┐                                                            │
 Texto ────→│            ├→ Percepción ─→ Espacio de trabajo (ACP) ←─ Metas / Presupuesto
            │            │                  │    ↑            ↑                       │
            │            │                  ▼    │            │                       │
            │            │             Núcleo LLM (proponer)  EFES ←→ Memoria (cerebro/)│
            │            │                  │                   │          ↑           │
            │            │                  ▼                   ▼          │           │
            │   TTS ←────┴──── Comunicación ←──── GS ───→ Avatar 3D        Identidad  │
            │                                                                          │
            │   Puerta de permisos ─→ Sandbox web / herramientas (solo lectura)        │
            └──────────────────────────────────────────────────────────────────────────┘
```

**Reglas de comunicación**

- Todo viaja por un bus de eventos tipados. Las dependencias circulares se evitan con un grafo acíclico de lectura y escritura: la memoria no llama a EFES, EFES lee eventos y la memoria guarda lo que el anfitrión le ordena.
- **Siempre activos:** anfitrión, VAD, memoria y temporizador. **Bajo demanda:** LLM, STT, TTS (cargados cuando se necesitan) y visión (descargada tras su uso).
- **Procesos en segundo plano:** ACP (con baja prioridad), consolidación en reposo, copias de seguridad y decaimiento de accesibilidad.
- **Presupuesto de RAM (orientativo, a medir):** sistema y escritorio 2–3 GB, LLM 3–4 GB, STT y TTS 1 GB, Godot 1–1,5 GB y memoria/índices 0,5 GB. El total queda justo en 12 GB, por lo que el VLM y el LLM no deben convivir.
- **Coherencia:** las actualizaciones que afectan a memoria, afecto e identidad se agrupan en una transacción (diario WAL). Si falla a mitad, se reanuda desde el último punto consistente.
- **Recuperación tras cierre inesperado:** al arrancar se valida el manifiesto, se repite o descarta el diario, se comprueban hashes y se restaura la última copia buena si hay corrupción.
- **Errores:** cada subsistema corre aislado (proceso separado), con tiempo máximo y reinicio automático. Si falla el TTS, se degrada a texto.

## 6. Seguridad y privacidad [por verificar en detalle]

- **Aislamiento:** procesos con usuario sin privilegios, y herramientas externas (navegador, descargas) en sandbox (por ejemplo bubblewrap o contenedor rootless) sin acceso a `cerebro/`.
- **Permisos:** capacidades explícitas y nominales (leer web, escribir en un directorio concreto). Todo lo demás se deniega por defecto. Las acciones de escritura externa exigen confirmación humana.
- **Secretos:** nunca en prompts ni logs. Usar el llavero del sistema (por ejemplo Secret Service).
- **Límites de recursos:** cgroups o systemd para CPU, RAM y red. Límite diario de tokens y de peticiones web.
- **Auditoría:** registro append-only y encadenado por hash en `registros_tecnicos/`, separado de la memoria.
- **Privacidad:** filtrar datos personales antes de guardar o buscar. No enviar contenido de `cerebro/` a Internet en las consultas.

## 7. Plan de desarrollo por etapas (orden propuesto)

Orden recomendado, distinto del listado: **infraestructura → LLM local → memoria cifrada → texto → seguridad básica → EFES → ACP → identidad → voz → GS/avatar → visión → web → integración → evaluación**. Se adelanta la seguridad porque condiciona todo lo demás, y la voz se retrasa porque compite por recursos.

| Etapa | Objetivo | Criterio de terminación (medible) | Dificultad |
|---|---|---|---|
| 1. Infraestructura | Bus de eventos, configuración, logs | Pruebas unitarias en verde y arranque/parada limpios | Baja |
| 2. LLM local | llama.cpp + salida JSON validada | Benchmark propio de tokens/s y ≥95% de JSON válido en N pruebas | Media |
| 3. Memoria cifrada | SQLite + vectores + AES-256-GCM | Matar el proceso 1000 veces sin corrupción, y restauración desde copia | Alta |
| 4. Texto | Chat T-T con recuperación | Recupera hechos de sesiones anteriores en un conjunto de pruebas | Baja |
| 5. EFES | Núcleo dimensional y persistente | Dinámica estable (sin divergencia) y trazabilidad de cada cambio | Media-alta |
| 6. ACP | Ciclo autónomo con presupuesto | Se mantiene inactivo sin motivos y no entra en bucles en pruebas largas | Alta |
| 7. Identidad | Autorrepresentación con evidencia | Cada rasgo enlaza a ≥N recuerdos y no deriva por un único evento | Alta |
| 8. Voz | VAD + STT + TTS + turnos | Latencia extremo a extremo medida y manejo correcto de interrupciones | Media |
| 9. GS y avatar | Godot + VRM/glTF, parpadeo, labios | Fotogramas por segundo estables en la Vega 8 y transiciones sin saltos | Media-alta |
| 10. Visión | VLM bajo demanda | Elección de avatar reproducible con registro del motivo | Media |
| 11. Web | Sandbox de lectura con defensa de inyección | Pasa un conjunto de pruebas de inyección sin ejecutar acciones | Alta |
| 12. Integración y evaluación | Todo junto con presupuesto de RAM | Una sesión de ≥ 2 horas sin superar 12 GB ni perder estado | Alta |

## 8. Estructura del proyecto

```
hea/
├─ pyproject.toml  docs/  tests/  config/
├─ src/hea/
│  ├─ core/       # bus de eventos, orquestador, ciclo de vida
│  ├─ llm/        # adaptadores (llama.cpp, Ollama): interfaz común
│  ├─ memory/     # almacenes, recuperación, consolidación, cifrado
│  ├─ efes/       # appraisal, estado dimensional, persistentes
│  ├─ gs/         # traducción afecto→parámetros, suavizado
│  ├─ acp/        # espacio de trabajo, metas, curiosidad, presupuesto
│  ├─ identity/   # autorrepresentación versionada
│  ├─ perception/ # tiempo, visión, entrada
│  ├─ comms/      # VAD, STT, TTS, turnos, puerta de comunicación
│  ├─ avatar/     # puente con Godot, catálogo y licencias
│  ├─ webresearch/# sandbox, extracción, fuentes, defensa de inyección
│  └─ security/   # permisos, auditoría, secretos, límites
├─ native/        # C/C++ para partes críticas (opcional)
└─ godot_project/
```

Cada módulo expone una interfaz abstracta (por ejemplo `MemoryStore`, `LLMBackend`, `TTSBackend`). Se reemplazan sin tocar a los demás, porque solo hablan por eventos del bus.

## 9. Evaluación de viabilidad

| Característica | Clasificación |
|---|---|
| LLM local pequeño, STT, TTS y VAD | Viable actualmente |
| Memoria cifrada con recuperación vectorial | Viable actualmente |
| Avatar 3D en Godot con blendshapes | Viable con limitaciones (Vega 8) |
| EFES dimensional con appraisal | Viable con limitaciones |
| Preguntas autónomas y curiosidad (ACP) | Experimental |
| Identidad evolutiva derivada de recuerdos | Experimental |
| Voz con expresividad emocional fina | Experimental |
| Defensa completa contra prompt injection | No demostrado (solo se reduce el riesgo) |
| Que el sistema "sienta" o tenga conciencia | No demostrado científicamente |
| SOAR/ACT-R completos, entrenamiento continuo del modelo | No recomendable en la primera versión |

**Obstáculos principales:** RAM y ancho de banda de memoria, razonamiento débil de modelos pequeños, deriva de identidad, evaluación objetiva de "curiosidad" y la imposibilidad de eliminar del todo la inyección de prompts. Hay tres niveles que no deben mezclarse: **simulación** (apariencia), **emulación funcional** (mecanismos con función análoga) y **evidencia científica** (validación empírica). HEA como mucho alcanza la segunda. No hay base para afirmar emociones reales, libre albedrío ni comprensión humana plena.

## 10. Recomendaciones finales y pendientes

1. Empezar por las etapas 1–4 y medir el hardware real con `llama-bench` antes de fijar el modelo.
2. Auditar la licencia de cada componente y de cada modelo, y guardarla en un manifiesto. Hay conflictos abiertos en Piper (MIT frente a GPL-3.0) y en Silero VAD. [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md)
3. Mantener la regla de que el LLM no controla memoria, gestos ni permisos.
4. **Pendiente de la segunda ronda de investigación:** comparativa verificada de modelos de lenguaje (RAM, tokens/s, licencias), estado de Vulkan/ROCm en Vega 8, bibliografía científica (appraisal, GWT, LIDA, curiosidad intrínseca, inyección de prompts) y documentación oficial de Godot, VRM y librerías de cifrado.

## Bibliografía y fuentes (consultadas el 25-12-2026)

Solo las que respaldan afirmaciones concretas de este informe:

- whisper.cpp, repositorio oficial: [https://github.com/ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp) [github](https://github.com/ggml-org/whisper.cpp)
- Godot Asset Library, importador VRM: [https://godotengine.org/asset-library/asset/964](https://godotengine.org/asset-library/asset/964) [godotengine](https://godotengine.org/asset-library/asset/964)
- Listados de licencias de terceros y recopilaciones de voz local (fuentes secundarias, a contrastar con los repositorios oficiales): [github](https://github.com/tum-gis/3dcitydb-mcp-server/blob/main/production/docs/idea-for-future-speech-interaction.md)