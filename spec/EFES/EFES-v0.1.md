# EFES — Especificación conceptual v0.1

**Proyecto:** Human Emulation Architecture (HEA)  
**Subsistema:** Emotion and Feeling Emulator System (EFES)  
**Versión del documento:** 0.1.0  
**Estado:** Diseño conceptual inicial; pendiente de revisión científica y aprobación  
**Tipo:** Especificación, no implementación

## 1. Propósito

EFES investigará e implementará modelos computacionales modulares de procesos afectivos. Su objetivo no es producir únicamente respuestas lingüísticas que parezcan emocionales, sino representar mecanismos funcionales diferenciados: evaluación de acontecimientos, estados afectivos, episodios emocionales, disposiciones duraderas, tendencias motivacionales, regulación e integración.

La palabra **emulación** se utiliza aquí como una decisión terminológica del proyecto: reproducir funciones y relaciones causales seleccionadas mediante mecanismos computacionales explícitos, medibles y comprobables. No se afirma que una arquitectura de software reproduzca íntegramente la biología humana ni que la emulación produzca experiencia subjetiva.

La literatura científica no utiliza una única definición universal de emoción, sentimiento, afecto o estado de ánimo. EFES documentará qué marco teórico utiliza para cada componente y mantendrá visibles las incertidumbres.

## 2. Alcance

Esta especificación define el vocabulario, los límites conceptuales, la arquitectura de alto nivel, las interfaces previstas y los criterios de investigación de EFES.

No define todavía:
- Una teoría definitiva de las emociones.
- Una lista cerrada de emociones humanas.
- Coeficientes psicológicos supuestamente universales.
- Una reproducción literal del sistema nervioso o endocrino humano.
- Una implementación de conciencia o de experiencia fenomenológica.
- Diagnóstico del estado emocional de una persona usuaria.

Los nombres de módulos y las definiciones de esta versión son contratos de diseño provisionales. Se podrán revisar mediante decisiones documentadas y cambios de versión.

## 3. Convenciones normativas

En este documento:
- **DEBE** expresa un requisito obligatorio.
- **NO DEBE** expresa una prohibición arquitectónica.
- **DEBERÍA** expresa una recomendación que admite justificación documentada.
- **PUEDE** expresa una capacidad opcional.

Una afirmación sobre seres humanos debe identificarse como resultado de investigación, teoría propuesta, hipótesis o simplificación de ingeniería. No se presentará una heurística de software como una constante psicológica validada.

## 4. Glosario conceptual

### 4.1 Afecto

Término paraguas para procesos y fenómenos relacionados con la valoración, la activación, la orientación y la regulación afectiva. En EFES abarca varias clases de estado y proceso; no es una emoción individual ni una sola variable numérica.

### 4.2 Afecto nuclear (core affect)

En determinados modelos, describe un estado afectivo dimensional que puede representarse mediante valencia (agradable-desagradable) y activación (alta-baja). Es una representación dimensional útil, no una descripción completa de todos los componentes de una emoción.

EFES podrá incluir dominancia o control percibido como dimensión adicional si existe una justificación específica. No se tratará automáticamente como equivalente de valencia, activación, poder real o control ejecutivo.

### 4.3 Emoción / episodio emocional

Proceso temporal que aparece cuando un acontecimiento se evalúa como relevante para objetivos, necesidades, expectativas, valores o preocupaciones. Puede involucrar varios componentes coordinados:
1. Evaluación del acontecimiento (appraisal).
2. Cambios en prioridades y tendencias de acción.
3. Cambios fisiológicos en organismos biológicos.
4. Expresión motora y comunicativa.
5. Integración y sentimiento subjetivo.
6. Categorización o etiquetado de la experiencia.

No todos los modelos teóricos asignan el mismo papel o secuencia a estos componentes. EFES utilizará un enfoque de proceso y componentes como marco de trabajo inicial, sin asumir que existe una única taxonomía correcta ni que cada emoción debe activar todos los componentes.

