# EFES P12 — Revisión científica y operacional

**Fecha de cierre:** 2026-12-27  
**Estado:** revisión narrativa completada; validación empírica del modelo HEA pendiente  
**Alcance:** investigación de marcos teóricos, análisis de benchmarks públicos y diseño de un protocolo de evaluación. No se descargaron datasets, entrenaron modelos ni estudiaron participantes para esta fase.

## 1. Conclusión ejecutiva

P12 recomienda conservar la arquitectura componencial de EFES como una hipótesis de ingeniería: evaluación de acontecimientos (appraisal), diferenciación de componentes, episodios concurrentes, estado dimensional auxiliar y propuestas motivacionales no ejecutables.

La evidencia actual es compatible con asociaciones entre evaluaciones y categorías emocionales, pero no respalda reglas deterministas universales. El metaanálisis de Yeo y Ong (2024) integró 2.634 tamaños de efecto, 309 estudios y 251 informes; 75 % de las relaciones hipotetizadas resultaron estadísticamente significativas, con una correlación media de r = .33. Esto es evidencia de asociación agregada, no una tabla universal de causalidad, no coeficientes listos para copiar a EFES y no validación del software HEA.

El afecto nuclear de Russell es útil como representación dimensional auxiliar. No sustituye los episodios, la evaluación, el contexto ni la dinámica de componentes. El Component Process Model ofrece un marco de proceso, pero sus componentes biológicos deben traducirse a variables computacionales limitadas; una variable artificial no es una respuesta autonómica humana.

Los estudios de redes de componentes ofrecen un argumento para permitir solapamiento y coexistencia. La evidencia disponible sigue circunscrita a los diseños, poblaciones, categorías y medidas estudiadas; no justifica fijar una red universal de emociones.

## 2. Evidencia examinada y consecuencias para el diseño

### 2.1 Appraisal y emoción

Yeo y Ong (2024) publicaron una revisión metaanalítica de asociaciones entre dimensiones de appraisal y emociones. Sus resultados apoyan que múltiples evaluaciones guardan relación estadística con distintas categorías, pero la heterogeneidad de dimensiones, tareas y operacionalizaciones impide trasladar el resultado a una regla uno-a-uno.

**Consecuencia para EFES:** mantener appraisal como mecanismo configurable y trazable. Cada dimensión debe documentar su definición, escala, evidencia y procedencia. No codificar reglas tales como «novedad alta siempre produce sorpresa» como ley psicológica. Los valores de los proyectores y las constantes temporales actuales siguen siendo parámetros de ingeniería.

Fernando, Kashima y Laham (2017) revisan alternativas a los modelos de appraisal de conjunto fijo y destacan que la selección y granularidad de evaluaciones sigue siendo un problema teórico y metodológico abierto.

### 2.2 Proceso, componentes y afecto dimensional

Scherer describe la emoción como una arquitectura dinámica de componentes que se diferencian y coordinan temporalmente. Russell distingue el afecto nuclear dimensional de episodios emocionales prototípicos y de otros fenómenos llamados emoción.

**Consecuencia para EFES:** conservar las capas separadas. CoreAffectState describe un estado dimensional operacional; EmotionEpisode describe un episodio con linaje y componentes; MoodState conserva su dinámica de fondo. No se permite que un vector dimensional se presente como una emoción completa ni que FeelingRepresentation se interprete como experiencia subjetiva.

### 2.3 Componentes superpuestos

Los enfoques de redes describen componentes que pueden participar en más de un episodio y cambiar en el tiempo. Los estudios de Lange y Zickfeld apoyan que este enfoque puede explicar ciertos casos de coexistencia mejor que modelos categóricos o dimensionales comparados en sus experimentos.

**Consecuencia para EFES:** conservar EmotionGraph como grafo tipado y versionado. Las aristas registradas son relaciones del modelo de software, no causalidad psicológica demostrada. No activar inferencia automática de relaciones sin una hipótesis y validación independientes.

### 2.4 Incertidumbre y conocimiento incompleto

Las medidas de evaluación psicológica y las anotaciones de datasets son dependientes de tarea, contexto, perspectiva y anotador. Una etiqueta anotada no es acceso directo a un estado privado.

**Consecuencia para EFES:** UNKNOWN se conserva distinto de cero, neutralidad o ausencia. Cuando la evidencia no soporte una actualización, el motor debe abstenerse en vez de fabricar un estado neutral. Las salidas propuestas por un LLM continúan como datos no confiables.

## 3. Benchmarks públicos: alcance y advertencias

Se revisaron GoEmotions, EmoBank, MELD e IEMOCAP como posibles instrumentos de investigación. El registro completo, las restricciones y los usos permitidos constan en DATASET-REGISTER-P12.md.

Ninguno es una medición objetiva de sentimientos internos de una persona usuaria de HEA. GoEmotions y EmoBank son conjuntos basados en texto y anotaciones humanas; MELD e IEMOCAP aportan contexto audiovisual/diálogo, pero sus contextos y condiciones de obtención son específicos. Los resultados no se deben generalizar a otros idiomas, grupos o situaciones sin validación externa.

