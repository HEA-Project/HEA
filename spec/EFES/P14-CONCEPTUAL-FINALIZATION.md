# EFES P14 — Conceptual Finalization

**Fecha:** 2026-12-27  
**Estado:** CERRADA — decisiones conceptuales aceptadas para el primer modelo computacional  
**Base de software:** HEA 1.19.0 / EFES P0–P13  
**Tipo de cambio:** especificación; no modifica código ni algoritmos existentes

## 1. Objetivo

P14 fija el vocabulario, los límites ontológicos y las decisiones arquitectónicas que deben gobernar los próximos emuladores. El resultado es una convención de ingeniería coherente, no una teoría psicológica universal ni una afirmación de experiencia subjetiva.

## 2. Arquitectura seleccionada

Se adopta una arquitectura híbrida y componencial:

1. **Appraisal:** evaluación estructurada de acontecimientos relevantes para objetivos, expectativas, normas declaradas y posibilidades de respuesta.
2. **Proceso y componentes:** los episodios se construyen a partir de componentes diferenciados que pueden evolucionar y coexistir.
3. **Red de componentes:** el grafo representa relaciones explícitas entre episodios y componentes. Sus aristas son hipótesis o relaciones del software, no causalidad psicológica demostrada.
4. **Afecto dimensional auxiliar:** valencia y activación representan dos dimensiones computacionales continuas. No sustituyen los episodios ni son una emoción completa.
5. **Perfiles categoriales:** nombres como alegría, miedo o frustración serán etiquetas descriptivas asociadas a perfiles revisables; nunca programas humanos universales.
6. **Motivación:** las tendencias son propuestas internas no ejecutables.
7. **Regulación:** una capa separada puede proponer transformaciones internas acotadas, sujetas al Host.

Esta combinación toma como referencias complementarias appraisal, Component Process Model, afecto nuclear y modelos de red. La literatura no justifica convertir una de estas familias en explicación exclusiva.

## 3. Glosario normativo de HEA

| Término | Definición operativa |
|---|---|
| Affective event | Acontecimiento estructurado, con origen, tiempo, evidencia y procedencia. |
| Appraisal | Perfil de evaluaciones atribuidas a un acontecimiento; admite valores desconocidos. |
| Emotion episode | Registro temporal de componentes asociados a un evento y a un appraisal. |
| Emotion profile | Plantilla versionada para describir patrones de componentes; no es una ley biológica. |
| Core affect | Estado dimensional auxiliar con valencia [-1,1] y activación [0,1]. |
| Mood state | Estado de fondo con dinámica temporal propia y configuración explícita. |
| Sentiment disposition | Evaluación relativamente persistente y dirigida a un objeto identificado. |
| Motivational tendency | Propuesta interna tipada de prioridad o preparación; no es una orden. |
| Operational need | Déficit o condición computacional declarado respecto a un objetivo o presupuesto. |
| Regulation | Proceso controlado que propone y, tras validación, actualiza estados internos permitidos. |
| Affective representation | Vista integrada, versionada y derivada de estados EFES; no equivale a un sentimiento vivido. |
| Subjective feeling | Concepto fenomenológico que HEA no afirma poseer ni medir. |

## 4. Separaciones obligatorias

- Un **episodio emocional** se refiere a un evento o conjunto de eventos identificables; un **mood state** es un estado de fondo, no necesariamente atribuido a un solo evento.
- **Core affect** no es una etiqueta emocional ni reemplaza el grafo.
- Una **sentiment disposition** se dirige a un objeto declarado; no es automáticamente un vínculo interpersonal.
- Una **need** describe una condición operacional del sistema; no debe denominarse hambre, dolor, cansancio o necesidad humana.
- Una **tendency** puede pedir revisión, exploración o espera; nunca porta código, herramientas ni capacidades.
- Una **affective representation** agrega referencias y resúmenes; no es una fuente de verdad independiente ni un módulo que se reescribe a sí mismo.
- Una salida expresiva del avatar o de la voz es una decisión de presentación, no evidencia de una experiencia interna.

## 5. Decisiones aceptadas en P14

Las propuestas anteriores se promueven a decisiones permanentes:

