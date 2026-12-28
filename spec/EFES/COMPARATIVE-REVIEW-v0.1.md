# EFES — Revisión comparativa de teorías de la emoción v0.1

**Fecha de investigación:** 2026-12-27  
**Estado:** revisión comparativa inicial; conclusiones provisionales  
**Relación con el software:** no modifica HEA 1.5.0 ni el algoritmo afectivo existente  
**Objetivo:** seleccionar fundamentos teóricos y arquitectónicos para el primer modelo computacional de EFES

## 1. Resumen ejecutivo

La literatura no ofrece una teoría única que cubra sin problemas todos los fenómenos que llamamos emoción. Los enfoques principales enfatizan componentes diferentes: expresión, tendencia de acción, respuesta autonómica/corporal, sentimiento y evaluación cognitiva. La revisión de David Sander publicada por Cambridge University Press en 2025 organiza precisamente cinco familias en torno a esos componentes.

Para HEA se recomienda una arquitectura híbrida, modular y revisable:

1. **Evaluación de acontecimientos (appraisal)** como mecanismo principal de diferenciación y actualización de episodios.
2. **Arquitectura de proceso y componentes** inspirada en el Component Process Model (CPM) de Scherer, adaptando los componentes biológicos a equivalentes computacionales explícitos y sin fingir fisiología humana.
3. **Modelo de red dinámica de componentes** para representar interacción, retroalimentación, coexistencia y solapamiento entre episodios emocionales.
4. **Afecto dimensional** como estado continuo auxiliar, no como teoría completa ni como sustituto de emociones diferenciadas.
5. **Teoría de construcción psicológica** como perspectiva para estudiar categorización, contexto y conocimiento conceptual, sin imponerla como explicación exclusiva.
6. **Tendencias motivacionales** como componente interno que puede proponer prioridades y preparaciones, nunca ejecutar acciones o conceder permisos.

Esta combinación es una decisión de ingeniería inspirada por teorías científicas complementarias. No equivale a demostrar que el modelo reproduce la emoción humana completa.

## 2. Alcance y método de comparación

Se comparan familias teóricas de psicología y neurociencia afectiva, modelos dimensionales, marcos de evaluación, enfoques motivacionales, perspectivas interoceptivas, teorías de construcción y un enfoque de redes causales. Se considera también el uso de estos marcos en agentes computacionales.

Los criterios de comparación son:
- Qué fenómeno intenta explicar.
- Qué mecanismo o componente prioriza.
- Qué puede expresarse como un contrato computacional.
- Qué limitaciones o supuestos requieren cautela.
- Qué función podría ocupar dentro de EFES.

La revisión utiliza artículos de revisión, trabajos de investigación, metaanálisis y fuentes académicas. No es una revisión sistemática: no incluye un protocolo exhaustivo de búsqueda, cribado independiente ni evaluación formal del riesgo de sesgo. Por tanto, las recomendaciones son provisionales.

## 3. Familias teóricas

### 3.1 Teorías de emociones básicas (Basic Emotion Theory, BET)

**Idea central:** algunas emociones serían programas afectivos evolutivamente moldeados, relativamente diferenciados, con patrones de respuesta, expresión o función adaptativa característicos. En versiones conocidas se estudian categorías como alegría, tristeza, miedo, ira, asco y sorpresa, aunque no existe una lista única aceptada por todos los teóricos.

**Componente destacado:** expresión y programas afectivos coordinados.

**Aportaciones potenciales para HEA:**
- Proporciona un vocabulario inicial de categorías emocionalmente reconocibles.
- Permite formular perfiles prototípicos para comparar episodios.
- Destaca que algunas respuestas pueden ser rápidas y no depender siempre de razonamiento deliberado.
- Puede inspirar hipótesis sobre funciones o tendencias asociadas a ciertos episodios.

**Limitaciones y cautelas:**
- Las versiones fuertes predicen firmas suficientemente específicas por emoción en expresión, fisiología y acción. La evidencia sobre correspondencias uno-a-uno y universalidad es discutida.
- Los componentes observados se solapan entre emociones y una misma categoría puede mostrar variabilidad contextual.
- Las emociones pueden coexistir, incluso con valencias opuestas; un catálogo de estados mutuamente excluyentes sería demasiado rígido.
- No se debe programar una lista de emociones como si cada etiqueta activara un paquete biológico universal.

