# HEA — OperationalNeed (I7)

**Release:** HEA 1.26.0  
**Module:** `hea.efes.core.needs`  
**Status:** Implemented; explicit typed samples and scheduler signals  
**Schema:** 1  
**Algorithm:** `hea-operational-need-v1`

## Purpose

OperationalNeed describes a measurable software or task condition compared with a declared desired range. It is a scheduling signal, not an emotion, human drive or physiological state.

Examples include:
- available memory, CPU load and available storage;
- battery level and device thermal telemetry;
- incomplete task count;
- missing required input count;
- pending review-item count.

The schema does not model hunger, thirst, pain, fatigue or sleep. Telemetry is not relabeled as a feeling.

## Provider boundary

An application/Host must register an `OperationalMetricProviderDescriptor` before its samples are accepted. Registration records provider ID, supported metric IDs, registering component, approval reference and timestamp. The registry stores metadata only; it does not call provider code and does not collect metrics.

A provider supplies an immutable `OperationalMetricSnapshot` with bounded `OperationalMetricSample` values, units, evidence status, timestamps and opaque provenance. I7 itself does not read `/proc`, sysfs, sensors, task stores, battery APIs or the filesystem.

## API sketch

```python
from datetime import datetime, timezone
from hea.efes import (
    EvidenceStatus, OperationalMetricId, OperationalMetricProviderRegistry,
    OperationalMetricSample, OperationalMetricSnapshot, OperationalNeedPolicy,
    OperationalNeedEngine,
)

now = datetime.now(timezone.utc)
providers = OperationalMetricProviderRegistry()
providers.register(
    "host.telemetry",
    (OperationalMetricId.MEMORY_AVAILABLE_BYTES,),
    registered_by="host.bootstrap",
    approval_ref="approval:telemetry",
    registered_at=now,
)

snapshot = OperationalMetricSnapshot(
    "host.telemetry",
    now,
    (
        OperationalMetricSample(
            "sample:memory", "host.telemetry",
            OperationalMetricId.MEMORY_AVAILABLE_BYTES, "resource:memory",
            1024 * 1024 * 256, "bytes", EvidenceStatus.OBSERVED,
            now, ("event:telemetry",),
        ),
    ),
)

policy = OperationalNeedPolicy(
    "policy:memory", "1",
    OperationalMetricId.MEMORY_AVAILABLE_BYTES,
    "resource:memory",
    desired_min=1024 * 1024 * 512,
    desired_max=1024 * 1024 * 1024 * 8,
    priority=0.7, urgency=0.6,
    ttl_seconds=60, stale_after_seconds=30,
)

result = OperationalNeedEngine(providers).evaluate(
    snapshot, (policy,), evaluated_at=now
)
```

## Data and policy rules

- Metric IDs have fixed units and value bounds. Count metrics accept integer values only.
- A snapshot belongs to one provider and contains at most one sample per metric/target pair.
- Providers must be explicitly registered for every metric they supply.
- Targets are opaque non-personal resource/task references. Personal, account and relationship namespaces are rejected.
- A policy declares a desired numeric range, priority and urgency in [0,1], freshness threshold, TTL and evidence policy.
- Priority and urgency are scheduling parameters chosen by application policy; they are not emotional intensities or probabilities.
- Values below/above the desired range emit a need. Values inside the range emit nothing.
- UNKNOWN samples have no value or provenance. They can emit an UNKNOWN need only when `emit_unknown=True`; they never acquire a fabricated zero/neutral value.
- INFERRED evidence is rejected by default. An application must explicitly allow it, and its status remains INFERRED.
- Stale samples generate diagnostics and are not used. Future timestamps are rejected.
- Need IDs are content-derived and checked on deserialization. TTL and provenance are explicit.

## Execution and persistence boundary

OperationalNeed is an output signal only. It does not reserve resources, interrupt tasks, launch processes, download data, change priorities in a scheduler or call external tools. A Host/scheduler must independently validate and decide what to do. I7 adds no persistence or background worker. Optional events and persistence are reserved for I8.
