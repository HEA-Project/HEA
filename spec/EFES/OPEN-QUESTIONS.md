# EFES — Preguntas abiertas

Estas preguntas deben resolverse mediante investigación, prototipos o decisiones explícitas. No se convertirán en supuestos implícitos del código.

## Fundamentos

1. ¿Qué teoría de emoción ofrece el mejor marco operacional para la primera implementación, y qué fenómenos deja fuera?
2. ¿Qué componentes del modelo de proceso de Scherer pueden trasladarse al software sin fingir equivalencias biológicas?
3. ¿Cómo distinguir operacionalmente el afecto nuclear de un episodio emocional completo?
4. ¿Qué definición precisa de sentimiento subjetivo se adoptará para la documentación, y cómo se nombrará la representación computacional sin sugerir fenomenología?
5. ¿Qué definición de sentimiento-disposición resulta más útil y consistente para HEA, dado que el término sentiment tiene usos distintos?
6. ¿Qué diferencias entre estado de ánimo y emoción deben representarse más allá de la duración?

## Modelo computacional

7. ¿Qué dimensiones afectivas serán necesarias y qué evidencia respalda cada una?
8. ¿Cómo se representarán simultáneamente episodios emocionales mixtos o en conflicto?
9. ¿Qué criterios de evaluación (appraisal) son suficientes para una primera versión?
10. ¿Cómo se modelarán agencia, atribución causal, certeza y evidencia incompleta?
11. ¿Qué estados tendrán persistencia temporal propia y qué mecanismos de decaimiento se usarán?
12. ¿Cómo interactuarán estado de ánimo, disposiciones y episodios sin introducir ciclos de realimentación inestables?
13. ¿Qué clase de objetivos o variables regulatorias pueden considerarse necesidades computacionales y cuáles deben excluirse?
14. ¿Cómo se diferenciará una tendencia motivacional de una orden o acción ejecutable?

## Datos, evaluación y seguridad

15. ¿Qué métricas pueden evaluar coherencia funcional sin confundirlas con una medición de emoción humana?
16. ¿Qué datos sintéticos y escenarios de prueba cubrirán los casos límite?
17. ¿Cómo se medirá la calibración de incertidumbre y qué debe ocurrir ante evidencia insuficiente?
18. ¿Qué información podrá conservarse en memoria y durante cuánto tiempo?
19. ¿Qué salidas expresivas del avatar o voz se permitirán sin dar a entender que son pruebas de experiencia subjetiva?
20. ¿Qué interfaces limitarán la influencia de EFES sobre LLM, memoria, GS y ACP?

## Refinamientos tras P7 (2026-12-27)

48. ¿Qué punto de extensión del Host debe poseer la bandeja y cómo se vincula a su ciclo de vida sin iniciar tareas autónomas?
49. ¿Qué modelo de identidad/autenticación del Host debe respaldar reviewer_id y los estados de revisión?
50. ¿Qué política de retención y borrado debe aplicarse a las propuestas en RAM y a cualquier futuro registro durable?
51. ¿Cómo evitar que ACKNOWLEDGED se interprete erróneamente como aprobación de una acción en capas superiores?
52. ¿Qué esquema de auditoría de solo metadatos permite explicar una decisión sin conservar payloads sensibles?

## Refinamientos tras P6 (2026-12-27)

43. ¿Qué pruebas de estrés deben cubrir políticas greedy de conflicto cuando existen preferencias cíclicas entre varios tipos de tendencia?
44. ¿Debe la política futura arbitrar solo dentro de un mismo episodio o también comparar propuestas de varios episodios activos?
45. ¿Qué interfaz de solo propuesta permitirá al Host consumir ArbitrationResult sin convertirlo automáticamente en una autorización?
46. ¿Cómo se auditará la decisión del Host de aceptar, ignorar o diferir una tendencia sin almacenar contenido sensible innecesario?
47. ¿Qué invariantes deben cumplirse al traducir una tendencia seleccionada a un candidato ACP, si esa integración llega a aprobarse?

## Refinamientos tras P5 (2026-12-27)