| Propuesta anterior | Decisión registrada |
|---|---|
| P-ADR-011, 012 y 013 | EFES-ADR-013 — arquitectura híbrida y componencial |
| P-ADR-014 | EFES-ADR-014 — categorías como perfiles descriptivos |
| P-ADR-015 | EFES-ADR-015 — moduladores independientes y trazables |
| P-ADR-016 | EFES-ADR-016 — UNKNOWN permanece explícito |
| P-ADR-017 | EFES-ADR-020 — tendencias no ejecutables |
| P-ADR-018 | EFES-ADR-017 — telemetría y estado afectivo separados |
| P-ADR-019 | EFES-ADR-019 — el LLM no es la fuente de verdad afectiva |

También se registran:
- **EFES-ADR-018:** SentimentDisposition es una disposición evaluativa dirigida a un objeto no personal en la primera versión.
- **EFES-ADR-021:** AffectiveRepresentation sustituye a FeelingRepresentation como nombre de la estructura integrada.
- **EFES-ADR-022:** regulación computacional acotada, determinista bajo configuración fija y subordinada al Host.

Los detalles y límites figuran en DECISIONS.md.

## 6. Evidencia y límites

Las fuentes apoyan marcos complementarios, no una traducción directa de procesos humanos a software:

- Scherer (2009) describe una arquitectura dinámica y componencial del episodio emocional.
- Russell (2003) distingue core affect de episodios y estados de ánimo.
- Frijda y Mesquita (2000) describen los sentiments como actitudes cuyo objeto tiene relevancia para preocupaciones; HEA adopta solo una convención computacional limitada de disposición dirigida a objeto.
- Gross (1998, 2015) organiza la regulación en distintos puntos del proceso; HEA no implementará estrategias clínicas ni afirmará reproducir regulación humana.
- Castellanos et al. (2026) proponen formalizar factores influyentes como moduladores con contratos explícitos y validación de coherencia.

## 7. Criterios de cierre

- [x] Vocabulario diferenciado para emoción, afecto, ánimo, disposición, motivación, necesidad y representación.
- [x] Arquitectura híbrida aceptada.
- [x] Categorías definidas como perfiles revisables.
- [x] UNKNOWN y procedencia preservados.
- [x] LLM separado de la autoridad y del estado persistente.
- [x] Necesidades computacionales separadas de analogías fisiológicas.
- [x] Decisiones trasladadas a DECISIONS.md.
- [x] Preguntas conceptuales actualizadas en OPEN-QUESTIONS.md.

**Conclusión:** P14 queda cerrada. La selección de parámetros, umbrales, perfiles concretos y tiempos de dinámica permanece pendiente de experimentación y no se inventa en esta fase.


## 8. Referencias principales

- Scherer, K. R. (2009). The dynamic architecture of emotion: Evidence for the component process model. *Cognition and Emotion*, 23(7), 1307–1351. https://doi.org/10.1080/02699930902928969
- Russell, J. A. (2003). Core affect and the psychological construction of emotion. *Psychological Review*, 110(1), 145–172. https://doi.org/10.1037/0033-295X.110.1.145
- Russell, J. A. & Barrett, L. F. (1999). Core affect, prototypical emotional episodes, and other things called emotion. *Journal of Personality and Social Psychology*, 76(5), 805–819. https://doi.org/10.1037/0022-3514.76.5.805
- Frijda, N. H. & Mesquita, B. (2000). Beliefs through emotions. En *Emotions and Beliefs*. Cambridge University Press. https://www.cambridge.org/core/books/emotions-and-beliefs/beliefs-through-emotions/8579F7FE5D6F12F41C31091C7217C3DB
- Gross, J. J. (1998). The emerging field of emotion regulation: An integrative review. *Review of General Psychology*, 2(3), 271–299. https://doi.org/10.1037/1089-2680.2.3.271
- Gross, J. J. (2015). Emotion regulation: Current status and future prospects. *Psychological Inquiry*, 26(1), 1–26. https://doi.org/10.1080/1047840X.2014.940781
- Castellanos, S. et al. (2026). Systematic guidelines for extending the appraisal process in computational models of emotion. *Cognitive Systems Research*, 96, 101442. https://doi.org/10.1016/j.cogsys.2026.101442

Estas referencias fundamentan la selección de conceptos y patrones de diseño. No calibran los parámetros de HEA, no demuestran equivalencia entre módulos de software y procesos humanos, y no validan experiencia subjetiva.
