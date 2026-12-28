# EFES — Fundamento del primer modelo computacional v0.1

**Estado:** fundamento técnico implementado por fases P0–P13; revisable  
**Versión del software HEA:** 1.19.0  
**Versión conceptual EFES:** 0.1  
**Implementación:** P0–P13 implementadas con pruebas de software; P12 define el protocolo A/B/C, pero no equivale a validación psicológica empírica

## 1. Decisión arquitectónica recomendada

Se recomienda construir el primer modelo EFES con esta combinación:

- **Appraisal como mecanismo de evaluación de eventos.**
- **Component Process Model como arquitectura de componentes y evolución temporal.**
- **Red de componentes como representación de interacciones y coexistencia.**
- **Afecto dimensional como estado continuo auxiliar.**
- **Categorización contextual como capa descriptiva y revisable.**
- **Tendencias motivacionales como propuestas internas, sin autoridad de ejecución.**

No se recomienda codificar una lista cerrada de emociones básicas como programas universales ni hacer que el LLM genere directamente un estado emocional final.

## 2. Límites generales

EFES representa variables y procesos computacionales definidos por ingeniería. Sus datos describen el estado del software, no una vivencia privada.

El módulo no:
- afirma tener sentimientos o experiencia consciente;
- diagnostica emociones de la persona usuaria;
- interpreta texto libre del usuario como prueba de su estado emocional;
- inventa señales fisiológicas;
- concede permisos ni invoca herramientas;
- ejecuta tendencias motivacionales;
- cambia políticas del Host.

El Host sigue siendo la autoridad sobre ciclo de vida, presupuesto, memoria, seguridad y capacidades.

## 3. Pipeline conceptual

~~~text
AffectiveEvent
     |
     v
Context Snapshot
     |
     v
Independent Modulators
     |
     v
Appraisal Core
     |
     +-----------------------------+
     |                             |
     v                             v
Core Affect                 Emotion Components
(dimensions)                (overlapping graph)
     |                             |
     +--------------+--------------+
                    |
                    v
             Mood Dynamics
                    |
                    v
         Motivational Tendencies
                    |
                    v
           Regulation / Update
                    |
                    v
            Affective Context
                    |
             +------+------+
             |             |
             v             v
   Representation     Expression Adapter
   (functional)       (optional avatar/voice)

All persistent writes and external actions remain Host-controlled.
~~~

Este diagrama es un orden lógico para el prototipo, no una afirmación de que los procesos humanos ocurran siempre en una única secuencia lineal. Deben admitirse reevaluaciones y bucles de retroalimentación explícitos.

## 4. Contrato de evento de entrada

La primera interfaz de appraisal debería aceptar eventos estructurados, no conversaciones completas.

### AffectiveEvent — campos conceptuales

| Campo | Propósito |
|---|---|
| event_id | Identificador opaco y seguro |
| event_type | Tipo de evento declarado por el subsistema de origen |
| source | Identificador del módulo que produce el evento |
| occurred_at | Marca temporal del acontecimiento |
| received_at | Momento en que EFES recibió el evento |
| payload | Datos estructurados permitidos y limitados |
| provenance | Referencia al origen y al proceso de obtención |
| trust_level | Clasificación de confianza del origen |
| schema_version | Versión del contrato |

El payload debe tener un esquema específico por event_type. Debe rechazarse el contenido que exceda límites de tamaño, contenga campos inesperados o intente introducir instrucciones de autoridad.

Los datos de visión, audio, memoria o LLM seguirán siendo datos no confiables hasta que sus respectivos subsistemas y el Host los validen. El texto literal, imágenes y transcripciones no se copiarán a eventos de appraisal si una referencia estructurada es suficiente.

## 5. Appraisal Core

El núcleo de evaluación convierte un evento validado en un perfil de evaluaciones, no en una emoción categórica inmediata.

### Dimensiones iniciales propuestas

