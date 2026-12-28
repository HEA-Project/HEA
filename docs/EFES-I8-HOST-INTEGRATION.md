# EFES I8 — Host Integration and Durable Output Snapshots

**Release:** HEA 1.27.0  
**Module ID:** `efes.integration`  
**State:** implemented; explicit opt-in  
**Persistence:** existing P10 encrypted allowlist only

## Purpose

I8 connects the read-only I5 representation, I6 regulation results and I7 operational needs to the real HEA Host lifecycle and event bus. It adds one explicit Host adapter and corresponding HEARuntime facade methods.

The adapter accepts already-produced typed objects. It does not run the I5, I6 or I7 engines itself, collect metrics, mutate source modules, approve proposals, reserve resources or execute actions.

## Lifecycle and opt-in

Register the adapter before Host startup:

```python
from hea.core import HEAConfig, Host

host = Host(HEAConfig())
host.register_efes_integration()
await host.start()
```

In the runtime facade, the feature is disabled by default:

```python
from hea.runtime import HEARuntime

runtime = HEARuntime(config, efes_integration=True)
await runtime.start()
```

Optional persistence is a separate explicit injection and requires `efes_integration=True`. The supplied `EFESStatePersistenceConfig` must allow at least one I5–I7 state kind. A partial allowlist persists only the selected kinds; other submitted results remain in RAM until Host shutdown.

## Result methods

The Host exposes three separate methods:

- `submit_efes_representation(AffectiveRepresentation)`
- `submit_efes_regulation_result(RegulationRunResult)`
- `submit_efes_operational_needs(OperationalNeedRunResult)`

HEARuntime exposes matching methods:

- `submit_affective_representation(...)`
- `submit_regulation_result(...)`
- `submit_operational_needs(...)`

The latest accepted snapshot can be retrieved by its `EFESIntegrationKind` while the Host module is RUNNING. The in-memory cache is cleared on Host shutdown. Explicitly persisted snapshots are restored at the next Host startup; restoration does not republish old events.

## Event contracts

I8 registers three metadata-only events with the Host ContractRegistry:

| Event | Payload |
|---|---|
| `efes.representation.updated` | representation ID, component count, stale/unavailable/unknown counts, generation time |
| `efes.regulation.proposed` | policy ID/version, proposal count, diagnostic count, evaluation time |
| `efes.operational.needs_detected` | provider ID, need count, diagnostic count, evaluation time |

Events intentionally omit target refs, metric values, proposal parameters, evidence payloads, source text, prompts and transcripts. Events are marked INTERNAL and delivered through the existing bounded EventBus.

A successful P10 commit is not rolled back if event delivery subsequently fails. The receipt reports `event_delivery_error="event_delivery_failed"`; the Host logs the delivery failure. This event bus is not a durable event log.

## P10 state kinds

I8 adds three entries to the existing exhaustive `EFESStateKind` allowlist:

| Kind | Stored object |
|---|---|
| `affective_representation` | `AffectiveRepresentation` |
| `regulation_result` | `RegulationRunResult`, including proposals and diagnostics |
| `operational_needs` | `OperationalNeedRunResult`, including needs and diagnostics |

Each kind has one versioned encrypted P10 snapshot and uses its strict `to_dict/from_dict` contract. The existing AES-256-GCM, Argon2id, SQLite transaction, retention, stable record identity and authenticated envelope are reused. I8 adds no encryption implementation.

Startup loads only allowlisted kinds. An incompatible, duplicated or corrupt snapshot fails module startup rather than being silently ignored. A write failure prevents in-memory acceptance and event publication. An identical already-current snapshot is idempotent: it does not add a P10 version or republish its event.

## Execution boundary

I6 proposals remain proposals. I7 needs remain scheduler signals. I8 does not provide `apply`, `execute`, approval, ACP conversion, automatic task dispatch or resource reservation methods. The Host's existing P13 ExecutionBoundary continues to require a separate exact ExecutionRequest, a trusted registered handler and an explicit application-layer human confirmation before a one-shot approval can be issued.

The P7 motivational proposal review inbox remains a separate schema and workflow. I8 does not coerce RegulationProposal into ArbitrationResult or ProposalInboxEntry.

## Failure and lifecycle behavior

- Adapter registration is pre-start and single-instance.
- The module restores state before becoming RUNNING.
- P10 save completes before the in-memory latest snapshot and metadata event are updated.
- P10 failure raises an integration persistence error and emits no success event.
- Event delivery failure is reported in the receipt after the accepted state transition; it does not undo a committed P10 record.
- Duplicate submissions do not create repeated encrypted versions or duplicate events.
- The adapter has no timers, background tasks, autonomous retries or hidden telemetry collection.
- P10 remains opt-in and each kind must be allowlisted independently.

## Verification

The I8 regression tests cover Host lifecycle, metadata-only event contracts, runtime facade, partial allowlists, encrypted save/restore for all three state families, restart behavior, duplicate idempotency, corrupted-state startup failure and persistence/event failure handling. See `docs/VERIFICATION-v1.27.md`.

These are synthetic software integration tests. They do not establish psychological validity, autonomous capability or production deployment certification.
