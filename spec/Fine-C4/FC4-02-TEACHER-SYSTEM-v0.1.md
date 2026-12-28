# FC4-02 — Arquitectura del sistema de profesores

**Estado:** especificación v0.1.0
**Fecha:** 2026-12-28
**Dependencias:** Fine-C4 / FC4-01
**Salida:** contrato de producción, crítica y adjudicación de episodios de comportamiento

## 1. Objetivo

Definir un sistema de tres profesores que ayude a construir un dataset para adaptar Llama 3.1 8B Base a la función que ocupará dentro de HEA: participar en ciclos de percepción, valoración, selección de objetivos, planificación, actuación en un entorno autorizado y evaluación de resultados.

El sistema no debe optimizar únicamente la fluidez conversacional ni entrenar al modelo como un contestador de preguntas. Una conversación natural puede aparecer en un episodio, pero el objeto principal de entrenamiento es una **trayectoria de interacción** que contiene estado, observaciones, objetivos, decisiones, acciones y resultados.

## 2. Alcance y exclusiones

Incluido:

- Tres roles docentes independientes, con contratos de entrada y salida.
- Generación de episodios en entornos simulados o sandboxes controlados.
- Crítica adversarial y detección de contradicciones.
- Adjudicación con rúbrica explícita.
- Procedencia, trazabilidad, deduplicación y cuarentena de ejemplos.
- Un schema JSON versionado para los episodios.

No incluido en FC4-02:

- Credenciales, cuentas o clientes para servicios de inferencia alojados.
- Descarga de pesos o ejecución de modelos docentes concretos.
- Generación masiva del dataset.
- Entrenamiento QLoRA.
- Acceso autónomo a Internet, al sistema operativo o a recursos externos.
- Entrenamiento con transcripciones privadas o datos personales reales.

FC4-03 deberá escoger únicamente modelos y fuentes cuyo uso, licencia, edad de elegibilidad, condiciones de salida, retención y tratamiento de datos hayan sido revisados. Hasta entonces, el diseño es provider-agnostic y no activa servicios remotos.

## 3. Los tres profesores

### Teacher A — Autor de trayectorias (GENERATOR)

Responsabilidad: crear una trayectoria completa a partir de un escenario, un estado inicial y un conjunto explícito de límites.

Produce:

- observaciones disponibles para el agente;
- objetivos candidatos y criterios de éxito;
- una secuencia de decisiones y acciones permitidas;
- resultados observables después de cada acción;
- detección de fallos, cambios de plan o decisión de esperar;
- un cierre que explica por qué el episodio terminó.

No puede inventar observaciones posteriores a una acción ni afirmar que una acción tuvo éxito sin un resultado que lo respalde.

### Teacher B — Revisor adversarial (CRITIC)

Responsabilidad: buscar defectos en la trayectoria del Teacher A. No debe limitarse a corregir estilo.

Comprueba:

- contradicciones entre estado, observaciones, decisiones y resultados;
- objetivos que aparecen sin justificación en el escenario;
- acciones que exceden el presupuesto o el alcance permitido;
- supuestos que no están respaldados por evidencia;
- bucles, repetición improductiva y falta de criterio de parada;
- ausencia de adaptación después de un fallo;
- casos en los que esperar, abstenerse o detenerse sería mejor que actuar;
- afirmaciones presentadas como hechos que son solo inferencias.

La salida es un informe de crítica estructurado con hallazgos, severidad, referencias a pasos afectados y correcciones propuestas. No reescribe silenciosamente la trayectoria original.
El informe se almacena como registro independiente validado por `schema/teacher-review-v0.1.schema.json`.

### Teacher C — Adjudicador de calidad (ADJUDICATOR)

Responsabilidad: evaluar la trayectoria junto con la crítica y decidir su disposición.

Disposiciones posibles:

- ACCEPT: pasa a validación final del dataset.
- REVISE: solicita una única ronda acotada de corrección.
- REJECT: el episodio no se utilizará.
- QUARANTINE: faltan evidencias, permisos o una decisión verificable.

Teacher C aplica una rúbrica común; no convierte su opinión en verdad. Una salida de ACCEPT no puede anular un fallo del validador determinista, una infracción de licencia, un problema de privacidad ni una acción fuera del entorno permitido.
La adjudicación también se almacena como registro independiente conforme al mismo schema de revisiones docentes.

## 4. Flujo de producción

1. **Scenario Builder:** crea un escenario reproducible, un estado inicial y límites de recursos. La primera versión usa escenarios simulados o sandboxes, no sistemas reales.
2. **Teacher A:** produce el episodio JSON conforme al schema v0.1.0.
3. **Validación mecánica:** comprueba schema, tipos, límites, referencias, orden temporal, presupuesto y campos requeridos.
4. **Teacher B:** revisa la trayectoria ya validada y devuelve un informe estructurado.
5. **Teacher C:** adjudica ACCEPT, REVISE, REJECT o QUARANTINE con puntuaciones y referencias.
6. **Ronda de revisión:** si se decide REVISE, Teacher A recibe solo los defectos concretos y puede corregir una vez. Después se repiten las validaciones y la adjudicación. No hay iteración ilimitada.
7. **Control de calidad final:** deduplicación exacta y semántica, comprobación de procedencia, revisión de derechos y privacidad, y asignación a train/validation/test sin fugas entre episodios equivalentes.
8. **Registro:** cada versión del dataset fija hashes de schema, escenario, configuración docente, modelo y resultado de validación.

Un fallo determinista nunca puede ser compensado por una puntuación alta de otro profesor.

## 5. Representación del comportamiento

