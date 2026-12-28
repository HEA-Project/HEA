# EFES P12 — Registro de datasets candidatos

**Estado:** análisis documental; ningún dataset descargado, redistribuido o integrado en HEA.  
**Propósito:** identificar tareas de benchmark apropiadas y evitar interpretar anotaciones como verdad psicológica.

## Resumen

| Dataset | Modalidad y escala aproximada | Tarea para la que podría servir | Restricciones y cautelas |
|---|---|---|---|
| GoEmotions | Texto inglés; aproximadamente 58.000 comentarios Reddit, 27 categorías emocionales y Neutral | Evaluación descriptiva de etiquetas multiclase en texto | Dominio Reddit en inglés; anotación humana; no es Ground Truth de sentimiento interno. Revisar licencia y condiciones del paper/repositorio. |
| EmoBank | Aproximadamente 10.000 oraciones con anotaciones de valencia, activación y dominancia; perspectivas de autor y lector | Estudio de anotación VAD y efectos de perspectiva | El repositorio indica CC-BY-SA 4.0, pero el corpus incorpora materiales derivados de fuentes previas; revisar también los derechos/avisos de las fuentes originales. |
| MELD | Aproximadamente 1.433 diálogos y 13.000 utterances de la serie *Friends*; audio, video y texto; siete etiquetas emocionales y tres de sentimiento | Benchmark contextual y multimodal de diálogo actuado | Datos derivados de obras audiovisuales de terceros; no asumir que la licencia del código cubre los medios. Revisar términos de descarga, derechos de clips y redistribución. |
| IEMOCAP | Cerca de 12 horas de material audiovisual y texto; 10 actores, improvisación y escenas guionizadas, etiquetas categóricas/dimensionales | Evaluación multimodal controlada y estudio del acuerdo entre anotadores | Acceso bajo solicitud y formulario de release; verificar la licencia/condiciones vigentes con USC antes de obtener o usar datos. |

## 1. GoEmotions

- Publicación: Demszky et al. (2020), *GoEmotions: A Dataset of Fine-Grained Emotions*. ACL 2020.
- Fuente primaria: https://aclanthology.org/2020.acl-main.372/
- Contenido publicado: unos 58k comentarios de Reddit en inglés; 27 etiquetas emocionales y Neutral.
- Uso potencial: tarea de clasificación de etiquetas anotadas en comentarios de Reddit, comparar resultados por categoría y estudiar confusiones.
- Límites: etiquetas de anotadores sobre lenguaje contextual, no mediciones fisiológicas ni acceso directo a estados privados. El dominio de Reddit y el idioma inglés limitan la generalización.
- Condición: inspeccionar licencia, términos y atribución de la versión exacta antes de descargar o crear derivados.

## 2. EmoBank

- Publicación: Buechel y Hahn (2017), *EmoBank: Studying the Impact of Annotation Perspective and Representation Format on Dimensional Emotion Analysis*. EACL 2017.
- Paper: https://aclanthology.org/E17-2092/
- Repositorio: https://github.com/JULIELab/EmoBank
- Contenido: aproximadamente 10k oraciones con anotaciones dimensionales de valencia, activación y dominancia; documenta perspectivas de autor y lector.
- Uso potencial: investigar el impacto de la perspectiva del anotador y realizar benchmarks de regresión VAD.
- Límites: una puntuación VAD anotada no mide directamente el estado interno del autor ni del lector. La perspectiva y el acuerdo de los anotadores deben formar parte del análisis.
- Licencia: el repositorio declara CC-BY-SA 4.0. El corpus tiene procedencia de fuentes anteriores, entre ellas MASC/ANC y SemEval; se deben comprobar sus licencias/avisos y condiciones antes de redistribuir derivados.

## 3. MELD

- Paper: Poria et al. (2019), *MELD: A Multimodal Multi-Party Dataset for Emotion Recognition in Conversations*. ACL 2019.
- Paper: https://aclanthology.org/P19-1050/
- Página oficial: https://affective-meld.github.io/
- Contenido: conversaciones y utterances procedentes de *Friends*, con texto, audio y video; anotaciones de emoción y sentimiento.
- Uso potencial: estudio de contexto de diálogo y de tareas multimodales sobre material actuado.
- Límites: escenas guionizadas/interpretadas no representan conversaciones cotidianas sin sesgo. Los clips son obras audiovisuales protegidas; no empaquetar ni redistribuir.
- Condición: verificar el texto de la licencia y los términos de los medios en la página oficial antes de cualquier utilización. No inferir derechos de video/audio a partir del código fuente.

## 4. IEMOCAP

- Publicación: Busso et al. (2008), *IEMOCAP: Interactive emotional dyadic motion capture database*. Language Resources and Evaluation, 42, 335–359.
- Página oficial USC SAIL: https://sail.usc.edu/iemocap/iemocap_release.htm
- Contenido: aproximadamente 12 horas de interacción audiovisual, diez actores, segmentos improvisados y guionizados, transcripciones y anotaciones categóricas/dimensionales de varios anotadores.
- Uso potencial: estudiar tareas controladas de reconocimiento en audio/video/texto y acuerdo entre evaluadores.
- Límites: muestra pequeña y de actores; actuación no equivale a experiencia emocional espontánea; riesgos de fuga si segmentos de una misma persona/sesión aparecen en más de un split.
- Acceso: solicitar el dataset y revisar el release form/licencia y restricciones actuales antes de su uso.

## Política de uso en HEA

1. No integrar datasets ni material audiovisual protegido al repositorio del código.
2. No usar anotaciones para inferir ni afirmar el estado emocional real de una persona usuaria.
3. No ajustar parámetros de EFES hasta que exista un protocolo de evaluación de nivel B que declare claramente qué tarea se está midiendo y qué dato queda fuera.
4. Separar entrenamiento, validación y prueba por autor, conversación, actor o sesión según la fuente para reducir fuga.
5. Reportar distribución de clases, desbalance, incertidumbre, acuerdo de anotadores y fallos por grupo/clase.
6. Confirmar licencias, procedencia y términos vigentes en las fuentes oficiales antes de descargar, entrenar, modificar, publicar o redistribuir.

## Estado de adquisición

**No se adquirieron archivos ni se incorporaron datos de estos conjuntos a HEA en P12.** Este documento es un registro de candidatos y no concede licencias, derechos de acceso ni permisos de redistribución.