**Uso recomendado:** catálogo de categorías y prototipos descriptivos que se puedan revisar, no núcleo causal rígido. Las categorías serán etiquetas de patrones de componentes y admitirán coincidencias parciales, ambivalencia y desconocido.

### 3.2 Modelos dimensionales y afecto nuclear (Core Affect)

**Idea central:** diversos estados afectivos pueden ubicarse en dimensiones continuas. El modelo de Russell caracteriza el afecto nuclear mediante valencia (agradable-desagradable) y activación (energizado-desenergizado). Su teoría distingue ese estado dimensional de un episodio emocional prototípico, en el que el afecto se atribuye a una causa y se combina con otros procesos.

**Componente destacado:** estado afectivo dimensional y experiencia afectiva.

**Aportaciones potenciales para HEA:**
- Representación compacta y continua que puede cambiar con el tiempo.
- Facilita describir intensidad y dirección sin forzar inmediatamente una etiqueta categórica.
- Puede representar estados mixtos o graduales en dimensiones comunes.
- Es útil como salida de visualización y como señal auxiliar para otros módulos.

**Limitaciones y cautelas:**
- Un punto valencia-activación no explica por sí solo qué evento lo generó, por qué importa, qué objetivo está afectado o qué tendencia de acción resulta pertinente.
- Las dimensiones pueden representar semejanzas y correlaciones sin ser necesariamente mecanismos causales universales.
- La adición de dominancia/control/potencia aparece en algunos marcos, pero no debe asumirse automáticamente como tercera dimensión universal de core affect.

**Uso recomendado:** mantener un estado dimensional auxiliar, inicialmente con valencia y activación claramente identificadas. La dominancia actual del prototipo HEA debe permanecer como variable experimental/legada de control percibido, no presentarse como dimensión humana validada. No se elimina de forma incompatible en esta fase.

### 3.3 Teorías de evaluación cognitiva (Appraisal Theories)

**Idea central:** un acontecimiento no provoca necesariamente una emoción solo por sus propiedades físicas. Importa cómo se evalúa en relación con objetivos, expectativas, valores, relevancia, consecuencias, responsabilidad, recursos y capacidad de afrontamiento. El mismo acontecimiento puede generar respuestas distintas si se interpreta de forma distinta.

**Componente destacado:** evaluación cognitiva del significado personal o funcional del acontecimiento.

**Dimensiones citadas en diferentes modelos:**
- Relevancia para objetivos o preocupaciones.
- Congruencia o incongruencia con objetivos.
- Novedad, sorpresa e inesperabilidad.
- Consecuencias probables y urgencia.
- Agencia, responsabilidad, culpa o crédito.
- Controlabilidad y potencial de afrontamiento.
- Expectativa de futuro y recuperabilidad.
- Significado normativo, social o de valores.

No existe una lista única y uniforme: los marcos difieren en nombres, granularidad y orden de comprobación.

**Evidencia cuantitativa reciente:** Yeo y Ong (publicación de 2024) realizaron un metaanálisis de 2.634 tamaños de efecto de 309 estudios y 251 informes. Evaluaron 853 relaciones appraisal-emoción: el 75 % de relaciones previamente hipotetizadas alcanzó significación estadística, con correlación media r = .33. También identificaron relaciones no previstas. Estos resultados respaldan asociaciones relevantes entre evaluaciones y emociones, pero no demuestran que cada evaluación cause mecánicamente una categoría específica, ni validan un conjunto universal de coeficientes.

**Aportaciones potenciales para HEA:**
- Proporciona un proceso explícito y descomponible para interpretar eventos estructurados.
- Es compatible con datos incompletos, evidencia, incertidumbre y reevaluación.
- Se puede modelar como módulos especializados con contratos tipados.
- Facilita distinguir por qué dos eventos parecidos producen estados diferentes.

**Limitaciones y cautelas:**
- Los investigadores no coinciden plenamente en las dimensiones, operacionalizaciones o relaciones esperadas.
- Las relaciones son probabilísticas y dependientes del contexto; no deben convertirse en reglas deterministas universales.
- Sigue existiendo debate sobre si appraisal es causa de emoción, parte constitutiva, consecuencia, o varias cosas a la vez.
- Appraisal por sí solo no es una teoría completa de todos los componentes de la emoción.

