#!/usr/bin/env python3
"""Reproducible, local-only P11 concurrency and persistence stress runner."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import platform
import tempfile
from threading import Barrier
from time import perf_counter

from hea.efes import (
    AffectEngine,
    AffectiveEvent,
    AppraisalCondition,
    ArbitrationPolicy,
    ConditionOperator,
    EFESStateKind,
    EFESStatePersistence,
    EFESStatePersistenceConfig,
    EventProvenance,
    MotivationalEngine,
    ProposalInbox,
    ProposalInboxConfig,
    ProposalInboxError,
    ProposalReviewStatus,
    TendencyArbitrator,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)
from hea.memory import EncryptedMemoryStore, KDFParameters


UTC = timezone.utc
POLICY_ID = "policy:p11-stress"
PASSPHRASE = "synthetic-p11-stress-passphrase"


def build_result(*, now: datetime, tendency_id: str | None = None):
    event = AffectiveEvent(
        event_id="event:p11-stress",
        event_type="appraisal.observation",
        source="fixture.p11-stress",
        occurred_at=now,
        received_at=now,
        payload={"appraisal": {"novelty": 0.9}},
        provenance=EventProvenance(
            "fixture.p11-stress",
            "synthetic",
            ("fixture:p11-stress",),
        ),
    )
    appraisal = build_payload_appraisal_engine().evaluate(
        event,
        evaluated_at=now,
    )
    episode = create_emotion_episode(
        appraisal,
        episode_id="episode:p11-stress",
    )
    rule = TendencyRule(
        rule_id="rule:p11-stress",
        version="1",
        kind=TendencyKind.REVIEW,
        conditions=(
            AppraisalCondition(
                "novelty",
                ConditionOperator.GREATER_THAN_OR_EQUAL,
                0.5,
            ),
        ),
        priority=0.6,
        urgency=0.4,
        ttl_seconds=86_400,
    )
    run = MotivationalEngine((rule,)).evaluate(
        appraisal.profile,
        episode,
        evaluated_at=now + timedelta(seconds=1),
    )
    result = TendencyArbitrator(
        ArbitrationPolicy(POLICY_ID, "1", ())
    ).arbitrate(
        run,
        evaluated_at=now + timedelta(seconds=2),
    )
    if tendency_id is None:
        return result
    tendency = replace(result.selected[0], tendency_id=tendency_id)
    return replace(result, selected=(tendency,))


def make_inbox(inbox_id: str, capacity: int) -> ProposalInbox:
    return ProposalInbox(
        ProposalInboxConfig(
            inbox_id=inbox_id,
            version="1",
            accepted_policy_ids=(POLICY_ID,),
            max_pending=capacity,
        )
    )


def run_duplicate_submission(workers: int, rounds: int, capacity: int, now: datetime):
    target = make_inbox("inbox:p11-duplicates", capacity)
    result = build_result(now=now)
    barrier = Barrier(workers)

    def worker(_worker_id: int):
        barrier.wait(timeout=30)
        added = 0
        duplicates = 0
        for _ in range(rounds):
            receipt = target.submit(
                result,
                submitted_at=now + timedelta(seconds=3),
            )
            added += len(receipt.added_entry_ids)
            duplicates += len(receipt.duplicate_tendency_ids)
        return added, duplicates

    with ThreadPoolExecutor(max_workers=workers) as pool:
        counts = tuple(pool.map(worker, range(workers)))

    total_added = sum(item[0] for item in counts)
    total_duplicates = sum(item[1] for item in counts)
    total_operations = workers * rounds
    final_count = len(target.list_pending())
    passed = (
        total_added == 1
        and total_duplicates == total_operations - 1
        and final_count == 1
    )
    return {
        "operations": total_operations,
        "added": total_added,
        "duplicates": total_duplicates,
        "final_pending": final_count,
        "passed": passed,
    }


def run_capacity_contention(
    workers: int,
    rounds: int,
    capacity: int,
    now: datetime,
):
    target = make_inbox("inbox:p11-capacity", capacity)
    attempts = min(capacity * 2, workers * rounds)
    results = tuple(
        build_result(now=now, tendency_id=f"tendency:p11-{index}")
        for index in range(attempts)
    )
    chunks = tuple(results[index::workers] for index in range(workers))
    barrier = Barrier(workers)

    def worker(chunk):
        barrier.wait(timeout=30)
        accepted = 0
        rejected = 0
        snapshots_checked = 0
        for result in chunk:
            try:
                target.submit(
                    result,
                    submitted_at=now + timedelta(seconds=3),
                )
                accepted += 1
            except ProposalInboxError:
                rejected += 1
            snapshot = target.snapshot()
            ids = [entry.tendency_id for entry in snapshot.entries]
            if len(ids) != len(set(ids)):
                raise RuntimeError("snapshot contains duplicate tendency IDs")
            if len(snapshot.entries) > capacity:
                raise RuntimeError("snapshot exceeded configured capacity")
            snapshots_checked += 1
        return accepted, rejected, snapshots_checked

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results_by_worker = tuple(pool.map(worker, chunks))

    accepted = sum(item[0] for item in results_by_worker)
    rejected = sum(item[1] for item in results_by_worker)
    snapshots_checked = sum(item[2] for item in results_by_worker)
    final_count = len(target.list_pending())
    passed = (
        accepted == min(attempts, capacity)
        and rejected == max(0, attempts - capacity)
        and accepted + rejected == attempts
        and final_count == accepted
    )
    return {
        "attempts": attempts,
        "accepted": accepted,
        "capacity_rejections": rejected,
        "snapshots_checked": snapshots_checked,
        "final_pending": final_count,
        "passed": passed,
    }


def run_review_contention(workers: int, capacity: int, now: datetime):
    target = make_inbox("inbox:p11-reviews", capacity)
    result = build_result(now=now)
    target.submit(result, submitted_at=now + timedelta(seconds=3))
    tendency_id = result.selected[0].tendency_id
    barrier = Barrier(workers)

    def reviewer(index: int):
        barrier.wait(timeout=30)
        status = (
            ProposalReviewStatus.ACKNOWLEDGED
            if index % 2 == 0
            else ProposalReviewStatus.DISMISSED
        )
        try:
            entry = target.review(
                tendency_id,
                status=status,
                reviewer_id=f"reviewer:p11-{index}",
                reviewed_at=now + timedelta(seconds=4),
            )
            return entry.status.value, None
        except ProposalInboxError as exc:
            return None, type(exc).__name__

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = tuple(pool.map(reviewer, range(workers)))

    accepted = sum(item[0] is not None for item in outcomes)
    rejected = sum(item[1] == "ProposalInboxError" for item in outcomes)
    final_status = target.get(tendency_id).status.value
    passed = accepted == 1 and rejected == workers - 1
    return {
        "reviewers": workers,
        "accepted_transitions": accepted,
        "rejected_transitions": rejected,
        "final_status": final_status,
        "passed": passed,
    }


def run_persistence_writers(workers: int, rounds: int):
    writes = min(workers * rounds, 2_048)
    now = datetime.now(UTC)
    with tempfile.TemporaryDirectory(prefix="hea-p11-stress-") as directory:
        database = Path(directory) / "memory.sqlite3"
        kdf = KDFParameters(
            time_cost=1,
            memory_cost_kib=8_192,
            parallelism=1,
        )
        first_store = EncryptedMemoryStore.create(
            database,
            PASSPHRASE,
            kdf=kdf,
        )
        try:
            second_store = EncryptedMemoryStore.open(database, PASSPHRASE)
            try:
                config = EFESStatePersistenceConfig(
                    allowed_kinds=(EFESStateKind.LEGACY_AFFECT,),
                    retention_seconds=3_600,
                )
                adapters = (
                    EFESStatePersistence(first_store, config),
                    EFESStatePersistence(second_store, config),
                )
                state = AffectEngine().snapshot
                chunks = tuple(
                    range(index, writes, workers)
                    for index in range(workers)
                )
                barrier = Barrier(workers)

                def worker(indices):
                    barrier.wait(timeout=30)
                    receipts = []
                    for index in indices:
                        receipt = adapters[index % 2].save(
                            EFESStateKind.LEGACY_AFFECT,
                            state,
                        )
                        receipts.append(receipt)
                    return receipts

                with ThreadPoolExecutor(max_workers=workers) as pool:
                    per_worker = tuple(pool.map(worker, chunks))
                receipts = tuple(
                    receipt
                    for items in per_worker
                    for receipt in items
                )
                record_ids = {receipt.record_id for receipt in receipts}
                if len(record_ids) != 1:
                    raise RuntimeError(
                        "concurrent persistence writers produced multiple record IDs"
                    )
                history = first_store.history(next(iter(record_ids)))
                versions = [record.version for record in history]
                passed = (
                    len(receipts) == writes
                    and len(history) == writes
                    and versions == list(range(1, writes + 1))
                )
                return {
                    "writers": workers,
                    "writes": writes,
                    "distinct_record_ids": len(record_ids),
                    "history_versions": len(history),
                    "passed": passed,
                }
            finally:
                second_store.close()
        finally:
            first_store.close()


def write_json_atomic(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run deterministic local EFES concurrency and persistence stress scenarios."
    )
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=64)
    parser.add_argument("--capacity", type=int, default=64)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("logs/efes-stress-v1.17.json"),
    )
    args = parser.parse_args()
    if not 2 <= args.workers <= 64:
        parser.error("--workers must be between 2 and 64")
    if not 1 <= args.rounds <= 1_000:
        parser.error("--rounds must be between 1 and 1000")
    if not 1 <= args.capacity <= 256:
        parser.error("--capacity must be between 1 and 256")
    return args


def main() -> int:
    args = parse_args()
    started = perf_counter()
    now = datetime.now(UTC) - timedelta(seconds=5)
    scenarios = {
        "duplicate_submission": run_duplicate_submission(
            args.workers, args.rounds, args.capacity, now
        ),
        "capacity_contention": run_capacity_contention(
            args.workers, args.rounds, args.capacity, now
        ),
        "review_contention": run_review_contention(
            args.workers, args.capacity, now
        ),
        "independent_persistence_writers": run_persistence_writers(
            args.workers, args.rounds
        ),
    }
    elapsed = perf_counter() - started
    passed = all(item["passed"] for item in scenarios.values())
    report = {
        "schema_version": 1,
        "runner": "hea-efes-stress-v1",
        "release_target": "1.17.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "parameters": {
            "workers": args.workers,
            "rounds": args.rounds,
            "capacity": args.capacity,
        },
        "elapsed_seconds": round(elapsed, 6),
        "passed": passed,
        "scenarios": scenarios,
        "limitations": [
            "This runner tests in-process threads and independent SQLite connections.",
            "It does not benchmark multiple independent Host processes or merge their in-memory inboxes.",
            "It does not test hostile code isolation or action execution.",
        ],
    }
    write_json_atomic(args.output, report)
    for name, result in scenarios.items():
        print(f"{name}: {'PASS' if result['passed'] else 'FAIL'} {result}")
    print(f"elapsed: {elapsed:.3f}s")
    print(f"report: {args.output}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
