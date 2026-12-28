from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from common import load_schema, read_jsonl, sha256_file, validate_episode_semantics, validate_review_set, validate_schema

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EPISODE_SCHEMA = ROOT / "spec/Fine-C4/schema/behavioral-episode-v0.1.schema.json"
DEFAULT_REVIEW_SCHEMA = ROOT / "spec/Fine-C4/schema/teacher-review-v0.1.schema.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an accepted Fine-C4 behavioral episode corpus.")
    parser.add_argument("--episodes", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--episode-schema", type=Path, default=DEFAULT_EPISODE_SCHEMA)
    parser.add_argument("--review-schema", type=Path, default=DEFAULT_REVIEW_SCHEMA)
    parser.add_argument("--report", type=Path, default=Path("fc4-validation-report.json"))
    parser.add_argument("--min-score", type=int, default=3, choices=range(0, 5))
    args = parser.parse_args()

    episode_schema = load_schema(args.episode_schema)
    review_schema = load_schema(args.review_schema)
    episodes = read_jsonl(args.episodes)
    reviews = read_jsonl(args.reviews)
    issues: list[str] = []
    ids: set[str] = set()
    hashes: set[str] = set()
    for index, episode in enumerate(episodes, 1):
        source = f"episode[{index}]"
        issues.extend(validate_schema(episode, episode_schema, source=source))
        issues.extend(validate_episode_semantics(episode, min_score=args.min_score))
        episode_id = episode.get("episode_id")
        if episode_id in ids:
            issues.append(f"{source}: duplicate episode_id {episode_id}")
        ids.add(episode_id)
        canonical_hash = hashlib.sha256(json.dumps(episode, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        if canonical_hash in hashes:
            issues.append(f"{source}: exact duplicate episode content")
        hashes.add(canonical_hash)
        issues.extend(validate_review_set(episode, reviews, review_schema))

    report = {
        "schema_version": "fc4-validation-report-v0.1",
        "episodes_file": str(args.episodes),
        "episodes_sha256": sha256_file(args.episodes),
        "reviews_file": str(args.reviews),
        "reviews_sha256": sha256_file(args.reviews),
        "episode_count": len(episodes),
        "review_count": len(reviews),
        "valid": not issues,
        "issues": issues,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": report["valid"], "episodes": len(episodes), "reviews": len(reviews), "issues": len(issues), "report": str(args.report)}, indent=2))
    return 0 if not issues else 2


if __name__ == "__main__":
    raise SystemExit(main())