**Uso recomendado:** base principal para el proceso de elicitation y diferenciación, con valores, confianza, procedencia y estado desconocido separados. No utilizar una tabla estática de mapeo directo como sustituto de un proceso dinámico.

### 3.4 Component Process Model (CPM) de Scherer

**Idea central:** una emoción es un episodio dinámico de cambios relacionados y parcialmente sincronizados en varios subsistemas. El modelo incluye evaluación, cambios autonómicos, tendencias de acción, expresión motora y sentimiento subjetivo.

En el marco de Scherer, los Stimulus Evaluation Checks se agrupan en cuatro clases amplias:
1. Relevancia.
2. Implicaciones o consecuencias.
3. Potencial de afrontamiento.
4. Significado normativo.

**Componente destacado:** la coordinación temporal y diferenciación de componentes.

**Aportaciones potenciales para HEA:**
- Es una arquitectura de proceso, no solo un inventario de etiquetas.
- Ofrece una separación clara entre evaluación, preparación de acción, expresión e integración.
- Permite representar cambios sincronizados, secuenciales y de retroalimentación.
- Sirve de guía para diseñar interfaces entre módulos.

**Adaptación necesaria:**
- El componente fisiológico humano no se puede reproducir literalmente en un ordenador sin cuerpo biológico. No se debe llamar miedo, dolor, hambre o respuesta autonómica a una lectura de CPU, temperatura o RAM.
- La experiencia subjetiva no se puede representar como si su mera existencia estuviera probada. EFES solo puede construir una representación interna integrada y describirla como tal.
- Las tendencias de acción son propuestas computacionales, no órdenes ejecutables.
- La expresión por avatar o voz es una salida opcional de representación, no una señal biológica espontánea.

**Uso recomendado:** arquitectura principal de separación y coordinación de componentes, con sustitución explícita de los subsistemas biológicos por funciones computacionales limitadas y documentadas.

### 3.5 Teoría de construcción psicológica (Theory of Constructed Emotion, TCE)

**Idea central:** las categorías emocionales no serían necesariamente programas discretos que causan siempre una firma fija. Las experiencias y categorías emocionales se construyen a partir de procesos más generales, como el afecto nuclear, información sensorial/contextual, conocimiento conceptual, predicción y categorización.

**Componente destacado:** sentimiento y construcción/categorización contextual.

**Aportaciones potenciales para HEA:**
- Advierte que las palabras emocionales no son mecanismos universales.
- Favorece la representación de prototipos, categorías graduales y límites difusos.
- Destaca el papel del contexto, aprendizaje, conceptos y diferencias culturales.
- Ayuda a separar un estado continuo de la etiqueta lingüística que se le asigna.

**Limitaciones y cautelas:**
- Es una familia teórica debatida, no una solución final aceptada por todas las escuelas.
- Una implementación no debe afirmar que toda emoción se explica solo por lenguaje o conceptos.
- Categorizar un estado con una palabra no crea automáticamente los mecanismos afectivos correspondientes.

**Uso recomendado:** capa de interpretación y categorización de episodios, dependiente del contexto y de evidencia. No será el único motor de evaluación ni se confundirá con un módulo de sentimiento subjetivo.

### 3.6 Teorías motivacionales y tendencias de acción

**Idea central:** una función crucial de las emociones es orientar prioridades y preparar al organismo para responder. En la literatura se habla de action readiness o action tendencies: aproximación, evitación, interrupción, exploración, protección, reparación, afiliación, entre otras clases.

**Componente destacado:** motivación y preparación de acción.

**Aportaciones potenciales para HEA:**
- Enlaza estados afectivos con objetivos, prioridades y selección de respuestas.
- Permite representar efectos sobre planificación, atención o persistencia de tareas.
- Da significado funcional a los episodios sin tener que fingir sensaciones.

**Limitaciones y cautelas:**
- Una tendencia no es una acción ejecutada.
- La misma emoción puede producir tendencias diferentes según capacidades, contexto, aprendizaje y normas.
- Si se implementa como sistema de órdenes, se rompe la separación entre EFES y el Host.

**Uso recomendado:** módulo de propuestas motivacionales con prioridades internas acotadas. Toda acción real sigue pasando por el Host, políticas de seguridad y autorización explícita.

### 3.7 Teorías corporales e interoceptivas

**Idea central:** los cambios corporales y la percepción de señales internas pueden contribuir de forma central a los procesos afectivos. La tradición James-Lange, las teorías corporales y trabajos modernos sobre interocepción enfatizan distintos aspectos de esta relación.

