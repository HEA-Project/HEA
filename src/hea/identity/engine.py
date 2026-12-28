"""Evidence-linked, versioned technical self-profile for HEA.

Identity claims describe system capabilities, constraints, configuration and
observed operating patterns. They are records derived from evidence, not a
personality, relationship model or claim of subjective selfhood.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
from typing import Iterable
from uuid import UUID, uuid4

from hea.memory import EncryptedMemoryStore, MemoryKind, MemoryRecord


IDENTITY_SCHEMA_VERSION = 1
_IDENTITY_SOURCE = "hea.identity.claim.v1"
_SAFE_ATTRIBUTE = re.compile(r"^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*$")


class IdentityError(RuntimeError):
    """Base class for identity-profile failures."""


class IdentityValidationError(IdentityError, ValueError):
    """Raised when an identity candidate or stored claim is malformed."""


class IdentityEvidenceError(IdentityError):
    """Raised when a claim lacks adequate verified evidence."""


class IdentityConflictError(IdentityError):
    """Raised when a claim would conflict with an existing profile entry."""


class ClaimType(str, Enum):
    CAPABILITY = "capability"
    LIMITATION = "limitation"
    CONFIGURATION = "configuration"
    OPERATIONAL_PATTERN = "operational_pattern"


class EvidenceRelation(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"


class ClaimStatus(str, Enum):
    ACTIVE = "active"
    RETIRED = "retired"
    INVALIDATED = "invalidated"


@dataclass(frozen=True, slots=True)
class EvidenceReference:
    record_id: str
    version: int
    relation: EvidenceRelation = EvidenceRelation.SUPPORTS

    def __post_init__(self) -> None:
        try:
            UUID(self.record_id)
        except (TypeError, ValueError, AttributeError) as exc:
            raise IdentityValidationError("record_id must be a valid UUID") from exc
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise IdentityValidationError("evidence version must be a positive integer")
        if not isinstance(self.relation, EvidenceRelation):
            raise IdentityValidationError("relation must be SUPPORTS or CONTRADICTS")

    def to_dict(self) -> dict[str, object]:
        return {"record_id": self.record_id, "version": self.version, "relation": self.relation.value}

    @classmethod
    def from_dict(cls, value: object) -> "EvidenceReference":
        if not isinstance(value, dict) or set(value) != {"record_id", "version", "relation"}:
            raise IdentityValidationError("Evidence reference has an invalid field set")
        try:
            return cls(
                record_id=value["record_id"],
                version=value["version"],
                relation=EvidenceRelation(value["relation"]),
            )
        except (ValueError, TypeError) as exc:
            if isinstance(exc, IdentityValidationError):
                raise
            raise IdentityValidationError("Evidence reference contains invalid values") from exc


@dataclass(frozen=True, slots=True)
class IdentityProposal:
    claim_type: ClaimType
    attribute: str
    value: str
    evidence: tuple[EvidenceReference, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.claim_type, ClaimType):
            raise IdentityValidationError("claim_type must be a ClaimType")
        if not isinstance(self.attribute, str) or not _SAFE_ATTRIBUTE.fullmatch(self.attribute):
            raise IdentityValidationError("attribute must be a safe dotted identifier")
        if not isinstance(self.value, str) or not self.value.strip() or len(self.value) > 512:
            raise IdentityValidationError("value must be a non-empty string up to 512 characters")
        object.__setattr__(self, "value", self.value.strip())
        if not isinstance(self.evidence, tuple) or not 1 <= len(self.evidence) <= 32:
            raise IdentityValidationError("evidence must be a tuple containing 1 to 32 references")
        if any(not isinstance(item, EvidenceReference) for item in self.evidence):
            raise IdentityValidationError("evidence must contain EvidenceReference objects")
        keys = [item.record_id for item in self.evidence]
        if len(keys) != len(set(keys)):
            raise IdentityValidationError("a memory record may be referenced only once per claim")


@dataclass(frozen=True, slots=True)
class IdentityPolicy:
    min_support_records: int = 2
    min_observation_days: int = 2
    min_confidence: float = 0.75
    max_claims: int = 256

    def __post_init__(self) -> None:
        for name, low, high in (
            ("min_support_records", 2, 32),
            ("min_observation_days", 1, 32),
            ("max_claims", 1, 1_000),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise IdentityValidationError(f"{name} must be an integer from {low} to {high}")
        value = self.min_confidence
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise IdentityValidationError("min_confidence must be between 0 and 1")
        object.__setattr__(self, "min_confidence", float(value))


@dataclass(frozen=True, slots=True)
class IdentityAssessment:
    accepted: bool
    confidence: float
    supporting_records: int
    contradicting_records: int
    observation_days: int
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IdentityClaim:
    claim_id: str
    claim_type: ClaimType
    attribute: str
    value: str
    evidence: tuple[EvidenceReference, ...]
    confidence: float
    status: ClaimStatus
    created_at: str
    updated_at: str
    revision: int = 1

    def __post_init__(self) -> None:
        try:
            UUID(self.claim_id)
        except (TypeError, ValueError, AttributeError) as exc:
            raise IdentityValidationError("claim_id must be a valid UUID") from exc
        if not isinstance(self.claim_type, ClaimType) or not isinstance(self.status, ClaimStatus):
            raise IdentityValidationError("claim_type or status is invalid")
        if not isinstance(self.attribute, str) or not _SAFE_ATTRIBUTE.fullmatch(self.attribute):
            raise IdentityValidationError("attribute must be a safe dotted identifier")
        if not isinstance(self.value, str) or not self.value.strip() or len(self.value) > 512:
            raise IdentityValidationError("value must be a non-empty string up to 512 characters")
        object.__setattr__(self, "value", self.value.strip())
        if not isinstance(self.evidence, tuple) or not 1 <= len(self.evidence) <= 32 or any(not isinstance(item, EvidenceReference) for item in self.evidence):
            raise IdentityValidationError("claim must contain 1 to 32 evidence references")
        evidence_ids = [item.record_id for item in self.evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise IdentityValidationError("claim evidence must use distinct memory record IDs")
        if not any(item.relation is EvidenceRelation.SUPPORTS for item in self.evidence):
            raise IdentityValidationError("claim must include at least one supporting evidence reference")
        confidence = self.confidence
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
            raise IdentityValidationError("confidence must be between 0 and 1")
        object.__setattr__(self, "confidence", float(confidence))
        for name in ("created_at", "updated_at"):
            try:
                parsed = datetime.fromisoformat(getattr(self, name))
            except (TypeError, ValueError) as exc:
                raise IdentityValidationError(f"{name} must be an ISO-8601 timestamp") from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise IdentityValidationError(f"{name} must include a timezone")
        if datetime.fromisoformat(self.updated_at) < datetime.fromisoformat(self.created_at):
            raise IdentityValidationError("updated_at cannot precede created_at")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise IdentityValidationError("revision must be a positive integer")

    def to_payload(self) -> dict[str, object]:
        return {
            "schema_version": IDENTITY_SCHEMA_VERSION,
            "claim_id": self.claim_id,
            "claim_type": self.claim_type.value,
            "attribute": self.attribute,
            "value": self.value,
            "evidence": [item.to_dict() for item in self.evidence],
            "confidence": self.confidence,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "revision": self.revision,
        }

    @classmethod
    def from_payload(cls, value: object) -> "IdentityClaim":
        expected = {
            "schema_version", "claim_id", "claim_type", "attribute", "value", "evidence",
            "confidence", "status", "created_at", "updated_at", "revision",
        }
        if (not isinstance(value, dict) or set(value) != expected
                or type(value.get("schema_version")) is not int
                or value.get("schema_version") != IDENTITY_SCHEMA_VERSION):
            raise IdentityValidationError("Identity claim payload has an unsupported schema")
        if not isinstance(value["evidence"], list):
            raise IdentityValidationError("Identity evidence payload must be a list")
        try:
            return cls(
                claim_id=value["claim_id"],
                claim_type=ClaimType(value["claim_type"]),
                attribute=value["attribute"],
                value=value["value"],
                evidence=tuple(EvidenceReference.from_dict(item) for item in value["evidence"]),
                confidence=value["confidence"],
                status=ClaimStatus(value["status"]),
                created_at=value["created_at"],
                updated_at=value["updated_at"],
                revision=value["revision"],
            )
        except (ValueError, TypeError) as exc:
            if isinstance(exc, IdentityValidationError):
                raise
            raise IdentityValidationError("Identity claim contains invalid values") from exc


class IdentityEngine:
    """Create/maintain a technical self-profile only from verified memory evidence."""

    def __init__(self, memory: EncryptedMemoryStore, *, policy: IdentityPolicy | None = None) -> None:
        if not isinstance(memory, EncryptedMemoryStore):
            raise TypeError("memory must be an EncryptedMemoryStore")
        if policy is not None and not isinstance(policy, IdentityPolicy):
            raise TypeError("policy must be an IdentityPolicy")
        self._memory = memory
        self.policy = policy or IdentityPolicy()
        self._record_ids: dict[str, str] = {}
        self._claims: dict[str, IdentityClaim] = {}
        self.reload()

    @property
    def claims(self) -> tuple[IdentityClaim, ...]:
        return tuple(sorted(self._claims.values(), key=lambda item: (item.attribute, item.claim_id)))

    @property
    def invalidated_claims(self) -> tuple[IdentityClaim, ...]:
        return tuple(claim for claim in self.claims if claim.status is ClaimStatus.INVALIDATED)

    def get(self, claim_id: str) -> IdentityClaim | None:
        return self._claims.get(claim_id)

    def by_attribute(self, attribute: str) -> IdentityClaim | None:
        matches = [claim for claim in self._claims.values() if claim.attribute == attribute and claim.status is ClaimStatus.ACTIVE]
        return matches[0] if matches else None

    def reload(self) -> tuple[IdentityClaim, ...]:
        try:
            records = self._memory.list_records(kind=MemoryKind.AUTOBIOGRAPHICAL, query=_IDENTITY_SOURCE, limit=1000)
            loaded: dict[str, tuple[IdentityClaim, str, int]] = {}
            for record in records:
                if record.source != _IDENTITY_SOURCE or record.sensitivity != "INTERNAL":
                    continue
                payload = json.loads(record.content)
                claim = IdentityClaim.from_payload(payload)
                if claim.status is ClaimStatus.ACTIVE:
                    evidence_valid = True
                    for reference in claim.evidence:
                        evidence_record = self._memory.get(reference.record_id, version=reference.version)
                        if (evidence_record is None or evidence_record.sensitivity == "SECRET"
                                or evidence_record.kind not in {MemoryKind.EPISODIC, MemoryKind.SEMANTIC, MemoryKind.PROCEDURAL}):
                            evidence_valid = False
                            break
                    if evidence_valid:
                        current_assessment = self.assess(IdentityProposal(
                            claim_type=claim.claim_type,
                            attribute=claim.attribute,
                            value=claim.value,
                            evidence=claim.evidence,
                        ))
                        evidence_valid = (
                            current_assessment.accepted
                            and math.isclose(current_assessment.confidence, claim.confidence, rel_tol=0.0, abs_tol=1e-9)
                        )
                    if not evidence_valid:
                        claim = replace(
                            claim,
                            status=ClaimStatus.INVALIDATED,
                            updated_at=datetime.now(timezone.utc).isoformat(),
                            revision=claim.revision + 1,
                        )
                current = loaded.get(claim.claim_id)
                if current is not None and current[1] != record.record_id:
                    raise IdentityValidationError("duplicate encrypted records claim the same identity claim_id")
                if current is None or record.version > current[2]:
                    loaded[claim.claim_id] = (claim, record.record_id, record.version)
            self._claims = {claim_id: values[0] for claim_id, values in loaded.items()}
            self._record_ids = {claim_id: values[1] for claim_id, values in loaded.items()}
            return self.claims
        except Exception as exc:
            raise IdentityError("Could not load the encrypted identity profile") from exc

    def assess(self, proposal: IdentityProposal) -> IdentityAssessment:
        if not isinstance(proposal, IdentityProposal):
            raise TypeError("proposal must be an IdentityProposal")
        supports: list[MemoryRecord] = []
        contradicts: list[MemoryRecord] = []
        try:
            for reference in proposal.evidence:
                record = self._memory.get(reference.record_id, version=reference.version)
                if record is None:
                    raise IdentityEvidenceError(f"Evidence record {reference.record_id} v{reference.version} does not exist")
                if record.sensitivity == "SECRET":
                    raise IdentityEvidenceError("SECRET records cannot support identity claims")
                if record.kind not in {MemoryKind.EPISODIC, MemoryKind.SEMANTIC, MemoryKind.PROCEDURAL}:
                    raise IdentityEvidenceError("Only episodic, semantic or procedural records may support a claim")
                if reference.relation is EvidenceRelation.SUPPORTS:
                    supports.append(record)
                else:
                    contradicts.append(record)
        except IdentityEvidenceError:
            raise
        except Exception as exc:
            raise IdentityEvidenceError("Could not verify identity evidence references") from exc

        distinct_supports = {record.record_id for record in supports}
        observation_days = {datetime.fromisoformat(record.created_at).date() for record in supports}
        support_average = sum(record.confidence for record in supports) / len(supports) if supports else 0.0
        contradiction_average = sum(record.confidence for record in contradicts) / len(contradicts) if contradicts else 0.0
        total = len(supports) + len(contradicts)
        confidence = support_average * (len(supports) / total) if total else 0.0
        reasons: list[str] = []
        if len(distinct_supports) < self.policy.min_support_records:
            reasons.append("insufficient_distinct_support_records")
        if len(observation_days) < self.policy.min_observation_days:
            reasons.append("insufficient_observation_days")
        if confidence < self.policy.min_confidence:
            reasons.append("confidence_below_threshold")
        if contradicts and contradiction_average >= support_average:
            reasons.append("contradictory_evidence_is_at_least_as_strong")
        return IdentityAssessment(
            accepted=not reasons,
            confidence=max(0.0, min(1.0, confidence)),
            supporting_records=len(distinct_supports),
            contradicting_records=len(contradicts),
            observation_days=len(observation_days),
            reasons=tuple(reasons),
        )

    def submit(self, proposal: IdentityProposal) -> tuple[IdentityClaim, IdentityAssessment]:
        assessment = self.assess(proposal)
        if not assessment.accepted:
            raise IdentityEvidenceError("Identity proposal rejected: " + ", ".join(assessment.reasons))
        existing = self.by_attribute(proposal.attribute)
        if existing is not None and existing.claim_type is not proposal.claim_type:
            raise IdentityConflictError("An active claim already exists for this attribute with a different type")
        if existing is not None and existing.value != proposal.value:
            raise IdentityConflictError("Attribute value changes must use revise() with fresh supporting evidence")
        now = datetime.now(timezone.utc).isoformat()
        if existing is None:
            if len(self._claims) >= self.policy.max_claims:
                raise IdentityError("Maximum number of identity claims reached")
            claim = IdentityClaim(
                claim_id=str(uuid4()),
                claim_type=proposal.claim_type,
                attribute=proposal.attribute,
                value=proposal.value,
                evidence=proposal.evidence,
                confidence=assessment.confidence,
                status=ClaimStatus.ACTIVE,
                created_at=now,
                updated_at=now,
                revision=1,
            )
            self._write_claim(claim, record_id=None)
        else:
            merged = _merge_evidence(existing.evidence, proposal.evidence)
            revised_proposal = IdentityProposal(existing.claim_type, existing.attribute, existing.value, merged)
            merged_assessment = self.assess(revised_proposal)
            if not merged_assessment.accepted:
                raise IdentityEvidenceError("Updated evidence rejected: " + ", ".join(merged_assessment.reasons))
            if len(merged) == len(existing.evidence):
                return existing, merged_assessment
            claim = IdentityClaim(
                claim_id=existing.claim_id,
                claim_type=existing.claim_type,
                attribute=existing.attribute,
                value=existing.value,
                evidence=merged,
                confidence=merged_assessment.confidence,
                status=ClaimStatus.ACTIVE,
                created_at=existing.created_at,
                updated_at=now,
                revision=existing.revision + 1,
            )
            self._write_claim(claim, record_id=self._record_ids[existing.claim_id])
            assessment = merged_assessment
        return claim, assessment

    def revise(self, claim_id: str, proposal: IdentityProposal) -> tuple[IdentityClaim, IdentityAssessment]:
        if not isinstance(proposal, IdentityProposal):
            raise TypeError("proposal must be an IdentityProposal")
        existing = self._claims.get(claim_id)
        if existing is None or existing.status is not ClaimStatus.ACTIVE:
            raise IdentityError("Active identity claim was not found")
        if proposal.attribute != existing.attribute or proposal.claim_type is not existing.claim_type:
            raise IdentityConflictError("A revision must preserve claim type and attribute")
        previous_record_ids = {item.record_id for item in existing.evidence}
        if any(item.record_id in previous_record_ids for item in proposal.evidence):
            raise IdentityEvidenceError("Identity revisions require fresh, previously unused evidence records")
        assessment = self.assess(proposal)
        if not assessment.accepted:
            raise IdentityEvidenceError("Identity revision rejected: " + ", ".join(assessment.reasons))
        now = datetime.now(timezone.utc).isoformat()
        claim = IdentityClaim(
            claim_id=existing.claim_id,
            claim_type=existing.claim_type,
            attribute=existing.attribute,
            value=proposal.value,
            evidence=proposal.evidence,
            confidence=assessment.confidence,
            status=ClaimStatus.ACTIVE,
            created_at=existing.created_at,
            updated_at=now,
            revision=existing.revision + 1,
        )
        self._write_claim(claim, record_id=self._record_ids[claim_id])
        return claim, assessment

    def retire(self, claim_id: str) -> IdentityClaim:
        existing = self._claims.get(claim_id)
        if existing is None:
            raise IdentityError("Identity claim was not found")
        if existing.status is ClaimStatus.RETIRED:
            return existing
        now = datetime.now(timezone.utc).isoformat()
        retired = IdentityClaim(
            claim_id=existing.claim_id,
            claim_type=existing.claim_type,
            attribute=existing.attribute,
            value=existing.value,
            evidence=existing.evidence,
            confidence=existing.confidence,
            status=ClaimStatus.RETIRED,
            created_at=existing.created_at,
            updated_at=now,
            revision=existing.revision + 1,
        )
        self._write_claim(retired, record_id=self._record_ids[claim_id])
        return retired

    def _write_claim(self, claim: IdentityClaim, *, record_id: str | None) -> None:
        content = json.dumps(claim.to_payload(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        try:
            if record_id is None:
                record = self._memory.add(
                    MemoryKind.AUTOBIOGRAPHICAL,
                    content,
                    source=_IDENTITY_SOURCE,
                    confidence=claim.confidence,
                    importance=0.2,
                    sensitivity="INTERNAL",
                    tags=("identity", claim.claim_type.value, claim.attribute),
                )
                self._record_ids[claim.claim_id] = record.record_id
            else:
                self._memory.update(
                    record_id,
                    content,
                    source=_IDENTITY_SOURCE,
                    confidence=claim.confidence,
                    importance=0.2,
                    sensitivity="INTERNAL",
                    tags=("identity", claim.claim_type.value, claim.attribute),
                )
            self._claims[claim.claim_id] = claim
        except Exception as exc:
            raise IdentityError("Could not persist the encrypted identity claim") from exc


def _merge_evidence(
    current: Iterable[EvidenceReference],
    additional: Iterable[EvidenceReference],
) -> tuple[EvidenceReference, ...]:
    merged = {item.record_id: item for item in current}
    for item in additional:
        previous = merged.get(item.record_id)
        if previous is not None and previous.version != item.version:
            raise IdentityValidationError("only one version of a memory record may support a claim")
        if previous is not None and previous.relation is not item.relation:
            raise IdentityValidationError("the same evidence record cannot both support and contradict a claim")
        merged[item.record_id] = item
    if len(merged) > 32:
        raise IdentityValidationError("Identity claim evidence is limited to 32 references")
    return tuple(sorted(merged.values(), key=lambda item: item.record_id))
