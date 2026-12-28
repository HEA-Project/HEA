# OBSOLETE PROMPT

# HEA Technical Specification (HTS)

**Versión:** 0.1.0  
**Estado:** Draft / En desarrollo  
**Proyecto:** HEA (Human Emulation Architecture)  
**Fecha:** 25 de diciembre de 2026  
**Documento de referencia:** Informe técnico de investigación v1

---

# 1. Introducción

## 1.1. Propósito

HTS establece los requisitos funcionales, técnicos y arquitectónicos necesarios para desarrollar HEA.

HEA será un sistema modular compuesto por subsistemas independientes, coordinados por un programa anfitrión determinista.

El sistema utilizará modelos de inteligencia artificial existentes como componentes sustituibles, sin depender exclusivamente de ellos para gestionar su funcionamiento interno.

## 1.2. Objetivos generales

- Implementar un núcleo cognitivo basado en LLM.
- Desarrollar memoria persistente y evolutiva.
- Implementar EFES (Emotion and Feeling Emulator System).
- Implementar ACP (Autonomous Cognitive Process).
- Desarrollar una identidad computacional evolutiva.
- Incorporar percepción temporal.
- Implementar comunicación textual y por voz.
- Incorporar un sistema de gestos (GS).
- Implementar un cuerpo virtual mediante un avatar 3D.
- Permitir exploración autónoma de información.
- Mantener seguridad, privacidad y modularidad.

## 1.3. Principios fundamentales

1. El anfitrión mantiene el control absoluto de la ejecución.
2. El LLM propone; el anfitrión valida y decide.
3. Los subsistemas se comunican mediante eventos tipados.
4. La memoria es independiente del modelo de lenguaje.
5. EFES representa estados funcionales, no emociones experimentadas.
6. La identidad se construye mediante experiencias registradas.
7. Ninguna acción externa se ejecuta sin autorización correspondiente.
8. Los componentes deben poder sustituirse sin reconstruir toda la arquitectura.

---

# 2. Arquitectura general

## 2.1. Modelo arquitectónico

HEA utilizará una arquitectura modular orientada a eventos.

El programa anfitrión será responsable de:

- Inicializar subsistemas.
- Gestionar dependencias.
- Administrar recursos.
- Validar comunicaciones.
- Gestionar permisos.
- Coordinar ciclos cognitivos.
- Gestionar errores y recuperación.
- Mantener la consistencia de los datos.

## 2.2. Subsistemas

| Identificador | Subsistema | Responsabilidad |
|---|---|---|
| CORE | Core Host | Orquestación central |
| LLM | Cognitive Engine | Procesamiento lingüístico |
| MEM | Memory System | Memoria persistente |
| EFES | Emotion and Feeling Emulator System | Emulación afectiva |
| ACP | Autonomous Cognitive Process | Procesamiento autónomo |
| ID | Identity System | Identidad computacional |
| TP | Temporal Perception | Percepción temporal |
| GS | Gesture System | Gestos y expresiones |
| COM | Communication System | Comunicación multimodal |
| AV | Avatar System | Cuerpo virtual |
| WEB | Web Research | Exploración de información |
| SEC | Security System | Seguridad y permisos |

## 2.3. Comunicación

Todos los subsistemas deberán utilizar interfaces definidas.

El transporte inicial será local y basado en mensajes estructurados.

Formato de intercambio inicial: JSON.

Cada evento deberá contener:

- Identificador único.
- Identificador del emisor.
- Identificador del destinatario o canal.
- Tipo de evento.
- Marca temporal.
- Versión del esquema.
- Carga útil.

---

# 3. Especificación del núcleo (CORE)

## 3.1. Responsabilidad

CORE constituye el punto central de ejecución de HEA.

Ningún subsistema podrá modificar directamente los datos privados de otro subsistema.

## 3.2. Requisitos funcionales

**CORE-FR-001:** Inicializar los subsistemas según sus dependencias.

**CORE-FR-002:** Administrar el ciclo de vida de cada proceso.

**CORE-FR-003:** Administrar el bus de eventos.

**CORE-FR-004:** Validar los mensajes recibidos.

**CORE-FR-005:** Administrar los presupuestos de CPU, RAM y procesamiento.

**CORE-FR-006:** Detectar fallos de subsistemas.

**CORE-FR-007:** Registrar eventos técnicos.

**CORE-FR-008:** Permitir la suspensión y reanudación controlada.

**CORE-FR-009:** Gestionar las autorizaciones de acciones externas.