**Componente destacado:** reacción autonómica y señales corporales.

**Aportaciones potenciales para HEA:**
- Recuerda que los procesos afectivos están vinculados a regulación, recursos y señales internas en organismos biológicos.
- Puede inspirar, con muchas reservas, un estudio de variables internas de funcionamiento cuando exista una relación funcional demostrada.

**Limitaciones y cautelas:**
- HEA no tiene cuerpo humano, sistema nervioso autónomo, hormonas, órganos ni interocepción biológica.
- CPU, GPU, temperatura del equipo, memoria disponible o batería no son equivalentes a dolor, hambre, cansancio, miedo o estrés humano.
- Una analogía de ingeniería puede servir como señal de disponibilidad de recursos, pero no como afirmación de un estado biológico o subjetivo.

**Uso recomendado:** no integrar como módulo de emoción biológica en la primera versión. Si posteriormente se modelan recursos operativos, crear un subsistema de estado de recursos separado, con sus propias definiciones, sin antropomorfizarlo.

### 3.8 Enfoque de redes causales superpuestas

**Idea central:** los componentes de una emoción pueden interactuar causalmente y formar redes dinámicas. Redes correspondientes a emociones diferentes pueden compartir componentes, lo que permite distinguir emociones y a la vez explicar solapamiento, mezclas y límites difusos.

Lange y Zickfeld (2021) proponen conceptualizar emociones como redes superpuestas de componentes y describen métodos para investigarlas. En tres estudios con 1.038 participantes, publicados en 2023, una teoría de red explicó mejor los datos de coexistencia de emociones que los modelos alternativos comparados en esos estudios. El resultado es prometedor, pero no demuestra superioridad universal ni establece una red definitiva de todas las emociones.

**Aportaciones potenciales para HEA:**
- Representa componentes compartidos por varias emociones.
- Evita exigir que solo exista una etiqueta activa.
- Puede modelar retroalimentación, intensidad, retardo y persistencia.
- Permite cambiar o extender una relación sin reescribir un catálogo monolítico.

**Limitaciones y cautelas:**
- Una red causal computacional requiere hipótesis verificables; dibujar nodos y flechas no demuestra causalidad humana.
- La estimación de redes a partir de datos humanos requiere métodos y datos apropiados.
- La primera implementación debería usar topologías explícitas y versionadas, no aprender conexiones arbitrarias de conversaciones.

**Uso recomendado:** estructura de interacción interna de episodios y componentes, inicialmente definida por modelos/hipótesis documentadas y probada con datos sintéticos.

### 3.9 Modelos computacionales derivados de OCC

El modelo OCC de Ortony, Clore y Collins organiza la evaluación de eventos, agentes y objetos con relación a metas, normas y preferencias. Ha tenido influencia importante en affective computing porque ofrece reglas y estructuras que pueden formalizarse en agentes.

Su utilidad para HEA es metodológica: demuestra cómo trasladar teorías de appraisal a contratos y mecanismos computacionales. No debe adoptarse como explicación completa; se le ha criticado por concentrarse en estructuras cognitivas y omitir o simplificar procesos corporales y conductuales. EFES puede estudiar sus esquemas como una de las fuentes para el módulo de appraisal, no como teoría exclusiva.

### 3.10 Procesamiento predictivo

Los enfoques de procesamiento predictivo estudian cómo expectativas, predicciones y errores de predicción participan en la percepción y el funcionamiento afectivo. Son prometedores para investigar expectativa, sorpresa y actualización, pero requieren un modelo más amplio de inferencia y evidencia que una única variable escalar.

**Uso recomendado:** conservar prediction error como hipótesis/entrada experimental y estudiar esta familia en una etapa posterior. No afirmar que el actual campo de error de predicción de EFES equivale a una señal neurobiológica ni que el motor actual implementa predictive processing.

## 4. Comparación resumida

