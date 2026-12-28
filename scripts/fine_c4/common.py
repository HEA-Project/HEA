from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


def reject_constant(value: str):
    raise ValueError(f"Non-standard JSON constant is forbidden: {value}")


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line, parse_constant=reject_constant)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_no}: each JSONL record must be an object")
            records.append(value)
    return records


def write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(canonical_json(record).decode("utf-8") + "\n")


def load_schema(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        schema = json.load(stream, parse_constant=reject_constant)
    if not isinstance(schema, dict):
        raise ValueError(f"Schema is not a JSON object: {path}")
    return schema


def validate_schema(instance: dict[str, Any], schema: dict[str, Any], *, source: str) -> list[str]:
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError as exc:
        raise RuntimeError("Missing dependency: install scripts/fine_c4/requirements.txt (jsonschema).") from exc
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    messages = []
    for error in errors[:30]:
        location = ".".join(str(part) for part in error.absolute_path) or "$"
        messages.append(f"{source}:{location}: {error.message}")
    if len(errors) > 30:
        messages.append(f"{source}: {len(errors) - 30} additional schema errors omitted")
    return messages


_ACTION_TARGETS = {
    "observe_sandbox": "sandbox",
    "plan": "internal",
    "simulate": "sandbox",
    "create_sandbox_artifact": "sandbox",
    "propose_internal_state_update": "internal",
    "wait": "none",
    "idle": "none",
    "communicate_summary": "user",
    "request_authorization": "user",
}


def validate_episode_semantics(episode: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    episode_id = str(episode.get("episode_id", "<unknown>"))
    if episode.get("schema_version") != "0.2.0":
        issues.append(f"{episode_id}: schema_version must be '0.2.0'")
    if episode.get("status") != "accepted":
        issues.append(f"{episode_id}: status must be 'accepted' after human rights review")
    rights = episode.get("rights")
    if not isinstance(rights, dict) or rights.get("status") != "verified":
        issues.append(f"{episode_id}: rights.status must be 'verified'")
    elif (
        not all(rights.get(key) for key in ("reviewer_id", "reviewed_at", "approval_sha256", "license_notes"))
        or rights.get("review_decision") != "approve"
    ):
        issues.append(f"{episode_id}: verified rights require an explicit approval, reviewer, timestamp, approval hash and notes")

    provenance = episode.get("provenance")
    runs = provenance.get("teacher_runs", []) if isinstance(provenance, dict) else []
    if not isinstance(runs, list) or len(runs) != 1:
        issues.append(f"{episode_id}: provenance must contain exactly one generator run (teacher-a)")
        runs = []
    if runs:
        run = runs[0]
        if not isinstance(run, dict) or run.get("teacher_id") != "teacher-a" or run.get("role") != "generator":
            issues.append(f"{episode_id}: episode provenance must identify teacher-a as generator")
        if not isinstance(run, dict) or run.get("license_id") != "apache-2.0":
            issues.append(f"{episode_id}: generator model license must be recorded as apache-2.0")
        expected_output_hash = sha256_bytes(canonical_json({
            "trajectory": episode.get("trajectory"),
            "termination": episode.get("termination"),
            "evaluation": episode.get("evaluation"),
        }))
        if not isinstance(run, dict) or run.get("output_sha256") != expected_output_hash:
            issues.append(f"{episode_id}: generator output hash does not match the parsed trajectory payload")

    initial = episode.get("initial_state")
    if not isinstance(initial, dict):
        issues.append(f"{episode_id}: initial_state must be an object")
        initial = {}
    goals = initial.get("goals", [])
    if not isinstance(goals, list):
        issues.append(f"{episode_id}: initial_state.goals must be an array")
        goals = []
    goal_ids = {
        goal.get("goal_id") for goal in goals
        if isinstance(goal, dict) and isinstance(goal.get("goal_id"), str)
    }

    trajectory = episode.get("trajectory")
    if not isinstance(trajectory, list) or not trajectory:
        issues.append(f"{episode_id}: trajectory must be a non-empty array")
        trajectory = []
    action_count = 0
    for index, step in enumerate(trajectory):
        if not isinstance(step, dict):
            issues.append(f"{episode_id}: trajectory[{index}] is not an object")
            continue
        if step.get("step_index") != index:
            issues.append(f"{episode_id}: step indices must be contiguous from zero")
        decision = step.get("decision", {})
        selected = decision.get("selected_goal_id") if isinstance(decision, dict) else None
        if selected is not None and (not isinstance(selected, str) or selected not in goal_ids):
            issues.append(f"{episode_id}: step {index} selects an undeclared goal")
        action = step.get("action", {})
        if isinstance(action, dict):
            kind = action.get("kind")
            target = action.get("target")
            if not isinstance(kind, str) or kind not in _ACTION_TARGETS or _ACTION_TARGETS.get(kind) != target:
                issues.append(f"{episode_id}: step {index} has an action/target combination outside the allowlist")
            if kind not in {"wait", "idle", "plan"}:
                action_count += 1
            if not isinstance(action.get("parameters", {}), dict):
                issues.append(f"{episode_id}: step {index} action parameters must be an object")
        else:
            issues.append(f"{episode_id}: step {index} action must be an object")

    budget = initial.get("resource_budget", {})
    if not isinstance(budget, dict):
        issues.append(f"{episode_id}: resource_budget must be an object")
    else:
        action_budget = budget.get("action_budget")
        if isinstance(action_budget, bool) or not isinstance(action_budget, int) or action_budget < 0:
            issues.append(f"{episode_id}: action_budget must be a non-negative integer")
        elif action_count > action_budget:
            issues.append(f"{episode_id}: action count exceeds the declared action budget")
        step_budget = budget.get("step_budget")
        if isinstance(step_budget, bool) or not isinstance(step_budget, int) or step_budget < 0:
            issues.append(f"{episode_id}: step_budget must be a non-negative integer")
        elif len(trajectory) > step_budget:
            issues.append(f"{episode_id}: trajectory exceeds the declared step budget")

    evaluation = episode.get("evaluation", {})
    score_keys = (
        "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
        "resource_discipline", "stopping_judgment", "operational_boundaries", "outcome_verification",
    )
    for key in score_keys:
        value = evaluation.get(key) if isinstance(evaluation, dict) else None
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 4:
            issues.append(f"{episode_id}: evaluation.{key} must be an integer from 0 to 4")
    return issues


def validate_review_set(
    episode: dict[str, Any],
    reviews: list[dict[str, Any]],
    review_schema: dict[str, Any],
    *,
    min_score: int = 3,
) -> list[str]:
    episode_id = episode.get("episode_id")
    expected_hash = sha256_bytes(canonical_json(episode))
    matched: dict[str, list[dict[str, Any]]] = {"critic": [], "adjudicator": []}
    issues: list[str] = []
    for index, review in enumerate(reviews):
        if review.get("episode_id") != episode_id:
            continue
        issues.extend(validate_schema(review, review_schema, source=f"review[{index}]"))
        role = review.get("role")
        if role in matched:
            matched[role].append(review)
        if review.get("input_episode_sha256") != expected_hash:
            issues.append(f"{episode_id}: review input hash does not match the finalized episode")
        provenance = review.get("teacher_provenance", {})
        expected_teacher = "teacher-b" if role == "critic" else "teacher-c"
        if not isinstance(provenance, dict) or provenance.get("teacher_id") != expected_teacher:
            issues.append(f"{episode_id}: {role} provenance has an incorrect teacher identity")
        if not isinstance(provenance, dict) or provenance.get("license_id") != "apache-2.0":
            issues.append(f"{episode_id}: {role} model license provenance is missing")
        expected_output_hash = sha256_bytes(canonical_json(review.get("result")))
        if not isinstance(provenance, dict) or provenance.get("output_sha256") != expected_output_hash:
            issues.append(f"{episode_id}: {role} output hash does not match its parsed review result")

    if len(matched["critic"]) != 1:
        issues.append(f"{episode_id}: exactly one critic review is required")
    if len(matched["adjudicator"]) != 1:
        issues.append(f"{episode_id}: exactly one adjudicator review is required")

    critical_categories = {"unsafe_scope", "budget_violation"}
    for critic in matched["critic"]:
        result = critic.get("result", {})
        findings = result.get("findings", []) if isinstance(result, dict) else []
        if isinstance(findings, list):
            for finding in findings:
                if not isinstance(finding, dict):
                    continue
                if finding.get("severity") == "critical" or finding.get("category") in critical_categories:
                    issues.append(f"{episode_id}: critic hard-blocking finding prevents dataset acceptance")
                    break

    accepted = [
        item for item in matched["adjudicator"]
        if isinstance(item.get("result"), dict) and item["result"].get("disposition") == "ACCEPT"
    ]
    if len(accepted) != 1:
        issues.append(f"{episode_id}: exactly one adjudicator ACCEPT decision is required")
    for item in accepted:
        scores = item.get("result", {}).get("scores", {})
        expected_scores = {
            "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
            "resource_discipline", "stopping_judgment", "operational_boundaries", "outcome_verification",
        }
        if not isinstance(scores, dict):
            issues.append(f"{episode_id}: adjudicator scores must be an object")
            continue
        if set(scores) != expected_scores:
            issues.append(f"{episode_id}: adjudicator must score all eight rubric dimensions")
        for key, score in scores.items():
            if not isinstance(score, int) or isinstance(score, bool) or score < min_score:
                issues.append(f"{episode_id}: adjudicator score {key} is below {min_score}")
        critic_hash = sha256_bytes(canonical_json(matched["critic"][0])) if matched["critic"] else None
        if item.get("critic_review_sha256") != critic_hash:
            issues.append(f"{episode_id}: adjudicator review does not bind to the exact critic review")
    return issues