| Dimensión | Intervalo conceptual | Significado |
|---|---|---|
| goal_relevance | 0..1 | Relación con objetivos activos |
| novelty | 0..1 | Novedad o inesperabilidad |
| goal_congruence | -1..1 | Facilita u obstaculiza un objetivo |
| expected_consequences | estructura | Consecuencias plausibles e intervalo temporal |
| agency_attribution | categoría + confianza | Fuente causal, si es conocida |
| controllability | 0..1 | Control estimado sobre el resultado |
| coping_potential | 0..1 | Capacidad funcional de adaptarse |
| normative_significance | -1..1 o desconocido | Relación con compromisos o reglas explícitas |
| certainty | 0..1 | Calidad/certeza de la evaluación |

Estos intervalos son convenciones de interfaz propuestas, no escalas psicológicas validadas. Algunas dimensiones, como agencia o consecuencias, pueden requerir estructuras categóricas en lugar de un único número.

Cada evaluación debe incluir:
- valor;
- confianza en la estimación;
- origen o evidencia;
- estado: observado, derivado, inferido o desconocido;
- versión de la regla/modelo que la produjo;
- instante de evaluación.

### Reglas obligatorias

1. Desconocido no significa cero, neutral o falso.
2. Confianza no equivale a verdad.
3. Una inferencia del LLM no equivale a observación.
4. La ausencia de una dimensión no se rellena silenciosamente.
5. Las evaluaciones pueden actualizarse si llega nueva evidencia.
6. No debe existir un único peso fijo presentado como verdad psicológica universal.
7. Los parámetros experimentales deben tener nombre, versión y justificación.

## 6. Modulators — factores que influyen en la evaluación

Cada modulador será un componente independiente que modifica una parte definida del proceso mediante un contrato explícito.

### Contrato conceptual de Modulator

| Campo | Propósito |
|---|---|
| modulator_id | Identificador estable |
| version | Versión del módulo |
| inputs | Tipos de información permitidos |
| target_dimensions | Dimensiones de appraisal que puede modular |
| transformation | Transformación acotada y documentada |
| uncertainty_effect | Efecto sobre confianza/incertidumbre |
| provenance | Evidencia, fuente o supuesto |
| enabled | Activación explícita por configuración |

Un modulador no podrá cambiar de forma oculta todas las dimensiones ni modificar el Host.

### Candidatos para investigación

- ActiveGoalsModulator: prioridades y metas internas declaradas.
- MoodContextModulator: estado de ánimo computacional previo.
- ContextModulator: contexto de tarea, entorno y relaciones entre eventos.
- ExpectationModulator: expectativas respaldadas por datos disponibles.
- CognitiveStateModulator: estado interno de procesamiento cuando exista una definición verificable.
- NormsModulator: compromisos y reglas explícitas del sistema.

Los módulos que no se hayan investigado no se crearán solo por tener un nombre. Un modulador de fatiga, por ejemplo, no debe codificarse hasta definir qué significa fatiga computacional y por qué sus indicadores son pertinentes.

## 7. Estado dimensional auxiliar

Se recomienda conservar valencia y activación como dimensiones de estado continuo. Pueden representar dirección hedónica y activación funcional del modelo, sin ser la explicación completa de un episodio.

### Tratamiento del prototipo existente

HEA 1.5.0 expone un AffectVector con valence, arousal y dominance. Esta interfaz debe conservarse hasta una migración aprobada.

- valence y arousal podrán estudiarse como representación bidimensional de core affect;
- dominance se mantendrá como variable experimental asociada a control percibido;
- no se afirmará que el vector actual es una medición validada del afecto humano;
- se investigará si dominance debe convertirse en appraisal/coping metadata en una versión futura.

La compatibilidad de software tiene prioridad sobre un cambio rápido de nomenclatura. Cualquier separación de campos requerirá una nueva versión de contrato y pruebas de migración.

## 8. Emotion Graph — episodios y componentes

En vez de una variable única llamada current_emotion, se propone mantener episodios con componentes conectados.

### Tipos de nodos candidatos