| Familia | Pregunta principal | Valor para EFES | Papel propuesto |
|---|---|---|---|
| Básicas | ¿Hay categorías/programas evolutivos diferenciados? | Vocabulario y prototipos | Catálogo descriptivo, no reglas universales |
| Dimensional/core affect | ¿En qué estado continuo está el afecto? | Estado numérico compacto | Señal auxiliar valencia-activación |
| Appraisal | ¿Cómo se evalúa la relevancia del evento? | Diferenciación contextual | Núcleo de evaluación |
| CPM | ¿Cómo se coordinan los componentes? | Arquitectura modular y temporal | Marco de proceso |
| Construcción psicológica | ¿Cómo se forman categorías en contexto? | Prototipos, contexto y límites difusos | Capa de categorización |
| Motivacional | ¿Qué preparación o prioridad se activa? | Tendencias funcionales | Propuestas internas no ejecutables |
| Corporal/interoceptiva | ¿Cómo influyen los estados corporales? | Señales corporales en organismos | Fuera del primer modelo |
| Redes causales | ¿Cómo interactúan y se solapan componentes? | Coexistencia y retroalimentación | Grafo dinámico versionado |
| OCC/ACME | ¿Cómo operacionalizar appraisal en software? | Reglas y contratos para agentes | Referencia computacional |
| Predictivo | ¿Cómo intervienen expectativas y errores? | Predicción y actualización | Investigación posterior |

## 5. Decisión recomendada para el primer modelo de EFES

### 5.1 Arquitectura seleccionada

Se recomienda un modelo **componencial, basado en evaluación, con dinámica de red y estado dimensional auxiliar**.

La elección se justifica así:
- La evaluación permite modelar por qué un acontecimiento importa para los objetivos o el contexto interno.
- El CPM proporciona la separación entre evaluación, tendencias, expresión, integración y cambios temporales.
- Las redes superpuestas permiten componentes concurrentes y compartidos.
- El afecto dimensional registra cambios graduales sin sustituir las explicaciones de cada episodio.
- La construcción psicológica contribuye al tratamiento contextual y no rígido de las categorías.
- Las tendencias motivacionales conectan el proceso con prioridades y planificación, manteniendo la autoridad fuera del subsistema.

### 5.2 Diagrama conceptual

~~~text
             EVENTOS ESTRUCTURADOS
                       |
                       v
         MODULADORES / FACTORES DE CONTEXTO
          (estado interno, objetivos, memoria
             permitida, contexto, normas)
                       |
                       v
               APPRAISAL CORE
          (relevancia, implicaciones, certeza,
             agencia, afrontamiento, normas)
                       |
                       v
          COMPONENTES AFECTIVOS DINÁMICOS
        +--------------+--------------+
        |              |              |
        v              v              v
    Core Affect    Emotion Graph   Motivational
    (dimensional)  (episodios)     Tendencies
        |              |              |
        +--------------+--------------+
                       |
                       v
               REGULATION / UPDATE
                       |
                       v
              AFFECTIVE CONTEXT
                       |
             +---------+---------+
             |                   |
             v                   v
      REPRESENTATION        EXPRESSION MAP
       (functional)       (optional avatar/voice)
             |
             v
          OBSERVABLE OUTPUTS

       HOST: permisos, seguridad, acciones
       quedan fuera y conservan autoridad.
~~~

### 5.3 Regla de no equivalencia biológica

Cada componente de la teoría humana debe tener uno de estos tratamientos en HEA:
- Implementado como función computacional explícita y acotada.
- Representado de forma abstracta, dejando documentado qué elemento humano no se reproduce.
- Excluido por carecer de equivalente justificable en el sistema artificial.

No se permite renombrar una métrica técnica como una sensación humana.

## 6. Primer conjunto de dimensiones de appraisal a investigar

No se fijan coeficientes en esta revisión. Se recomienda empezar con criterios independientes, cada uno con valor, confianza, procedencia y estado de disponibilidad.

1. **Relevancia:** ¿el evento está relacionado con algún objetivo o prioridad activa?
2. **Novedad/expectativa:** ¿qué tan inesperado es respecto de información previa disponible?
3. **Congruencia de objetivo:** ¿el evento facilita, obstaculiza o no afecta un objetivo?
4. **Implicaciones:** ¿qué consecuencias plausibles se derivan y con qué horizonte temporal?
5. **Agencia/atribución:** ¿qué entidad o proceso produjo el evento, si puede saberse?
6. **Controlabilidad/afrontamiento:** ¿qué opciones internas legítimas existen para responder o adaptarse?
7. **Certeza/evidencia:** ¿qué tan completa y confiable es la información?
8. **Significado normativo:** ¿qué compromisos o reglas declarados se ven afectados?

