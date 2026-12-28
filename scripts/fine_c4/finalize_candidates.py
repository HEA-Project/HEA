from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
import tempfile

from common import canonical_json, load_schema, read_jsonl, sha256_bytes, validate_schema

ROOT = Path(__file__).resolve().parents[2]
EPISODE_SCHEMA = ROOT / "spec/Fine-C4/schema/behavioral-episode-v0.2.schema.json"
APPROVAL_SCHEMA = ROOT / "spec/Fine-C4/schema/rights-approval-v0.1.schema.json"


def atomic_write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            for record in records:
                stream.write(canonical_json(record).decode("utf-8") + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Promote generated Fine-C4 candidates only after an explicit responsible-adult rights decision."
    )
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--approvals", type=Path, required=True)
    parser.add_argument("--out-episodes", type=Path, required=True)
    parser.add_argument("--out-rejected", type=Path, required=True)
    args = parser.parse_args()

    if args.out_episodes.exists() or args.out_rejected.exists():
        raise SystemExit("Refusing to overwrite existing output. Choose new output paths or archive the previous run.")

    episode_schema = load_schema(EPISODE_SCHEMA)
    approval_schema = load_schema(APPROVAL_SCHEMA)
    candidates = read_jsonl(args.candidates)
    approvals = read_jsonl(args.approvals)
    if not candidates:
        raise SystemExit("No candidate episodes were supplied.")
    if len(approvals) != len(candidates):
        raise SystemExit("There must be exactly one explicit rights decision for every candidate episode.")

    candidate_errors: list[str] = []
    for index, candidate in enumerate(candidates, 1):
        candidate_errors.extend(validate_schema(candidate, episode_schema, source=f"candidate[{index}]"))
    if candidate_errors:
        raise SystemExit("Candidate schema validation failed; no rights were finalized:\\n" + "\\n".join(candidate_errors[:100]))

    approval_by_id: dict[str, dict] = {}
    errors: list[str] = []
    for index, approval in enumerate(approvals, 1):
        errors.extend(validate_schema(approval, approval_schema, source=f"approval[{index}]"))
        episode_id = approval.get("episode_id")
        if episode_id in approval_by_id:
            errors.append(f"Duplicate rights decision for episode {episode_id}")
        approval_by_id[episode_id] = approval
    if errors:
        raise SystemExit("Rights finalization refused; approval file has schema or duplicate-ID errors:\n" + "\n".join(errors[:100]))

    accepted: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    for index, candidate in enumerate(candidates, 1):
        episode_id = candidate.get("episode_id")
        if episode_id in seen:
            errors.append(f"Duplicate candidate episode_id {episode_id}")
            continue
        seen.add(episode_id)
        if candidate.get("status") != "candidate" or candidate.get("rights", {}).get("status") != "pending_review":
            errors.append(f"{episode_id}: candidates must remain status=candidate and rights.status=pending_review")
            continue
        approval = approval_by_id.get(episode_id)
        if approval is None:
            errors.append(f"{episode_id}: missing responsible-adult rights decision")
            continue
        expected_hash = sha256_bytes(canonical_json(candidate))
        if approval.get("input_episode_sha256") != expected_hash:
            errors.append(f"{episode_id}: rights decision is not bound to this exact candidate revision")
            continue
        reviewer_id = approval.get("reviewer_id", "")
        if not reviewer_id or reviewer_id.startswith("REPLACE_"):
            errors.append(f"{episode_id}: replace the template reviewer_id with a real reviewer reference")
            continue
        if approval.get("reviewed_at") == "1970-01-01T00:00:00Z":
            errors.append(f"{episode_id}: replace the template timestamp with the actual review time")
            continue
        if any("REPLACE_" in item for item in approval.get("source_references", [])):
            errors.append(f"{episode_id}: replace placeholder source references with reviewed sources")
            continue
        if "REVIEW REQUIRED" in approval.get("license_notes", ""):
            errors.append(f"{episode_id}: record actual rights-review notes")
            continue
        try:
            reviewed_at = datetime.fromisoformat(approval["reviewed_at"].replace("Z", "+00:00"))
            created_at = datetime.fromisoformat(candidate["created_at"].replace("Z", "+00:00"))
        except (TypeError, ValueError):
            errors.append(f"{episode_id}: review timestamps must be valid ISO-8601 values")
            continue
        if reviewed_at < created_at:
            errors.append(f"{episode_id}: rights review timestamp predates candidate creation")
            continue

        finalized = json.loads(json.dumps(candidate))
        decision_hash = sha256_bytes(canonical_json(approval))
        finalized["rights"] = {
            "status": "verified" if approval["decision"] == "approve" else "rejected",
            "source_references": approval["source_references"],
            "license_notes": approval["license_notes"],
            "reviewer_id": approval["reviewer_id"],
            "reviewed_at": approval["reviewed_at"],
            "review_decision": approval["decision"],
            "approval_sha256": decision_hash,
        }
        finalized["status"] = "accepted" if approval["decision"] == "approve" else "rejected"
        if approval["decision"] == "approve":
            accepted.append(finalized)
        else:
            rejected.append(finalized)

    missing_ids = set(approval_by_id) - seen
    if missing_ids:
        errors.append(f"Rights decisions reference unknown episode IDs: {sorted(missing_ids)}")
    if errors:
        raise SystemExit("Rights finalization refused; no output files were written:\n" + "\n".join(errors[:100]))

    atomic_write_jsonl(args.out_episodes, accepted)
    atomic_write_jsonl(args.out_rejected, rejected)
    print(json.dumps({
        "candidate_count": len(candidates),
        "approved_count": len(accepted),
        "rejected_count": len(rejected),
        "approved_file": str(args.out_episodes),
        "rejected_file": str(args.out_rejected),
        "note": "Rights are marked verified only from the explicit responsible-adult decision file.",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
