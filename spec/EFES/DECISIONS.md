# EFES — Registro de decisiones

Las decisiones pueden revisarse mediante una nueva entrada. No se deben borrar decisiones históricas: se marcan como reemplazadas y se enlaza la decisión que las sustituye.

## EFES-ADR-001 — Emulación funcional delimitada

**Decisión:** EFES se define como un sistema de emulación funcional de procesos afectivos seleccionados.  
**Motivo:** el proyecto busca representar mecanismos y relaciones funcionales, no limitarse a respuestas lingüísticas que parezcan emocionales.  
**Límite:** esta definición es una convención operativa de HEA, no una distinción científica universal entre simulación y emulación.  
**Estado:** aceptada provisionalmente.

## EFES-ADR-002 — No afirmar experiencia subjetiva

**Decisión:** ningún estado, vector, episodio, etiqueta o representación computacional será presentado como prueba de que HEA siente o experimenta algo.  
**Motivo:** una estructura funcional no demuestra por sí sola experiencia fenomenológica.  
**Estado:** aceptada.

## EFES-ADR-003 — La conciencia queda fuera del alcance

**Decisión:** no se implementará un módulo de conciencia ni una supuesta conciencia artificial durante esta etapa.  
**Motivo:** no existe una explicación científica definitiva y consensuada que justifique tal implementación.  
**Estado:** aceptada.

## EFES-ADR-004 — Enfoque de procesos y componentes

**Decisión:** el diseño inicial estudiará evaluación de acontecimientos, tendencias de acción, respuestas de sistema, integración, regulación y expresión como componentes relacionados.  
**Motivo:** una emoción no se reduce a una palabra o una única puntuación.  
**Estado:** aceptada como marco de trabajo, no como teoría exclusiva.

## EFES-ADR-005 — Fenómenos afectivos separados

**Decisión:** emoción, afecto nuclear, sentimiento subjetivo, estado de ánimo, sentimiento-disposición y motivación tendrán definiciones y tipos de datos separados.  
**Motivo:** sus usos y funciones no son intercambiables en la literatura.  
**Estado:** aceptada provisionalmente.

## EFES-ADR-006 — Implementación modular en Python 3

**Decisión:** Python 3 será el lenguaje principal de implementación de EFES, dentro del paquete existente src/hea/efes/.  
**Motivo:** facilita ampliar, probar y sustituir módulos especializados sin acoplarlos al Host.  
**Estado:** aceptada.

## EFES-ADR-007 — Host conserva la autoridad

**Decisión:** EFES puede emitir estados y tendencias internas, pero no puede otorgar permisos, ejecutar herramientas, modificar políticas ni realizar acciones externas.  
**Motivo:** mantiene la separación entre procesamiento afectivo y autoridad del sistema.  
**Estado:** aceptada.

## EFES-ADR-008 — LLM como proponente, no autoridad afectiva

**Decisión:** un LLM podrá proponer interpretaciones estructuradas cuando esté habilitado, pero EFES validará los datos y conservará el control de sus transiciones.  
**Motivo:** las salidas del LLM son probabilísticas y deben tratarse como datos no confiables.  
**Estado:** aceptada.

## EFES-ADR-009 — Compatibilidad con el prototipo v0.7.0

**Decisión:** el motor existente basado en valencia, activación y dominancia no será reemplazado silenciosamente.  
**Motivo:** HEA 1.5.0 contiene código y pruebas de ese diseño; su evolución requiere una migración versionada.  
**Estado:** aceptada.

## EFES-ADR-010 — No inferir el estado emocional de la persona usuaria

**Decisión:** EFES no diagnosticará ni afirmará conocer sentimientos privados de la persona usuaria a partir de texto o señales ambiguas.  
**Motivo:** evitar atribuciones no verificadas y mantener el alcance centrado en el estado computacional de HEA.  
**Estado:** aceptada.

## EFES-ADR-011 — Evidencia científica por niveles y sin equivalencias fenomenológicas

**Decisión:** EFES distinguirá verificación de software (A), evaluación del comportamiento computacional (B) y validación empírica humana (C). Los resultados, etiquetas de datasets y coeficientes de ingeniería se reportarán según su nivel y alcance; las anotaciones no se tratarán como acceso directo a estados privados.  
**Motivo:** las asociaciones agregadas y benchmarks son útiles pero dependen de tarea, contexto, muestra, medida y anotador.  
**Estado:** aceptada; protocolo documentado en P12. La validación empírica de HEA no se ha realizado.

## EFES-ADR-012 — La ejecución es exclusiva del Host y de código confiable registrado

**Decisión:** EFES, ACP y la bandeja de revisión no ejecutarán propuestas ni concederán permisos. El Host solo podrá despachar una acción declarada mediante un handler registrado por código confiable antes del arranque, con alcance exacto, aprobación humana explícita realizada por la aplicación, credencial de un solo uso y auditoría hash-chain obligatoria.  
**Motivo:** conservar una frontera de autoridad independiente del motor afectivo y de sus propuestas.  
**Límite:** HEA no autentica cuentas ni muestra el prompt de confirmación; la aplicación anfitriona debe autenticar a la persona y presentar exactamente la petición. Los handlers se ejecutan en el mismo proceso y no están aislados.  
**Estado:** aceptada e implementada en P13. No existe ejecución genérica de shell/eval ni herramientas externas incorporadas.