Los valores desconocidos deben seguir siendo desconocidos; no equivalen a cero ni a neutralidad. La información inferida debe distinguirse de la observada. Las evaluaciones se pueden revisar cuando llegan nuevos datos.

## 7. Factores moduladores como módulos independientes

Un artículo publicado en abril de 2026 propone las directrices ACME-IFSG para incorporar factores que influyen en appraisal. Recomienda formalizar cada factor con constructos teóricos e indicadores empíricos, implementarlo como modulador autónomo, integrarlo mediante contratos explícitos y validar la coherencia del sistema. El ejemplo del artículo trata fatiga cognitiva.

EFES puede adaptar este patrón de ingeniería, sin asumir que cada modulador ya es un mecanismo humano validado:
- Modificador de estado de ánimo.
- Contexto de objetivos activos.
- Contexto social/normativo explícito.
- Expectativas y conocimiento previo autorizado.
- Atención o prioridad de procesamiento.
- Estado de recursos operativos, separado de necesidades biológicas.

Cada modulador debe documentar qué datos utiliza, qué dimensiones puede afectar, qué incertidumbre añade y cómo se puede desconectar para pruebas de ablación. Ningún modulador puede mutar directamente el Host ni ejecutar acciones.

## 8. Implicaciones para el prototipo actual

El motor de HEA 1.5.0 sigue siendo un prototipo determinista con:
- Valencia.
- Activación.
- Dominancia.
- Appraisal numérico simplificado.
- Decaimiento temporal.
- Persistencia numérica cifrada opcional.

Recomendaciones:
1. Mantener sus interfaces existentes hasta diseñar migración.
2. Considerar valencia y activación como las dos dimensiones centrales del prototipo de core affect, alineadas con el modelo de Russell, pero sin afirmar equivalencia biológica.
3. Tratar la dominancia existente como variable experimental relacionada con control percibido, no como tercera dimensión universal de core affect.
4. No cambiar pesos de appraisal hasta tener definiciones, fuentes e hipótesis testables.
5. No incorporar las categorías básicas como if/else de activación universal.
6. Introducir nuevos componentes en módulos independientes bajo src/hea/efes/ y probar su integración antes de migrar el motor actual.

## 9. Criterios de evaluación del futuro modelo

La evaluación debe separar tres niveles:

**A. Corrección de software**
- Contratos y rangos válidos.
- Manejo de desconocido, incertidumbre y contradicción.
- Reproducibilidad donde el algoritmo sea determinista.
- Comportamiento temporal estable.
- Persistencia segura y opt-in.
- Ausencia de autoridad sobre el Host.

**B. Coherencia teórica**
- Cada transición puede rastrearse a criterios definidos.
- Cada módulo enlaza sus constructos con fuentes e hipótesis.
- Estados mixtos y coexistencia no se descartan de forma artificial.
- Se puede retirar un modulador sin reescribir el appraisal core.
- Las hipótesis pueden refutarse mediante pruebas.

**C. Validez empírica**
- Debe evaluarse por separado con diseños y datos adecuados, cuando proceda.
- Los tests sintéticos no prueban similitud con la psicología humana.
- La coincidencia con etiquetas de usuarios no demuestra una experiencia subjetiva.
- No se hará diagnóstico de emociones de personas usuarias.

## 10. Secuencia recomendada de investigación y prototipado

1. Formalizar el contrato de appraisal y los criterios iniciales sin coeficientes.
2. Diseñar AppraisalProfile con valor, confianza, evidencia, fuente y estado observado/inferido/desconocido.
3. Separar core affect dimensional de los perfiles de episodios.
4. Definir el esquema de grafo de componentes: nodo, arista, dirección, retardo, fuerza hipotética, origen y versión.
5. Crear dos o tres escenarios sintéticos para validar el flujo, sin etiquetar sus resultados como emociones humanas reales.
6. Implementar un prototipo de episodios en Python con coexistencia y terminación temporal.
7. Añadir un modulador independiente y pruebas de ablación.
8. Diseñar integración de tendencias motivacionales como propuestas no ejecutables.
9. Recién después, diseñar una migración del motor v0.7.0.

## 11. Riesgos de diseño que deben evitarse

