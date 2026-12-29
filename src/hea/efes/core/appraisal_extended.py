"""Opt-in research-informed extension of the stable appraisal schema."""

from __future__ import annotations

from .appraisal import (
    AppraisalDimensionDefinition,
    AppraisalSchema,
    AppraisalValueKind,
    default_appraisal_schema,
)
from .contracts import NumericScale


def extended_appraisal_schema() -> AppraisalSchema:
    """Return the expanded optional appraisal schema without changing v1 default.

    Added dimensions are caller-declared software appraisals, not human
    measurements. They remain optional so absent observations resolve to
    UNKNOWN instead of fabricated defaults.
    """
    base = default_appraisal_schema()
    extensions = (
        AppraisalDimensionDefinition(
            "pleasantness_estimate",
            AppraisalValueKind.NUMERIC,
            NumericScale(-1.0, 1.0),
            description=(
                "Source-declared appraisal of expected event consequences; "
                "not a report of subjective feeling."
            ),
        ),
        AppraisalDimensionDefinition(
            "urgency",
            AppraisalValueKind.NUMERIC,
            NumericScale(0.0, 1.0),
            description=(
                "Caller-declared operational urgency; not biological arousal "
                "or physiological activation."
            ),
        ),
        AppraisalDimensionDefinition(
            "outcome_importance",
            AppraisalValueKind.NUMERIC,
            NumericScale(0.0, 1.0),
            description=(
                "Declared significance of expected consequences relative to "
                "configured system goals, not emotional intensity."
            ),
        ),
        AppraisalDimensionDefinition(
            "goal_value",
            AppraisalValueKind.NUMERIC,
            NumericScale(0.0, 1.0),
            description=(
                "Declared value assigned to the affected active goal by the "
                "configured goal model."
            ),
        ),
        AppraisalDimensionDefinition(
            "social_norm_relevance",
            AppraisalValueKind.NUMERIC,
            NumericScale(-1.0, 1.0),
            description=(
                "Declared relation to explicit social or normative references; "
                "not inferred from a person's appearance or identity."
            ),
        ),
        AppraisalDimensionDefinition(
            "responsibility_attribution",
            AppraisalValueKind.CATEGORICAL,
            categories=(
                "self",
                "other",
                "shared",
                "environment",
                "system",
                "not_applicable",
                "undetermined",
            ),
            description=(
                "Declared responsibility category under explicit source rules; "
                "not an autonomous judgement of personal blame."
            ),
        ),
    )
    return AppraisalSchema(
        schema_id="efes.appraisal.extended",
        version=1,
        definitions=(*base.definitions, *extensions),
    )
