# EFES P6 — Motivational Proposal Arbitration v1

**Implementación:** HEA 1.12.0  
**Algoritmo:** efes-motivation-arbitration-v1  
**Estado:** arbitraje determinista de datos; sin Host/ACP ni ejecución  
**Datos de prueba:** sintéticos

## 1. Objetivo

P6 incorpora una capa que toma las propuestas MotivationalTendency generadas por P5 y aplica una política explícita para:
- conservar propuestas compatibles;
- suprimir propuestas declaradas incompatibles;
- separar propuestas caducadas;
- registrar la política y versión aplicadas.

La arbitraje no realiza planificación ni ejecución. Su salida sigue siendo un conjunto de datos tipados que el Host puede aceptar, ignorar o someter a un proceso adicional.

## 2. Contratos

### TendencyConflictRule

Declara:
- conflict_id;
- first_kind y second_kind;
- preferred_kind opcional.

Dos tipos distintos quedan definidos como incompatibles por esa regla. Si se declara preferred_kind, ese tipo vence frente al otro cuando ambos aparecen. Si no hay preferencia, gana la propuesta con mayor prioridad; luego urgencia y desempate por ID estable.

Una pareja de tipos puede tener una sola regla de conflicto en cada política.

### ArbitrationPolicy

Contiene:
- policy_id y version;
- conjunto de reglas de conflicto;
- max_selected (máximo 64).

No existe política predeterminada de conflictos. La aplicación debe crear y versionar explícitamente sus reglas.

### ArbitrationResult

Separa:
- selected: propuestas seleccionadas;
- suppressed: propuestas suprimidas y la regla/razón aplicada;
- expired_tendency_ids: propuestas que ya no son válidas por TTL.

También conserva policy_id, policy_version, episodio, evento, perfil y timestamp de arbitraje.

## 3. Algoritmo

La política procesa propuestas válidas en orden determinista de:
1. priority descendente;
2. urgency descendente;
3. tendency_id ascendente.

Para cada propuesta:
- si no entra en conflicto con las ya seleccionadas, se conserva mientras exista capacidad;
- si hay una regla con preferred_kind y el candidato es el tipo preferido, puede sustituir a propuestas incompatibles ya seleccionadas;
- si una propuesta seleccionada es del tipo preferido, bloquea al candidato;
- sin preferencia declarada, el orden de prioridad/urgencia/ID decide;
- los límites de capacidad generan una supresión CAPACITY_LIMIT.

La implementación es una política greedy, local a un único MotivationRunResult. No constituye un solucionador matemático general de todos los grafos de conflicto ni garantiza una solución global óptima ante ciclos de preferencias complejos. Las reglas deben ser pequeñas, revisadas y versionadas.

## 4. TTL

Antes del arbitraje, cada tendencia se valida en el timestamp solicitado:
- timestamp menor que expires_at y no menor que created_at: candidata;
- fuera de ese intervalo: se marca como caducada.

No existe timer, daemon, proceso background ni borrado automático. La validación se realiza únicamente cuando un consumidor llama arbitrate().

## 5. Uso

~~~python
from hea.efes import (
    ArbitrationPolicy,
    TendencyConflictRule,
    TendencyArbitrator,
    TendencyKind,
)

policy = ArbitrationPolicy(
    policy_id="policy:task-v1",
    version="1",
    conflicts=(
        TendencyConflictRule(
            conflict_id="conflict:explore-wait",
            first_kind=TendencyKind.EXPLORE,
            second_kind=TendencyKind.WAIT,
            preferred_kind=TendencyKind.WAIT,
        ),
    ),
)

arbitrator = TendencyArbitrator(policy)
# result = arbitrator.arbitrate(motivation_run, evaluated_at=timestamp)
~~~

El ejemplo no llama a herramientas, no agenda trabajo y no autoriza acciones.

## 6. Límites de P6

- Solo arbitra tendencias de un mismo MotivationRunResult.
- No resuelve conflictos a través de perfiles/episodios distintos.
- No aplica políticas de seguridad del Host; estas siguen separadas.
- No convierte propuestas en candidatos ACP.
- No llama operaciones internas, comandos o herramientas.
- No persiste resultados.
- No aprende preferencias desde conversaciones.
- No decide cuál acción debe ejecutar el agente.
- La política greedy puede ser subóptima en redes complejas de conflictos; un futuro modelo deberá declarar y probar su criterio global.

## 7. Pruebas

Archivo: tests/test_efes_arbitration.py.

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_arbitration.py' -v
~~~

Las pruebas cubren round-trip de políticas, duplicados, preferencias, prioridad, coexistencia, límites, caducidad, linaje, y que los resultados no contienen capacidades de ejecución.