38. ¿Qué política explícita de arbitraje debería resolver tendencias incompatibles sin permitir que EFES ejecute acciones?
39. ¿Cómo evitar starvation o oscilación de prioridades cuando reglas concurrentes producen propuestas repetidas?
40. ¿Qué criterio de evidencia permitiría que una tendencia persistiera más allá de su TTL sin convertir una hipótesis en hecho?
41. ¿Cuándo conviene soportar condiciones categóricas/estructuradas, y qué esquema permitiría validarlas de forma segura?
42. ¿Qué límites y políticas de retención debería aplicar el Host si decide persistir tendencias?

## Refinamientos tras P4 (2026-12-27)

33. ¿Qué conjuntos de datos y diseños de validación podrían justificar los coeficientes de cada proyección appraisal → valencia/activación sin confundir ajuste estadístico con mecanismo psicológico?
34. ¿Cómo se debe propagar incertidumbre multidimensional y dependencia entre dimensiones cuando se calibre un proyector?
35. ¿Qué criterios empíricos diferenciarían una dinámica de estado de ánimo computacional útil de un simple filtro temporal configurable?
36. ¿Qué política de migración preservaría la compatibilidad entre AffectVector legado (incluye dominance) y CoreAffectState (valencia/activación)?
37. ¿Qué persistencia, caducidad y privacidad deben aplicarse a MoodState antes de integrarlo con memoria?

## Investigación pendiente

21. Comparar modelos dimensionales, modelos de evaluación y modelos de construcción psicológica.
22. Revisar la literatura de sentimientos-disposición, actitudes afectivas y compromisos duraderos.
23. Revisar modelos de regulación emocional y su posible traducción a mecanismos de software.
24. Definir criterios de aceptación científica separados de los criterios de aceptación de software.

## Cuestiones refinadas tras la revisión comparativa (2026-12-27)

25. ¿Qué dimensiones de appraisal se implementarán en P0 y cuáles quedan para fases posteriores?
26. ¿Qué representación mínima de un nodo y una arista permitirá modelar relaciones sin afirmar causalidad empírica no demostrada?
27. ¿Qué datos permitirán distinguir evidencia observada, inferencia del LLM y supuesto de ingeniería?
28. ¿Cómo se definen y miden los horizontes temporales de episodios y estados de ánimo en HEA sin copiar duraciones humanas arbitrarias?
29. ¿Qué propiedades del modelo OCC conviene aprovechar como estructura computacional, y cuáles son demasiado restrictivas para EFES?
30. ¿Qué experimentos de ablación permitirán medir la contribución de cada modulador?
31. ¿Cómo preservar compatibilidad con AffectVector si se separa dominance de core affect?
32. ¿Qué criterios diferencian una buena categorización descriptiva de una hipótesis sobre mecanismo afectivo?

## Refinamientos tras P8/P9 (2026-12-27)

53. ¿Qué proveedor externo de identidad (si alguno) debe integrarse para autenticar cuentas humanas antes de que la aplicación emita credenciales bearer?
54. ¿Qué política de retención, exportación y borrado sería aceptable si una futura versión añade persistencia de propuestas?
55. ¿Qué duración y acceso de retención deben tener los registros hash-chain de permisos en distintos despliegues?
56. ¿Qué benchmarks de carga y concurrencia deben ejecutarse antes de elevar los límites de inbox y revisores?
57. ¿Qué diseños de estudios empíricos, separados del producto y con revisión ética, podrían evaluar constructos psicológicos sin inferir estados personales de usuarios?
58. ¿Qué datos y métodos de calibración justificarían cualquier coeficiente de appraisal o constante temporal sin introducir equivalencias biológicas infundadas?

## Cierre de P12 — investigación y protocolo (2026-12-27)

P12 se cierra como revisión narrativa y definición de evaluación:
- Se documentó evidencia de appraisal, proceso componencial, afecto dimensional y redes superpuestas.
- Se registraron GoEmotions, EmoBank, MELD e IEMOCAP con sus tareas, límites y puntos de licencia.
- Se definieron niveles A (software), B (comportamiento computacional) y C (validación empírica humana).
- No se descargaron datasets, no se ejecutó benchmark público y no se realizó investigación con participantes.

Quedan abiertas las cuestiones de validez empírica, la justificación de parámetros mediante una tarea B bien especificada y la eventual evaluación C bajo protocolo ético independiente. P12 no valida psicológicamente los mecanismos de HEA.