- Convertir palabras como miedo, alegría o ira en variables mágicas sin mecanismos.
- Tratar la salida textual del LLM como evidencia objetiva de un estado afectivo.
- Confundir confianza del modelo con certeza del mundo.
- Equiparar la carga de CPU con fatiga humana o una batería baja con hambre.
- Forzar una única categoría activa por ciclo.
- Asignar valores ausentes como neutrales.
- Afirmar que el avatar representa una experiencia real.
- Permitir que EFES decida o ejecute acciones externas.
- Llamar validación científica a un conjunto de pruebas unitarias.

## 12. Conclusión

La recomendación para HEA es adoptar un **modelo componencial appraisal-driven, de dinámica temporal y componentes conectados en red, con afecto dimensional auxiliar**.

Esta decisión obtiene lo más útil de distintos enfoques sin asumir que alguno explica por sí solo toda la emoción humana. Es lo suficientemente modular para crecer en Python 3 y permite conservar el motor actual mientras se investigan contratos más precisos.

La recomendación queda **provisional y pendiente de aprobación del responsable del proyecto**. No se ha implementado todavía el modelo nuevo ni se han modificado los pesos o algoritmos de EFES 1.5.0.

## 13. Referencias

1. Sander, D. (2025). *Theories of Emotion for Human Affective Neuroscience*. En The Cambridge Handbook of Human Affective Neuroscience, pp. 7–32. Cambridge University Press. https://doi.org/10.1017/9781009342919.003
2. Scherer, K. R. & Moors, A. (2019). *The Emotion Process: Event Appraisal and Component Differentiation*. Annual Review of Psychology, 70, 719–745. https://doi.org/10.1146/annurev-psych-122216-011854
3. Yeo, G. C. & Ong, D. C. (2024). *Associations between cognitive appraisals and emotions: A meta-analytic review*. Psychological Bulletin, 150(12), 1440–1471. https://doi.org/10.1037/bul0000452
4. Russell, J. A. (2003). *Core affect and the psychological construction of emotion*. Psychological Review, 110(1), 145–172. https://doi.org/10.1037/0033-295X.110.1.145
5. Russell, J. A. & Barrett, L. F. (1999). *Core affect, prototypical emotional episodes, and other things called emotion: dissecting the elephant*. Journal of Personality and Social Psychology, 76(5), 805–819. https://doi.org/10.1037/0022-3514.76.5.805
6. Lange, J. & Zickfeld, J. H. (2021). *Emotions as Overlapping Causal Networks of Emotion Components: Implications and Methodological Approaches*. Emotion Review, 13(2), 157–167. https://doi.org/10.1177/1754073920988787
7. Lange, J. & Zickfeld, J. H. (2023). *Comparing implications of distinct emotion, network, and dimensional approaches for co-occurring emotions*. Emotion. https://doi.org/10.1037/emo0001214
8. Dukes, D. & Sander, D. (2024). *Affectivism and the Emotional Elephant: How a Componential Approach Can Reconcile Opposing Theories to Serve the Future of Affective Sciences*. Affective Science, 5, 196–200. https://doi.org/10.1007/s42761-024-00272-y
9. Castellanos, S., Osuna Cuen, E., Padilla, E. L. & Rodríguez, L.-F. (2026). *Systematic guidelines for extending the appraisal process in computational models of emotion*. Cognitive Systems Research, 96, 101442. https://doi.org/10.1016/j.cogsys.2026.101442
10. Ortony, A., Clore, G. L. & Collins, A. (1988). *The Cognitive Structure of Emotions*. Cambridge University Press.
11. Gratch, J. & Marsella, S. (2022). *There and Back Again: OCC and Affective Computing*. En The Cognitive Structure of Emotions, pp. 232–247. Cambridge University Press. https://doi.org/10.1017/9781108934053.012
12. Barrett, L. F. & Lida, T. (2024). *Constructionist theories of emotions in psychology and neuroscience*. En Emotion Theory: The Routledge Comprehensive Guide, cap. 17.
13. Stanford Encyclopedia of Philosophy. *Emotion*. https://plato.stanford.edu/entries/emotion/

Fuentes destacadas y límites:
- La página del capítulo de Sander (2025) ofrece resumen editorial y taxonomía de cinco familias, no acceso íntegro al capítulo.
- El metaanálisis de Yeo y Ong sintetiza asociaciones appraisal-emoción; no demuestra causalidad determinista.
- Los resultados de redes de Lange y Zickfeld proceden de estudios concretos de coexistencia y no garantizan validez universal.
- ACME-IFSG (2026) propone un proceso de ingeniería reciente; no es aún un estándar universal.
