"""Tests for budgeted ACP scheduling with trusted internal operations only."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import unittest

from hea.acp import (
    ACPBudget, ACPEngine, ACPRegistryError, ACPValidationError,
    Candidate, CandidateStatus, CycleStatus, OperationContext,
    OperationRegistry, OperationResult,
)


class RecordingOperation:
    def __init__(self, summary="completed", *, delay=0.0, fail=False, result=None):
        self.summary = summary
        self.delay = delay
        self.fail = fail
        self.result = result
        self.calls = []

    async def execute(self, candidate, context: OperationContext):
        self.calls.append((candidate.candidate_id, context.token_budget))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("synthetic internal failure")
        if self.result is not None:
            return self.result
        return OperationResult(self.summary, tokens_used=min(1, context.token_budget))


def make_candidate(
    candidate_id="candidate.1", *, operation_id="memory.summarize", topic="topic.one",
    duplicate="duplicate.one", utility=0.9, novelty=0.8, risk=0.05,
    tokens=16, seconds=1.0, payload='{"fixture":"synthetic"}', rationale="synthetic test",
):
    return Candidate(
        candidate_id=candidate_id,
        operation_id=operation_id,
        topic_key=topic,
        duplicate_key=duplicate,
        utility=utility,
        novelty=novelty,
        risk=risk,
        estimated_tokens=tokens,
        estimated_seconds=seconds,
        payload_json=payload,
        rationale=rationale,
    )


def make_engine(operation=None, *, budget=None, monotonic=None, utcnow=None):
    registry = OperationRegistry()
    registry.register("memory.summarize", operation or RecordingOperation())
    registry.register("memory.inspect", RecordingOperation("inspected"))
    registry.seal()
    kwargs = {"budget": budget or ACPBudget()}
    if monotonic is not None:
        kwargs["monotonic"] = monotonic
    if utcnow is not None:
        kwargs["utcnow"] = utcnow
    return ACPEngine(registry, **kwargs)


class FakeUTCClock:
    def __init__(self):
        self.value = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)

    def __call__(self):
        return self.value

    def advance_day(self):
        from datetime import timedelta
        self.value += timedelta(days=1)


class FakeClock:
    def __init__(self):
        self.value = 100.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


class ACPTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_candidate_list_returns_idle(self):
        engine = make_engine()
        report = await engine.run_cycle([])
        self.assertEqual(report.status, CycleStatus.IDLE)
        self.assertEqual(report.steps_used, 0)

    async def test_low_scoring_candidate_is_not_executed(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(minimum_score=0.5))
        candidate = make_candidate(utility=0.1, novelty=0.0, risk=0.2)
        report = await engine.run_cycle([candidate])
        self.assertEqual(report.status, CycleStatus.IDLE)
        self.assertEqual(report.decisions[0].reason, "score_below_threshold")
        self.assertEqual(operation.calls, [])

    async def test_high_risk_candidate_is_skipped(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(maximum_risk=0.2))
        report = await engine.run_cycle([make_candidate(risk=0.8)])
        self.assertEqual(report.decisions[0].reason, "risk_above_limit")
        self.assertEqual(operation.calls, [])

    async def test_allowlisted_operation_executes(self):
        operation = RecordingOperation("synthetic result")
        engine = make_engine(operation)
        report = await engine.run_cycle([make_candidate()])
        self.assertEqual(report.status, CycleStatus.COMPLETED)
        self.assertEqual(report.decisions[0].status, CandidateStatus.EXECUTED)
        self.assertEqual(report.decisions[0].summary, "synthetic result")
        self.assertEqual(report.steps_used, 1)

    async def test_candidates_are_sorted_by_score(self):
        operation = RecordingOperation()
        engine = make_engine(operation)
        low = make_candidate("low", utility=0.6, novelty=0.4, risk=0.2, duplicate="low.key", topic="low.topic")
        high = make_candidate("high", utility=0.99, novelty=0.9, risk=0.0, duplicate="high.key", topic="high.topic")
        report = await engine.run_cycle([low, high])
        executed = [item.candidate_id for item in report.decisions if item.status is CandidateStatus.EXECUTED]
        self.assertEqual(executed[0], "high")

    async def test_unregistered_operation_is_skipped(self):
        engine = make_engine()
        report = await engine.run_cycle([make_candidate(operation_id="web.fetch")])
        self.assertEqual(report.decisions[0].reason, "operation_not_allowlisted")
        self.assertEqual(report.steps_used, 0)

    async def test_duplicate_candidate_key_executes_only_once(self):
        operation = RecordingOperation()
        engine = make_engine(operation)
        first = make_candidate("first", duplicate="same.key", topic="topic.first")
        second = make_candidate("second", duplicate="same.key", topic="topic.second", utility=0.7)
        report = await engine.run_cycle([first, second])
        self.assertEqual(sum(item.status is CandidateStatus.EXECUTED for item in report.decisions), 1)
        self.assertEqual(sum(item.reason == "duplicate_candidate" for item in report.decisions), 1)
        self.assertEqual(len(operation.calls), 1)

    async def test_risky_duplicate_does_not_block_eligible_duplicate(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(maximum_risk=0.2))
        risky = make_candidate("risky", duplicate="shared.key", topic="topic.risky", risk=0.9, utility=1.0)
        safe = make_candidate("safe", duplicate="shared.key", topic="topic.safe", risk=0.1, utility=0.9)
        report = await engine.run_cycle([risky, safe])
        self.assertTrue(any(item.candidate_id == "safe" and item.status is CandidateStatus.EXECUTED for item in report.decisions))

    async def test_duplicate_key_is_suppressed_across_cycles(self):
        operation = RecordingOperation()
        engine = make_engine(operation)
        await engine.run_cycle([make_candidate()])
        report = await engine.run_cycle([make_candidate("candidate.2", topic="another.topic")])
        self.assertEqual(report.decisions[0].reason, "duplicate_candidate")
        self.assertEqual(len(operation.calls), 1)

    async def test_topic_cooldown_suppresses_repeated_work(self):
        clock = FakeClock()
        operation = RecordingOperation()
        engine = make_engine(operation, monotonic=clock)
        await engine.run_cycle([make_candidate()])
        report = await engine.run_cycle([make_candidate("candidate.2", duplicate="new.key")])
        self.assertEqual(report.decisions[0].reason, "topic_cooldown")
        clock.advance(301)
        report2 = await engine.run_cycle([make_candidate("candidate.3", duplicate="third.key")])
        self.assertEqual(report2.decisions[0].status, CandidateStatus.EXECUTED)

    async def test_cycle_step_budget_is_enforced(self):
        operation = RecordingOperation()
        budget = ACPBudget(max_steps_per_cycle=1, max_tokens_per_cycle=100)
        engine = make_engine(operation, budget=budget)
        candidates = [
            make_candidate("first", topic="topic.first", duplicate="dup.first"),
            make_candidate("second", topic="topic.second", duplicate="dup.second", utility=0.8),
        ]
        report = await engine.run_cycle(candidates)
        self.assertEqual(report.steps_used, 1)
        self.assertEqual(report.status, CycleStatus.BUDGET_EXHAUSTED)
        self.assertTrue(any(item.reason == "step_budget_exhausted" for item in report.decisions))

    async def test_cycle_token_budget_is_enforced(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(max_tokens_per_cycle=10))
        report = await engine.run_cycle([make_candidate(tokens=11)])
        self.assertEqual(report.status, CycleStatus.BUDGET_EXHAUSTED)
        self.assertEqual(report.steps_used, 0)
        self.assertEqual(report.decisions[0].reason, "cycle_token_budget_exhausted")

    async def test_daily_token_budget_is_enforced(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(daily_token_limit=20, max_tokens_per_cycle=50))
        await engine.run_cycle([make_candidate(tokens=12)])
        report = await engine.run_cycle([make_candidate("second", duplicate="dup.second", topic="topic.second", tokens=12)])
        self.assertEqual(report.status, CycleStatus.BUDGET_EXHAUSTED)
        self.assertEqual(report.decisions[0].reason, "daily_token_budget_exhausted")

    async def test_daily_budget_resets_on_new_utc_day(self):
        operation = RecordingOperation()
        utc_clock = FakeUTCClock()
        engine = make_engine(
            operation, budget=ACPBudget(daily_token_limit=20, max_tokens_per_cycle=50), utcnow=utc_clock
        )
        await engine.run_cycle([make_candidate(tokens=12)])
        utc_clock.advance_day()
        report = await engine.run_cycle([
            make_candidate("next.day", topic="topic.day2", duplicate="dup.day2", tokens=12)
        ])
        self.assertEqual(report.steps_used, 1)
        self.assertEqual(report.status, CycleStatus.COMPLETED)

    async def test_daily_step_limit_is_enforced(self):
        operation = RecordingOperation()
        engine = make_engine(operation, budget=ACPBudget(daily_step_limit=1, daily_token_limit=100))
        await engine.run_cycle([make_candidate()])
        report = await engine.run_cycle([make_candidate("second", duplicate="dup.second", topic="topic.second")])
        self.assertEqual(report.decisions[0].reason, "step_budget_exhausted")
        self.assertEqual(report.status, CycleStatus.BUDGET_EXHAUSTED)

    async def test_operation_timeout_is_recorded_and_budget_consumed(self):
        operation = RecordingOperation(delay=0.05)
        engine = make_engine(operation)
        candidate = make_candidate(seconds=0.01)
        report = await engine.run_cycle([candidate])
        self.assertEqual(report.decisions[0].status, CandidateStatus.TIMED_OUT)
        self.assertEqual(report.steps_used, 1)
        self.assertEqual(report.tokens_reserved, candidate.estimated_tokens)

    async def test_operation_failure_does_not_crash_cycle(self):
        operation = RecordingOperation(fail=True)
        engine = make_engine(operation)
        report = await engine.run_cycle([make_candidate()])
        self.assertEqual(report.decisions[0].status, CandidateStatus.FAILED)
        self.assertEqual(report.decisions[0].error_type, "RuntimeError")
        self.assertEqual(report.status, CycleStatus.COMPLETED)

    async def test_invalid_operation_result_is_rejected(self):
        operation = RecordingOperation(result="not-an-operation-result")
        engine = make_engine(operation)
        report = await engine.run_cycle([make_candidate()])
        self.assertEqual(report.decisions[0].status, CandidateStatus.FAILED)
        self.assertEqual(report.decisions[0].error_type, "ACPValidationError")

    async def test_operation_cannot_exceed_reserved_tokens(self):
        operation = RecordingOperation(result=OperationResult("too many", tokens_used=20))
        engine = make_engine(operation)
        report = await engine.run_cycle([make_candidate(tokens=4)])
        self.assertEqual(report.decisions[0].status, CandidateStatus.FAILED)
        self.assertEqual(report.decisions[0].error_type, "ACPValidationError")

    async def test_registry_requires_explicit_seal(self):
        registry = OperationRegistry()
        registry.register("memory.summarize", RecordingOperation())
        with self.assertRaises(ACPRegistryError):
            ACPEngine(registry)

    async def test_registry_rejects_duplicate_operation(self):
        registry = OperationRegistry()
        registry.register("memory.summarize", RecordingOperation())
        with self.assertRaises(ACPRegistryError):
            registry.register("memory.summarize", RecordingOperation())

    async def test_registry_rejects_operations_without_execute(self):
        registry = OperationRegistry()
        with self.assertRaises(ACPRegistryError):
            registry.register("bad.operation", object())

    async def test_registry_cannot_change_after_sealing(self):
        registry = OperationRegistry()
        registry.register("memory.summarize", RecordingOperation())
        registry.seal()
        with self.assertRaises(ACPRegistryError):
            registry.register("memory.inspect", RecordingOperation())

    async def test_registry_cannot_be_sealed_empty(self):
        with self.assertRaises(ACPRegistryError):
            OperationRegistry().seal()

    async def test_candidate_payload_is_json_and_returned_as_copy(self):
        candidate = make_candidate(payload='{"value":1}')
        payload = candidate.payload
        payload["value"] = 99
        self.assertEqual(candidate.payload["value"], 1)

    async def test_candidate_rejects_invalid_payloads(self):
        for payload in ("[]", "{bad", '{"v":NaN}'):
            with self.subTest(payload=payload):
                with self.assertRaises(ACPValidationError):
                    make_candidate(payload=payload)

    async def test_candidate_payload_size_is_bounded(self):
        with self.assertRaises(ACPValidationError):
            make_candidate(payload='{"x":"' + ('a' * 9000) + '"}')

    async def test_candidate_rejects_unsafe_identifiers_and_numeric_values(self):
        with self.assertRaises(ACPValidationError):
            make_candidate(candidate_id="raw user text")
        with self.assertRaises(ACPValidationError):
            make_candidate(risk=float("nan"))
        with self.assertRaises(ACPValidationError):
            make_candidate(tokens=True)

    async def test_candidate_count_is_bounded(self):
        engine = make_engine(budget=ACPBudget(max_candidates_per_cycle=1))
        with self.assertRaises(ACPValidationError):
            await engine.run_cycle([make_candidate(), make_candidate("second")])

    async def test_naive_timestamp_is_rejected(self):
        engine = make_engine(utcnow=lambda: datetime(2026, 12, 25))
        with self.assertRaises(ACPValidationError):
            await engine.run_cycle([])

    async def test_topic_history_remains_bounded(self):
        operation = RecordingOperation()
        clock = FakeClock()
        budget = ACPBudget(topic_cooldown_seconds=0, topic_history_size=1)
        engine = make_engine(operation, budget=budget, monotonic=clock)
        await engine.run_cycle([make_candidate("first", topic="topic.first", duplicate="dup.first")])
        await engine.run_cycle([make_candidate("second", topic="topic.second", duplicate="dup.second")])
        self.assertLessEqual(len(engine._topic_last_run), 1)

    async def test_operation_receives_only_bounded_context(self):
        operation = RecordingOperation()
        engine = make_engine(operation)
        report = await engine.run_cycle([make_candidate(tokens=7)])
        self.assertEqual(operation.calls, [("candidate.1", 7)])
        self.assertEqual(report.tokens_reserved, 7)


if __name__ == "__main__":
    unittest.main()
