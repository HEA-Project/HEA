"""I7 operational metric provider, policy and need-engine tests."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    EvidenceStatus,
    OperationalCapacityError,
    OperationalCompatibilityError,
    OperationalMetricError,
    OperationalMetricId,
    OperationalMetricProviderRegistry,
    OperationalMetricProviderDescriptor,
    OperationalMetricSample,
    OperationalMetricSnapshot,
    OperationalNeed,
    OperationalNeedEngine,
    OperationalNeedError,
    OperationalNeedPolicy,
    OperationalNeedRunResult,
    OperationalPolicyError,
    OperationalProviderError,
)

NOW = datetime(2026, 12, 28, 20, 0, tzinfo=timezone.utc)
METRIC = OperationalMetricId.MEMORY_AVAILABLE_BYTES


def registry(*, metrics=(METRIC,), max_providers=8):
    result = OperationalMetricProviderRegistry(max_providers=max_providers)
    result.register(
        "host.telemetry",
        metrics,
        registered_by="host.bootstrap",
        approval_ref="approval:metrics",
        registered_at=NOW - timedelta(seconds=1),
    )
    return result


def sample(
    value=1024.0,
    *,
    metric=METRIC,
    target_ref="resource:memory",
    status=EvidenceStatus.OBSERVED,
    observed_at=NOW,
    sample_id="sample:001",
    provider_id="host.telemetry",
    unit="bytes",
    provenance=None,
):
    return OperationalMetricSample(
        sample_id, provider_id, metric, target_ref, value, unit, status,
        observed_at,
        (() if status is EvidenceStatus.UNKNOWN else
         (("event:metric",) if provenance is None else provenance)),
    )


def snapshot(*samples, provider_id="host.telemetry", captured_at=NOW):
    return OperationalMetricSnapshot(provider_id, captured_at, tuple(samples))


def policy(**overrides):
    values = {
        "policy_id": "policy:memory-low",
        "version": "1",
        "metric_id": METRIC,
        "target_ref": "resource:memory",
        "desired_min": 4096.0,
        "desired_max": 16_384.0,
        "priority": 0.8,
        "urgency": 0.6,
        "ttl_seconds": 120.0,
        "stale_after_seconds": 300.0,
    }
    values.update(overrides)
    return OperationalNeedPolicy(**values)


class OperationalProviderRegistryTests(unittest.TestCase):
    def test_explicit_provider_registration_and_resolve(self):
        item_registry = registry()
        descriptor = item_registry.resolve("host.telemetry")
        self.assertIsNotNone(descriptor)
        self.assertEqual(descriptor.provider_id, "host.telemetry")
        self.assertIn(METRIC, descriptor.supported_metrics)

    def test_identical_provider_registration_is_idempotent(self):
        item_registry = registry()
        first = item_registry.resolve("host.telemetry")
        second = item_registry.register(
            "host.telemetry", (METRIC,), registered_by="host.bootstrap",
            approval_ref="approval:metrics", registered_at=NOW - timedelta(seconds=1),
        )
        self.assertIs(first, second)

    def test_conflicting_provider_registration_is_rejected(self):
        item_registry = registry()
        with self.assertRaises(OperationalProviderError):
            item_registry.register(
                "host.telemetry", (OperationalMetricId.CPU_LOAD_PERCENT,),
                registered_by="host.bootstrap", approval_ref="approval:metrics",
                registered_at=NOW - timedelta(seconds=1),
            )

    def test_provider_capacity_is_bounded(self):
        item_registry = OperationalMetricProviderRegistry(max_providers=1)
        item_registry.register(
            "provider.one", (METRIC,), registered_by="host.bootstrap",
            approval_ref="approval:one", registered_at=NOW,
        )
        with self.assertRaises(OperationalCapacityError):
            item_registry.register(
                "provider.two", (METRIC,), registered_by="host.bootstrap",
                approval_ref="approval:two", registered_at=NOW,
            )

    def test_provider_descriptor_round_trip(self):
        descriptor = registry().resolve("host.telemetry")
        self.assertEqual(OperationalMetricProviderDescriptor.from_dict(descriptor.to_dict()), descriptor)

    def test_registry_requires_metric_approval(self):
        item_registry = registry(metrics=(METRIC,))
        with self.assertRaises(OperationalProviderError):
            item_registry.require("host.telemetry", OperationalMetricId.CPU_LOAD_PERCENT)

    def test_registry_does_not_execute_provider_code(self):
        item_registry = registry()
        descriptor = item_registry.resolve("host.telemetry")
        self.assertFalse(callable(descriptor))
        self.assertFalse(hasattr(item_registry, "collect"))
        self.assertFalse(hasattr(item_registry, "sample"))


class OperationalMetricContractTests(unittest.TestCase):
    def test_sample_round_trip(self):
        original = sample()
        self.assertEqual(OperationalMetricSample.from_dict(original.to_dict()), original)

    def test_snapshot_round_trip(self):
        original = snapshot(sample())
        self.assertEqual(OperationalMetricSnapshot.from_dict(original.to_dict()), original)

    def test_unit_must_match_metric(self):
        with self.assertRaises(OperationalMetricError):
            sample(unit="percent")

    def test_count_metrics_reject_fractional_samples(self):
        with self.assertRaises(OperationalMetricError):
            sample(
                1.5, metric=OperationalMetricId.TASKS_INCOMPLETE_COUNT,
                target_ref="task:queue", unit="count",
            )

    def test_metric_value_must_be_in_range(self):
        with self.assertRaises(OperationalNeedError):
            sample(-1.0)

    def test_bool_nan_infinity_and_overflow_values_are_rejected(self):
        for value in (True, float("nan"), float("inf"), 10**1000):
            with self.subTest(value=str(value)[:20]):
                with self.assertRaises(OperationalNeedError):
                    sample(value)

    def test_unknown_sample_has_no_value_or_provenance(self):
        item = sample(None, status=EvidenceStatus.UNKNOWN)
        self.assertIsNone(item.value)
        self.assertEqual(item.provenance, ())

    def test_unknown_sample_rejects_fabricated_zero(self):
        with self.assertRaises(OperationalMetricError):
            sample(0.0, status=EvidenceStatus.UNKNOWN)

    def test_known_sample_requires_provenance(self):
        with self.assertRaises(OperationalMetricError):
            sample(provenance=())

    def test_personal_targets_are_rejected(self):
        for ref in ("user:123", "person:123", "account:123", "task:user:123", "resource/profile/abc"):
            with self.subTest(ref=ref):
                with self.assertRaises(OperationalNeedError):
                    sample(target_ref=ref)

    def test_snapshot_cannot_mix_providers(self):
        with self.assertRaises(OperationalProviderError):
            snapshot(sample(), sample(provider_id="another.provider", sample_id="sample:002"))

    def test_snapshot_rejects_duplicate_sample_ids(self):
        with self.assertRaises(OperationalMetricError):
            snapshot(sample(), sample())

    def test_snapshot_rejects_multiple_samples_for_same_metric_and_target(self):
        with self.assertRaises(OperationalMetricError):
            snapshot(sample(), sample(sample_id="sample:002", value=2048.0))

    def test_snapshot_rejects_future_sample(self):
        with self.assertRaises(OperationalMetricError):
            snapshot(sample(observed_at=NOW + timedelta(seconds=1)))

    def test_schema_boolean_is_rejected(self):
        with self.assertRaises(OperationalCompatibilityError):
            OperationalMetricSample(
                "sample:bad", "host.telemetry", METRIC, "resource:memory",
                1024.0, "bytes", EvidenceStatus.OBSERVED, NOW,
                ("event:metric",), True,
            )


class OperationalNeedPolicyTests(unittest.TestCase):
    def test_policy_round_trip(self):
        original = policy()
        self.assertEqual(OperationalNeedPolicy.from_dict(original.to_dict()), original)

    def test_policy_requires_increasing_desired_range(self):
        with self.assertRaises(OperationalPolicyError):
            policy(desired_min=100.0, desired_max=100.0)

    def test_count_policy_requires_integer_range(self):
        with self.assertRaises(OperationalMetricError):
            policy(
                metric_id=OperationalMetricId.TASKS_INCOMPLETE_COUNT,
                target_ref="task:queue", desired_min=0.5, desired_max=10.0,
            )

    def test_policy_priority_and_urgency_are_bounded(self):
        for changes in ({"priority": -0.1}, {"priority": 1.1}, {"urgency": 1.2}):
            with self.subTest(changes=changes):
                with self.assertRaises(OperationalNeedError):
                    policy(**changes)

    def test_policy_ttl_and_staleness_bounds_are_enforced(self):
        with self.assertRaises(OperationalNeedError):
            policy(ttl_seconds=0.0)
        with self.assertRaises(OperationalNeedError):
            policy(stale_after_seconds=0.0)

    def test_policy_cannot_target_personal_namespace(self):
        with self.assertRaises(OperationalNeedError):
            policy(target_ref="user:123")

    def test_unknown_emission_flag_must_be_boolean(self):
        with self.assertRaises(OperationalPolicyError):
            policy(emit_unknown=1)


class OperationalNeedEngineTests(unittest.TestCase):
    def setUp(self):
        self.providers = registry()
        self.engine = OperationalNeedEngine(self.providers)

    def test_low_metric_emits_need_with_explicit_scheduling_fields(self):
        result = self.engine.evaluate(snapshot(sample(1024.0)), (policy(),), evaluated_at=NOW)
        self.assertEqual(len(result.needs), 1)
        need = result.needs[0]
        self.assertEqual(need.reason_code, "metric.below_desired_range")
        self.assertEqual(need.current_value, 1024.0)
        self.assertEqual(need.priority, 0.8)
        self.assertEqual(need.urgency, 0.6)
        self.assertEqual(need.target_ref, "resource:memory")

    def test_high_metric_emits_need(self):
        cpu = OperationalMetricId.CPU_LOAD_PERCENT
        cpu_registry = registry(metrics=(cpu,))
        engine = OperationalNeedEngine(cpu_registry)
        item = sample(
            95.0, metric=cpu, target_ref="resource:cpu", unit="percent",
        )
        configured = policy(
            metric_id=cpu, target_ref="resource:cpu",
            desired_min=10.0, desired_max=80.0,
        )
        result = engine.evaluate(snapshot(item), (configured,), evaluated_at=NOW)
        self.assertEqual(result.needs[0].reason_code, "metric.above_desired_range")

    def test_metric_inside_desired_range_emits_no_need(self):
        result = self.engine.evaluate(
            snapshot(sample(8192.0)), (policy(),), evaluated_at=NOW,
        )
        self.assertEqual(result.needs, ())

    def test_unknown_metric_emits_unknown_need_by_default(self):
        result = self.engine.evaluate(
            snapshot(sample(None, status=EvidenceStatus.UNKNOWN)),
            (policy(),), evaluated_at=NOW,
        )
        self.assertEqual(len(result.needs), 1)
        need = result.needs[0]
        self.assertIs(EvidenceStatus.UNKNOWN, need.evidence_status)
        self.assertIsNone(need.current_value)
        self.assertEqual(need.provenance, ())
        self.assertEqual(need.reason_code, "metric.unknown")

    def test_unknown_metric_can_be_suppressed(self):
        configured = policy(emit_unknown=False)
        result = self.engine.evaluate(
            snapshot(sample(None, status=EvidenceStatus.UNKNOWN)),
            (configured,), evaluated_at=NOW,
        )
        self.assertEqual(result.needs, ())
        self.assertEqual(result.diagnostics[0].code, "metric.unknown_suppressed")

    def test_inferred_evidence_is_rejected_by_default(self):
        result = self.engine.evaluate(
            snapshot(sample(1024.0, status=EvidenceStatus.INFERRED)),
            (policy(),), evaluated_at=NOW,
        )
        self.assertEqual(result.needs, ())
        self.assertEqual(result.diagnostics[0].code, "evidence.not_permitted")

    def test_inferred_evidence_can_be_explicitly_allowed_without_upgrade(self):
        configured = policy(allowed_evidence_statuses=(
            EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED, EvidenceStatus.INFERRED,
        ))
        result = self.engine.evaluate(
            snapshot(sample(1024.0, status=EvidenceStatus.INFERRED)),
            (configured,), evaluated_at=NOW,
        )
        self.assertIs(EvidenceStatus.INFERRED, result.needs[0].evidence_status)

    def test_stale_sample_is_not_used(self):
        result = self.engine.evaluate(
            snapshot(sample(observed_at=NOW - timedelta(hours=1))),
            (policy(),), evaluated_at=NOW,
        )
        self.assertEqual(result.needs, ())
        self.assertEqual(result.diagnostics[0].code, "sample.stale")

    def test_future_snapshot_is_rejected(self):
        with self.assertRaises(OperationalMetricError):
            self.engine.evaluate(
                snapshot(sample(), captured_at=NOW + timedelta(seconds=1)),
                (policy(),), evaluated_at=NOW,
            )

    def test_future_evaluation_time_compared_to_sample_is_allowed(self):
        result = self.engine.evaluate(
            snapshot(sample()), (policy(),), evaluated_at=NOW + timedelta(seconds=5),
        )
        self.assertEqual(len(result.needs), 1)

    def test_unregistered_provider_is_rejected(self):
        other = OperationalMetricSample(
            "sample:other", "provider.unknown", METRIC, "resource:memory",
            1024.0, "bytes", EvidenceStatus.OBSERVED, NOW, ("event:metric",),
        )
        with self.assertRaises(OperationalProviderError):
            self.engine.evaluate(snapshot(other, provider_id="provider.unknown"), (policy(),), evaluated_at=NOW)

    def test_unsupported_metric_provider_is_rejected(self):
        sample_cpu = OperationalMetricSample(
            "sample:cpu", "host.telemetry", OperationalMetricId.CPU_LOAD_PERCENT,
            "resource:cpu", 90.0, "percent", EvidenceStatus.OBSERVED,
            NOW, ("event:cpu",),
        )
        with self.assertRaises(OperationalProviderError):
            self.engine.evaluate(snapshot(sample_cpu), (policy(),), evaluated_at=NOW)

    def test_mismatched_policy_metric_or_target_is_ignored(self):
        result = self.engine.evaluate(
            snapshot(sample()), (policy(target_ref="resource:disk"),), evaluated_at=NOW,
        )
        self.assertEqual(result.needs, ())

    def test_duplicate_policy_ids_are_rejected(self):
        with self.assertRaises(OperationalPolicyError):
            self.engine.evaluate(snapshot(sample()), (policy(), policy()), evaluated_at=NOW)

    def test_need_and_run_result_round_trip(self):
        result = self.engine.evaluate(snapshot(sample(1024.0)), (policy(),), evaluated_at=NOW)
        self.assertEqual(OperationalNeed.from_dict(result.needs[0].to_dict()), result.needs[0])
        self.assertEqual(OperationalNeedRunResult.from_dict(result.to_dict()), result)

    def test_tampered_need_payload_is_rejected(self):
        result = self.engine.evaluate(snapshot(sample(1024.0)), (policy(),), evaluated_at=NOW)
        payload = result.needs[0].to_dict()
        payload["priority"] = 0.1
        with self.assertRaises(OperationalNeedError):
            OperationalNeed.from_dict(payload)

    def test_need_ttl_is_explicit(self):
        result = self.engine.evaluate(
            snapshot(sample(1024.0)), (policy(ttl_seconds=45.0),), evaluated_at=NOW,
        )
        self.assertEqual(result.needs[0].expires_at - NOW, timedelta(seconds=45))

    def test_determinism_and_collection_order_independence(self):
        cpu = OperationalMetricId.CPU_LOAD_PERCENT
        p = OperationalMetricProviderRegistry()
        p.register("host.full", (METRIC, cpu), registered_by="host",
                   approval_ref="approval:full", registered_at=NOW)
        engine = OperationalNeedEngine(p)
        a = sample(1024.0, sample_id="sample:a", provider_id="host.full")
        b = OperationalMetricSample(
            "sample:b", "host.full", cpu, "resource:cpu", 95.0,
            "percent", EvidenceStatus.OBSERVED, NOW, ("event:cpu",),
        )
        policies = (
            policy(policy_id="policy:memory"),
            policy(policy_id="policy:cpu", metric_id=cpu, target_ref="resource:cpu",
                   desired_min=10.0, desired_max=80.0),
        )
        snap1 = OperationalMetricSnapshot("host.full", NOW, (a,b))
        snap2 = OperationalMetricSnapshot("host.full", NOW, (b,a))
        first = engine.evaluate(snap1, policies, evaluated_at=NOW)
        second = engine.evaluate(snap2, tuple(reversed(policies)), evaluated_at=NOW)
        self.assertEqual(first, second)

    def test_engine_has_no_telemetry_collection_or_execution_api(self):
        self.assertFalse(hasattr(self.engine, "collect"))
        self.assertFalse(hasattr(self.engine, "execute"))
        self.assertFalse(hasattr(self.engine, "reserve_resources"))

    def test_result_rejects_malformed_arrays(self):
        result = self.engine.evaluate(snapshot(sample(8192.0)), (policy(),), evaluated_at=NOW)
        payload = result.to_dict()
        payload["needs"] = None
        with self.assertRaises(OperationalNeedError):
            OperationalNeedRunResult.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
