"""Budgeted internal ACP scheduler with no external-action interfaces."""

from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
import json
import math
import re
import time
from typing import Callable, Protocol, Sequence
from uuid import uuid4


ALGORITHM_VERSION = "acp-scheduler-v1"
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_CANDIDATE_PAYLOAD_BYTES = 8_192


class ACPError(RuntimeError):
    """Base error for the ACP scheduler."""


class ACPValidationError(ACPError, ValueError):
    """Raised for malformed candidates, budgets or operation results."""


class ACPRegistryError(ACPError):
    """Raised when trusted operations are registered incorrectly."""


class CandidateStatus(str, Enum):
    EXECUTED = "executed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    SKIPPED = "skipped"


class CycleStatus(str, Enum):
    IDLE = "idle"
    COMPLETED = "completed"
    BUDGET_EXHAUSTED = "budget_exhausted"


@dataclass(frozen=True, slots=True)
class Candidate:
    """Untrusted structured proposal; it contains no executable code."""

    candidate_id: str
    operation_id: str
    topic_key: str
    duplicate_key: str
    utility: float
    novelty: float
    risk: float
    estimated_tokens: int
    estimated_seconds: float
    payload_json: str = "{}"
    rationale: str = ""

    def __post_init__(self) -> None:
        for name in ("candidate_id", "operation_id", "topic_key", "duplicate_key"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
                raise ACPValidationError(f"{name} must be a safe identifier")
        for name in ("utility", "novelty", "risk"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ACPValidationError(f"{name} must be a finite number from 0 to 1")
            object.__setattr__(self, name, float(value))
        if isinstance(self.estimated_tokens, bool) or not isinstance(self.estimated_tokens, int) or not 0 <= self.estimated_tokens <= 65_536:
            raise ACPValidationError("estimated_tokens must be an integer from 0 to 65536")
        if isinstance(self.estimated_seconds, bool) or not isinstance(self.estimated_seconds, (int, float)) or not math.isfinite(self.estimated_seconds) or not 0.001 <= self.estimated_seconds <= 60.0:
            raise ACPValidationError("estimated_seconds must be from 0.001 to 60")
        if not isinstance(self.payload_json, str) or len(self.payload_json.encode("utf-8")) > _MAX_CANDIDATE_PAYLOAD_BYTES:
            raise ACPValidationError("payload_json exceeds the 8192-byte limit")
        try:
            payload = json.loads(self.payload_json, parse_constant=_reject_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ACPValidationError("payload_json must contain valid standard JSON") from exc
        if not isinstance(payload, dict):
            raise ACPValidationError("payload_json must encode an object")
        if not isinstance(self.rationale, str) or len(self.rationale) > 512:
            raise ACPValidationError("rationale must be a string up to 512 characters")

    @property
    def payload(self) -> dict:
        """Return a fresh copy so handlers cannot mutate the candidate."""
        return json.loads(self.payload_json)

    @property
    def score(self) -> float:
        # Heuristic scheduler score, not a learned reward function.
        return 0.60 * self.utility + 0.25 * self.novelty - 0.75 * self.risk


def _reject_constant(value: str):
    raise ValueError(f"Non-standard JSON constant is not allowed: {value}")


@dataclass(frozen=True, slots=True)
class ACPBudget:
    max_steps_per_cycle: int = 4
    max_tokens_per_cycle: int = 2_048
    max_seconds_per_cycle: float = 20.0
    daily_step_limit: int = 12
    daily_token_limit: int = 8_192
    minimum_score: float = 0.15
    maximum_risk: float = 0.30
    topic_cooldown_seconds: float = 300.0
    duplicate_history_size: int = 128
    topic_history_size: int = 256
    max_candidates_per_cycle: int = 128

    def __post_init__(self) -> None:
        integer_limits = {
            "max_steps_per_cycle": (1, 32),
            "max_tokens_per_cycle": (1, 65_536),
            "daily_step_limit": (1, 256),
            "daily_token_limit": (1, 1_000_000),
            "duplicate_history_size": (1, 4_096),
            "topic_history_size": (1, 4_096),
            "max_candidates_per_cycle": (1, 512),
        }
        for name, (low, high) in integer_limits.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise ACPValidationError(f"{name} must be an integer from {low} to {high}")
        float_limits = {
            "max_seconds_per_cycle": (0.01, 300.0),
            "minimum_score": (-1.0, 1.0),
            "maximum_risk": (0.0, 1.0),
            "topic_cooldown_seconds": (0.0, 86_400.0),
        }
        for name, (low, high) in float_limits.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ACPValidationError(f"{name} must be finite and within [{low}, {high}]")
            object.__setattr__(self, name, float(value))


@dataclass(frozen=True, slots=True)
class OperationContext:
    cycle_id: str
    token_budget: int
    deadline_monotonic: float


@dataclass(frozen=True, slots=True)
class OperationResult:
    summary: str
    tokens_used: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.summary, str) or len(self.summary) > 2_048:
            raise ACPValidationError("operation summary must be a string up to 2048 characters")
        if isinstance(self.tokens_used, bool) or not isinstance(self.tokens_used, int) or not 0 <= self.tokens_used <= 65_536:
            raise ACPValidationError("tokens_used must be an integer from 0 to 65536")


class InternalOperation(Protocol):
    async def execute(self, candidate: Candidate, context: OperationContext) -> OperationResult: ...


@dataclass(slots=True)
class _RegistryEntry:
    implementation: InternalOperation


class OperationRegistry:
    """Explicit allowlist. Registration is closed before any ACP cycle starts."""

    def __init__(self) -> None:
        self._entries: dict[str, _RegistryEntry] = {}
        self._sealed = False

    def register(self, operation_id: str, implementation: InternalOperation) -> None:
        if self._sealed:
            raise ACPRegistryError("Operation registry is sealed")
        if not isinstance(operation_id, str) or not _SAFE_ID.fullmatch(operation_id):
            raise ACPRegistryError("operation_id must be a safe identifier")
        if operation_id in self._entries:
            raise ACPRegistryError(f"Operation {operation_id!r} is already registered")
        if not callable(getattr(implementation, "execute", None)):
            raise ACPRegistryError("Operation must implement async execute(candidate, context)")
        self._entries[operation_id] = _RegistryEntry(implementation)

    def seal(self) -> None:
        if not self._entries:
            raise ACPRegistryError("At least one internal operation must be registered")
        self._sealed = True

    @property
    def sealed(self) -> bool:
        return self._sealed

    def get(self, operation_id: str) -> InternalOperation | None:
        if not self._sealed:
            raise ACPRegistryError("Operation registry must be sealed before use")
        entry = self._entries.get(operation_id)
        return entry.implementation if entry else None


@dataclass(frozen=True, slots=True)
class CandidateDecision:
    candidate_id: str
    status: CandidateStatus
    reason: str
    score: float
    tokens_reserved: int = 0
    summary: str = ""
    error_type: str | None = None


@dataclass(frozen=True, slots=True)
class CycleReport:
    cycle_id: str
    status: CycleStatus
    started_at: str
    finished_at: str
    candidates_seen: int
    decisions: tuple[CandidateDecision, ...]
    steps_used: int
    tokens_reserved: int
    elapsed_seconds: float
    daily_steps_remaining: int
    daily_tokens_remaining: int
    algorithm_version: str = ALGORITHM_VERSION


class ActivityBudgetLedger:
    """In-memory UTC daily counters. A restart resets this v0.8 ledger."""

    def __init__(self, *, step_limit: int, token_limit: int) -> None:
        self._step_limit = step_limit
        self._token_limit = token_limit
        self._day: date | None = None
        self._steps = 0
        self._tokens = 0

    def reset_for_day(self, day: date) -> None:
        if self._day != day:
            self._day = day
            self._steps = 0
            self._tokens = 0

    @property
    def steps_used(self) -> int:
        return self._steps

    @property
    def tokens_used(self) -> int:
        return self._tokens

    @property
    def steps_remaining(self) -> int:
        return max(0, self._step_limit - self._steps)

    @property
    def tokens_remaining(self) -> int:
        return max(0, self._token_limit - self._tokens)

    def consume(self, tokens: int) -> None:
        self._steps += 1
        self._tokens += tokens


class ACPEngine:
    """Execute selected allowlisted internal operations under strict budgets."""

    def __init__(
        self,
        registry: OperationRegistry,
        *,
        budget: ACPBudget | None = None,
        ledger: ActivityBudgetLedger | None = None,
        monotonic=time.monotonic,
        utcnow: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if not isinstance(registry, OperationRegistry) or not registry.sealed:
            raise ACPRegistryError("A sealed OperationRegistry is required")
        if budget is not None and not isinstance(budget, ACPBudget):
            raise TypeError("budget must be an ACPBudget")
        if ledger is not None and not isinstance(ledger, ActivityBudgetLedger):
            raise TypeError("ledger must be an ActivityBudgetLedger")
        if not callable(monotonic):
            raise TypeError("monotonic must be callable")
        if not callable(utcnow):
            raise TypeError("utcnow must be callable")
        self._registry = registry
        self.budget = budget or ACPBudget()
        self._ledger = ledger or ActivityBudgetLedger(
            step_limit=self.budget.daily_step_limit,
            token_limit=self.budget.daily_token_limit,
        )
        self._clock = monotonic
        self._utc_clock = utcnow
        self._cycle_lock = asyncio.Lock()
        self._recent_duplicates: deque[str] = deque(maxlen=self.budget.duplicate_history_size)
        self._topic_last_run: OrderedDict[str, float] = OrderedDict()

    async def run_cycle(
        self,
        candidates: Sequence[Candidate],
    ) -> CycleReport:
        if isinstance(candidates, (str, bytes)) or not isinstance(candidates, Sequence):
            raise ACPValidationError("candidates must be a finite sequence of Candidate objects")
        if len(candidates) > self.budget.max_candidates_per_cycle:
            raise ACPValidationError("candidate count exceeds the per-cycle limit")
        if any(not isinstance(candidate, Candidate) for candidate in candidates):
            raise ACPValidationError("all candidates must be Candidate objects")
        timestamp = self._utc_clock()
        if not isinstance(timestamp, datetime):
            raise ACPValidationError("UTC clock must return a datetime")
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ACPValidationError("now_utc must be timezone-aware")
        timestamp = timestamp.astimezone(timezone.utc)

        async with self._cycle_lock:
            self._ledger.reset_for_day(timestamp.date())
            started_at = datetime.now(timezone.utc).isoformat()
            started_clock = self._clock()
            deadline = started_clock + self.budget.max_seconds_per_cycle
            cycle_id = str(uuid4())
            decisions: list[CandidateDecision] = []
            executed = 0
            tokens_reserved = 0
            seen_ids: set[str] = set()
            seen_keys: set[str] = set()
            candidates_seen = len(candidates)
            status = CycleStatus.IDLE

            ordered = sorted(candidates, key=lambda item: (item.score, item.utility, item.novelty, item.candidate_id), reverse=True)
            for candidate in ordered:
                if candidate.candidate_id in seen_ids:
                    decisions.append(self._skip(candidate, "duplicate_candidate_id"))
                    continue
                seen_ids.add(candidate.candidate_id)
                if candidate.duplicate_key in seen_keys or candidate.duplicate_key in self._recent_duplicates:
                    decisions.append(self._skip(candidate, "duplicate_candidate"))
                    continue
                if candidate.risk > self.budget.maximum_risk:
                    decisions.append(self._skip(candidate, "risk_above_limit"))
                    continue
                if candidate.score < self.budget.minimum_score:
                    decisions.append(self._skip(candidate, "score_below_threshold"))
                    continue
                last_topic = self._topic_last_run.get(candidate.topic_key)
                elapsed_cooldown = self._clock() - last_topic if last_topic is not None else None
                if elapsed_cooldown is not None and elapsed_cooldown < self.budget.topic_cooldown_seconds:
                    decisions.append(self._skip(candidate, "topic_cooldown"))
                    continue
                operation = self._registry.get(candidate.operation_id)
                if operation is None:
                    decisions.append(self._skip(candidate, "operation_not_allowlisted"))
                    continue
                if executed >= self.budget.max_steps_per_cycle or self._ledger.steps_remaining <= 0:
                    decisions.append(self._skip(candidate, "step_budget_exhausted"))
                    status = CycleStatus.BUDGET_EXHAUSTED
                    break
                if tokens_reserved + candidate.estimated_tokens > self.budget.max_tokens_per_cycle:
                    decisions.append(self._skip(candidate, "cycle_token_budget_exhausted"))
                    status = CycleStatus.BUDGET_EXHAUSTED
                    break
                if candidate.estimated_tokens > self._ledger.tokens_remaining:
                    decisions.append(self._skip(candidate, "daily_token_budget_exhausted"))
                    status = CycleStatus.BUDGET_EXHAUSTED
                    break
                remaining_time = deadline - self._clock()
                timeout = min(candidate.estimated_seconds, remaining_time)
                if timeout <= 0:
                    decisions.append(self._skip(candidate, "cycle_time_budget_exhausted"))
                    status = CycleStatus.BUDGET_EXHAUSTED
                    break

                # Reserve budget before calling the handler. Failed/timed-out
                # operations still consume the reservation to prevent retry loops.
                seen_keys.add(candidate.duplicate_key)
                executed += 1
                tokens_reserved += candidate.estimated_tokens
                self._ledger.consume(candidate.estimated_tokens)
                self._recent_duplicates.append(candidate.duplicate_key)
                self._topic_last_run[candidate.topic_key] = self._clock()
                self._topic_last_run.move_to_end(candidate.topic_key)
                while len(self._topic_last_run) > self.budget.topic_history_size:
                    self._topic_last_run.popitem(last=False)
                context = OperationContext(
                    cycle_id=cycle_id,
                    token_budget=candidate.estimated_tokens,
                    deadline_monotonic=self._clock() + timeout,
                )
                try:
                    result = await asyncio.wait_for(operation.execute(candidate, context), timeout=timeout)
                    if not isinstance(result, OperationResult):
                        raise ACPValidationError("Internal operation returned an invalid result")
                    if result.tokens_used > context.token_budget:
                        raise ACPValidationError("Internal operation exceeded its reserved token budget")
                    decisions.append(CandidateDecision(
                        candidate_id=candidate.candidate_id,
                        status=CandidateStatus.EXECUTED,
                        reason="executed",
                        score=candidate.score,
                        tokens_reserved=candidate.estimated_tokens,
                        summary=result.summary,
                    ))
                except asyncio.TimeoutError:
                    decisions.append(CandidateDecision(
                        candidate_id=candidate.candidate_id,
                        status=CandidateStatus.TIMED_OUT,
                        reason="operation_timeout",
                        score=candidate.score,
                        tokens_reserved=candidate.estimated_tokens,
                        error_type="TimeoutError",
                    ))
                except Exception as exc:
                    decisions.append(CandidateDecision(
                        candidate_id=candidate.candidate_id,
                        status=CandidateStatus.FAILED,
                        reason="operation_failed",
                        score=candidate.score,
                        tokens_reserved=candidate.estimated_tokens,
                        error_type=type(exc).__name__,
                    ))

            if executed > 0:
                status = CycleStatus.COMPLETED if status is not CycleStatus.BUDGET_EXHAUSTED else status
            elif status is not CycleStatus.BUDGET_EXHAUSTED:
                status = CycleStatus.IDLE
            finished_clock = self._clock()
            return CycleReport(
                cycle_id=cycle_id,
                status=status,
                started_at=started_at,
                finished_at=datetime.now(timezone.utc).isoformat(),
                candidates_seen=candidates_seen,
                decisions=tuple(decisions),
                steps_used=executed,
                tokens_reserved=tokens_reserved,
                elapsed_seconds=max(0.0, finished_clock - started_clock),
                daily_steps_remaining=self._ledger.steps_remaining,
                daily_tokens_remaining=self._ledger.tokens_remaining,
            )

    @staticmethod
    def _skip(candidate: Candidate, reason: str) -> CandidateDecision:
        return CandidateDecision(
            candidate_id=candidate.candidate_id,
            status=CandidateStatus.SKIPPED,
            reason=reason,
            score=candidate.score,
        )
