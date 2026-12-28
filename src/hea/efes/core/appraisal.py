"""Deterministic appraisal orchestration for structured EFES events.

The engine does not read free-form conversation text and does not infer
subjective experience. It invokes explicitly registered evaluators over
validated AffectiveEvent objects and preserves missing/invalid evidence as
UNKNOWN with a diagnostic.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable

from .contracts import (
    SCHEMA_VERSION,
    AffectiveEvent,
    AppraisalDimension,
    AppraisalProfile,
    EFESContractError,
    EvidenceStatus,
    NumericScale,
)


ALGORITHM_VERSION = "efes-appraisal-v1"
_DIMENSION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
MAX_CATEGORICAL_LENGTH = 128


def _plain_json_value(value: Any, *, depth: int = 0) -> Any:
    if depth > 8:
        raise EFESContractError("structured appraisal value exceeds maximum nesting depth")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EFESContractError("structured appraisal numbers must be finite")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise EFESContractError("structured appraisal object keys must be strings")
            result[key] = _plain_json_value(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_plain_json_value(item, depth=depth + 1) for item in value]
    raise EFESContractError("structured appraisal value must contain JSON-compatible data")


class AppraisalEngineError(RuntimeError):
    """Base exception for appraisal engine configuration failures."""


class AppraisalConfigurationError(AppraisalEngineError, ValueError):
    """Raised when the appraisal schema or evaluator registry is invalid."""


class AppraisalValueKind(str, Enum):
    NUMERIC = "numeric"
    CATEGORICAL = "categorical"
    STRUCTURED = "structured"


@dataclass(frozen=True, slots=True)
class AppraisalDimensionDefinition:
    """Versioned definition of a dimension accepted by the appraisal schema."""

    name: str
    kind: AppraisalValueKind
    scale: NumericScale | None = None
    categories: tuple[str, ...] = ()
    required: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _DIMENSION_NAME.fullmatch(self.name):
            raise AppraisalConfigurationError("dimension name must be lowercase snake_case")
        if not isinstance(self.kind, AppraisalValueKind):
            raise AppraisalConfigurationError("kind must be an AppraisalValueKind")
        if not isinstance(self.required, bool):
            raise AppraisalConfigurationError("required must be boolean")
        if not isinstance(self.description, str) or len(self.description) > 512:
            raise AppraisalConfigurationError("description must be text of at most 512 characters")

        categories = tuple(self.categories)
        if any(not isinstance(item, str) or not item or len(item) > MAX_CATEGORICAL_LENGTH for item in categories):
            raise AppraisalConfigurationError("categories must be non-empty strings of at most 128 characters")
        if len(categories) != len(set(categories)):
            raise AppraisalConfigurationError("categories must not contain duplicates")
        if self.kind is AppraisalValueKind.NUMERIC:
            if not isinstance(self.scale, NumericScale):
                raise AppraisalConfigurationError("numeric dimensions require a NumericScale")
            if categories:
                raise AppraisalConfigurationError("numeric dimensions cannot declare categories")
        elif self.kind is AppraisalValueKind.CATEGORICAL:
            if self.scale is not None:
                raise AppraisalConfigurationError("categorical dimensions cannot declare a NumericScale")
            if not categories:
                raise AppraisalConfigurationError("categorical dimensions require an allowlist")
        else:
            if self.scale is not None or categories:
                raise AppraisalConfigurationError("structured dimensions cannot declare a scale or categories")
        object.__setattr__(self, "categories", categories)

    def validate_value(self, value: Any) -> Any:
        """Validate the value shape and range without interpreting its meaning."""
        if self.kind is AppraisalValueKind.NUMERIC:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise EFESContractError(f"{self.name} must be numeric")
            try:
                number = float(value)
            except (OverflowError, ValueError) as exc:
                raise EFESContractError(f"{self.name} is outside numeric range") from exc
            if not math.isfinite(number):
                raise EFESContractError(f"{self.name} must be finite")
            assert self.scale is not None
            if not self.scale.minimum <= number <= self.scale.maximum:
                raise EFESContractError(
                    f"{self.name} must be within [{self.scale.minimum}, {self.scale.maximum}]"
                )
            return number

        if self.kind is AppraisalValueKind.CATEGORICAL:
            if not isinstance(value, str) or len(value) > MAX_CATEGORICAL_LENGTH:
                raise EFESContractError(f"{self.name} must be a categorical string")
            if value not in self.categories:
                raise EFESContractError(f"{self.name} contains an unsupported category")
            return value

        if not isinstance(value, Mapping):
            raise EFESContractError(f"{self.name} must be a structured JSON object")
        plain = _plain_json_value(value)
        try:
            encoded = json.dumps(
                plain, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as exc:
            raise EFESContractError(f"{self.name} is not a valid JSON object") from exc
        if len(encoded) > 4_096:
            raise EFESContractError(f"{self.name} exceeds 4096 bytes")
        return plain


@dataclass(frozen=True, slots=True)
class AppraisalSchema:
    """Immutable, named collection of dimensions evaluated by one engine."""

    schema_id: str
    version: int
    definitions: tuple[AppraisalDimensionDefinition, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.schema_id, str) or not _SAFE_ID.fullmatch(self.schema_id):
            raise AppraisalConfigurationError("schema_id must be a safe identifier")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise AppraisalConfigurationError("schema version must be a positive integer")
        definitions = tuple(self.definitions)
        if not definitions or any(not isinstance(item, AppraisalDimensionDefinition) for item in definitions):
            raise AppraisalConfigurationError("schema requires dimension definitions")
        names = [item.name for item in definitions]
        if len(names) != len(set(names)):
            raise AppraisalConfigurationError("dimension names must be unique")
        object.__setattr__(self, "definitions", definitions)

    @property
    def by_name(self) -> Mapping[str, AppraisalDimensionDefinition]:
        return MappingProxyType({item.name: item for item in self.definitions})


@dataclass(frozen=True, slots=True)
class AppraisalObservation:
    """A source's value for one dimension; provenance is added by the engine."""

    value: Any
    status: EvidenceStatus = EvidenceStatus.DERIVED
    confidence: float | None = None
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.status, EvidenceStatus):
            raise EFESContractError("observation status must be an EvidenceStatus")
        if not isinstance(self.evidence_refs, (tuple, list)):
            raise EFESContractError("evidence_refs must be a tuple or list")
        refs = tuple(self.evidence_refs)
        if any(not isinstance(item, str) or not _SAFE_ID.fullmatch(item) for item in refs):
            raise EFESContractError("evidence references must be safe identifiers")
        if len(refs) != len(set(refs)):
            raise EFESContractError("evidence_refs must not contain duplicates")
        object.__setattr__(self, "evidence_refs", refs)

        if self.confidence is not None:
            if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
                raise EFESContractError("confidence must be a finite number within [0, 1]")
            confidence = float(self.confidence)
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise EFESContractError("confidence must be a finite number within [0, 1]")
            object.__setattr__(self, "confidence", confidence)

        if self.status is EvidenceStatus.UNKNOWN:
            if self.value is not None or self.confidence is not None:
                raise EFESContractError("UNKNOWN observation requires value=None and confidence=None")
        elif self.value is None:
            raise EFESContractError("known observation requires a value")