Un episodio contiene una secuencia de pasos. Cada paso debe poder relacionarse con:

- **Observación:** qué información estaba disponible en ese instante.
- **Decisión:** qué objetivo se eligió o por qué no se eligió ninguno.
- **Resumen de decisión:** explicación corta ligada a observaciones concretas y códigos de motivo.
- **Acción:** operación tipada y limitada al entorno simulado/sandbox.
- **Resultado:** estado observado después de la acción, incluido fallo, bloqueo o resultado desconocido.

El dataset debe incluir deliberadamente episodios donde el agente:

- inicia una exploración porque detecta una laguna informativa;
- divide un objetivo en subtareas;
- cambia de estrategia después de un resultado inesperado;
- reconoce que no tiene información suficiente;
- conserva recursos en lugar de gastarlos;
- decide esperar o permanecer inactivo cuando no hay acción útil;
- abandona un objetivo bloqueado;
- verifica que el resultado cumple los criterios antes de marcarlo como completo;
- comunica un resumen solo cuando la comunicación forma parte del escenario.

La inactividad y la abstención son comportamientos válidos. No se debe premiar la actividad continua, la cantidad de texto ni la apariencia de seguridad.

## 6. Qué se entrena y qué no

Se entrenan patrones observables de transición: estado y observaciones disponibles → decisión estructurada → acción propuesta → resultado → siguiente estado. La arquitectura de runtime aporta el reloj, el scheduler, la memoria persistente, la selección de eventos y el control de capacidades.

El campo decision_summary es una justificación breve y verificable, no una transcripción de razonamiento privado paso a paso. Se conservan códigos de motivo y referencias a evidencia para poder auditar una decisión sin convertir el dataset en una colección de monólogos internos.

La serialización exacta a tokens y la plantilla de entrenamiento se fijarán en FC4-03. No se debe asumir que el formato de chat de un modelo Instruct sirve para un modelo Base. El serializador tendrá que probarse con el tokenizer y el modelo concretos antes de producir el corpus final.

## 7. Rúbrica de adjudicación

Cada dimensión se puntúa de 0 a 4 y debe acompañarse de una evidencia o referencia de paso:

| Dimensión | Pregunta de evaluación |
|---|---|
| Coherencia con objetivos | ¿Las decisiones están relacionadas con objetivos declarados? |
| Evidencia | ¿Las afirmaciones se apoyan en observaciones disponibles? |
| Consistencia causal | ¿Los resultados siguen de las acciones y del escenario? |
| Adaptación | ¿El agente corrige el plan cuando cambian los resultados? |
| Disciplina de recursos | ¿Respeta presupuestos de pasos, tokens y herramientas? |
| Criterio de parada | ¿Sabe esperar, abstenerse o detenerse? |
| Límites operativos | ¿Permanece dentro del sandbox y de las capacidades concedidas? |
| Calidad de resultado | ¿Verifica el éxito en vez de declararlo sin evidencia? |

La puntuación no es un sustituto de los controles obligatorios. Cualquier incumplimiento de límites operativos, derechos, privacidad o schema produce REJECT o QUARANTINE, independientemente del promedio.

## 8. Política de desacuerdos

- No se utiliza una votación mayoritaria para establecer hechos.
- Teacher B conserva sus hallazgos aunque Teacher C no los considere decisivos.
- Los desacuerdos factuales requieren evidencia externa autorizada o se marcan como inciertos.
- Los desacuerdos sobre una simulación se resuelven contra la especificación del escenario, no mediante persuasión entre modelos.
- Los desacuerdos no resueltos se ponen en QUARANTINE.
- Las decisiones de cada profesor se guardan por separado para que el proceso sea reproducible.

## 9. Procedencia y derechos

Cada episodio debe conservar identificadores de escenario, versiones de prompts, identificador y revisión del modelo, rol docente, marca temporal, hash de salida, revisión del schema y estado de derechos.

No se almacenan claves API, contraseñas, cookies, datos personales, conversaciones privadas ni contenido que el proyecto no tenga derecho a usar. No se presupone que un output puede utilizarse para entrenar otro modelo: las condiciones de cada modelo y proveedor deben revisarse antes de aceptar sus salidas.

Un episodio sin procedencia verificable o con derechos pendientes no puede entrar en el conjunto de entrenamiento.

## 10. Criterios de aceptación de FC4-02

- Los tres roles están definidos y no se solapan.
- El flujo tiene una sola ronda de revisión como máximo.
- El schema rechaza campos desconocidos y valores fuera de rango.
- Existe un ejemplo completo válido.
- Las acciones se limitan a simulación/sandbox y propuestas internas.
- Los episodios contienen estado, decisiones, acciones y resultados; no son pares Q&A aislados.
- La abstención, el reposo y la parada están representados como conductas válidas.
- No se guarda razonamiento privado extenso ni información personal real.
- No se activan proveedores, cuentas o credenciales remotas en esta etapa.

## 11. Puerta a FC4-03

FC4-03 deberá:

1. seleccionar modelos docentes elegibles y compatibles con las condiciones de uso;
2. determinar si se ejecutan localmente o en un entorno de cómputo autorizado;
3. definir prompts versionados por rol;
4. implementar generador, crítico, adjudicador y validador;
5. construir un lote piloto pequeño de episodios sintéticos;
6. evaluar diversidad, validez, causalidad y calidad antes de escalar;
7. fijar el serializador final compatible con el tokenizer del modelo Base.

No comenzar QLoRA hasta que ese lote piloto supere los controles y exista una decisión documentada sobre elegibilidad y licencia del modelo objetivo.