## Cierre de P13 — frontera de autorización/ejecución (2026-12-27)

P13 implementa un dispatcher opcional propiedad del Host para handlers Python explícitamente registrados antes del arranque. Solicita una confirmación afirmativa desde la aplicación confiable, crea una capacidad de alcance exacto, la vincula a una petición inmutable y utiliza una credencial de un solo uso con expiración y auditoría obligatoria.

La capa no proporciona autenticación de cuentas, MFA, interfaz de confirmación, aislamiento de procesos, coordinación multi-Host ni garantía de exactamente-una-vez para efectos externos. Los handlers deben ser código confiable, validados por el proveedor y estrechos en alcance. EFES y los estados ACKNOWLEDGED/DISMISSED/DEFERRED no pueden originar una ejecución por sí solos.

## Pendientes fuera de P12/P13

1. Benchmark público de nivel B, solo después de fijar una tarea concreta y confirmar las licencias/condiciones del corpus.
2. Estudio empírico de nivel C únicamente con revisión ética independiente, consentimiento y medidas definidas; no es requisito para declarar cerrado el desarrollo de software P0–P13.
3. Autenticación de cuentas, MFA y UI de aprobación en una futura aplicación anfitriona, no dentro de EFES.
4. Aislamiento de handlers o integración de workers en procesos/usuarios restringidos si un despliegue futuro requiere ejecutar código no confiable.
5. Protocolo distribuido de propiedad y replay si en el futuro se operan varias instancias Host sobre una misma cola de acciones.


## Cierre de preparación P14–P19 — 2026-12-27

P14–P19 cierran las decisiones y especificaciones necesarias para comenzar la implementación modular. No convierten cuestiones de calibración o validez empírica en hechos.

### Resueltas a nivel de diseño

- Las preguntas 1–6: se adopta arquitectura híbrida; emoción, afecto nuclear, mood, sentiment disposition y sentimiento subjetivo quedan diferenciados.
- Las preguntas 7–14: se fijan valencia/activación auxiliares, episodios coexistentes, dimensiones de appraisal existentes, UNKNOWN, temporalidad explícita, OperationalNeed y motivación no ejecutable.
- Las preguntas 18–20: P17/P18/P19 definen retención opt-in, expresión opcional y fronteras de los módulos.
- Las preguntas 25–32: P14/P16/P18 fijan moduladores independientes, relaciones tipadas, procedencia, perfiles descriptivos y límites de categorización.
- Las preguntas 38–42: se conserva motivación propuesta/no ejecutable, se mantiene arbitraje explícito y se requiere TTL, políticas versionadas y reglas de evidencia.
- Las preguntas 43–47: se mantienen límites de un solo Host; cualquier futura conexión con ACP debe ser propuesta mediada por Host, no ejecución EFES.
- Las preguntas 48–52: P13 y P17–P19 conservan revisión como metadato, no autorización; persistencia y auditoría siguen siendo explícitas.
- Las decisiones P-ADR-011 a P-ADR-019 se promovieron a EFES-ADR-013 a EFES-ADR-020; se añadieron ADR-021 y ADR-022.

### Continúan abiertas por necesitar medición o investigación posterior

1. Benchmarks de nivel B y calibración de cualquier score/umbral de perfil, proyección o disposición.
2. Selección empírica de los moduladores que aporten valor; cada uno requiere ablación.
3. Valores de constantes de tiempo, TTL, pesos y límites de recursos en el hardware objetivo.
4. Política final de retención para cada nueva clase de estado al implementarse.
5. Migración futura del vector legado si alguna vez se decide sustituirlo; no es requisito para I1–I8.
6. Verificación real de rendimiento, temperatura, RAM y latencia después de existir los módulos ejecutables.

### Fuera de alcance de la preparación

- Validación psicológica de nivel C o inferencia del estado privado de una persona usuaria.
- Autenticación externa/MFA, UI de aprobación y coordinación multi-Host de P13.
- Aislamiento de procesos para handlers no confiables.
- Entrenamiento continuo del LLM como sustituto de los motores EFES.

**Conclusión:** las preguntas de arquitectura y contratos necesarias para empezar a programar están resueltas. Los puntos abiertos restantes son tareas de experimentación, calibración o despliegue y no bloquean la primera implementación modular.