@dataclass(frozen=True, slots=True)
class DimensionEvaluatorSpec:
    """Identity and allowed event types for one dimension evaluator."""

    dimension_name: str
    evaluator_id: str
    version: str
    supported_event_types: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.dimension_name, str) or not _DIMENSION_NAME.fullmatch(self.dimension_name):
            raise AppraisalConfigurationError("dimension_name must be lowercase snake_case")
        for name in ("evaluator_id", "version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
                raise AppraisalConfigurationError(f"{name} must be a safe identifier")
        types = tuple(self.supported_event_types)
        if not types or any(not isinstance(item, str) or not _SAFE_ID.fullmatch(item) for item in types):
            raise AppraisalConfigurationError("supported_event_types must contain safe event types")
        if len(types) != len(set(types)):
            raise AppraisalConfigurationError("supported_event_types must not contain duplicates")
        object.__setattr__(self, "supported_event_types", types)


@runtime_checkable
class AppraisalEvaluator(Protocol):
    """Reviewed plugin that returns one observation for one dimension."""

    @property
    def spec(self) -> DimensionEvaluatorSpec:
        ...

    def evaluate(self, event: AffectiveEvent) -> AppraisalObservation | None:
        ...


class PayloadFieldEvaluator:
    """Reads one explicitly structured field; never parses free-form text."""

    def __init__(
        self,
        spec: DimensionEvaluatorSpec,
        *,
        field_name: str | None = None,
        status: EvidenceStatus = EvidenceStatus.DERIVED,
        confidence: float | None = None,
    ) -> None:
        if not isinstance(spec, DimensionEvaluatorSpec):
            raise TypeError("spec must be a DimensionEvaluatorSpec")
        chosen_field = field_name or spec.dimension_name
        if not isinstance(chosen_field, str) or not _DIMENSION_NAME.fullmatch(chosen_field):
            raise AppraisalConfigurationError("field_name must be lowercase snake_case")
        if not isinstance(status, EvidenceStatus) or status is EvidenceStatus.UNKNOWN:
            raise AppraisalConfigurationError("payload field status must be OBSERVED, DERIVED or INFERRED")
        if confidence is not None:
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
                raise AppraisalConfigurationError("confidence must be within [0, 1]")
            confidence = float(confidence)
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise AppraisalConfigurationError("confidence must be within [0, 1]")
        self._spec = spec
        self._field_name = chosen_field
        self._status = status
        self._confidence = confidence

    @property
    def spec(self) -> DimensionEvaluatorSpec:
        return self._spec

    def evaluate(self, event: AffectiveEvent) -> AppraisalObservation | None:
        appraisal = event.payload.get("appraisal")
        if not isinstance(appraisal, Mapping):
            return None
        if self._field_name not in appraisal:
            return None
        value = appraisal[self._field_name]
        return AppraisalObservation(
            value=value,
            status=self._status,
            confidence=self._confidence,
            evidence_refs=event.provenance.evidence_refs,
        )


@dataclass(frozen=True, slots=True)
class AppraisalDiagnostic:
    """Sanitized issue report; never stores raw payload or exception messages."""

    code: str
    dimension_name: str
    evaluator_id: str | None = None
    detail_type: str | None = None

    def __post_init__(self) -> None:
        for name in ("code", "dimension_name"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
                raise EFESContractError(f"{name} must be a safe identifier")
        if self.evaluator_id is not None and not _SAFE_ID.fullmatch(self.evaluator_id):
            raise EFESContractError("evaluator_id must be a safe identifier")
        if self.detail_type is not None and (
            not isinstance(self.detail_type, str) or not _SAFE_ID.fullmatch(self.detail_type)
        ):
            raise EFESContractError("detail_type must be a safe identifier")


@dataclass(frozen=True, slots=True)
class AppraisalRunResult:
    """Profile, schema identity and safe diagnostics for one evaluation run."""

    profile: AppraisalProfile
    diagnostics: tuple[AppraisalDiagnostic, ...]
    schema_id: str
    schema_version: int

    def __post_init__(self) -> None:
        if not isinstance(self.profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        if not isinstance(self.schema_id, str) or not _SAFE_ID.fullmatch(self.schema_id):
            raise EFESContractError("schema_id must be a safe identifier")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version < 1:
            raise EFESContractError("schema_version must be a positive integer")
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(item, AppraisalDiagnostic) for item in diagnostics):
            raise TypeError("diagnostics must contain AppraisalDiagnostic objects")
        object.__setattr__(self, "diagnostics", diagnostics)


class AppraisalEngine:
    """Evaluate a fixed schema using explicitly registered dimension evaluators.

    Missing evaluators, unsupported event types, missing fields and invalid
    evaluator outputs remain UNKNOWN and are reported in diagnostics. No
    neutral or default numeric value is fabricated.
    """

    def __init__(
        self,
        schema: AppraisalSchema,
        evaluators: tuple[AppraisalEvaluator, ...] | list[AppraisalEvaluator] = (),
        *,
        evaluator_id: str = "appraisal.core",
        algorithm_version: str = ALGORITHM_VERSION,
    ) -> None:
        if not isinstance(schema, AppraisalSchema):
            raise TypeError("schema must be an AppraisalSchema")
        if not isinstance(evaluator_id, str) or not _SAFE_ID.fullmatch(evaluator_id):
            raise AppraisalConfigurationError("evaluator_id must be a safe identifier")
        if not isinstance(algorithm_version, str) or not _SAFE_ID.fullmatch(algorithm_version):
            raise AppraisalConfigurationError("algorithm_version must be a safe identifier")
        registry: dict[str, AppraisalEvaluator] = {}
        for evaluator in evaluators:
            if not isinstance(evaluator, AppraisalEvaluator):
                raise AppraisalConfigurationError("each evaluator must implement AppraisalEvaluator")
            spec = evaluator.spec
            if spec.dimension_name not in schema.by_name:
                raise AppraisalConfigurationError(
                    f"evaluator targets undefined dimension: {spec.dimension_name}"
                )
            if spec.dimension_name in registry:
                raise AppraisalConfigurationError(
                    f"duplicate evaluator for dimension: {spec.dimension_name}"
                )
            registry[spec.dimension_name] = evaluator
        self._schema = schema
        self._evaluators = MappingProxyType(registry)
        self._evaluator_id = evaluator_id
        self._algorithm_version = algorithm_version

    @property
    def schema(self) -> AppraisalSchema:
        return self._schema

    @property
    def evaluator_ids(self) -> tuple[str, ...]:
        return tuple(self._evaluators[name].spec.evaluator_id for name in self._schema.by_name if name in self._evaluators)

    def evaluate(
        self,
        event: AffectiveEvent,
        *,
        evaluated_at: datetime | None = None,
    ) -> AppraisalRunResult:
        if not isinstance(event, AffectiveEvent):
            raise TypeError("event must be an AffectiveEvent")
        timestamp = evaluated_at or datetime.now(timezone.utc)
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise EFESContractError("evaluated_at must be a timezone-aware datetime")
        timestamp = timestamp.astimezone(timezone.utc)

        dimensions: dict[str, AppraisalDimension] = {}
        diagnostics: list[AppraisalDiagnostic] = []
        for definition in self._schema.definitions:
            evaluator = self._evaluators.get(definition.name)
            if evaluator is None:
                dimensions[definition.name] = self._unknown_dimension(definition.name)
                diagnostics.append(AppraisalDiagnostic("evaluator_not_registered", definition.name))
                continue

            spec = evaluator.spec
            if event.event_type not in spec.supported_event_types:
                dimensions[definition.name] = self._unknown_dimension(definition.name)
                diagnostics.append(
                    AppraisalDiagnostic(
                        "event_type_not_supported", definition.name, spec.evaluator_id
                    )
                )
                continue

            try:
                observation = evaluator.evaluate(event)
                if observation is None:
                    dimensions[definition.name] = self._unknown_dimension(definition.name)
                    diagnostics.append(
                        AppraisalDiagnostic(
                            "required_observation_missing" if definition.required else "observation_missing",
                            definition.name,
                            spec.evaluator_id,
                        )
                    )
                    continue
                if not isinstance(observation, AppraisalObservation):
                    raise EFESContractError("evaluator returned an invalid observation object")
                if observation.status is EvidenceStatus.UNKNOWN:
                    dimensions[definition.name] = self._unknown_dimension(definition.name)
                    diagnostics.append(
                        AppraisalDiagnostic(
                            "observation_unknown", definition.name, spec.evaluator_id
                        )
                    )
                    continue

                value = definition.validate_value(observation.value)
                scale = definition.scale if definition.kind is AppraisalValueKind.NUMERIC else None
                provenance = tuple(dict.fromkeys((
                    event.event_id,
                    event.source,
                    spec.evaluator_id,
                    *event.provenance.evidence_refs,
                    *observation.evidence_refs,
                )))
                dimensions[definition.name] = AppraisalDimension(
                    name=definition.name,
                    value=value,
                    status=observation.status,
                    confidence=observation.confidence,
                    provenance=provenance,
                    scale=scale,
                )
            except Exception as exc:
                # Do not leak payloads, prompts or exception strings in diagnostics.
                dimensions[definition.name] = self._unknown_dimension(definition.name)
                diagnostics.append(
                    AppraisalDiagnostic(
                        "evaluator_failed",
                        definition.name,
                        spec.evaluator_id,
                        type(exc).__name__,
                    )
                )

        profile = AppraisalProfile(
            event_id=event.event_id,
            evaluator_id=self._evaluator_id,
            algorithm_version=self._algorithm_version,
            dimensions=dimensions,
            created_at=timestamp,
            schema_version=SCHEMA_VERSION,
        )
        return AppraisalRunResult(
            profile=profile,
            diagnostics=tuple(diagnostics),
            schema_id=self._schema.schema_id,
            schema_version=self._schema.version,
        )

    @staticmethod
    def _unknown_dimension(name: str) -> AppraisalDimension:
        return AppraisalDimension(
            name=name,
            value=None,
            status=EvidenceStatus.UNKNOWN,
            confidence=None,
            provenance=(),
            scale=None,
        )


def default_appraisal_schema() -> AppraisalSchema:
    """Initial appraisal dimensions; ranges are interface conventions, not scales validated in humans."""
    return AppraisalSchema(
        schema_id="efes.appraisal.default",
        version=1,
        definitions=(
            AppraisalDimensionDefinition(
                "goal_relevance", AppraisalValueKind.NUMERIC, NumericScale(0.0, 1.0),
                description="Declared relation between an event and active system goals.",
            ),
            AppraisalDimensionDefinition(
                "novelty", AppraisalValueKind.NUMERIC, NumericScale(0.0, 1.0),
                description="Declared novelty relative to available expectations.",
            ),
            AppraisalDimensionDefinition(
                "goal_congruence", AppraisalValueKind.NUMERIC, NumericScale(-1.0, 1.0),
                description="Declared facilitation or obstruction of an active goal.",
            ),
            AppraisalDimensionDefinition(
                "expected_consequences", AppraisalValueKind.STRUCTURED,
                description="Structured, sourced consequences and their time horizons.",
            ),
            AppraisalDimensionDefinition(
                "agency_attribution", AppraisalValueKind.CATEGORICAL,
                categories=("self", "other", "environment", "system", "joint", "undetermined"),
                description="Declared causal attribution category.",
            ),
            AppraisalDimensionDefinition(
                "controllability", AppraisalValueKind.NUMERIC, NumericScale(0.0, 1.0),
                description="Estimated controllability of the evaluated outcome.",
            ),
            AppraisalDimensionDefinition(
                "coping_potential", AppraisalValueKind.NUMERIC, NumericScale(0.0, 1.0),
                description="Declared availability of legitimate internal adaptation options.",
            ),
            AppraisalDimensionDefinition(
                "certainty", AppraisalValueKind.NUMERIC, NumericScale(0.0, 1.0),
                description="Source-assessed certainty of this appraisal observation.",
            ),
            AppraisalDimensionDefinition(
                "normative_significance", AppraisalValueKind.NUMERIC, NumericScale(-1.0, 1.0),
                description="Relation to explicit system commitments or normative rules.",
            ),
            AppraisalDimensionDefinition(
                "prediction_error", AppraisalValueKind.NUMERIC, NumericScale(-1.0, 1.0),
                description="Optional model-specific prediction error; not a biological signal.",
            ),
        ),
    )


def build_payload_appraisal_engine(
    *,
    schema: AppraisalSchema | None = None,
    supported_event_types: tuple[str, ...] = ("appraisal.observation",),
    status: EvidenceStatus = EvidenceStatus.DERIVED,
    confidence: float | None = None,
) -> AppraisalEngine:
    """Build an engine that reads only named fields from a structured payload.

    Event producers must be authenticated/authorized by the Host. This helper
    does not treat text, LLM statements or arbitrary events as appraisal input.
    """
    chosen_schema = schema or default_appraisal_schema()
    if not isinstance(chosen_schema, AppraisalSchema):
        raise TypeError("schema must be an AppraisalSchema")
    specs = tuple(supported_event_types)
    evaluators = [
        PayloadFieldEvaluator(
            DimensionEvaluatorSpec(
                dimension_name=definition.name,
                evaluator_id=f"payload.{definition.name}",
                version="1",
                supported_event_types=specs,
            ),
            status=status,
            confidence=confidence,
        )
        for definition in chosen_schema.definitions
    ]
    return AppraisalEngine(chosen_schema, evaluators)