**Resultado operativo de P12:** se creó un registro de datasets y un protocolo de evaluación. No se descargó ni incluyó en el repositorio material protegido, no se entrenó un clasificador y no se calibró ningún parámetro del modelo con esos datos.

## 4. Protocolo recomendado de evaluación

Se establecen tres niveles no intercambiables:

| Nivel | Qué verifica | Evidencia aceptable | Qué no permite afirmar |
|---|---|---|---|
| A — Software | Contratos, límites, invariantes, persistencia, concurrencia, autorización | Pruebas unitarias, integración, fuzzing acotado y estrés reproducible | Validez psicológica |
| B — Modelo computacional | Comportamiento reproducible de la hipótesis computacional | Escenarios sintéticos, ablaciones, sensibilidad, benchmarks públicos correctamente licenciados y splits sin fuga | Experiencia subjetiva o estado real de usuario |
| C — Empírico humano | Validez de constructos en personas y contextos definidos | Protocolo preregistrado, ética, consentimiento, muestra justificada, medidas validadas, análisis de acuerdo e incertidumbre | Validez universal, diagnóstico o conciencia artificial |

P12 completa el diseño de niveles A/B/C y la revisión bibliográfica narrativa. El nivel C no se ha ejecutado y no se considera implícito en los tests actuales.

### 4.1 Métricas sugeridas para futuras tareas de nivel B

- Clasificación descriptiva: macro-F1, precisión/recall por clase, matriz de confusión y resultados desglosados por clase.
- Calibración: Brier score o Expected Calibration Error cuando el modelo produzca probabilidades calibrables; reportar además la tasa de abstención.
- Acuerdo de anotadores: Krippendorff's alpha o kappa apropiado al tipo de etiqueta y diseño.
- Dinámica: estabilidad, sensibilidad a parámetros, propagación de UNKNOWN, dependencia de contexto, repetibilidad y análisis de ablación.
- Generalización: separación por autor, conversación, sesión o actor según el dataset; ninguna muestra del mismo grupo o diálogo debe filtrarse entre entrenamiento y prueba.

No se escogerá un único número de puntuación como evidencia total de calidad. Deben publicarse las limitaciones, distribución de datos, intervalos y fallos por clase.

## 5. Criterios de aceptación de P12

- [x] Revisar fuentes teóricas y un metaanálisis de appraisal.
- [x] Separar la evidencia asociativa de la causalidad.
- [x] Evaluar las restricciones y límites de cuatro benchmarks públicos.
- [x] Especificar niveles A/B/C y métricas para futuras evaluaciones.
- [x] Mantener parámetros no calibrados como configuración de ingeniería.
- [x] Declarar que no se hizo validación empírica humana.
- [x] No descargar, distribuir ni entrenar con datasets en P12.

## 6. Conclusión y estado

P12 queda cerrado como fase de investigación y definición del protocolo. No se cierra la pregunta científica sobre si el modelo actual representa adecuadamente constructos psicológicos; esa pregunta requiere trabajos empíricos independientes. HEA puede afirmar que implementa variables afectivas computacionales y que sus invariantes de software se prueban. No puede afirmar que siente, que ha validado emociones humanas o que diagnostica el estado afectivo de nadie.

## 7. Fuentes principales

- Yeo, G. C. & Ong, D. C. (2024). *Associations between cognitive appraisals and emotions: A meta-analytic review*. Psychological Bulletin, 150(12), 1440–1471. https://doi.org/10.1037/bul0000452
- Scherer, K. R. (2009). *The dynamic architecture of emotion: Evidence for the component process model*. Cognition and Emotion, 23(7), 1307–1351. https://doi.org/10.1080/02699930902928969
- Russell, J. A. (2003). *Core affect and the psychological construction of emotion*. Psychological Review, 110(1), 145–172. https://doi.org/10.1037/0033-295X.110.1.145
- Fernando, J. W., Kashima, Y. & Laham, S. M. (2017). *Alternatives to the fixed-set model: A review of appraisal models of emotion*. Cognition and Emotion, 31(1), 19–32. https://doi.org/10.1080/02699931.2015.1074548
- Lange, J. & Zickfeld, J. H. (2021). *Emotions as Overlapping Causal Networks of Emotion Components*. Emotion Review, 13(2), 157–167. https://doi.org/10.1177/1754073920988787
- Lange, J. & Zickfeld, J. H. (2023). *Comparing implications of distinct emotion, network, and dimensional approaches for co-occurring emotions*. Emotion. https://doi.org/10.1037/emo0001214
- NIST (2023). *Artificial Intelligence Risk Management Framework (AI RMF 1.0)*. https://doi.org/10.6028/NIST.AI.100-1

Ver DATASET-REGISTER-P12.md para las fuentes de cada conjunto de datos. Cada benchmark debe revisarse en su fuente oficial y en su licencia antes de cualquier descarga, modificación, redistribución o uso comercial.