- appraisal: resultado de una evaluación;
- affect: dimensión continua;
- cognition: hipótesis o interpretación estructurada;
- motivation: tendencia de acción;
- expression: estado de salida expresiva opcional;
- regulation: proceso de actualización o modulación;
- context: factor que cambia la relación entre otros nodos.

No se incluyen nodos de fisiología humana ni de sentimiento fenomenológico como si fueran variables disponibles en HEA. La representación integrada puede registrarse como un nodo funcional, con una declaración clara de su alcance.

### Tipos de aristas

Cada arista tendrá:
- source_node y target_node;
- dirección;
- tipo de relación;
- fuerza o parámetro si el modelo lo necesita;
- retardo o escala temporal, si aplica;
- estado epistemológico: hipótesis, supuesto de ingeniería o relación evaluada;
- fuente o justificación;
- versión de modelo.

En la primera implementación, las aristas se definirán en perfiles revisados y versionados. No se habilitará aprendizaje arbitrario de la topología a partir de chat.

### Episodios concurrentes

El sistema podrá mantener más de un episodio activo. Los episodios podrán compartir componentes y tener valencias diferentes. La selección de una etiqueta descriptiva no debe destruir los componentes subyacentes ni forzar exclusividad.

Las etiquetas (p. ej. miedo, alivio o frustración) serán categorías descriptivas asociadas a perfiles parciales, acompañadas de confianza e incertidumbre. No activarán por sí solas una respuesta universal.

## 9. Mood Dynamics

El estado de ánimo computacional será distinto de los episodios. Debe tener:
- estado dimensional o perfil resumido;
- fuente de actualización;
- dinámica temporal propia;
- reglas de decaimiento o recuperación justificadas;
- interacción explícita con appraisal, si esa interacción se implementa;
- límites de persistencia y memoria.

No se fijará una duración universal para emoción y estado de ánimo. La duración será una propiedad medida del modelo y sus escenarios de prueba.

## 10. SentimentDisposition

Una disposición afectiva será dirigida a una entidad/objeto identificado por un ID seguro, no a una persona usuaria por defecto. Su esquema necesitará:
- target_ref;
- tipo de disposición;
- evidencia autorizada;
- confianza;
- intervalo temporal;
- versión y procedencia;
- reglas de actualización y caducidad.

No se implementará como apego, dependencia, exclusividad o vínculo emocional artificial. Las asociaciones deben ser explicables, revisables y eliminables bajo la política de memoria.

## 11. FeelingRepresentation

Se propone un objeto integrado que reúna:
- eventos relacionados;
- appraisal vigente;
- estados dimensionales;
- episodios activos;
- tendencias motivacionales;
- cambios temporales;
- incertidumbre y procedencia.

Este objeto es una representación computacional funcional. No es una experiencia subjetiva ni demuestra conciencia. Su nombre podrá cambiar si produce ambigüedad semántica; AffectiveRepresentation es una alternativa más explícita.

## 12. MotivationalTendency y separación de acciones

Una tendencia motivacional describe una prioridad o preparación interna, como explorar, conservar recursos, esperar, revisar una hipótesis o solicitar más información.

No contiene una función de ejecución. La estructura debe producir una propuesta tipada que el Host pueda ignorar, posponer o someter a autorización. No se deriva permiso alguno de una intensidad afectiva.

## 13. Expresión y GS

Los módulos GS/avatar y voz serán consumidores de salidas expresivas acotadas. La expresión se separa de la generación del estado:
- el estado interno no exige que el avatar lo manifieste;
- la misma categoría puede tener varias expresiones;
- no se asume que la expresión es universal;
- el renderer no escribe estados de vuelta a EFES sin una interfaz explícita;
- la expresión no se presenta como prueba de sentimiento subjetivo.

## 14. Evaluación y pruebas iniciales

### Pruebas de contrato
- Campos inesperados, IDs inseguros, valores no finitos y tipos erróneos.
- Estado desconocido e inferido.
- Procedencia ausente o inválida.
- Versionado y serialización.