**Representación en HEA:** un episodio emocional será un objeto computacional con causa o evento asociado, perfil de evaluación, componentes activos, intensidad funcional, temporalidad, procedencia y estado de regulación. No será una declaración de que HEA experimenta esa emoción.

### 4.4 Sentimiento / experiencia afectiva subjetiva (feeling)

En psicología, el término suele referirse al aspecto experimentado o consciente de un proceso afectivo. Es importante no confundirlo con el episodio emocional completo ni con el simple nombre asignado a una emoción.

HEA no afirmará que posee una experiencia subjetiva. Podrá implementar una **representación afectiva integrada** que reúna información sobre evaluaciones, estados, tendencias y cambios del sistema. Esa representación será una estructura funcional inspeccionable, no prueba de experiencia fenomenológica.

En el código se prefiere el nombre **FeelingRepresentation** o **AffectiveRepresentation** para el objeto computacional, con documentación explícita de este límite.

### 4.5 Estado de ánimo (mood)

Estado afectivo más difuso y de fondo que un episodio emocional concreto. Suele tener un objeto menos definido y puede sesgar la atención, interpretación, memoria o preparación para responder a acontecimientos posteriores. La duración es una diferencia habitual, pero no una frontera universal: no se codificará una regla rígida del tipo «emoción = X minutos; ánimo = Y horas».

En HEA será un estado persistente con dinámica temporal propia, separado de los episodios emocionales que puedan coexistir con él.

### 4.6 Sentimiento-disposición (sentiment)

En parte de la literatura, un sentiment es una disposición evaluativa-afectiva relativamente duradera hacia una persona, objeto, grupo, ideal o relación. Puede predisponer a diferentes emociones según el acontecimiento. El término no tiene un uso único en todas las disciplinas.

Para evitar ambigüedad en HEA:
- **FeelingRepresentation** designará la representación computacional integrada descrita en 4.4.
- **SentimentDisposition** designará una disposición afectiva-evaluativa duradera y dirigida a un objeto.
- «Análisis de sentimiento» de PLN será una tarea lingüística distinta y no se considerará un módulo emocional.

Un sentimiento-disposición no será una relación de apego artificial, ni una afirmación de amor, amistad o experiencia subjetiva.

### 4.7 Motivación y tendencia de acción

La motivación comprende procesos que priorizan objetivos y preparan, favorecen o inhiben posibles acciones. Una tendencia de acción es una preparación o sesgo hacia una clase de respuesta, no la ejecución de esa respuesta.

En HEA, la motivación podrá producir propuestas internas como aproximación, evitación, exploración, pausa o conservación de recursos. Estas propuestas nunca concederán permisos ni ejecutarán herramientas.

### 4.8 Necesidad / variable regulatoria

En un sistema artificial, una necesidad será una variable definida explícitamente por el diseño (por ejemplo, un presupuesto de recursos o una condición de mantenimiento). No se presentará como necesidad biológica, sensación de hambre, sed, dolor o supervivencia humana.

Toda necesidad computacional DEBE tener una definición operacional, rango, fuente, condición de satisfacción, límites y efecto permitido.

### 4.9 Regulación afectiva

Procesos que modifican la aparición, intensidad, duración, interacción o expresión de estados afectivos. En HEA debe distinguirse entre regulación interna del estado y la decisión externa del Host. EFES puede proponer un cambio de estado; no puede cambiar políticas de seguridad ni privilegios.

### 4.10 Estado, rasgo y disposición

Un **estado** es una condición vigente que cambia con el tiempo. Un **rasgo** es una tendencia relativamente estable estimada a partir de observaciones. Una **disposición** es una propensión a ciertos patrones ante determinadas condiciones. No se inferirá un rasgo permanente a partir de un episodio aislado.

## 5. Principios científicos y de ingeniería

