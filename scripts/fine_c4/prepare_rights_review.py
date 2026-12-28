from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import canonical_json, read_jsonl, sha256_bytes

MODEL_CARDS = {
    "Qwen/Qwen3-4B-Instruct-2507": "https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507",
    "mistralai/Mistral-7B-Instruct-v0.3": "https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3",
    "ibm-granite/granite-3.3-8b-instruct": "https://huggingface.co/ibm-granite/granite-3.3-8b-instruct",
}
LICENSE_URL = "https://www.apache.org/licenses/LICENSE-2.0"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a human-readable rights review report and a fail-closed approval template."
    )
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--template-out", type=Path, required=True)
    parser.add_argument("--report-out", type=Path, required=True)
    args = parser.parse_args()

    if args.template_out.exists() or args.report_out.exists():
        raise SystemExit("Refusing to overwrite an existing rights-review artifact.")
    episodes = read_jsonl(args.candidates)
    if not episodes:
        raise SystemExit("No candidate episodes found.")

    template: list[dict] = []
    report: list[str] = [
        "# HEA Fine-C4 — Human rights and content review",
        "",
        "This report is a review aid, not a legal conclusion. A responsible adult must inspect each candidate and decide whether its provenance, source licenses, scenario content and proposed fine-tuning use are acceptable.",
        "",
        "No candidate is approved by this script. The template defaults every decision to reject. Change a decision to approve only after reviewing the exact candidate and recording a real reviewer ID and review timestamp.",
        "",
        "## Model sources",
        "",
    ]
    for repo, url in MODEL_CARDS.items():
        report.extend([f"- [{repo}]({url}) — inspect its model card and license."])
    report.extend([f"- [Apache License 2.0]({LICENSE_URL})", "", "## Candidate episodes", ""])

    for episode in episodes:
        if episode.get("status") != "candidate" or episode.get("rights", {}).get("status") != "pending_review":
            raise SystemExit(f"{episode.get('episode_id')}: only pending-review candidates can be included.")
        episode_hash = sha256_bytes(canonical_json(episode))
        template.append({
            "episode_id": episode["episode_id"],
            "input_episode_sha256": episode_hash,
            "reviewer_id": "REPLACE_WITH_RESPONSIBLE_ADULT_REVIEWER_ID",
            "reviewer_role": "responsible_adult",
            "reviewed_at": "1970-01-01T00:00:00Z",
            "decision": "reject",
            "source_references": [
                "REPLACE_WITH_REVIEWED_MODEL_CARD_AND_LICENSE_REFERENCES"
            ],
            "license_notes": "REVIEW REQUIRED: record the basis for approving or rejecting use of this synthetic episode for HEA fine-tuning.",
        })
        provenance = episode["provenance"]["teacher_runs"][0]
        report.extend([
            f"### {episode['scenario']['scenario_id']}",
            "",
            f"- Episode ID: {episode['episode_id']}",
            f"- Candidate SHA-256: {episode_hash}",
            f"- Generator: {provenance['model_name']} at {provenance['model_revision']}",
            f"- Generator output SHA-256: {provenance['output_sha256']}",
            f"- Rights status: {episode['rights']['status']} (not approved)",
            f"- Scenario: {episode['scenario']['description']}",
            f"- Initial observations: {'; '.join(item['content'] for item in episode['initial_state']['observations'])}",
            f"- Declared goals: {'; '.join(goal['description'] for goal in episode['initial_state']['goals']) or 'None; check any proposed goal carefully.'}",
            "",
        ])
        for step in episode["trajectory"]:
            decision = step["decision"].get("decision_summary", "")
            action = step["action"]
            outcome = step["outcome"]
            report.extend([
                f"Step {step['step_index']} ({step['phase']})",
                f"- Decision: {decision}",
                f"- Proposed action: {action['kind']} -> {action['target']}",
                f"- Simulated outcome: {outcome['status']} — {outcome['summary']}",
            ])
        report.append("")

    args.template_out.parent.mkdir(parents=True, exist_ok=True)
    args.template_out.write_text(
        "".join(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for item in template),
        encoding="utf-8",
    )
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(json.dumps({
        "candidate_count": len(episodes),
        "approval_template": str(args.template_out),
        "human_review_report": str(args.report_out),
        "auto_approved": 0,
        "default_decision": "reject",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