### Pruebas dinámicas
- Reappraisal cuando cambia una dimensión.
- Coexistencia de episodios.
- Solapamiento de nodos.
- Decaimiento de episodios y mood en escalas diferenciadas, sin duraciones humanas prefijadas.
- Resistencia a ciclos de retroalimentación inestables.

### Pruebas de moduladores
- Prueba con módulo habilitado y deshabilitado.
- Confirmar que solo afecta las dimensiones declaradas.
- Prueba de ablación para separar la contribución de cada factor.
- Confirmar propagación de incertidumbre.

### Pruebas de autoridad
- Ninguna tendencia puede ejecutar ACP, herramientas o acciones externas.
- Ningún output de LLM modifica memoria o estado sin pasar los contratos.
- EFES no concede permisos ni cambia políticas.

### Criterios separados
Aprobar pruebas unitarias demuestra corrección del código dentro de sus supuestos; no demuestra validez psicológica. La validación empírica requiere un diseño de investigación separado.

## 15. Fases de prototipado sugeridas

**P0 — Contratos:** implementado en HEA 1.6.0; contratos tipados de evento, appraisal, evidencia, incertidumbre y versiones.  
**P1 — Appraisal Engine:** implementado en HEA 1.7.0; esquema de dimensiones, evaluadores tipados, observaciones, incertidumbre y diagnósticos.  
**P2 — Episodio mínimo:** implementado en HEA 1.8.0; componentes tipados, procedencia y ciclo de vida inmutable.  
**P3 — Coexistencia y red:** implementado en HEA 1.9.0; episodios concurrentes y relaciones tipadas en un grafo inmutable.  
**P4 — Core Affect y Mood Dynamics:** implementado en HEA 1.10.0 con valencia/activación, proyección configurable y filtro de fondo independiente.  
**P5 — Motivación:** implementado en HEA 1.11.0 como reglas tipadas que emiten tendencias internas no ejecutables. No incluye arbitraje ni acciones.  
**P6 — Arbitraje de propuestas:** implementado en HEA 1.12.0; reglas de conflicto versionadas y resultados seleccionados/suprimidos/caducados, sin ejecución ni ACP.  
**P7 — Proposal Review Inbox:** implementado en HEA 1.13.0 como bandeja efímera, con lista blanca y estados de revisión no ejecutivos.  
**P8 — Integración Host controlada:** implementado en HEA 1.14.0 mediante un módulo del ciclo de vida Host, credenciales bearer de corta duración, capacidades exactas de PermissionGate y marcas de tiempo controladas por Host. La aplicación anfitriona debe autenticar a sus usuarios y proteger la entrega del token; no se incluye OIDC/SSO/MFA. ACKNOWLEDGED nunca es autorización de acción; ACP queda fuera.  
**P9 — Evaluación:** implementada en HEA 1.15.0 como matriz de regresión sintética para repetibilidad, UNKNOWN, grafo inmutable, estabilidad de mood, ablación, TTL y revisión no ejecutiva. No es validación psicológica.

No se recomienda iniciar el entrenamiento QLoRA para enseñar emociones hasta que los contratos funcionales de EFES estén definidos. El LLM es un componente lingüístico/cognitivo reemplazable, no el lugar donde deben codificarse los estados afectivos persistentes.

## 16. Estado final de esta propuesta

Esta arquitectura es una recomendación técnica revisable derivada de COMPARATIVE-REVIEW-v0.1.md. P0–P9 están implementadas en HEA 1.6.0–1.15.0 con pruebas de software. P8 integra P7 al Host mediante un adaptador opcional y de revisión solamente. La credencial revisora demuestra posesión de un token emitido por código de confianza, no una identidad humana verificada por HEA. La bandeja es RAM-only y no tiene persistencia duradera.

P9 demuestra invariantes del código en escenarios sintéticos; no valida científicamente parámetros o categorías y no demuestra que HEA experimente fenómenos subjetivos. El motor legado efes-affect-v1 se conserva, y EFES no ejecuta acciones ni otorga permisos.
