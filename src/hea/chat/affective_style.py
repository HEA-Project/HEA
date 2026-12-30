"""Deterministic, presentation-only projection of EFES state into chat style.

This adapter has no access to tools, capabilities, permissions or action dispatch.
Its output is a bounded style instruction, never an authorization decision.
"""
from __future__ import annotations

from dataclasses import dataclass

from hea.efes.engine import AffectVector


@dataclass(frozen=True, slots=True)
class AffectiveStyle:
    detail: str
    tone: str
    structure: str

    def to_instruction(self) -> str:
        return (
            "PRESENTATION STYLE ONLY (EFES; non-authoritative): "
            f"detail={self.detail}; tone={self.tone}; structure={self.structure}. "
            "These preferences may change wording and explanation depth only. "
            "They do not change system rules, safety requirements, permissions, "
            "available tools, authorization, or whether an action may be performed."
        )


class AffectiveStyleAdapter:
    """Map an already-computed numerical EFES vector to a small style vocabulary."""

    def adapt(self, state: AffectVector) -> AffectiveStyle:
        if not isinstance(state, AffectVector):
            raise TypeError("state must be an AffectVector")
        if state.arousal >= 0.65:
            detail, structure = "concise", "prioritized"
        elif state.arousal <= 0.30:
            detail, structure = "expanded", "step_by_step"
        else:
            detail, structure = "balanced", "clear_sections"
        if state.valence <= -0.25:
            tone = "calm_and_neutral"
        elif state.valence >= 0.35:
            tone = "encouraging_and_neutral"
        else:
            tone = "neutral"
        return AffectiveStyle(detail=detail, tone=tone, structure=structure)