## 3.3. Estados del anfitrión

- INITIALIZING
- READY
- RUNNING
- IDLE
- SUSPENDED
- RECOVERING
- SHUTTING_DOWN
- ERROR

## 3.4. Gestión de procesos

Cada subsistema deberá tener:

- Identificador.
- Estado de ejecución.
- Presupuesto de recursos.
- Tiempo máximo de operación.
- Interfaz de comunicación.
- Política de reinicio.
- Registro de errores.

---

# 4. Núcleo cognitivo (LLM)

## 4.1. Objetivo

Proporcionar capacidades de procesamiento lingüístico, generación de hipótesis, razonamiento y estructuración de información.

## 4.2. Requisitos

**LLM-FR-001:** Permitir sustituir el modelo sin modificar CORE.

**LLM-FR-002:** Admitir inferencia local.

**LLM-FR-003:** Admitir respuestas estructuradas.

**LLM-FR-004:** Permitir generar propuestas para ACP.

**LLM-FR-005:** Permitir generar candidatos de valoración para EFES.

**LLM-FR-006:** No modificar directamente la memoria persistente.

**LLM-FR-007:** No ejecutar herramientas sin autorización del anfitrión.

## 4.3. Tecnología provisional

- llama.cpp.
- Formato GGUF.
- Vulkan como backend experimental.
- CPU como alternativa.

Modelo inicial objetivo: familia de 1–4B parámetros, cuantización Q4.

La elección definitiva dependerá de benchmarks realizados en el hardware disponible.

---

# 5. Sistema de memoria (MEM)

## 5.1. Objetivo

Almacenar, recuperar, relacionar y consolidar información adquirida durante el funcionamiento de HEA.

## 5.2. Tipos de memoria

**MEM-001 — Memoria de trabajo:** información temporal del ciclo actual.

**MEM-002 — Memoria episódica:** experiencias y acontecimientos.

**MEM-003 — Memoria semántica:** conocimientos, conceptos y hechos.

**MEM-004 — Memoria procedimental:** procedimientos y estrategias.

**MEM-005 — Memoria autobiográfica:** representación narrativa derivada de experiencias consolidadas.

## 5.3. Recuperación

La recuperación deberá considerar:

- Similitud semántica.
- Antigüedad.
- Importancia.
- Relevancia afectiva.

La puntuación de recuperación será configurable.

## 5.4. Consolidación

MEM deberá permitir:

1. Identificar episodios relacionados.
2. Extraer información recurrente.
3. Proponer nuevos conocimientos semánticos.
4. Actualizar resúmenes autobiográficos.
5. Conservar la procedencia de los datos.
6. Mantener versiones anteriores.

## 5.5. Persistencia y seguridad

Tecnologías propuestas:

- SQLite.
- Índice vectorial.
- AES-256-GCM.
- Argon2id.
- Copias de seguridad cifradas.

Las operaciones de escritura deberán ser recuperables ante interrupciones inesperadas.

---

# 6. Sistema EFES

## 6.1. Definición

EFES (Emotion and Feeling Emulator System) será el subsistema encargado de mantener y actualizar estados afectivos computacionales.

Su finalidad será producir estados funcionales que puedan influir en otros procesos de HEA.

EFES no constituye evidencia de emociones reales ni de experiencia subjetiva.

## 6.2. Arquitectura interna

EFES estará dividido en tres capas:

**EFES-APPRAISAL**

Responsable de evaluar acontecimientos.

Variables iniciales:

- Relevancia.
- Congruencia con objetivos.
- Control.
- Novedad.
- Certeza.

**EFES-DIMENSIONAL**

Responsable de mantener un estado afectivo dimensional.

Vector inicial:

x = [v, a, d]

Donde:

- v: valencia.
- a: activación.
- d: dominancia.

**EFES-PERSISTENT**

Responsable de mantener variables afectivas de evolución lenta.

Ejemplos:

- Confianza computacional.
- Curiosidad de fondo.
- Estado relacional.
- Tendencias afectivas persistentes.

## 6.3. Actualización

El estado dimensional seguirá inicialmente:

x(t+1) = x(t) + α(u(t) - x(t)) - β(x(t) - b(t))

Los parámetros serán configurables y deberán someterse a pruebas de estabilidad.

## 6.4. Requisitos

**EFES-FR-001:** Recibir acontecimientos mediante eventos.

**EFES-FR-002:** Evaluar acontecimientos.

**EFES-FR-003:** Actualizar estados dimensionales.

**EFES-FR-004:** Mantener estados persistentes.