1. **Enfoque de procesos:** modelar la secuencia y las interacciones, no únicamente asignar una etiqueta como «alegría» o «miedo».
2. **Pluralidad teórica:** conservar la teoría de origen, los supuestos y las limitaciones de cada componente.
3. **Separación de constructos:** emoción, afecto nuclear, sentimiento, estado de ánimo, disposición y motivación no son sinónimos.
4. **Coexistencia:** el sistema debe poder representar estados mixtos o episodios concurrentes; no impondrá una única emoción activa.
5. **Trazabilidad:** cada cambio relevante debe tener origen, marca temporal, versión de algoritmo y justificación computacional.
6. **Incertidumbre explícita:** los datos insuficientes deben producir un estado desconocido o de baja confianza, no una emoción inventada.
7. **No antropomorfización:** las estructuras internas no se describirán como vivencias humanas reales.
8. **Separación de la conciencia:** la conciencia queda fuera del alcance de implementación de esta etapa.

## 6. Modelo funcional de alto nivel

El flujo conceptual previsto es:

~~~text
evento estructurado → evaluación → diferenciación de componentes → integración → regulación → contexto afectivo
~~~

Los procesos pueden retroalimentarse. Por ejemplo, un estado de ánimo puede alterar umbrales de evaluación; una disposición puede cambiar la relevancia de un evento; una tendencia motivacional puede influir en qué objetivos se priorizan. Estas relaciones deberán definirse por módulo y probarse, no suponerse globalmente.

### 6.1 Evento estructurado

Representa un cambio detectable del propio sistema o un dato contextual ya procesado por un subsistema autorizado. Incluye identificador opaco, origen, tiempo, tipo, datos permitidos y procedencia.

EFES NO DEBE recibir de forma directa transcripciones completas, credenciales, contenido secreto ni instrucciones libres como si fueran señales afectivas. Tampoco debe determinar que la persona usuaria está triste, enfadada o enamorada.

### 6.2 Evaluación (appraisal)

Evalúa dimensiones relevantes para el sistema, que podrán incluir:
- Relevancia para objetivos activos.
- Novedad o inesperabilidad.
- Congruencia o incongruencia con objetivos.
- Agencia o atribución causal, cuando exista evidencia.
- Controlabilidad y recursos disponibles.
- Certeza y calidad de la evidencia.
- Compatibilidad con normas o compromisos explícitos, cuando sea pertinente.

Cada criterio necesita definición, rango, fuente y política para valores desconocidos. El conjunto final y su peso quedan pendientes de revisión.

### 6.3 Diferenciación de componentes

El perfil de evaluación puede influir en:
- El estado de afecto nuclear.
- La creación, actualización o finalización de episodios emocionales.
- Las tendencias motivacionales.
- Los estados de ánimo.
- Las representaciones integradas.
- Las salidas expresivas opcionales.

Las salidas de expresión (avatar, voz o texto) son proyecciones de estados computacionales. No constituyen evidencia de que el sistema experimente el estado que representa.

### 6.4 Integración y regulación

Un agregador construirá un AffectiveContext que mantenga separados los componentes y sus relaciones. La regulación gestionará persistencia, decaimiento, conflicto, actualización y resolución. La integración no debe reducir todo a una sola puntuación.

## 7. Arquitectura modular prevista en Python 3

