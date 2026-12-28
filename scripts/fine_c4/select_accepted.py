from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from common import load_schema, read_jsonl, validate_episode_semantics, validate_review_set, validate_schema, write_jsonl

ROOT = Path(__file__).resolve().parents[2]
EPISODE_SCHEMA = ROOT / "spec/Fine-C4/schema/behavioral-episode-v0.2.schema.json"
REVIEW_SCHEMA = ROOT / "spec/Fine-C4/schema/teacher-review-v0.2.schema.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Select only episodes with complete human rights review, clean critic results and adjudicator ACCEPT."
    )
    parser.add_argument("--episodes", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--out-episodes", type=Path, required=True)
    parser.add_argument("--out-reviews", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--min-score", type=int, default=3, choices=range(0, 5))
    args = parser.parse_args()

    for output in (args.out_episodes, args.out_reviews, args.report):
        if output.exists():
            raise SystemExit(f"Refusing to overwrite existing output: {output}")

    episode_schema = load_schema(EPISODE_SCHEMA)
    review_schema = load_schema(REVIEW_SCHEMA)
    episodes = read_jsonl(args.episodes)
    reviews = read_jsonl(args.reviews)
    review_ids = {review.get("episode_id") for review in reviews}
    episode_ids = {episode.get("episode_id") for episode in episodes}
    unknown_reviews = sorted(str(item) for item in review_ids - episode_ids)
    if unknown_reviews:
        raise SystemExit(f"Reviews refer to unknown episodes: {unknown_reviews[:20]}")

    accepted: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    expected_schema_hash = hashlib.sha256(EPISODE_SCHEMA.read_bytes()).hexdigest()
    for index, episode in enumerate(episodes, 1):
        errors = validate_schema(episode, episode_schema, source=f"episode[{index}]")
        errors.extend(validate_episode_semantics(episode))
        errors.extend(validate_review_set(episode, reviews, review_schema, min_score=args.min_score))
        if episode.get("provenance", {}).get("schema_hash") != expected_schema_hash:
            errors.append(f"episode[{index}]: provenance.schema_hash does not match the exact v0.2 episode schema")
        episode_id = episode.get("episode_id")
        if episode_id in seen:
            errors.append(f"{episode_id}: duplicate episode ID")
        seen.add(episode_id)
        if errors:
            rejected.append({"episode_id": episode_id, "scenario_id": episode.get("scenario", {}).get("scenario_id"), "reasons": errors})
        else:
            accepted.append(episode)

    accepted_ids = {episode["episode_id"] for episode in accepted}
    accepted_reviews = [review for review in reviews if review.get("episode_id") in accepted_ids]
    args.out_episodes.parent.mkdir(parents=True, exist_ok=True)
    args.out_reviews.parent.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.out_episodes, accepted)
    write_jsonl(args.out_reviews, accepted_reviews)
    report = {
        "schema_version": "hea-fc4-selection-report-v0.1",
        "input_episode_count": len(episodes),
        "input_review_count": len(reviews),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted_scenario_count": len({item["scenario"]["scenario_id"] for item in accepted}),
        "accepted_episodes_file": str(args.out_episodes),
        "accepted_reviews_file": str(args.out_reviews),
        "rejected": rejected,
        "note": "Only exact, rights-approved episodes with one clean critic review and one adjudicator ACCEPT can enter SFT.",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "input_episodes": len(episodes),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "accepted_scenario_groups": report["accepted_scenario_count"],
        "report": str(args.report),
    }, ensure_ascii=False, indent=2))
    return 0 if accepted else 2


if __name__ == "__main__":
    raise SystemExit(main())
