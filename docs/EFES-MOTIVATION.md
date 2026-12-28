# EFES P5 — Motivational Tendencies v1

**Implementación:** HEA 1.11.0  
**Algoritmo:** efes-motivation-v1  
**Estado:** motor de propuestas internas; sin resolución de conflictos ni ejecución  
**Datos de prueba:** sintéticos

## 1. Propósito

P5 convierte condiciones explícitas de appraisal en tendencias motivacionales internas. Una tendencia expresa una prioridad o preparación funcional, por ejemplo explorar, revisar o solicitar más información.

La tendencia **no es una orden**. No contiene un comando, callback, nombre de herramienta, capacidad ni función de ejecución. EFES no llama ACP, Host, herramientas, red ni memoria. La autorización y ejecución de cualquier acción posterior pertenecen exclusivamente al Host y requieren un diseño separado.

## 2. Tipos

### TendencyKind

Clases de propuestas incluidas:
- ATTEND
- EXPLORE
- SEEK_INFORMATION
- MAINTAIN
- REVIEW
- WAIT
- CONSERVE_RESOURCES
- APPROACH
- WITHDRAW
- REPAIR
- REQUEST_CONTEXT

Son categorías de prioridad computacional, no afirmaciones de motivación humana.

### AppraisalCondition

Una condición referencia una dimensión numérica del AppraisalProfile:
- dimension_name;
- operador GTE, LTE o BETWEEN;
- threshold;
- upper_threshold opcional para BETWEEN.

Los umbrales se deben encontrar dentro de la escala declarada por esa dimensión. Los valores categóricos y estructurados no son compatibles con las reglas P5 iniciales.

### TendencyRule

Una regla versionada declara:
- rule_id y version;
- kind;
- una o más condiciones;
- priority y urgency en [0,1];
- ttl_seconds, mayor que cero y no superior a 24 horas;
- enabled.

No se incluye un conjunto de reglas predeterminado. La aplicación debe registrar reglas explícitas, revisadas y versionadas. P5 no aprende reglas de conversaciones.

### MotivationalTendency

La propuesta resultante contiene:
- tendency_id determinista para iguales episodio/perfil/regla/versión/timestamp;
- kind, priority y urgency;
- EvidenceStatus;
- rule_id y versión;
- episode_id, event_id y appraisal_profile_id;
- dimensiones fuente y procedencia;
- created_at y expires_at;
- algorithm_version y schema_version.

Una propuesta es válida cuando el timestamp está en el intervalo [created_at, expires_at). La caducidad se consulta explícitamente; no existe timer ni worker que borre o ejecute tendencias.

## 3. Evaluación

MotivationalEngine recibe:
- AppraisalProfile;
- EmotionEpisode correspondiente;
- timestamp explícito.

Verifica que evento y perfil coincidan, que el episodio proceda de ese perfil y que esté ACTIVE. Una evaluación sobre un episodio cerrado no genera propuestas.

Para cada regla habilitada:
1. comprueba que cada dimensión exista;
2. rechaza dimensiones UNKNOWN;
3. exige valores numéricos con NumericScale;
4. verifica que los umbrales pertenezcan a las escalas;
5. evalúa todas las condiciones;
6. si coinciden, genera una propuesta tipada con procedencia.

Si cualquier dimensión falta, es UNKNOWN, no es numérica o tiene un umbral fuera de escala, la regla no produce tendencia y se emite un diagnóstico seguro.

Una coincidencia normal no genera diagnóstico de error. Una regla que no coincide simplemente no propone nada.

## 4. Incertidumbre

Si cualquier dimensión que satisface una regla está marcada INFERRED, la tendencia también será INFERRED. En caso contrario será DERIVED. No se inventa confidence de salida ni se convierte una inferencia en observación.

La prioridad y la urgencia son parámetros de regla, no probabilidades ni intensidades emocionales humanas.

## 5. Coexistencia y orden

Varias reglas pueden producir tendencias simultáneas. Las salidas se ordenan:
1. priority descendente;
2. urgency descendente;
3. tendency_id como desempate estable.

P5 no resuelve conflictos semánticos entre, por ejemplo, EXPLORE y WAIT. El conjunto devuelto conserva todas las propuestas que satisfacen las reglas. Un futuro arbitraje explícito será responsabilidad de otra capa.

## 6. Límites de seguridad y autoridad

P5:
- no ejecuta acciones;
- no invoca herramientas;
- no otorga permisos;
- no llama ACP ni Host;
- no escribe en memoria;
- no lee texto de usuario;
- no transforma categorías lingüísticas en motivaciones;
- no inicia trabajo autónomo ni temporizadores;
- no implementa conflictos, planificación o selección de acciones.

El motor solo emite objetos MotivationalTendency. El Host conserva autoridad total y no debe interpretar la mera existencia o priority de una tendencia como autorización de acción.

## 7. Límites del modelo inicial

- Las condiciones P5 solo soportan dimensiones numéricas; no hay reglas categóricas/estructuradas.
- No hay reglas incorporadas por defecto.
- No hay aprendizaje de reglas ni QLoRA en el motor motivacional.
- No hay decaimiento dinámico de priority/urgency; las propuestas caducan mediante TTL.
- No hay memoria persistente ni reanudación tras reinicio.
- No hay resolución de incompatibilidades ni arbitraje.
- No hay integración con Host/runtime, ACP o herramientas.

## 8. Ejemplo de configuración

~~~python
from hea.efes import (
    AppraisalCondition,
    ConditionOperator,
    MotivationalEngine,
    TendencyKind,
    TendencyRule,
)

rules = (
    TendencyRule(
        rule_id="rule:explore-novelty",
        version="1",
        kind=TendencyKind.EXPLORE,
        conditions=(
            AppraisalCondition(
                "novelty",
                ConditionOperator.GREATER_THAN_OR_EQUAL,
                0.7,
            ),
        ),
        priority=0.6,
        urgency=0.3,
        ttl_seconds=120.0,
    ),
)

engine = MotivationalEngine(rules)
# engine.evaluate(profile, active_episode, evaluated_at=timestamp)
~~~

Los valores solo ilustran la forma de la API. No son pesos psicológicos calibrados ni recomendaciones para un agente autónomo.

## 9. Pruebas

Archivo: tests/test_efes_motivation.py.

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_motivation.py' -v
~~~

Las pruebas usan episodios y perfiles sintéticos. Pasar las pruebas no demuestra motivación humana o experiencia subjetiva.