**EFES-FR-005:** Registrar cambios afectivos.

**EFES-FR-006:** Permitir persistencia mediante MEM.

**EFES-FR-007:** Proporcionar estados al sistema GS.

**EFES-FR-008:** Evitar oscilaciones inestables.

**EFES-FR-009:** Permitir inspeccionar las variables internas.

---

# 7. Proceso cognitivo autónomo (ACP)

## 7.1. Objetivo

ACP permitirá que HEA realice ciclos de procesamiento sin necesitar una solicitud inmediata del usuario.

## 7.2. Ciclo principal

PERCEPCIÓN → EVALUACIÓN → DECISIÓN → EJECUCIÓN → REFLEXIÓN.

## 7.3. Capacidades

- Generación de preguntas.
- Identificación de lagunas de conocimiento.
- Evaluación de información.
- Exploración de hipótesis.
- Recuperación de recuerdos.
- Evaluación de objetivos.
- Administración de inactividad.

## 7.4. Control de actividad

ACP deberá implementar:

- Presupuesto de operaciones.
- Presupuesto de tokens.
- Límites temporales.
- Detección de repetición.
- Enfriamiento por temática.
- Umbrales de actividad.
- Suspensión automática.

## 7.5. Inactividad

Cuando no existan candidatos que superen los umbrales establecidos, ACP deberá permanecer inactivo.

La inactividad será un estado válido y necesario.

---

# 8. Sistema de identidad (ID)

## 8.1. Objetivo

Mantener una representación computacional evolutiva de HEA.

## 8.2. Componentes

- Rasgos observados.
- Preferencias registradas.
- Historial de experiencias.
- Relaciones computacionales.
- Valores emergentes.
- Autodescripción.
- Versiones anteriores.

## 8.3. Requisitos

**ID-FR-001:** Iniciar con una identidad vacía.

**ID-FR-002:** Construir representaciones a partir de experiencias.

**ID-FR-003:** Vincular afirmaciones con recuerdos de respaldo.

**ID-FR-004:** Mantener versiones históricas.

**ID-FR-005:** Evitar cambios significativos basados en acontecimientos aislados.

**ID-FR-006:** Permitir consultar el estado de identidad.

---

# 9. Percepción temporal (TP)

## 9.1. Objetivo

Permitir que HEA represente el transcurso del tiempo.

## 9.2. Componentes

- Tiempo cronológico.
- Tiempo estimado.
- Tiempo autobiográfico.

## 9.3. Funcionalidades

- Registrar marcas temporales.
- Detectar intervalos de inactividad.
- Relacionar acontecimientos cronológicamente.
- Establecer relaciones temporales entre recuerdos.
- Generar referencias temporales narrativas.

---

# 10. Sistema de gestos (GS)

## 10.1. Objetivo

Transformar estados afectivos y señales de comunicación en parámetros visuales.

## 10.2. Entradas

- Vector dimensional EFES.
- Estado de comunicación.
- Eventos de interacción.
- Información de audio.

## 10.3. Salidas

- Expresiones faciales.
- Movimiento ocular.
- Parpadeo.
- Postura.
- Sincronización labial.

## 10.4. Requisitos

**GS-FR-001:** Recibir estados de EFES.

**GS-FR-002:** Traducir estados a parámetros visuales.

**GS-FR-003:** Suavizar transiciones.

**GS-FR-004:** Evitar cambios visuales bruscos.

**GS-FR-005:** Sincronizar movimientos labiales con audio.

---

# 11. Sistema de comunicación (COM)

## 11.1. Objetivo

Gestionar la comunicación entre HEA y el usuario.

## 11.2. Modalidades

- Texto → Texto (T-T).
- Voz → Voz (V-V).
- Texto → Voz (T-V).
- Voz → Texto (V-T).

## 11.3. Componentes

- STT.
- TTS.
- VAD.
- Gestor de turnos.
- Control de interrupciones.

## 11.4. Tecnologías provisionales

- whisper.cpp.
- Piper.
- Silero VAD, pendiente de auditoría de licencia.

## 11.5. Interrupciones

El anfitrión deberá poder detener la reproducción de audio cuando se detecte una nueva intervención del usuario.

---

# 12. Sistema de avatar (AV)

## 12.1. Objetivo

Proporcionar una representación visual tridimensional.

## 12.2. Tecnología

- Godot.
- glTF/GLB.
- VRM.
- Blender para preparación de modelos.

## 12.3. Requisitos