## EFES-ADR-013 — Arquitectura híbrida componencial

**Decisión:** el primer modelo EFES combinará appraisal como evaluación de acontecimientos, episodios y componentes dinámicos, un grafo de relaciones explícitas, afecto dimensional auxiliar y perfiles categoriales revisables. Ninguna familia teórica se toma como explicación exclusiva.  
**Motivo:** las teorías examinadas describen aspectos complementarios y sus resultados no justifican reglas universales uno-a-uno.  
**Límite:** el grafo y sus relaciones son hipótesis del software; no prueban causalidad psicológica.  
**Estado:** aceptada en P14.

## EFES-ADR-014 — Categorías como perfiles descriptivos

**Decisión:** etiquetas emocionales convencionales se representarán mediante perfiles versionados de componentes y condiciones; no activarán secuencias biológicas universales ni forzarán una única etiqueta ganadora.  
**Motivo:** los episodios pueden contener componentes superpuestos y coexistentes.  
**Límite:** coincidencia de software no equivale a probabilidad calibrada ni a una emoción humana observada.  
**Estado:** aceptada en P14.

## EFES-ADR-015 — Moduladores independientes y trazables

**Decisión:** cada factor que influya en appraisal se implementará como modulador separado con entradas, dimensiones destino, transformación, efecto sobre incertidumbre, versión, procedencia y pruebas de ablación.  
**Motivo:** evita integrar factores mediante reglas ad hoc difíciles de evaluar.  
**Límite:** solo se implementarán moduladores con fuentes de datos y justificación explícitas; no se habilitan automáticamente factores humanos o fisiológicos.  
**Estado:** aceptada en P14.

## EFES-ADR-016 — UNKNOWN se propaga y permite abstención

**Decisión:** las dimensiones desconocidas siguen siendo UNKNOWN y pueden producir resultados INDETERMINATE o abstención. No se convierten silenciosamente en cero, neutralidad, falsedad ni ausencia.  
**Motivo:** evita fabricar evidencia y mantiene la trazabilidad epistémica.  
**Estado:** aceptada; extiende los contratos P0 existentes.

## EFES-ADR-017 — Telemetría operativa separada de afecto

**Decisión:** CPU, RAM, batería, temperatura, almacenamiento y otras métricas de equipo se modelan como telemetría/recursos. No se denominan hambre, sed, dolor, sueño, estrés ni fatiga humana.  
**Motivo:** una señal operacional no es equivalente a un fenómeno fisiológico o subjetivo.  
**Estado:** aceptada en P14.

## EFES-ADR-018 — SentimentDisposition dirigida a objetos no personales en v1

**Decisión:** la disposición evaluativa persistente solo podrá apuntar a referencias de objetos no personales declarados, tales como conceptos, proyectos, tareas, componentes o artefactos.  
**Motivo:** permite estudiar persistencia y relevancia de objetivos sin construir perfiles afectivos de personas.  
**Límite:** no se infiere por frecuencia de mención, no modela apego o dependencia y no persiste sin política explícita.  
**Estado:** aceptada en P14.

## EFES-ADR-019 — El LLM no es fuente de verdad afectiva

**Decisión:** un LLM puede proponer interpretaciones marcadas INFERRED, pero no define directamente estados persistentes, perfiles, disposiciones, políticas ni versiones. Las estructuras Python y el Host validan y conservan la fuente de verdad.  
**Motivo:** las salidas generativas son probabilísticas y deben ser inspeccionables, versionadas y reemplazables.  
**Límite:** entrenamiento o ajuste de estilo no sustituye appraisal, memoria ni motores explícitos.  
**Estado:** aceptada en P14.

## EFES-ADR-020 — Motivación y regulación no ejecutan acciones

**Decisión:** MotivationalTendency y RegulationProposal son propuestas tipadas para cambios o tareas internas permitidas. No contienen callbacks, comandos, herramientas ni capacidades. Solo el Host puede validar una eventual operación autorizada.  
**Motivo:** mantiene separación entre evaluación, propuesta y autoridad.  
**Estado:** aceptada; refuerza ADR-007 y ADR-012.

## EFES-ADR-021 — AffectiveRepresentation es una vista derivada

**Decisión:** el nombre AffectiveRepresentation se utilizará para la instantánea integrada de EFES. Será una vista de lectura compuesta por referencias versionadas a estados, episodios, disposiciones y tendencias.  
**Motivo:** evita confundir una estructura de software con sentimiento subjetivo.  
**Límite:** no es una entidad experiencial ni una fuente de verdad independiente.  
**Estado:** aceptada en P14.

## EFES-ADR-022 — Regulación computacional acotada y mediada por Host

**Decisión:** Regulation Engine solo podrá emitir propuestas internas explícitas y limitadas. El Host valida el estado/revisión destino, política, presupuesto, expiración y resultado antes de aplicar una actualización.  
**Motivo:** hace observables las transformaciones y previene ciclos de realimentación autónomos.  
**Límite:** no implementa intervención psicológica, modulación de conducta de usuarios ni regulación fisiológica humana.  
**Estado:** aceptada en P14–P18.
