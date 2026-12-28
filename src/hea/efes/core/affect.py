"""Two-axis core-affect state contracts for functional EFES.

The values are software representations on declared numeric scales. They are
not measurements of human experience and do not imply subjective feeling.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import math
import re
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from .contracts import AppraisalProfile, EvidenceStatus


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
CORE_AFFECT_ALGORITHM_VERSION = "efes-core-affect-v1"


class CoreAffectError(ValueError):
    """Raised when a core-affect state violates its contract."""


class AffectAxisKind(str, Enum):
    VALENCE = "valence"
    AROUSAL = "arousal"


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise CoreAffectError(f"{name} must be a safe identifier")
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise CoreAffectError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class AffectAxisValue:
    """One continuous affect axis with explicit epistemic status and provenance."""

    axis: AffectAxisKind
    value: float | None
    status: EvidenceStatus
    confidence: float | None
    provenance: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AffectAxisKind):
            raise CoreAffectError("axis must be an AffectAxisKind")
        if not isinstance(self.status, EvidenceStatus):
            raise CoreAffectError("status must be an EvidenceStatus")

        if self.confidence is not None:
            if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
                raise CoreAffectError("confidence must be a finite number in [0, 1]")
            try:
                confidence = float(self.confidence)
            except (OverflowError, ValueError) as exc:
                raise CoreAffectError("confidence must be a finite number in [0, 1]") from exc
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise CoreAffectError("confidence must be a finite number in [0, 1]")
            object.__setattr__(self, "confidence", confidence)

        if not isinstance(self.provenance, (tuple, list)):
            raise CoreAffectError("provenance must be a sequence")
        refs = tuple(_safe_id(item, "provenance") for item in self.provenance)
        if len(refs) != len(set(refs)):
            raise CoreAffectError("provenance references must be unique")
        object.__setattr__(self, "provenance", refs)

        if self.status is EvidenceStatus.UNKNOWN:
            if self.value is not None or self.confidence is not None or refs:
                raise CoreAffectError(
                    "UNKNOWN axis values require value=None, confidence=None and empty provenance"
                )
            return

        if self.value is None or isinstance(self.value, bool) or not isinstance(self.value, (int, float)):
            raise CoreAffectError("known axis values require a finite numeric value")
        try:
            numeric = float(self.value)
        except (OverflowError, ValueError) as exc:
            raise CoreAffectError("axis value is outside the numeric range") from exc
        if not math.isfinite(numeric):
            raise CoreAffectError("axis value must be finite")
        minimum, maximum = (-1.0, 1.0) if self.axis is AffectAxisKind.VALENCE else (0.0, 1.0)
        if not minimum <= numeric <= maximum:
            raise CoreAffectError(f"{self.axis.value} must be within [{minimum}, {maximum}]")
        if not refs:
            raise CoreAffectError("known axis values require provenance")
        object.__setattr__(self, "value", numeric)

    def to_dict(self) -> dict[str, Any]:
        return {
            "axis": self.axis.value,
            "value": self.value,
            "status": self.status.value,
            "confidence": self.confidence,
            "provenance": list(self.provenance),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AffectAxisValue":
        fields = {"axis", "value", "status", "confidence", "provenance"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise CoreAffectError("AffectAxisValue has missing or unexpected fields")
        if not isinstance(payload["provenance"], (tuple, list)):
            raise CoreAffectError("provenance must be a JSON array")
        try:
            return cls(
                axis=AffectAxisKind(payload["axis"]),
                value=payload["value"],
                status=EvidenceStatus(payload["status"]),
                confidence=payload["confidence"],
                provenance=tuple(payload["provenance"]),
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, CoreAffectError):
                raise
            raise CoreAffectError("invalid serialized affect axis") from exc


@dataclass(frozen=True, slots=True)
class CoreAffectState:
    """A valence/arousal snapshot without the legacy dominance dimension."""

    state_id: str
    source_event_id: str
    observed_at: datetime
    valence: AffectAxisValue
    arousal: AffectAxisValue
    algorithm_version: str = CORE_AFFECT_ALGORITHM_VERSION
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "state_id", _safe_id(self.state_id, "state_id"))
        object.__setattr__(
            self, "source_event_id", _safe_id(self.source_event_id, "source_event_id")
        )
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        if not isinstance(self.valence, AffectAxisValue) or self.valence.axis is not AffectAxisKind.VALENCE:
            raise CoreAffectError("valence must be a VALENCE AffectAxisValue")
        if not isinstance(self.arousal, AffectAxisValue) or self.arousal.axis is not AffectAxisKind.AROUSAL:
            raise CoreAffectError("arousal must be an AROUSAL AffectAxisValue")
        if not isinstance(self.algorithm_version, str) or not _SAFE_ID.fullmatch(self.algorithm_version):
            raise CoreAffectError("algorithm_version must be a safe identifier")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version < 1:
            raise CoreAffectError("schema_version must be a positive integer")

    @property
    def complete(self) -> bool:
        return (
            self.valence.status is not EvidenceStatus.UNKNOWN
            and self.arousal.status is not EvidenceStatus.UNKNOWN
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "state_id": self.state_id,
            "source_event_id": self.source_event_id,
            "observed_at": self.observed_at.isoformat(),
            "valence": self.valence.to_dict(),
            "arousal": self.arousal.to_dict(),
            "algorithm_version": self.algorithm_version,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "CoreAffectState":
        fields = {
            "state_id", "source_event_id", "observed_at", "valence", "arousal",
            "algorithm_version", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise CoreAffectError("CoreAffectState has missing or unexpected fields")
        try:
            return cls(
                state_id=payload["state_id"],
                source_event_id=payload["source_event_id"],
                observed_at=datetime.fromisoformat(payload["observed_at"]),
                valence=AffectAxisValue.from_dict(payload["valence"]),
                arousal=AffectAxisValue.from_dict(payload["arousal"]),
                algorithm_version=payload["algorithm_version"],
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, CoreAffectError):
                raise
            raise CoreAffectError("invalid serialized CoreAffectState") from exc


def unknown_core_affect(
    *,
    state_id: str,
    source_event_id: str,
    observed_at: datetime,
) -> CoreAffectState:
    """Create an explicitly unknown two-axis state; no neutral values are fabricated."""
    unknown_valence = AffectAxisValue(
        AffectAxisKind.VALENCE, None, EvidenceStatus.UNKNOWN, None, ()
    )
    unknown_arousal = AffectAxisValue(
        AffectAxisKind.AROUSAL, None, EvidenceStatus.UNKNOWN, None, ()
    )
    return CoreAffectState(
        state_id=state_id,
        source_event_id=source_event_id,
        observed_at=observed_at,
        valence=unknown_valence,
        arousal=unknown_arousal,
    )


@dataclass(frozen=True, slots=True)
class AffectProjectionAxisSpec:
    """Explicit weighted projection from named numeric appraisal dimensions."""

    axis: AffectAxisKind
    bias: float
    weights: Mapping[str, float]

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AffectAxisKind):
            raise CoreAffectError("axis must be an AffectAxisKind")
        if isinstance(self.bias, bool) or not isinstance(self.bias, (int, float)):
            raise CoreAffectError("projection bias must be a finite number")
        try:
            bias = float(self.bias)
        except (OverflowError, ValueError) as exc:
            raise CoreAffectError("projection bias is outside numeric range") from exc
        if not math.isfinite(bias):
            raise CoreAffectError("projection bias must be finite")
        if not isinstance(self.weights, Mapping) or not self.weights:
            raise CoreAffectError("projection weights must be a non-empty mapping")
        copied: dict[str, float] = {}
        for name, weight in self.weights.items():
            if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name):
                raise CoreAffectError("projection weight keys must be dimension names")
            if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                raise CoreAffectError("projection weights must be finite numbers")
            try:
                number = float(weight)
            except (OverflowError, ValueError) as exc:
                raise CoreAffectError("projection weight is outside numeric range") from exc
            if not math.isfinite(number):
                raise CoreAffectError("projection weights must be finite")
            copied[name] = number
        object.__setattr__(self, "bias", bias)
        object.__setattr__(self, "weights", MappingProxyType(copied))

    def to_dict(self) -> dict[str, Any]:
        return {
            "axis": self.axis.value,
            "bias": self.bias,
            "weights": dict(self.weights),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AffectProjectionAxisSpec":
        fields = {"axis", "bias", "weights"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise CoreAffectError("AffectProjectionAxisSpec has missing or unexpected fields")
        if not isinstance(payload["weights"], Mapping):
            raise CoreAffectError("projection weights must be an object")
        try:
            return cls(
                axis=AffectAxisKind(payload["axis"]),
                bias=payload["bias"],
                weights=payload["weights"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, CoreAffectError):
                raise
            raise CoreAffectError("invalid serialized axis projection spec") from exc


@dataclass(frozen=True, slots=True)
class CoreAffectProjectionConfig:
    """Versioned projection hypothesis; coefficients require external justification."""

    projection_id: str
    version: str
    valence: AffectProjectionAxisSpec
    arousal: AffectProjectionAxisSpec
    algorithm_version: str = "efes-core-affect-projector-v1"

    def __post_init__(self) -> None:
        for name in ("projection_id", "version", "algorithm_version"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        if not isinstance(self.valence, AffectProjectionAxisSpec):
            raise CoreAffectError("valence must be an AffectProjectionAxisSpec")
        if not isinstance(self.arousal, AffectProjectionAxisSpec):
            raise CoreAffectError("arousal must be an AffectProjectionAxisSpec")
        if self.valence.axis is not AffectAxisKind.VALENCE:
            raise CoreAffectError("valence projection spec must target VALENCE")
        if self.arousal.axis is not AffectAxisKind.AROUSAL:
            raise CoreAffectError("arousal projection spec must target AROUSAL")

    def to_dict(self) -> dict[str, Any]:
        return {
            "projection_id": self.projection_id,
            "version": self.version,
            "valence": self.valence.to_dict(),
            "arousal": self.arousal.to_dict(),
            "algorithm_version": self.algorithm_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "CoreAffectProjectionConfig":
        fields = {"projection_id", "version", "valence", "arousal", "algorithm_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise CoreAffectError("CoreAffectProjectionConfig has missing or unexpected fields")
        try:
            return cls(
                projection_id=payload["projection_id"],
                version=payload["version"],
                valence=AffectProjectionAxisSpec.from_dict(payload["valence"]),
                arousal=AffectProjectionAxisSpec.from_dict(payload["arousal"]),
                algorithm_version=payload["algorithm_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, CoreAffectError):
                raise
            raise CoreAffectError("invalid serialized projection config") from exc


@dataclass(frozen=True, slots=True)
class CoreAffectProjectionDiagnostic:
    """Safe report for a projection axis that could not be computed."""

    axis: AffectAxisKind
    code: str
    dimension_name: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AffectAxisKind):
            raise CoreAffectError("diagnostic axis must be an AffectAxisKind")
        if not isinstance(self.code, str) or not _SAFE_ID.fullmatch(self.code):
            raise CoreAffectError("diagnostic code must be a safe identifier")
        if self.dimension_name is not None:
            object.__setattr__(
                self, "dimension_name", _safe_id(self.dimension_name, "dimension_name")
            )


@dataclass(frozen=True, slots=True)
class CoreAffectProjectionResult:
    """Projected state plus non-sensitive diagnostics."""

    state: CoreAffectState
    diagnostics: tuple[CoreAffectProjectionDiagnostic, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.state, CoreAffectState):
            raise TypeError("state must be a CoreAffectState")
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(item, CoreAffectProjectionDiagnostic) for item in diagnostics):
            raise TypeError("diagnostics must contain CoreAffectProjectionDiagnostic objects")
        object.__setattr__(self, "diagnostics", diagnostics)


class CoreAffectProjector:
    """Project explicit appraisal dimensions onto valence and arousal.

    Every coefficient is supplied by a versioned config. Numeric inputs are
    normalized from their declared NumericScale to [-1, 1], weighted, summed
    with a bias, and clamped to the target axis range. If any configured input
    is missing, UNKNOWN or non-numeric, that output axis remains UNKNOWN.
    """

    def __init__(self, config: CoreAffectProjectionConfig) -> None:
        if not isinstance(config, CoreAffectProjectionConfig):
            raise TypeError("config must be a CoreAffectProjectionConfig")
        self._config = config

    @property
    def config(self) -> CoreAffectProjectionConfig:
        return self._config

    def project(
        self,
        profile: AppraisalProfile,
        *,
        observed_at: datetime,
        state_id: str | None = None,
    ) -> CoreAffectProjectionResult:
        if not isinstance(profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        timestamp = _utc(observed_at, "observed_at")
        if timestamp < profile.created_at:
            raise CoreAffectError("projection timestamp cannot predate the appraisal profile")
        diagnostics: list[CoreAffectProjectionDiagnostic] = []
        valence = self._project_axis(
            profile, self._config.valence, diagnostics
        )
        arousal = self._project_axis(
            profile, self._config.arousal, diagnostics
        )
        state = CoreAffectState(
            state_id=state_id or f"core-affect:{uuid4()}",
            source_event_id=profile.event_id,
            observed_at=timestamp,
            valence=valence,
            arousal=arousal,
            algorithm_version=self._config.algorithm_version,
        )
        return CoreAffectProjectionResult(state, tuple(diagnostics))

    @staticmethod
    def _project_axis(
        profile: AppraisalProfile,
        spec: AffectProjectionAxisSpec,
        diagnostics: list[CoreAffectProjectionDiagnostic],
    ) -> AffectAxisValue:
        normalized_inputs: list[tuple[float, float]] = []
        source_statuses: list[EvidenceStatus] = []
        provenance: list[str] = [profile.profile_id]
        for dimension_name, weight in spec.weights.items():
            dimension = profile.dimensions.get(dimension_name)
            if dimension is None:
                diagnostics.append(
                    CoreAffectProjectionDiagnostic(
                        spec.axis, "dimension_missing", dimension_name
                    )
                )
                return AffectAxisValue(
                    spec.axis, None, EvidenceStatus.UNKNOWN, None, ()
                )
            if dimension.status is EvidenceStatus.UNKNOWN:
                diagnostics.append(
                    CoreAffectProjectionDiagnostic(
                        spec.axis, "dimension_unknown", dimension_name
                    )
                )
                return AffectAxisValue(
                    spec.axis, None, EvidenceStatus.UNKNOWN, None, ()
                )
            if (
                isinstance(dimension.value, bool)
                or not isinstance(dimension.value, (int, float))
                or dimension.scale is None
            ):
                diagnostics.append(
                    CoreAffectProjectionDiagnostic(
                        spec.axis, "dimension_not_numeric", dimension_name
                    )
                )
                return AffectAxisValue(
                    spec.axis, None, EvidenceStatus.UNKNOWN, None, ()
                )
            numeric = float(dimension.value)
            minimum = dimension.scale.minimum
            maximum = dimension.scale.maximum
            normalized = 2.0 * ((numeric - minimum) / (maximum - minimum)) - 1.0
            normalized_inputs.append((weight, normalized))
            source_statuses.append(dimension.status)
            provenance.extend(dimension.provenance)

        score = spec.bias + sum(weight * value for weight, value in normalized_inputs)
        if not math.isfinite(score):
            diagnostics.append(
                CoreAffectProjectionDiagnostic(spec.axis, "projection_non_finite")
            )
            return AffectAxisValue(spec.axis, None, EvidenceStatus.UNKNOWN, None, ())

        if spec.axis is AffectAxisKind.VALENCE:
            projected = min(1.0, max(-1.0, score))
        else:
            projected = min(1.0, max(0.0, score))
        unique_provenance = tuple(dict.fromkeys(provenance))
        output_status = (
            EvidenceStatus.INFERRED
            if EvidenceStatus.INFERRED in source_statuses
            else EvidenceStatus.DERIVED
        )
        return AffectAxisValue(
            axis=spec.axis,
            value=projected,
            status=output_status,
            confidence=None,
            provenance=unique_provenance,
        )
