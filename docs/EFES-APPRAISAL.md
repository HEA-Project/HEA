# EFES P1 — Appraisal Engine v1

**Implementación:** HEA 1.7.0  
**Algoritmo:** efes-appraisal-v1  
**Estado:** implementado; integración con el Host/runtime aún no habilitada automáticamente  
**Datos de pruebas:** sintéticos

## 1. Objetivo

P1 añade un motor de orquestación para evaluar dimensiones de appraisal sobre eventos estructurados AffectiveEvent. Recibe un evento validado, ejecuta evaluadores explícitamente registrados, aplica un esquema de dimensiones y produce un AppraisalProfile junto con diagnósticos seguros.

El motor no interpreta texto libre, no analiza conversaciones y no infiere emociones desde las palabras de una persona. Un productor autorizado debe entregar las observaciones estructuradas en el evento.

P1 normaliza, valida y organiza observaciones. No implementa todavía una teoría cognitiva completa ni determina de manera autónoma el significado psicológico de un acontecimiento.

## 2. API pública

~~~python
from datetime import datetime, timezone

from hea.efes import (
    AffectiveEvent,
    EventProvenance,
    build_payload_appraisal_engine,
)

now = datetime.now(timezone.utc)

event = AffectiveEvent(
    event_id="event:synthetic-01",
    event_type="appraisal.observation",
    source="fixture.appraisal",
    occurred_at=now,
    received_at=now,
    payload={
        "appraisal": {
            "goal_relevance": 0.8,
            "novelty": 0.4,
            "goal_congruence": -0.3,
            "agency_attribution": "system",
            "controllability": 0.6,
        }
    },
    provenance=EventProvenance(
        origin="fixture.appraisal",
        method="structured_fixture",
        evidence_refs=("fixture:source-01",),
    ),
)

engine = build_payload_appraisal_engine()
result = engine.evaluate(event)

print(result.schema_id, result.schema_version)
print(result.profile.dimensions["goal_relevance"])
print(result.diagnostics)
~~~

El ejemplo usa valores artificiales. No representa una emoción humana ni una evaluación de una persona.

## 3. Componentes

### AppraisalSchema

Define una lista versionada e inmutable de dimensiones. El esquema predeterminado se identifica como efes.appraisal.default, versión 1.

### AppraisalDimensionDefinition

Define:
- nombre de dimensión;
- tipo numérico, categórico o estructurado;
- NumericScale obligatoria para valores numéricos;
- allowlist de categorías para valores categóricos;
- indicador de observación requerida;
- descripción funcional.

Los intervalos numéricos son contratos de software para validar entradas. No son baremos psicológicos, escalas clínicas ni coeficientes humanos validados.

### DimensionEvaluatorSpec

Cada evaluador declara:
- dimensión que produce;
- ID y versión;
- tipos de evento que puede procesar.

Solo se permite un evaluador por dimensión en una instancia de AppraisalEngine. La configuración queda fija después de construir el motor.

### AppraisalEvaluator

Protocolo que define evaluate(event) -> AppraisalObservation | None. Es posible crear evaluadores propios para reglas internas u otros productores estructurados.

### PayloadFieldEvaluator

Implementación de referencia que lee un campo con nombre desde event.payload["appraisal"]. No analiza cadenas ni ejecuta un LLM. Su estado epistemológico predeterminado es DERIVED y su confianza predeterminada es None.

Un adaptador específico puede usar INFERRED para observaciones procedentes de un modelo probabilístico, siempre que su procedencia y calibración se documenten. El motor no presupone que una confianza suministrada sea verdad.

### AppraisalRunResult

Contiene:
- AppraisalProfile;
- schema_id y schema_version exactos;
- diagnósticos de dimensiones ausentes o fallidas.

El perfil conserva event_id, evaluator_id, algorithm_version y timestamp.

## 4. Esquema predeterminado

| Dimensión | Tipo | Intervalo/forma |
|---|---|---|
| goal_relevance | numérico | [0, 1] |
| novelty | numérico | [0, 1] |
| goal_congruence | numérico | [-1, 1] |
| expected_consequences | estructurado | objeto JSON |
| agency_attribution | categórico | self, other, environment, system, joint, undetermined |
| controllability | numérico | [0, 1] |
| coping_potential | numérico | [0, 1] |
| certainty | numérico | [0, 1] |
| normative_significance | numérico | [-1, 1] |
| prediction_error | numérico | [-1, 1] |