- Carga de modelos.
- Renderizado.
- Expresiones faciales.
- Integración con GS.
- Gestión de licencias.
- Selección y sustitución de avatares.

---

# 13. Exploración de Internet (WEB)

## 13.1. Objetivo

Permitir que HEA obtenga información de fuentes externas.

## 13.2. Pipeline

1. Búsqueda.
2. Descarga.
3. Extracción.
4. Evaluación de fuentes.
5. Comparación con memoria.
6. Registro de información y procedencia.

## 13.3. Seguridad

- Lectura externa por defecto.
- Aislamiento de descargas.
- Protección frente a prompt injection.
- Validación de fuentes.
- Registro de procedencia.
- Prohibición de ejecutar instrucciones externas.

Las acciones de escritura externa requerirán autorización humana explícita.

---

# 14. Seguridad (SEC)

## 14.1. Objetivo

Proteger la integridad, confidencialidad y disponibilidad de HEA.

## 14.2. Requisitos

- Principio de mínimo privilegio.
- Separación de procesos.
- Control de capacidades.
- Protección de secretos.
- Auditoría.
- Límites de recursos.
- Copias de seguridad.
- Recuperación ante fallos.

## 14.3. Privacidad

La memoria privada no deberá enviarse automáticamente a servicios externos.

Los registros técnicos deberán permanecer separados de los recuerdos y de la identidad.

---

# 15. Requisitos de hardware

## 15.1. Hardware de referencia

- CPU: AMD Ryzen 5 2500U.
- GPU: Radeon Vega 8.
- RAM: 12 GB.
- Almacenamiento: SSD NVMe.
- Sistema operativo: Arch Linux.

## 15.2. Restricciones

El sistema deberá gestionar los recursos compartidos de la APU.

El LLM y los modelos de visión no deberán mantenerse residentes simultáneamente.

Las cifras de consumo y rendimiento del informe de investigación son estimaciones pendientes de benchmark.

---

# 16. Estructura de software

```text
hea/
├── docs/
├── config/
├── tests/
├── cerebro/
│   ├── memoria/
│   ├── identidad/
│   ├── afecto/
│   ├── elecciones/
│   └── backups/
├── registros_tecnicos/
├── src/
│   └── hea/
│       ├── core/
│       ├── llm/
│       ├── memory/
│       ├── efes/
│       ├── acp/
│       ├── identity/
│       ├── perception/
│       ├── gs/
│       ├── comms/
│       ├── avatar/
│       ├── webresearch/
│       └── security/
├── native/
├── godot_project/
└── pyproject.toml
```

---

# 17. Metodología de desarrollo

El desarrollo se realizará por etapas.

| Etapa | Subsistema | Resultado |
|---|---|---|
| 01 | CORE | Infraestructura funcional |
| 02 | LLM | Inferencia local |
| 03 | MEM | Memoria persistente cifrada |
| 04 | COM | Comunicación textual |
| 05 | SEC | Seguridad básica |
| 06 | EFES | Emulación afectiva |
| 07 | ACP | Procesamiento autónomo |
| 08 | ID | Identidad evolutiva |
| 09 | COM | Comunicación por voz |
| 10 | GS + AV | Gestos y avatar |
| 11 | TP | Percepción temporal integrada |
| 12 | WEB | Exploración de Internet |
| 13 | Integración | Sistema completo |
| 14 | Evaluación | Pruebas de estabilidad |

Cada etapa deberá contar con pruebas unitarias, pruebas de integración y criterios verificables de finalización.

---

# 18. Gestión de versiones

La especificación utilizará versionado semántico:

MAJOR.MINOR.PATCH

- MAJOR: cambios arquitectónicos incompatibles.
- MINOR: incorporación de requisitos o subsistemas.
- PATCH: correcciones y aclaraciones.

Las modificaciones deberán documentarse.

---

# 19. Estado de esta especificación

**HTS 0.1.0 es una especificación inicial y provisional.**

Todavía no constituye una definición completa de interfaces, estructuras de datos, protocolos ni algoritmos finales.

Los siguientes elementos requieren mayor precisión:

1. Contratos JSON de cada subsistema.
2. Máquina de estados completa de CORE.
3. Esquema SQL de MEM.
4. Algoritmos definitivos de EFES.
5. Arquitectura interna de ACP.
6. Protocolo de actualización de identidad.
7. Sistema de permisos SEC.
8. Gestión de concurrencia y sincronización.
9. Presupuestos medidos de recursos.
10. Pruebas automatizadas de aceptación.

**Fin de HTS v0.1.0.**