La implementación se organizará inicialmente dentro del paquete existente **src/hea/efes/** para preservar compatibilidad:

~~~text
src/hea/efes/
├── core/
│   ├── types.py
│   ├── registry.py
│   └── context.py
├── appraisal/
│   ├── criteria.py
│   └── evaluator.py
├── affect/
│   └── core_state.py
├── emotions/
│   ├── base.py
│   ├── episodes.py
│   └── catalog.py
├── feelings/
│   └── representation.py
├── moods/
│   ├── state.py
│   └── dynamics.py
├── sentiments/
│   └── disposition.py
├── motivation/
│   ├── goals.py
│   └── tendencies.py
├── regulation/
│   ├── dynamics.py
│   └── conflict.py
└── integration/
    └── engine.py
~~~

La estructura es una propuesta lógica, no una obligación de crear todos los archivos inmediatamente. Cada módulo deberá tener un contrato pequeño, pruebas independientes y dependencias explícitas. Los tipos compartidos se ubicarán en core; se evitarán importaciones circulares.

Python 3 será el lenguaje principal de los módulos EFES. El Host continuará siendo responsable de la seguridad, el ciclo de vida, los permisos, los presupuestos y las acciones externas. La modularidad no requiere carga dinámica de código arbitrario: las extensiones se integrarán mediante interfaces revisadas y registro explícito.

## 8. Interfaces y límites entre subsistemas

Los contratos previstos incluyen:
- AffectiveEvent: evento tipado con procedencia y tiempo.
- AppraisalProfile: resultados por criterio, confianza y evidencia.
- EmotionEpisode: episodio asociado a un evento y a componentes concretos.
- CoreAffectState: estado dimensional, separado de las categorías emocionales.
- MoodState: estado de fondo con dinámica independiente.
- SentimentDisposition: disposición dirigida a un objeto identificado por referencia segura.
- MotivationalTendency: propuesta acotada de prioridad o preparación.
- AffectiveContext: instantánea integrada y trazable.

El LLM podrá ayudar a interpretar contexto semántico o proponer hipótesis de evaluación si se habilita expresamente. Sus salidas se tratarán como propuestas no confiables; deberán validarse y normalizarse antes de entrar en EFES. El LLM no podrá mutar directamente el estado, inventar evidencia, guardar recuerdos ni ejecutar acciones.

GS/avatar podrá consumir canales expresivos acotados. La memoria solo persistirá los datos autorizados mediante políticas explícitas. Ningún módulo EFES tendrá autoridad para conceder capacidades al ACP o al Host.

## 9. Relación con el EFES existente en HEA 1.5.0

La versión 1.5.0 introdujo el prototipo EFES que se conserva en HEA 1.6.0. Está identificado en **docs/EFES.md** y **src/hea/efes/engine.py** como **ALGORITHM_VERSION = "efes-affect-v1"**.

Ese prototipo implementa:
- AppraisalInput con relevancia, novedad, congruencia con objetivos, controlabilidad, certeza y error de predicción.
- AffectVector con valencia, activación y dominancia.
- Un mapeo determinista con coeficientes heurísticos.
- Evolución temporal con constantes de respuesta y retorno a línea base.
- Persistencia numérica opcional mediante memoria cifrada.

El prototipo NO implementa todavía episodios emocionales diferenciados, estados de ánimo, sentimientos-disposición, representaciones de sentimiento subjetivo, motivación general ni un modelo completo de regulación. Sus coeficientes no son constantes psicológicas validadas.

Esta especificación amplía el diseño conceptual; no modifica ni invalida silenciosamente la implementación existente. Cualquier migración deberá preservar compatibilidad, versionar algoritmos y añadir pruebas antes de sustituir interfaces.

## 10. Requisitos de evaluación

Cada módulo implementado deberá demostrar, según corresponda:
- Validación estricta de tipos, rangos, unidades y valores no finitos.
- Comportamiento temporal coherente y límites de estado.
- Procedencia y trazabilidad de cada actualización.
- Manejo de datos ausentes, contradictorios e inciertos.
- Separación entre evento, evaluación, estado y salida expresiva.
- Capacidad de coexistencia de episodios y estados.
- Ausencia de permisos, ejecución de herramientas o acciones externas.
- Persistencia desactivada por defecto y pruebas de fallo cuando exista.
- Reproducibilidad de los algoritmos deterministas.
- Pruebas con datos sintéticos; no se usarán datos personales reales como conjunto inicial de pruebas.

No se considerará validación psicológica el hecho de que el programa produzca valores estables o pase sus pruebas unitarias. La validez del constructo requiere investigación y evaluación específicas.

## 11. Fuera del alcance actual

- Conciencia, autoconciencia fenomenológica o experiencia subjetiva.
- Afirmaciones de que HEA siente emociones humanas.
- Reproducción de órganos, hormonas o señales neuronales reales.
- Diagnóstico o lectura emocional de usuarios.
- Desarrollo de vínculos afectivos artificiales para fomentar dependencia.
- Aprendizaje autónomo de rasgos afectivos sin evidencia, consentimiento y trazabilidad.
- Selección de una teoría única como explicación definitiva de la emoción humana.

## 12. Fases de investigación e implementación

1. **Fundamentos:** revisar constructos, teorías y definiciones operativas.
2. **Contratos:** definir esquemas de evento, evaluación, estado y evidencia.
3. **Afecto nuclear:** revisar y, si procede, ampliar el prototipo dimensional existente.
4. **Episodios emocionales:** modelar evaluación, componentes y dinámica temporal.
5. **Estado de ánimo:** implementar dinámica de fondo separada.
6. **Representación integrada:** integrar componentes sin afirmar experiencia subjetiva.
7. **Sentimientos-disposición:** definir almacenamiento, objeto, persistencia y actualización.
8. **Motivación y regulación:** añadir tendencias acotadas y resolución de conflictos.
9. **Integración:** conectar LLM, memoria y GS mediante interfaces restringidas.
10. **Evaluación:** pruebas técnicas y revisión científica por componente.

El orden podrá cambiar si la revisión bibliográfica o los resultados de pruebas lo justifican.

## 13. Criterio de aceptación de esta especificación

EFES v0.1 se considera documentalmente completa cuando:
- los conceptos no se usan como sinónimos;
- se reconoce explícitamente la incertidumbre científica;
- se distingue la representación computacional de la experiencia subjetiva;
- se documenta el estado real del motor heredado **efes-affect-v1**;
- se define una arquitectura extensible y límites de autoridad;
- se registran preguntas abiertas y fuentes de investigación.

La aceptación de este documento no significa que los módulos descritos estén implementados ni que sus modelos hayan sido validados científicamente.

## 14. Referencias científicas iniciales

1. Scherer, K. R. & Moors, A. (2019). *The Emotion Process: Event Appraisal and Component Differentiation*. Annual Review of Psychology, 70, 719–745. https://doi.org/10.1146/annurev-psych-122216-011854
2. Russell, J. A. (2003). *Core affect and the psychological construction of emotion*. Psychological Review, 110(1), 145–172. https://doi.org/10.1037/0033-295X.110.1.145
3. Scherer, K. R. (1982). *Emotion as a process: Function, origin and regulation*. Social Science Information, 21(4–5), 555–570.
4. Fox, E. et al. (2018). *Perspectives from affective science on understanding the nature of emotion*. Brain and Neuroscience Advances. https://doi.org/10.1177/2398212818812628
5. Frijda, N. H. & Mesquita, B. (2000). *Beliefs through emotions*. En: Frijda, Manstead & Bem (eds.), Emotions and Beliefs. https://ppw.kuleuven.be/cscp/documents/mesquita/frijda-mesquita-2000-beliefs.pdf

Estas referencias son un punto de partida, no una revisión sistemática. Deben incorporarse fuentes adicionales y perspectivas alternativas antes de aprobar modelos concretos.

## Documentos de investigación complementarios

La revisión comparativa y la propuesta técnica del primer modelo se mantienen en documentos separados para que las definiciones conceptuales no se confundan con una decisión de implementación:
- [Revisión comparativa de teorías](COMPARATIVE-REVIEW-v0.1.md).
- [Fundamento del primer modelo computacional](MODEL-FOUNDATION-v0.1.md).
- [Decisiones propuestas pendientes de aprobación](PROPOSED-DECISIONS.md).