Estos campos se seleccionaron como contrato operativo inicial a partir de las dimensiones descritas en la bibliografía de appraisal y en MODEL-FOUNDATION-v0.1.md. El conjunto, las escalas y las categorías son revisables. No se aplican pesos entre dimensiones y no hay una conversión automática a etiquetas como miedo o alegría.

## 5. Incertidumbre y datos ausentes

Si falta el evaluador, no se admite el tipo de evento, falta el campo o una validación falla:
- el valor resultante es None;
- el estado es EvidenceStatus.UNKNOWN;
- confidence es None;
- se añade un diagnóstico tipado.

UNKNOWN nunca se reemplaza por cero o neutralidad. Un error del evaluador no detiene las demás dimensiones; el diagnóstico almacena únicamente código, dimensión, ID de evaluador y tipo de excepción. No almacena el payload, texto, prompt ni mensaje completo de la excepción.

## 6. Procedencia

Cada dimensión evaluada registra:
- event_id;
- source del evento;
- ID del evaluador;
- referencias de evidencia del evento y de la observación.

Las referencias describen el origen declarado. No demuestran que la fuente sea veraz. La autenticación del productor, la autorización del tipo de evento y la selección de evaluadores corresponden al Host.

## 7. Límite de confianza

build_payload_appraisal_engine() acepta por defecto solo appraisal.observation. Cambiar el tipo de evento admitido es una decisión explícita de configuración.

El Host no debe convertir texto arbitrario del usuario en un evento de appraisal sin un contrato de origen, un propósito y controles independientes. Los resultados LLM deben marcarse INFERRED y ser validados; no adquieren autoridad sobre EFES, memoria ni acciones.

Los evaluadores son código Python de confianza. AppraisalEngine no es sandbox ni aislamiento de proceso. Solo deben cargarse implementaciones revisadas. P1 no concede capacidades, no invoca herramientas, no modifica memoria y no produce acciones ACP.

## 8. Compatibilidad con el motor legado

El motor anterior se mantiene:
- AffectEngine
- AffectVector
- AppraisalInput
- AppraisalResult
- ALGORITHM_VERSION = efes-affect-v1

P1 utiliza APPRAISAL_ALGORITHM_VERSION = efes-appraisal-v1. Son algoritmos distintos y no existe conversión automática entre AppraisalProfile y AppraisalInput. La migración del vector heredado se tratará en una fase separada.

## 9. Pruebas y uso

Pruebas: tests/test_efes_appraisal.py.

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_appraisal.py' -v
~~~

Se usan eventos y observaciones sintéticos. Pasar pruebas valida contratos y comportamiento del software, no validez psicológica.

## 10. Pendiente

- Registro de evaluadores controlado por Host y validación de productor.
- Evaluadores semánticos revisados para dimensiones que requieran inferencia.
- Reglas de appraisal respaldadas por hipótesis empíricas, si se decide introducirlas.
- Reappraisal temporal y comparación de perfiles.
- Episodios emocionales y red dinámica de componentes.
- Integración con LLM, memoria, GS, avatar o runtime, siempre mediante interfaces explícitas.

P1 está implementado como motor de evaluación estructurada aislado. No se presenta como una teoría computacional completa de la emoción humana.


## I12 — Esquema extendido opcional (HEA 1.31.0)

El esquema predeterminado de diez dimensiones permanece sin cambios. I12 añade la función pública extended_appraisal_schema(), que produce efes.appraisal.extended v1: las diez dimensiones originales más pleasantness_estimate, urgency, outcome_importance, goal_value, social_norm_relevance y responsibility_attribution.

Las seis dimensiones adicionales son opcionales; si faltan, permanecen UNKNOWN. Sus valores proceden de campos estructurados aportados por un productor autorizado. pleasantness_estimate representa una evaluación declarada de consecuencias esperadas, no un sentimiento subjetivo; urgency es urgencia operativa, no activación fisiológica; outcome_importance y goal_value no son intensidad emocional. responsibility_attribution solo acepta categorías explícitas y no calcula culpa personal.

Consulte [I12 — Extended Appraisal Schema](EFES-APPRAISAL-EXTENDED.md). El esquema ampliado no altera ni migra datos de efes.appraisal.default v1.
