# HTS v0.3 — Contratos e interfaces

**Estado:** contratos lógicos definidos  
**Depende de:** v0.1–v0.2

## Sobre de evento obligatorio
Cada evento contiene:
- `event_id`: identificador único.
- `event_type`: nombre estable y versionado.
- `schema_version`: versión del esquema del payload.
- `occurred_at`: instante UTC.
- `producer`: módulo emisor.
- `correlation_id`: correlación entre operaciones.
- `sensitivity`: clasificación de datos.
- `payload`: objeto validable contra un esquema.

Los eventos inválidos, sobredimensionados o de versión no soportada se rechazan y registran sin volcar secretos al log.

## Interfaces principales
- `LLMBackend.generate(request) -> GenerationResult`
- `MemoryStore.append(record)`, `retrieve(query)`, `forget(selector)`
- `AffectEvaluator.evaluate(event, goals) -> Appraisal`
- `AffectState.update(appraisal, timestamp) -> AffectSnapshot`
- `AutonomyScheduler.propose(context, budget) -> Candidate[]`
- `PermissionGate.authorize(capability, context) -> Decision`
- `SpeechBackend.transcribe(audio)` y `synthesize(text, voice_config)`

## Reglas de contrato
1. Toda entrada externa se valida antes de entrar al dominio.
2. Las salidas del LLM se validan contra JSON Schema o contrato equivalente.
3. Reintentos con límite, timeout y cancelación.
4. Idempotencia para escrituras repetibles.
5. Los errores tienen código, módulo, severidad y correlación.
6. Ningún adaptador recibe una referencia directa a claves maestras.

## Criterio de salida
Contratos documentados, esquemas versionados y pruebas de validación planificadas. Implementación pendiente.
