"""Explicit, bounded context modulators for EFES appraisal profiles.

These trusted implementations consume structured, versioned signals only.
They never read free-form text, infer missing values, write state or execute
actions. Coefficients are engineering parameters, not calibrated psychology.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re
from typing import Any
from uuid import uuid4

from .contracts import (
    AppraisalDimension, AppraisalProfile, EvidenceStatus, ModulatorSpec,
    NumericScale, apply_modulator,
)

_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DIMENSION = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_EVIDENCE_RANK = {
    EvidenceStatus.OBSERVED: 0,
    EvidenceStatus.DERIVED: 1,
    EvidenceStatus.INFERRED: 2,
    EvidenceStatus.UNKNOWN: 3,
}
MAX_MODULATORS = 16
MAX_ADJUSTMENTS = 32
MAX_SIGNAL_PROVENANCE = 32


class ModulatorPipelineError(ValueError):
    """Invalid modulator configuration, signal or pipeline execution."""


class ModulatorRangeError(ModulatorPipelineError):
    """A proposed appraisal adjustment exceeds its declared numeric scale."""


def _id(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SAFE.fullmatch(value):
        raise ModulatorPipelineError(f"{field} must be a safe identifier")
    return value


def _finite(value: object, field: str, *, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModulatorPipelineError(f"{field} must be a finite number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ModulatorPipelineError(f"{field} is outside the numeric range") from exc
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ModulatorPipelineError(f"{field} must be within [{minimum}, {maximum}]")
    return number


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ModulatorPipelineError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class ModulatorSignal:
    """One explicit numeric context signal with epistemic status and provenance."""
    signal_id: str
    value: float | None
    status: EvidenceStatus
    scale: NumericScale | None
    provenance: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "signal_id", _id(self.signal_id, "signal_id"))
        if not isinstance(self.status, EvidenceStatus):
            raise ModulatorPipelineError("status must be an EvidenceStatus")
        if not isinstance(self.provenance, (tuple, list)):
            raise ModulatorPipelineError("provenance must be a sequence")
        refs = tuple(_id(item, "provenance") for item in self.provenance)
        if len(refs) > MAX_SIGNAL_PROVENANCE or len(refs) != len(set(refs)):
            raise ModulatorPipelineError("signal provenance must be unique and bounded")
        object.__setattr__(self, "provenance", refs)
        if self.status is EvidenceStatus.UNKNOWN:
            if self.value is not None or self.scale is not None or refs:
                raise ModulatorPipelineError("UNKNOWN signals require null value/scale and empty provenance")
            return
        if not isinstance(self.scale, NumericScale):
            raise ModulatorPipelineError("known numeric signals require a NumericScale")
        number = _finite(self.value, "signal.value", minimum=self.scale.minimum, maximum=self.scale.maximum)
        if not refs:
            raise ModulatorPipelineError("known signals require provenance")
        object.__setattr__(self, "value", number)

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_id": self.signal_id,
            "value": self.value,
            "status": self.status.value,
            "scale": self.scale.to_dict() if self.scale is not None else None,
            "provenance": list(self.provenance),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ModulatorSignal":
        fields = {"signal_id", "value", "status", "scale", "provenance"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ModulatorPipelineError("ModulatorSignal has missing or unexpected fields")
        try:
            status = EvidenceStatus(payload["status"])
            scale = NumericScale.from_dict(payload["scale"]) if payload["scale"] is not None else None
            if not isinstance(payload["provenance"], (tuple, list)):
                raise ModulatorPipelineError("signal provenance must be an array")
            return cls(
                signal_id=payload["signal_id"], value=payload["value"],
                status=status, scale=scale, provenance=tuple(payload["provenance"]),
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ModulatorPipelineError):
                raise
            raise ModulatorPipelineError("invalid serialized ModulatorSignal") from exc


@dataclass(frozen=True, slots=True)
class ContextAdjustment:
    """Add a configured delta derived from one normalized signal to one dimension."""
    target_dimension: str
    signal_key: str
    gain: float

    def __post_init__(self) -> None:
        if not isinstance(self.target_dimension, str) or not _DIMENSION.fullmatch(self.target_dimension):
            raise ModulatorPipelineError("target_dimension must be a dimension identifier")
        object.__setattr__(self, "signal_key", _id(self.signal_key, "signal_key"))
        object.__setattr__(self, "gain", _finite(self.gain, "gain", minimum=-100.0, maximum=100.0))


class NumericContextModulator:
    """Apply declared additive adjustments from structured numeric context.

    Signal values are normalized to [-1, 1] using their own NumericScale.
    The configured gain is expressed in target-dimension units. Out-of-range
    results are rejected rather than silently clamped. UNKNOWN inputs abstain.
    """

    def __init__(self, spec: ModulatorSpec, adjustments: tuple[ContextAdjustment, ...] | list[ContextAdjustment]) -> None:
        if not isinstance(spec, ModulatorSpec):
            raise TypeError("spec must be a ModulatorSpec")
        if not isinstance(adjustments, (tuple, list)) or not adjustments:
            raise ModulatorPipelineError("adjustments must be a non-empty sequence")
        values = tuple(adjustments)
        if len(values) > MAX_ADJUSTMENTS or any(not isinstance(item, ContextAdjustment) for item in values):
            raise ModulatorPipelineError("adjustments must contain at most 32 ContextAdjustment objects")
        targets = [item.target_dimension for item in values]
        if len(targets) != len(set(targets)):
            raise ModulatorPipelineError("each target dimension may be adjusted only once per modulator")
        if set(targets) != set(spec.target_dimensions):
            raise ModulatorPipelineError("adjustment targets must exactly match ModulatorSpec.target_dimensions")
        signal_keys = {item.signal_key for item in values}
        if not signal_keys.issubset(set(spec.input_keys)):
            raise ModulatorPipelineError("all signal keys must be declared in ModulatorSpec.input_keys")
        if "evaluated_at" not in spec.input_keys:
            raise ModulatorPipelineError("ModulatorSpec.input_keys must declare evaluated_at")
        self._spec = spec
        self._adjustments = values

    @property
    def spec(self) -> ModulatorSpec:
        return self._spec

    @property
    def adjustments(self) -> tuple[ContextAdjustment, ...]:
        return self._adjustments

    def apply(self, profile: AppraisalProfile, context: Mapping[str, Any]) -> AppraisalProfile:
        if not isinstance(profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        if not isinstance(context, Mapping):
            raise ModulatorPipelineError("context must be a mapping")
        try:
            evaluated_at = datetime.fromisoformat(context["evaluated_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ModulatorPipelineError("context.evaluated_at must be an ISO-8601 timestamp") from exc
        timestamp = _utc(evaluated_at, "evaluated_at")
        if timestamp < profile.created_at:
            raise ModulatorPipelineError("modulator timestamp cannot predate its input profile")

        dimensions = dict(profile.dimensions)
        for adjustment in self._adjustments:
            if adjustment.target_dimension not in dimensions:
                raise ModulatorPipelineError("modulator target dimension is absent from the appraisal profile")
            signal = ModulatorSignal.from_dict(context.get(adjustment.signal_key))
            source = dimensions[adjustment.target_dimension]
            if source.status is EvidenceStatus.UNKNOWN or signal.status is EvidenceStatus.UNKNOWN:
                continue
            if source.scale is None or not isinstance(source.value, (int, float)):
                raise ModulatorPipelineError("numeric context modulation requires a known numeric target dimension")
            assert signal.scale is not None and signal.value is not None
            normalized = 2.0 * (
                (signal.value - signal.scale.minimum) /
                (signal.scale.maximum - signal.scale.minimum)
            ) - 1.0
            candidate = float(source.value) + adjustment.gain * normalized
            if not source.scale.minimum <= candidate <= source.scale.maximum:
                raise ModulatorRangeError(
                    f"adjustment for {adjustment.target_dimension} exceeds its declared NumericScale"
                )
            status = max((source.status, signal.status), key=_EVIDENCE_RANK.__getitem__)
            provenance = tuple(dict.fromkeys((
                *source.provenance, *signal.provenance,
                f"modulator:{self._spec.modulator_id}",
                f"signal:{signal.signal_id}",
            )))
            if len(provenance) > 64:
                raise ModulatorPipelineError("combined appraisal provenance exceeds 64 references")
            dimensions[adjustment.target_dimension] = AppraisalDimension(
                name=source.name, value=candidate, status=status,
                confidence=None, provenance=provenance, scale=source.scale,
            )

        return AppraisalProfile(
            event_id=profile.event_id,
            evaluator_id=profile.evaluator_id,
            algorithm_version=profile.algorithm_version,
            dimensions=dimensions,
            profile_id=f"modulated:{uuid4()}",
            created_at=timestamp,
            parent_profile_id=profile.profile_id,
            schema_version=profile.schema_version,
        )


@dataclass(frozen=True, slots=True)
class ModulatorTrace:
    modulator_id: str
    input_profile_id: str
    output_profile_id: str
    changed_dimensions: tuple[str, ...]
    skipped_unknown_dimensions: tuple[str, ...]
    algorithm_version: str
    stage_index: int = 1
    skipped_reasons: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        for name in ("modulator_id", "input_profile_id", "output_profile_id", "algorithm_version"):
            object.__setattr__(self, name, _id(getattr(self, name), name))
        changed = tuple(self.changed_dimensions)
        skipped = tuple(self.skipped_unknown_dimensions)
        if any(not isinstance(item, str) or not _DIMENSION.fullmatch(item) for item in changed + skipped):
            raise ModulatorPipelineError("trace dimension names are invalid")
        if len(changed) != len(set(changed)) or len(skipped) != len(set(skipped)):
            raise ModulatorPipelineError("trace dimension names must be unique")
        if set(changed) & set(skipped):
            raise ModulatorPipelineError("a dimension cannot be both changed and skipped")
        if isinstance(self.stage_index, bool) or not isinstance(self.stage_index, int) or self.stage_index < 1:
            raise ModulatorPipelineError("stage_index must be a positive integer")
        reasons = tuple(tuple(item) for item in self.skipped_reasons)
        if reasons:
            if any(
                len(item) != 2
                or not isinstance(item[0], str)
                or not _DIMENSION.fullmatch(item[0])
                or not isinstance(item[1], str)
                or item[1] not in {
                    "target_unknown", "context_unknown", "target_and_context_unknown"
                }
                for item in reasons
            ):
                raise ModulatorPipelineError("skipped_reasons contain an unknown reason code")
            if len({item[0] for item in reasons}) != len(reasons) or {item[0] for item in reasons} != set(skipped):
                raise ModulatorPipelineError("skipped_reasons must describe every skipped dimension exactly once")
        elif skipped:
            # Compatibility for callers constructing traces without reason metadata.
            reasons = tuple((name, "target_and_context_unknown") for name in skipped)
        object.__setattr__(self, "changed_dimensions", changed)
        object.__setattr__(self, "skipped_unknown_dimensions", skipped)
        object.__setattr__(self, "skipped_reasons", reasons)

    @property
    def outcome(self) -> str:
        if self.changed_dimensions and self.skipped_unknown_dimensions:
            return "partially_applied"
        if self.changed_dimensions:
            return "applied"
        if self.skipped_unknown_dimensions:
            return "abstained"
        return "no_change"


@dataclass(frozen=True, slots=True)
class ModulationPipelineResult:
    profile: AppraisalProfile
    traces: tuple[ModulatorTrace, ...]
    pipeline_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        traces = tuple(self.traces)
        if any(not isinstance(item, ModulatorTrace) for item in traces):
            raise TypeError("traces must contain ModulatorTrace objects")
        previous_output = None
        for expected_index, trace in enumerate(traces, start=1):
            if trace.stage_index != expected_index:
                raise ModulatorPipelineError("trace stages must use contiguous one-based indexes")
            if previous_output is not None and trace.input_profile_id != previous_output:
                raise ModulatorPipelineError("trace profile chain is discontinuous")
            previous_output = trace.output_profile_id
        if traces and traces[-1].output_profile_id != self.profile.profile_id:
            raise ModulatorPipelineError("final trace output does not match pipeline result profile")
        fingerprint = self.pipeline_fingerprint
        if fingerprint and (
            not isinstance(fingerprint, str)
            or len(fingerprint) != 64
            or any(char not in "0123456789abcdef" for char in fingerprint)
        ):
            raise ModulatorPipelineError("pipeline_fingerprint must be a lowercase SHA-256 hex digest")
        object.__setattr__(self, "traces", traces)


class ModulatorPipeline:
    """Run an explicitly ordered set of trusted modulators, with per-stage trace."""

    def __init__(self, modulators: tuple[object, ...] | list[object]) -> None:
        if not isinstance(modulators, (tuple, list)) or len(modulators) > MAX_MODULATORS:
            raise ModulatorPipelineError(f"modulators must contain at most {MAX_MODULATORS} entries")
        items = tuple(modulators)
        ids = []
        for item in items:
            spec = getattr(item, "spec", None)
            if not isinstance(spec, ModulatorSpec) or not callable(getattr(item, "apply", None)):
                raise ModulatorPipelineError("every pipeline item must implement the Modulator protocol")
            ids.append(spec.modulator_id)
        if len(ids) != len(set(ids)):
            raise ModulatorPipelineError("modulator IDs must be unique")
        manifest = []
        for item in items:
            spec = item.spec
            entry = {
                "modulator_id": spec.modulator_id,
                "version": spec.version,
                "algorithm_version": spec.algorithm_version,
                "input_keys": list(spec.input_keys),
                "target_dimensions": list(spec.target_dimensions),
                "implementation": f"{type(item).__module__}.{type(item).__qualname__}",
            }
            adjustments = getattr(item, "adjustments", None)
            if adjustments is not None:
                entry["adjustments"] = [
                    {
                        "target_dimension": adjustment.target_dimension,
                        "signal_key": adjustment.signal_key,
                        "gain": adjustment.gain,
                    }
                    for adjustment in adjustments
                ]
            manifest.append(entry)
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self._fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self._modulators = items

    @property
    def fingerprint(self) -> str:
        """Stable digest of the ordered module configuration, not the input data."""
        return self._fingerprint

    def run(self, profile: AppraisalProfile, contexts: Mapping[str, Mapping[str, Any]]) -> ModulationPipelineResult:
        if not isinstance(profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        if not isinstance(contexts, Mapping) or set(contexts) != {
            item.spec.modulator_id for item in self._modulators
        }:
            raise ModulatorPipelineError("contexts must provide exactly one mapping per configured modulator")
        current = profile
        traces: list[ModulatorTrace] = []
        for stage_index, modulator in enumerate(self._modulators, start=1):
            spec = modulator.spec
            context = contexts[spec.modulator_id]
            updated = apply_modulator(modulator, current, context)
            changed = tuple(sorted(
                key for key in current.dimensions
                if current.dimensions[key] != updated.dimensions[key]
            ))
            reason_map: dict[str, str] = {}
            for adjustment in getattr(modulator, "adjustments", ()):
                target_unknown = current.dimensions[adjustment.target_dimension].status is EvidenceStatus.UNKNOWN
                signal_unknown = ModulatorSignal.from_dict(context[adjustment.signal_key]).status is EvidenceStatus.UNKNOWN
                if target_unknown or signal_unknown:
                    reason_map[adjustment.target_dimension] = (
                        "target_and_context_unknown" if target_unknown and signal_unknown
                        else "target_unknown" if target_unknown
                        else "context_unknown"
                    )
            skipped = tuple(sorted(reason_map))
            traces.append(ModulatorTrace(
                modulator_id=spec.modulator_id,
                input_profile_id=current.profile_id,
                output_profile_id=updated.profile_id,
                changed_dimensions=changed,
                skipped_unknown_dimensions=skipped,
                algorithm_version=spec.algorithm_version,
                stage_index=stage_index,
                skipped_reasons=tuple((name, reason_map[name]) for name in skipped),
            ))
            current = updated
        return ModulationPipelineResult(current, tuple(traces), self._fingerprint)
