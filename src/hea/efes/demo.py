"""Demonstrate numerical EFES state and avatar mapping with synthetic inputs."""
from __future__ import annotations

import argparse

from hea.avatar import ExpressionMapper
from hea.efes.engine import AffectEngine, AppraisalInput, AffectVector, evaluate_appraisal


def run_demo() -> int:
    engine = AffectEngine(initial=AffectVector(valence=0.0, arousal=0.1, dominance=0.0))
    event = AppraisalInput(
        event_id="demo-complex-task",
        source="demo.objective_task_metadata",
        relevance=0.9,
        novelty=0.8,
        goal_congruence=0.7,
        controllability=0.8,
        certainty=0.9,
        prediction_error=0.2,
    )
    appraisal = evaluate_appraisal(event)
    state = engine.update(event, elapsed_seconds=8.0)
    frame = ExpressionMapper().map(state)
    print("HEA EFES → AVATAR DEMO (synthetic data; no model call)")
    print(f"Event: {event.event_id}")
    print(f"Appraisal: target={appraisal.target.to_dict()}; intensity={appraisal.intensity:.3f}")
    print(f"State: {state.vector.to_dict()}")
    print(f"Blend shapes: {dict(frame.blend_shapes)}")
    print(f"Pose: {dict(frame.pose)}")
    print("No instructions are sent to a language model. No audio or rendering is produced.")
    return 0


def main() -> int:
    argparse.ArgumentParser(description="Show numerical EFES-to-avatar mapping").parse_args()
    return run_demo()


if __name__ == "__main__":
    raise SystemExit(main())
