# EFES P0 — Contratos de eventos, appraisal y moduladores v0.1

**Implementación:** HEA 1.6.0 (P0 contracts)  
**Python:** 3.11+  
**Dependencias de estos contratos:** biblioteca estándar de Python  
**Estado:** implementado y probado con datos sintéticos

## 1. Propósito

P0 establece las estructuras tipadas que permiten intercambiar eventos afectivamente relevantes y perfiles de evaluación sin acoplarlos al motor afectivo heredado ni al LLM.

El código está en src/hea/efes/core/contracts.py y se exporta desde hea.efes y hea.efes.core.

## 2. API pública

~~~python
from datetime import datetime, timezone

from hea.efes import (
    AffectiveEvent,
    AppraisalDimension,
    AppraisalProfile,
    EvidenceStatus,
    EventProvenance,
    ModulatorSpec,
    NumericScale,
    apply_modulator,
)

event = AffectiveEvent(
    event_id="event:task-001",
    event_type="task.progress",
    source="runtime.task-monitor",
    occurred_at=datetime.now(timezone.utc),
    received_at=datetime.now(timezone.utc),
    payload={"task_id": "task:001", "progress": 0.75},
    provenance=EventProvenance(
        origin="runtime.task-monitor",
        method="structured_status",
        evidence_refs=("task:001",),
    ),
)

dimension = AppraisalDimension(
    name="goal_relevance",
    value=0.8,
    status=EvidenceStatus.OBSERVED,
    confidence=0.95,
    provenance=("event:task-001",),
    scale=NumericScale(0.0, 1.0),
)

profile = AppraisalProfile(
    event_id=event.event_id,
    evaluator_id="appraisal.core",
    algorithm_version="appraisal-v0.1",
    dimensions={"goal_relevance": dimension},
)
~~~

Este ejemplo construye estructuras de contrato; no calcula emociones. El ejemplo es sintético y no representa datos de una persona.

## 3. AffectiveEvent

Campos:
- event_id: ID seguro y opaco.
- event_type: tipo de evento registrado por el subsistema productor.
- source: identificador del productor.
- occurred_at y received_at: timestamps timezone-aware; se normalizan a UTC.
- payload: objeto JSON acotado a 16 KiB y profundidad máxima 8.
- provenance: origen, método y referencias.
- schema_version: versión positiva del contrato.

El payload se copia profundamente y se congela; las listas se convierten en tuplas y los objetos en mappings inmutables. to_dict() produce una representación JSON-compatible. from_dict() exige campos exactos y rechaza extras.

El contrato limita tamaño y estructura, pero no reemplaza el registro de esquemas específicos por event_type. El Host/producer deberá validar el contenido permitido para cada tipo de evento antes de entregarlo a EFES.

## 4. AppraisalDimension

Una dimensión contiene:
- name: nombre snake_case.
- value: valor numérico, categórico o JSON estructurado.
- status: OBSERVED, DERIVED, INFERRED o UNKNOWN.
- confidence: opcional en [0, 1].
- provenance: referencias a eventos, reglas o módulos.
- scale: obligatorio si value es numérico.

UNKNOWN exige value=None y confidence=None. No significa 0, neutralidad ni falsedad.

Los números deben ser finitos, no booleanos, y estar dentro de una NumericScale explícita. Los valores categóricos/estructurados no usan escala numérica. Los valores estructurados se congelan y se limitan a 4 KiB.

confidence expresa confianza asignada a la estimación; no demuestra que el valor sea verdadero.

## 5. AppraisalProfile

Un perfil vincula:
- event_id.
- evaluator_id.
- algorithm_version.
- dimensiones indexadas por nombre.
- profile_id y created_at.
- parent_profile_id opcional para conservar el encadenamiento después de modificaciones.
- schema_version.

El perfil no contiene un resultado emocional categórico obligatorio. Puede contener dimensiones conocidas y desconocidas en paralelo.

## 6. Modulator

Cada implementación declara un ModulatorSpec:
- modulator_id y versión.
- input_keys permitidos.
- target_dimensions que puede modificar.
- algorithm_version propia.
- enabled_by_default, que permanece False salvo configuración explícita.

El protocolo Modulator define apply(profile, context) -> AppraisalProfile.

apply_modulator() aplica validaciones de contrato:
- Contexto JSON acotado a 8 KiB.
- Rechazo de claves de contexto no declaradas.
- Mismo evento, evaluador, versión del algoritmo principal y versión del schema.
- Nuevo profile_id y parent_profile_id enlazado al perfil de entrada.
- No se permite eliminar dimensiones existentes.
- Solo se pueden cambiar o añadir dimensiones declaradas como targets.
- Cada dimensión modificada debe incluir la referencia de procedencia modulator:<modulator_id>.
- La marca temporal no puede retroceder.

**Límite de seguridad:** Protocol y apply_modulator() no sandboxean código Python ni impiden efectos secundarios del sistema operativo. El Host solo debe registrar implementaciones revisadas y mantiene autoridad exclusiva sobre permisos, memoria y acciones externas.

enabled_by_default es metadato declarativo; la activación real debe gestionarse por configuración/registro del Host. La función apply_modulator() no habilita módulos automáticamente.

## 7. Separación del motor anterior

El motor existente en engine.py conserva:
- AffectVector.
- AppraisalInput.
- AppraisalResult.
- AffectEngine.
- ALGORITHM_VERSION = efes-affect-v1.

Los nuevos tipos no sustituyen ni renombran las clases existentes. No hay conversión automática entre AppraisalProfile y AppraisalInput porque representan niveles conceptuales distintos. La futura migración necesitará un adaptador explícito y pruebas.

## 8. Importación independiente

Los contratos solo requieren la biblioteca estándar. hea.efes exporta los nuevos tipos y carga de forma diferida los símbolos del motor heredado, cuyo adaptador de persistencia depende de argon2-cffi y cryptography.

Esto permite importar y probar contratos sin inicializar dependencias de memoria cifrada. Importar AffectEngine seguirá cargando el motor y sus dependencias existentes.

## 9. Límites conocidos de P0

- No hay registro global de esquemas de payload por event_type.
- No hay motor de appraisal ni coeficientes.
- No hay implementación de moduladores concretos.
- No hay Emotion Graph, Mood Dynamics ni tendencias motivacionales implementadas.
- No se conecta P0 a LLM, memoria, avatar, GS o runtime.
- Las validaciones de salida no impiden efectos secundarios internos de una implementación Python no confiable.

## 10. Pruebas

Archivo: tests/test_efes_contracts.py

La batería cubre:
- Identificadores, timestamps, schema version.
- JSON inválido, tamaño, profundidad y mutabilidad.
- UNKNOWN, escalas, NaN, confianza y procedencia.
- Serialización y restauración.
- Inmutabilidad y campos de perfiles.
- Scope de entrada y salida de moduladores.
- Trazabilidad y encadenamiento de perfiles.
- Importación pública y carga diferida del motor antiguo.

Comando:

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_contracts.py' -v
~~~

La ejecución completa de pruebas heredadas todavía depende de instalar las dependencias declaradas del proyecto en el entorno Python usado para ejecutar los tests.
