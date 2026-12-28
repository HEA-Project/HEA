"""Proposal-only, policy-driven EFES regulation contracts and engine.

The regulator never applies state changes, invokes handlers or executes actions.
The Host remains the sole authority for target, revision, TTL and budget checks.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from hashlib import sha256
import json
import math
import re
from types import MappingProxyType
from typing import Any

from .contracts import EvidenceStatus

REGULATION_SCHEMA_VERSION = 1
REGULATION_ENGINE_ID = "efes.regulation_engine"
REGULATION_ALGORITHM_VERSION = "efes-regulation-v1"
MAX_REGULATION_RULES = 128
MAX_REGULATION_TARGETS = 128
MAX_REGULATION_PROPOSALS = 256
MAX_REGULATION_PROVENANCE = 128
MAX_REGULATION_PARAMETERS_BYTES = 8_192
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class RegulationError(ValueError):
    """Base error for regulation contracts and evaluation."""


class RegulationInputError(RegulationError):
    """Raised for an invalid or inconsistent target snapshot."""


class RegulationPolicyError(RegulationError):
    """Raised for an invalid regulation policy or rule."""


class RegulationCompatibilityError(RegulationError):
    """Raised when a regulation schema is unsupported."""


class RegulationCapacityError(RegulationError):
    """Raised when bounded regulation input/output limits are exceeded."""


class RegulationOperation(str, Enum):
    BOUND = "bound"
    DECAY_TO_BASELINE = "decay_to_baseline"
    ABSTAIN = "abstain"
    REQUEST_REASSESSMENT = "request_reassessment"
    HOLD = "hold"


class RegulationComparator(str, Enum):
    ALWAYS = "always"
    UNKNOWN = "unknown"
    LESS_THAN = "less_than"
    GREATER_THAN = "greater_than"
    OUTSIDE_RANGE = "outside_range"


def _id(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise RegulationError(f"{field} must be a safe identifier")
    return value


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise RegulationError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RegulationError(f"{field} must be numeric")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise RegulationError(f"{field} must be finite")
    return numeric


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(x) for x in value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return float(value)
    raise RegulationError("parameters must be finite JSON-compatible values")


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_plain(x) for x in value]
    return value


def _refs(value: object, field: str, *, maximum: int = MAX_REGULATION_PROVENANCE) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)):
        raise RegulationError(f"{field} must be a tuple/list")
    refs = tuple(_id(x, field) for x in value)
    if len(refs) > maximum or len(refs) != len(set(refs)):
        raise RegulationCapacityError(f"{field} is duplicated or exceeds its bound")
    return tuple(sorted(refs))


@dataclass(frozen=True, slots=True)
class RegulationDimensionSnapshot:
    dimension: str
    value: float | None
    evidence_status: EvidenceStatus
    provenance: tuple[str, ...]
    schema_version: int = REGULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "dimension", _id(self.dimension, "dimension"))
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise RegulationInputError("evidence_status is invalid")
        refs = _refs(self.provenance, "provenance")
        object.__setattr__(self, "provenance", refs)
        if self.evidence_status is EvidenceStatus.UNKNOWN:
            if self.value is not None or refs:
                raise RegulationInputError("UNKNOWN dimensions require value=None and empty provenance")
        else:
            if self.value is None:
                raise RegulationInputError("known dimensions require a numeric value")
            object.__setattr__(self, "value", _number(self.value, "value"))
            if not refs:
                raise RegulationInputError("known dimensions require provenance")
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported regulation dimension schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension, "value": self.value,
            "evidence_status": self.evidence_status.value,
            "provenance": list(self.provenance), "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationDimensionSnapshot":
        fields = {"dimension", "value", "evidence_status", "provenance", "schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationInputError("RegulationDimensionSnapshot fields are invalid")
        return cls(
            payload["dimension"], payload["value"], EvidenceStatus(payload["evidence_status"]),
            tuple(payload["provenance"]), payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class RegulationTargetSnapshot:
    target_module: str
    target_state_ref: str
    revision: int
    observed_at: datetime
    dimensions: tuple[RegulationDimensionSnapshot, ...]
    source_refs: tuple[str, ...] = ()
    schema_version: int = REGULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_module", _id(self.target_module, "target_module"))
        object.__setattr__(self, "target_state_ref", _id(self.target_state_ref, "target_state_ref"))
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise RegulationInputError("revision must be a positive integer")
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        dimensions = tuple(self.dimensions)
        if len(dimensions) > 256 or any(not isinstance(x, RegulationDimensionSnapshot) for x in dimensions):
            raise RegulationCapacityError("target dimensions are invalid or exceed the bound")
        names = [x.dimension for x in dimensions]
        if len(names) != len(set(names)):
            raise RegulationInputError("target dimension names must be unique")
        object.__setattr__(self, "dimensions", tuple(sorted(dimensions, key=lambda x: x.dimension)))
        object.__setattr__(self, "source_refs", _refs(self.source_refs, "source_refs"))
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported regulation target schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_module": self.target_module, "target_state_ref": self.target_state_ref,
            "revision": self.revision, "observed_at": self.observed_at.isoformat(),
            "dimensions": [x.to_dict() for x in self.dimensions],
            "source_refs": list(self.source_refs), "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationTargetSnapshot":
        fields = {"target_module", "target_state_ref", "revision", "observed_at", "dimensions", "source_refs", "schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationInputError("RegulationTargetSnapshot fields are invalid")
        return cls(
            payload["target_module"], payload["target_state_ref"], payload["revision"],
            datetime.fromisoformat(payload["observed_at"]),
            tuple(RegulationDimensionSnapshot.from_dict(x) for x in payload["dimensions"]),
            tuple(payload["source_refs"]), payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class RegulationRule:
    rule_id: str
    target_module: str
    dimension: str
    comparator: RegulationComparator
    operation: RegulationOperation
    threshold: float | None = None
    upper_threshold: float | None = None
    parameters: Mapping[str, Any] | None = None
    reason_code: str = "policy.matched"
    allowed_evidence_statuses: tuple[EvidenceStatus, ...] = (
        EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED,
    )
    enabled: bool = True
    schema_version: int = REGULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("rule_id", "target_module", "dimension", "reason_code"):
            object.__setattr__(self, name, _id(getattr(self, name), name))
        if not isinstance(self.comparator, RegulationComparator) or not isinstance(self.operation, RegulationOperation):
            raise RegulationPolicyError("rule comparator/operation is invalid")
        if not isinstance(self.enabled, bool):
            raise RegulationPolicyError("enabled must be boolean")
        statuses = tuple(self.allowed_evidence_statuses)
        if not statuses or any(not isinstance(x, EvidenceStatus) for x in statuses):
            raise RegulationPolicyError("allowed evidence statuses must be EvidenceStatus values")
        if len(statuses) != len(set(statuses)):
            raise RegulationPolicyError("allowed evidence statuses must be unique")
        if EvidenceStatus.UNKNOWN in statuses and self.operation not in (RegulationOperation.ABSTAIN, RegulationOperation.HOLD):
            raise RegulationPolicyError("UNKNOWN evidence may only be allowed for ABSTAIN/HOLD rules")
        object.__setattr__(self, "allowed_evidence_statuses", statuses)
        threshold = None if self.threshold is None else _number(self.threshold, "threshold")
        upper = None if self.upper_threshold is None else _number(self.upper_threshold, "upper_threshold")
        if self.comparator in (RegulationComparator.LESS_THAN, RegulationComparator.GREATER_THAN):
            if threshold is None or upper is not None:
                raise RegulationPolicyError("scalar comparator requires threshold only")
        elif self.comparator is RegulationComparator.OUTSIDE_RANGE:
            if threshold is None or upper is None or threshold >= upper:
                raise RegulationPolicyError("OUTSIDE_RANGE requires ordered threshold bounds")
        elif threshold is not None or upper is not None:
            raise RegulationPolicyError("ALWAYS/UNKNOWN comparators do not take thresholds")
        if self.comparator is RegulationComparator.UNKNOWN and self.operation is not RegulationOperation.ABSTAIN:
            raise RegulationPolicyError("UNKNOWN comparator may only emit ABSTAIN")
        object.__setattr__(self, "threshold", threshold)
        object.__setattr__(self, "upper_threshold", upper)
        params = _freeze(self.parameters or {})
        if not isinstance(params, Mapping):
            raise RegulationPolicyError("rule parameters must be a mapping")
        keys = set(params)
        if self.operation is RegulationOperation.BOUND:
            if keys != {"minimum", "maximum"}:
                raise RegulationPolicyError("BOUND requires exactly minimum and maximum")
            minimum = _number(params["minimum"], "minimum")
            maximum = _number(params["maximum"], "maximum")
            if minimum >= maximum:
                raise RegulationPolicyError("BOUND minimum must be less than maximum")
            params = MappingProxyType({"minimum": minimum, "maximum": maximum})
        elif self.operation is RegulationOperation.DECAY_TO_BASELINE:
            if keys != {"config_ref", "config_version"}:
                raise RegulationPolicyError("DECAY_TO_BASELINE requires a versioned config reference")
            params = MappingProxyType({
                "config_ref": _id(params["config_ref"], "config_ref"),
                "config_version": _id(params["config_version"], "config_version"),
            })
        elif self.operation in (RegulationOperation.ABSTAIN, RegulationOperation.HOLD, RegulationOperation.REQUEST_REASSESSMENT):
            if keys:
                raise RegulationPolicyError(f"{self.operation.value} rule must not carry parameters")
        if self.operation is RegulationOperation.ABSTAIN and self.comparator is RegulationComparator.UNKNOWN:
            pass
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported regulation rule schema")
        object.__setattr__(self, "parameters", params)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id, "target_module": self.target_module,
            "dimension": self.dimension, "comparator": self.comparator.value,
            "operation": self.operation.value, "threshold": self.threshold,
            "upper_threshold": self.upper_threshold, "parameters": _plain(self.parameters),
            "reason_code": self.reason_code,
            "allowed_evidence_statuses": [x.value for x in self.allowed_evidence_statuses],
            "enabled": self.enabled, "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationRule":
        fields = {"rule_id","target_module","dimension","comparator","operation","threshold","upper_threshold","parameters","reason_code","allowed_evidence_statuses","enabled","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationPolicyError("RegulationRule fields are invalid")
        return cls(
            payload["rule_id"], payload["target_module"], payload["dimension"],
            RegulationComparator(payload["comparator"]), RegulationOperation(payload["operation"]),
            payload["threshold"], payload["upper_threshold"], payload["parameters"],
            payload["reason_code"], tuple(EvidenceStatus(x) for x in payload["allowed_evidence_statuses"]),
            payload["enabled"], payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class RegulationPolicy:
    policy_id: str
    version: str
    rules: tuple[RegulationRule, ...]
    proposal_ttl_seconds: float = 60.0
    max_target_age_seconds: float = 3_600.0
    max_proposals: int = 64
    schema_version: int = REGULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _id(self.policy_id, "policy_id"))
        object.__setattr__(self, "version", _id(self.version, "version"))
        rules = tuple(self.rules)
        if len(rules) > MAX_REGULATION_RULES or any(not isinstance(x, RegulationRule) for x in rules):
            raise RegulationCapacityError("policy rules are invalid or exceed the bound")
        ids = [x.rule_id for x in rules]
        if len(ids) != len(set(ids)):
            raise RegulationPolicyError("rule IDs must be unique")
        object.__setattr__(self, "rules", tuple(sorted(rules, key=lambda x: x.rule_id)))
        ttl = _number(self.proposal_ttl_seconds, "proposal_ttl_seconds")
        age = _number(self.max_target_age_seconds, "max_target_age_seconds")
        if not 1.0 <= ttl <= 86_400.0 or not 1.0 <= age <= 31_536_000.0:
            raise RegulationPolicyError("policy TTL or maximum target age is outside bounds")
        object.__setattr__(self, "proposal_ttl_seconds", ttl)
        object.__setattr__(self, "max_target_age_seconds", age)
        if isinstance(self.max_proposals, bool) or not isinstance(self.max_proposals, int) or not 1 <= self.max_proposals <= MAX_REGULATION_PROPOSALS:
            raise RegulationCapacityError("max_proposals is outside supported bounds")
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported regulation policy schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id, "version": self.version,
            "rules": [x.to_dict() for x in self.rules],
            "proposal_ttl_seconds": self.proposal_ttl_seconds,
            "max_target_age_seconds": self.max_target_age_seconds,
            "max_proposals": self.max_proposals, "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationPolicy":
        fields = {"policy_id","version","rules","proposal_ttl_seconds","max_target_age_seconds","max_proposals","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationPolicyError("RegulationPolicy fields are invalid")
        return cls(
            payload["policy_id"], payload["version"],
            tuple(RegulationRule.from_dict(x) for x in payload["rules"]),
            payload["proposal_ttl_seconds"], payload["max_target_age_seconds"],
            payload["max_proposals"], payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class RegulationProposal:
    proposal_id: str
    policy_id: str
    policy_version: str
    rule_id: str
    target_module: str
    target_state_ref: str
    expected_revision: int
    operation: RegulationOperation
    parameters: Mapping[str, Any]
    reason_code: str
    evidence_status: EvidenceStatus
    provenance: tuple[str, ...]
    created_at: datetime
    expires_at: datetime
    schema_version: int = REGULATION_SCHEMA_VERSION
    algorithm_version: str = REGULATION_ALGORITHM_VERSION

    def __post_init__(self) -> None:
        for name in ("proposal_id","policy_id","policy_version","rule_id","target_module","target_state_ref","reason_code","algorithm_version"):
            object.__setattr__(self, name, _id(getattr(self, name), name))
        if isinstance(self.expected_revision, bool) or not isinstance(self.expected_revision, int) or self.expected_revision < 1:
            raise RegulationError("expected_revision must be a positive integer")
        if not isinstance(self.operation, RegulationOperation) or not isinstance(self.evidence_status, EvidenceStatus):
            raise RegulationError("proposal operation/evidence status is invalid")
        created = _utc(self.created_at, "created_at")
        expires = _utc(self.expires_at, "expires_at")
        if expires <= created:
            raise RegulationError("expires_at must be later than created_at")
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "expires_at", expires)
        refs = _refs(self.provenance, "provenance")
        if self.evidence_status is EvidenceStatus.UNKNOWN and refs:
            raise RegulationError("UNKNOWN evidence proposals cannot claim provenance")
        object.__setattr__(self, "provenance", refs)
        params = _freeze(self.parameters)
        if not isinstance(params, Mapping):
            raise RegulationError("proposal parameters must be a mapping")
        keys = set(params)
        if self.operation is RegulationOperation.BOUND:
            if keys != {"dimension", "minimum", "maximum"}:
                raise RegulationError("BOUND proposal parameters are invalid")
            _id(params["dimension"], "dimension")
            minimum = _number(params["minimum"], "minimum")
            maximum = _number(params["maximum"], "maximum")
            if minimum >= maximum:
                raise RegulationError("BOUND proposal interval is invalid")
            params = MappingProxyType({"dimension": params["dimension"], "minimum": minimum, "maximum": maximum})
        elif self.operation is RegulationOperation.DECAY_TO_BASELINE:
            if keys != {"dimension", "config_ref", "config_version"}:
                raise RegulationError("DECAY_TO_BASELINE proposal parameters are invalid")
            params = MappingProxyType({
                "dimension": _id(params["dimension"], "dimension"),
                "config_ref": _id(params["config_ref"], "config_ref"),
                "config_version": _id(params["config_version"], "config_version"),
            })
        elif self.operation in (RegulationOperation.ABSTAIN, RegulationOperation.HOLD):
            if keys:
                raise RegulationError(f"{self.operation.value} proposal parameters must be empty")
        elif self.operation is RegulationOperation.REQUEST_REASSESSMENT:
            if keys != {"event_refs", "remaining_budget"}:
                raise RegulationError("REQUEST_REASSESSMENT proposal parameters are invalid")
            event_refs = _refs(params["event_refs"], "event_refs")
            budget = params["remaining_budget"]
            if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
                raise RegulationError("remaining_budget must be a non-negative integer")
            params = MappingProxyType({"event_refs": event_refs, "remaining_budget": budget})
        if self.evidence_status is EvidenceStatus.UNKNOWN and self.operation not in (RegulationOperation.ABSTAIN, RegulationOperation.HOLD):
            raise RegulationError("UNKNOWN evidence may only produce ABSTAIN or HOLD")
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported proposal schema")
        object.__setattr__(self, "parameters", params)
        expected_id = _proposal_identity(
            self.policy_id, self.policy_version, self.rule_id, self.target_module,
            self.target_state_ref, self.expected_revision, self.operation, _plain(params),
            self.reason_code, self.evidence_status, refs, created, expires,
            self.schema_version, self.algorithm_version,
        )
        if self.proposal_id != expected_id:
            raise RegulationError("proposal_id does not match proposal content")

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id, "policy_id": self.policy_id,
            "policy_version": self.policy_version, "rule_id": self.rule_id,
            "target_module": self.target_module, "target_state_ref": self.target_state_ref,
            "expected_revision": self.expected_revision, "operation": self.operation.value,
            "parameters": _plain(self.parameters), "reason_code": self.reason_code,
            "evidence_status": self.evidence_status.value, "provenance": list(self.provenance),
            "created_at": self.created_at.isoformat(), "expires_at": self.expires_at.isoformat(),
            "schema_version": self.schema_version, "algorithm_version": self.algorithm_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationProposal":
        fields = {"proposal_id","policy_id","policy_version","rule_id","target_module","target_state_ref","expected_revision","operation","parameters","reason_code","evidence_status","provenance","created_at","expires_at","schema_version","algorithm_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationError("RegulationProposal fields are invalid")
        return cls(
            payload["proposal_id"], payload["policy_id"], payload["policy_version"],
            payload["rule_id"], payload["target_module"], payload["target_state_ref"],
            payload["expected_revision"], RegulationOperation(payload["operation"]),
            payload["parameters"], payload["reason_code"], EvidenceStatus(payload["evidence_status"]),
            tuple(payload["provenance"]), datetime.fromisoformat(payload["created_at"]),
            datetime.fromisoformat(payload["expires_at"]), payload["schema_version"],
            payload["algorithm_version"],
        )


@dataclass(frozen=True, slots=True)
class RegulationDiagnostic:
    rule_id: str
    target_module: str
    target_state_ref: str | None
    code: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "rule_id", _id(self.rule_id, "rule_id"))
        object.__setattr__(self, "target_module", _id(self.target_module, "target_module"))
        if self.target_state_ref is not None:
            object.__setattr__(self, "target_state_ref", _id(self.target_state_ref, "target_state_ref"))
        object.__setattr__(self, "code", _id(self.code, "code"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id, "target_module": self.target_module,
            "target_state_ref": self.target_state_ref, "code": self.code,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationDiagnostic":
        fields = {"rule_id", "target_module", "target_state_ref", "code"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationError("RegulationDiagnostic fields are invalid")
        return cls(payload["rule_id"], payload["target_module"], payload["target_state_ref"], payload["code"])


@dataclass(frozen=True, slots=True)
class RegulationRunResult:
    policy_id: str
    policy_version: str
    evaluated_at: datetime
    proposals: tuple[RegulationProposal, ...]
    diagnostics: tuple[RegulationDiagnostic, ...]
    schema_version: int = REGULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _id(self.policy_id, "policy_id"))
        object.__setattr__(self, "policy_version", _id(self.policy_version, "policy_version"))
        object.__setattr__(self, "evaluated_at", _utc(self.evaluated_at, "evaluated_at"))
        proposals = tuple(self.proposals)
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(x, RegulationProposal) for x in proposals):
            raise TypeError("proposals must contain RegulationProposal objects")
        if any(not isinstance(x, RegulationDiagnostic) for x in diagnostics):
            raise TypeError("diagnostics must contain RegulationDiagnostic objects")
        ids = [x.proposal_id for x in proposals]
        if len(ids) != len(set(ids)) or len(proposals) > MAX_REGULATION_PROPOSALS:
            raise RegulationCapacityError("proposal IDs are duplicated or too many")
        object.__setattr__(self, "proposals", tuple(sorted(proposals, key=lambda x: x.proposal_id)))
        object.__setattr__(self, "diagnostics", tuple(sorted(diagnostics, key=lambda x: (x.rule_id, x.target_state_ref or "", x.code))))
        if isinstance(self.schema_version, bool) or self.schema_version != REGULATION_SCHEMA_VERSION:
            raise RegulationCompatibilityError("unsupported regulation result schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id, "policy_version": self.policy_version,
            "evaluated_at": self.evaluated_at.isoformat(),
            "proposals": [x.to_dict() for x in self.proposals],
            "diagnostics": [x.to_dict() for x in self.diagnostics],
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RegulationRunResult":
        fields = {"policy_id", "policy_version", "evaluated_at", "proposals", "diagnostics", "schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise RegulationError("RegulationRunResult fields are invalid")
        if not isinstance(payload["proposals"], (tuple, list)) or not isinstance(payload["diagnostics"], (tuple, list)):
            raise RegulationError("result proposals/diagnostics must be arrays")
        return cls(
            payload["policy_id"], payload["policy_version"],
            datetime.fromisoformat(payload["evaluated_at"]),
            tuple(RegulationProposal.from_dict(x) for x in payload["proposals"]),
            tuple(RegulationDiagnostic.from_dict(x) for x in payload["diagnostics"]),
            payload["schema_version"],
        )


def _proposal_identity(
    policy_id, policy_version, rule_id, module, state_ref, revision,
    operation, parameters, reason, evidence, provenance, created, expires,
    schema_version=REGULATION_SCHEMA_VERSION,
    algorithm_version=REGULATION_ALGORITHM_VERSION,
) -> str:
    body = {
        "policy_id": policy_id, "policy_version": policy_version, "rule_id": rule_id,
        "target_module": module, "target_state_ref": state_ref,
        "expected_revision": revision, "operation": operation.value,
        "parameters": parameters, "reason_code": reason,
        "evidence_status": evidence.value, "provenance": list(provenance),
        "created_at": created.isoformat(), "expires_at": expires.isoformat(),
        "schema_version": schema_version, "algorithm_version": algorithm_version,
    }
    digest = sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:32]
    return f"regulation-proposal:{digest}"


class RegulationEngine:
    """Pure proposal generator. The Host alone validates and applies proposals."""

    def evaluate(
        self,
        targets: tuple[RegulationTargetSnapshot, ...] | list[RegulationTargetSnapshot],
        policy: RegulationPolicy,
        *,
        evaluated_at: datetime,
        new_evidence_refs: tuple[str, ...] | list[str] = (),
        previously_processed_event_refs: tuple[str, ...] | list[str] = (),
        reassessment_budget: int = 0,
    ) -> RegulationRunResult:
        if not isinstance(policy, RegulationPolicy):
            raise TypeError("policy must be RegulationPolicy")
        if not isinstance(targets, (tuple, list)):
            raise RegulationInputError("targets must be a tuple/list")
        if len(targets) > MAX_REGULATION_TARGETS or any(not isinstance(x, RegulationTargetSnapshot) for x in targets):
            raise RegulationCapacityError("targets are invalid or exceed the bound")
        identities = [(x.target_module, x.target_state_ref) for x in targets]
        if len(identities) != len(set(identities)):
            raise RegulationInputError("target snapshots must be unique by module and state reference")
        now = _utc(evaluated_at, "evaluated_at")
        new_refs = _refs(new_evidence_refs, "new_evidence_refs")
        old_refs = set(_refs(previously_processed_event_refs, "previously_processed_event_refs"))
        fresh_refs = tuple(x for x in new_refs if x not in old_refs)
        if isinstance(reassessment_budget, bool) or not isinstance(reassessment_budget, int) or not 0 <= reassessment_budget <= 1_024:
            raise RegulationInputError("reassessment_budget must be an integer within [0, 1024]")
        remaining_budget = reassessment_budget
        reassessment_emitted = False
        proposals: list[RegulationProposal] = []
        diagnostics: list[RegulationDiagnostic] = []
        ordered_targets = tuple(sorted(targets, key=lambda x: (x.target_module, x.target_state_ref)))
        for target in ordered_targets:
            if target.observed_at > now:
                raise RegulationInputError("target snapshot is future-dated")
            if now - target.observed_at > timedelta(seconds=policy.max_target_age_seconds):
                diagnostics.append(RegulationDiagnostic("policy.stale_target", target.target_module, target.target_state_ref, "target_stale"))
                continue
            dimension_map = {x.dimension: x for x in target.dimensions}
            for rule in policy.rules:
                if not rule.enabled or rule.target_module != target.target_module:
                    continue
                dimension = dimension_map.get(rule.dimension)
                if dimension is None:
                    diagnostics.append(RegulationDiagnostic(rule.rule_id, target.target_module, target.target_state_ref, "dimension_missing"))
                    continue
                operation = rule.operation
                reason = rule.reason_code
                status = dimension.evidence_status
                provenance = (
                    () if status is EvidenceStatus.UNKNOWN
                    else tuple(sorted(set(target.source_refs) | set(dimension.provenance)))
                )
                if status not in rule.allowed_evidence_statuses:
                    operation = RegulationOperation.ABSTAIN
                    params: Mapping[str, Any] = MappingProxyType({})
                    reason = "evidence.not_permitted"
                elif rule.comparator is RegulationComparator.UNKNOWN:
                    if status is not EvidenceStatus.UNKNOWN:
                        continue
                    params = MappingProxyType({})
                elif status is EvidenceStatus.UNKNOWN or dimension.value is None:
                    operation = (
                        RegulationOperation.HOLD
                        if operation is RegulationOperation.HOLD
                        else RegulationOperation.ABSTAIN
                    )
                    params = MappingProxyType({})
                    reason = "evidence.unknown"
                elif not _matches(rule, dimension.value):
                    continue
                elif operation is RegulationOperation.REQUEST_REASSESSMENT:
                    if reassessment_emitted:
                        diagnostics.append(RegulationDiagnostic(rule.rule_id, target.target_module, target.target_state_ref, "reassessment.already_requested"))
                        continue
                    if not fresh_refs:
                        diagnostics.append(RegulationDiagnostic(rule.rule_id, target.target_module, target.target_state_ref, "reassessment.no_new_evidence"))
                        continue
                    if remaining_budget <= 0:
                        diagnostics.append(RegulationDiagnostic(rule.rule_id, target.target_module, target.target_state_ref, "reassessment.budget_exhausted"))
                        continue
                    remaining_budget -= 1
                    reassessment_emitted = True
                    params = MappingProxyType({"event_refs": fresh_refs, "remaining_budget": remaining_budget})
                    provenance = tuple(sorted(set(provenance) | set(fresh_refs)))
                else:
                    params = _proposal_parameters(rule)
                if status is EvidenceStatus.UNKNOWN and operation not in (RegulationOperation.ABSTAIN, RegulationOperation.HOLD):
                    operation = RegulationOperation.ABSTAIN
                    params = MappingProxyType({})
                    reason = "evidence.unknown"
                expires = now + timedelta(seconds=policy.proposal_ttl_seconds)
                proposal_id = _proposal_identity(
                    policy.policy_id, policy.version, rule.rule_id, target.target_module,
                    target.target_state_ref, target.revision, operation, _plain(params),
                    reason, status, provenance, now, expires,
                )
                proposals.append(RegulationProposal(
                    proposal_id, policy.policy_id, policy.version, rule.rule_id,
                    target.target_module, target.target_state_ref, target.revision,
                    operation, params, reason, status, provenance, now, expires,
                ))
                if len(proposals) > min(policy.max_proposals, MAX_REGULATION_PROPOSALS):
                    raise RegulationCapacityError("policy proposal maximum exceeded")
        return RegulationRunResult(policy.policy_id, policy.version, now, tuple(proposals), tuple(diagnostics))


def _matches(rule: RegulationRule, value: float) -> bool:
    if rule.comparator is RegulationComparator.ALWAYS:
        return True
    if rule.comparator is RegulationComparator.LESS_THAN:
        return value < rule.threshold
    if rule.comparator is RegulationComparator.GREATER_THAN:
        return value > rule.threshold
    if rule.comparator is RegulationComparator.OUTSIDE_RANGE:
        return value < rule.threshold or value > rule.upper_threshold
    return False


def _proposal_parameters(rule: RegulationRule) -> Mapping[str, Any]:
    if rule.operation is RegulationOperation.BOUND:
        return MappingProxyType({
            "dimension": rule.dimension,
            "minimum": rule.parameters["minimum"],
            "maximum": rule.parameters["maximum"],
        })
    if rule.operation is RegulationOperation.DECAY_TO_BASELINE:
        return MappingProxyType({
            "dimension": rule.dimension,
            "config_ref": rule.parameters["config_ref"],
            "config_version": rule.parameters["config_version"],
        })
    return MappingProxyType({})
