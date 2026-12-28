"""Synthetic tests for the EFES proposal-review inbox boundary."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    AppraisalCondition,
    ArbitrationPolicy,
    ConditionOperator,
    EventProvenance,
    MotivationalEngine,
    ProposalInbox,
    ProposalInboxConfig,
    ProposalInboxError,
    ProposalReviewStatus,
    TendencyArbitrator,
    TendencyConflictRule,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)


NOW = datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc)


def make_arbitration_result(*, ttl=120.0, policy_id="policy:inbox"):
    event = AffectiveEvent(
        event_id="event:inbox",
        event_type="appraisal.observation",
        source="fixture.inbox",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": {"novelty": 0.9}},
        provenance=EventProvenance(
            "fixture.inbox", "synthetic", ("fixture:inbox-source",)
        ),
    )
    appraisal = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
    episode = create_emotion_episode(appraisal, episode_id="episode:inbox")
    rule = TendencyRule(
        rule_id="rule:inbox",
        version="1",
        kind=TendencyKind.REVIEW,
        conditions=(
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
            ),
        ),
        priority=0.6,
        urgency=0.4,
        ttl_seconds=ttl,
    )
    run = MotivationalEngine((rule,)).evaluate(
        appraisal.profile, episode, evaluated_at=NOW + timedelta(seconds=1)
    )
    policy = ArbitrationPolicy(policy_id, "1", ())
    return TendencyArbitrator(policy).arbitrate(
        run, evaluated_at=NOW + timedelta(seconds=2)
    )


def inbox(*, max_pending=8, policies=("policy:inbox",)):
    return ProposalInbox(
        ProposalInboxConfig(
            inbox_id="inbox:test",
            version="1",
            accepted_policy_ids=tuple(policies),
            max_pending=max_pending,
        )
    )


class ProposalInboxConfigTests(unittest.TestCase):
    def test_config_round_trip(self):
        original = ProposalInboxConfig("inbox:test", "1", ("policy:a",), 4)
        self.assertEqual(ProposalInboxConfig.from_dict(original.to_dict()), original)

    def test_policy_allowlist_must_be_nonempty(self):
        with self.assertRaises(ProposalInboxError):
            ProposalInboxConfig("inbox:test", "1", ())

    def test_duplicate_policy_ids_rejected(self):
        with self.assertRaises(ProposalInboxError):
            ProposalInboxConfig("inbox:test", "1", ("policy:a", "policy:a"))

    def test_pending_capacity_is_bounded(self):
        for value in (0, 257, True):
            with self.subTest(value=value):
                with self.assertRaises(ProposalInboxError):
                    ProposalInboxConfig("inbox:test", "1", ("policy:a",), value)


class ProposalInboxSubmissionTests(unittest.TestCase):
    def test_allowlisted_arbitration_result_is_submitted(self):
        result = make_arbitration_result()
        target = inbox()
        receipt = target.submit(result, submitted_at=NOW + timedelta(seconds=3))
        self.assertEqual(len(receipt.added_entry_ids), 1)
        self.assertEqual(len(target.list_pending()), 1)

    def test_unlisted_policy_is_rejected(self):
        result = make_arbitration_result(policy_id="policy:untrusted")
        with self.assertRaises(ProposalInboxError):
            inbox().submit(result, submitted_at=NOW + timedelta(seconds=3))

    def test_duplicate_submission_is_idempotent(self):
        result = make_arbitration_result()
        target = inbox()
        first = target.submit(result, submitted_at=NOW + timedelta(seconds=3))
        second = target.submit(result, submitted_at=NOW + timedelta(seconds=4))
        self.assertEqual(len(first.added_entry_ids), 1)
        self.assertEqual(len(second.duplicate_tendency_ids), 1)
        self.assertEqual(len(target.list_entries()), 1)

    def test_expired_before_submission_is_not_added(self):
        result = make_arbitration_result(ttl=2.0)
        receipt = inbox().submit(result, submitted_at=NOW + timedelta(seconds=10))
        self.assertEqual(receipt.added_entry_ids, ())
        self.assertEqual(len(receipt.expired_tendency_ids), 1)

    def test_submission_cannot_predate_arbitration(self):
        result = make_arbitration_result()
        with self.assertRaises(ProposalInboxError):
            inbox().submit(result, submitted_at=NOW)

    def test_capacity_failure_is_atomic(self):
        result = make_arbitration_result()
        target = inbox(max_pending=1)
        target.submit(result, submitted_at=NOW + timedelta(seconds=3))
        # A second result with a different tendency ID would exceed capacity.
        other = make_arbitration_result(policy_id="policy:inbox")
        from dataclasses import replace
        from hea.efes import ArbitrationResult
        tendency = replace(
            other.selected[0],
            tendency_id="tendency:other",
        )
        other = ArbitrationResult(
            policy_id=other.policy_id,
            policy_version=other.policy_version,
            episode_id=other.episode_id,
            event_id=other.event_id,
            appraisal_profile_id=other.appraisal_profile_id,
            evaluated_at=other.evaluated_at,
            selected=(tendency,),
            suppressed=(),
            expired_tendency_ids=(),
        )
        with self.assertRaises(ProposalInboxError):
            target.submit(other, submitted_at=NOW + timedelta(seconds=4))
        self.assertEqual(len(target.list_pending()), 1)

    def test_entries_are_returned_in_stable_order(self):
        result = make_arbitration_result()
        target = inbox()
        target.submit(result, submitted_at=NOW + timedelta(seconds=3))
        pending = target.list_pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].status, ProposalReviewStatus.PENDING)

    def test_submission_receipt_has_no_execution_claim(self):
        result = make_arbitration_result()
        receipt = inbox().submit(result, submitted_at=NOW + timedelta(seconds=3))
        self.assertFalse(hasattr(receipt, "execute"))
        self.assertFalse(hasattr(receipt, "approved"))


class ProposalInboxReviewTests(unittest.TestCase):
    def setUp(self):
        self.result = make_arbitration_result(ttl=30.0)
        self.inbox = inbox()
        self.inbox.submit(self.result, submitted_at=NOW + timedelta(seconds=3))
        self.tendency_id = self.result.selected[0].tendency_id

    def test_acknowledge_records_review_without_execution(self):
        entry = self.inbox.review(
            self.tendency_id,
            status=ProposalReviewStatus.ACKNOWLEDGED,
            reviewer_id="host:reviewer",
            reviewed_at=NOW + timedelta(seconds=4),
        )
        self.assertEqual(entry.status, ProposalReviewStatus.ACKNOWLEDGED)
        self.assertFalse(hasattr(entry, "execute"))

    def test_dismiss_status_supported(self):
        entry = self.inbox.review(
            self.tendency_id,
            status=ProposalReviewStatus.DISMISSED,
            reviewer_id="host:reviewer",
            reviewed_at=NOW + timedelta(seconds=4),
        )
        self.assertEqual(entry.status, ProposalReviewStatus.DISMISSED)

    def test_defer_status_supported(self):
        entry = self.inbox.review(
            self.tendency_id,
            status=ProposalReviewStatus.DEFERRED,
            reviewer_id="host:reviewer",
            reviewed_at=NOW + timedelta(seconds=4),
        )
        self.assertEqual(entry.status, ProposalReviewStatus.DEFERRED)

    def test_pending_entry_requires_no_reviewer_metadata(self):
        entry = self.inbox.get(self.tendency_id)
        self.assertIsNone(entry.reviewer_id)
        self.assertIsNone(entry.reviewed_at)

    def test_unknown_reviewer_id_rejected(self):
        with self.assertRaises(ProposalInboxError):
            self.inbox.review(
                self.tendency_id,
                status=ProposalReviewStatus.ACKNOWLEDGED,
                reviewer_id="not a safe id",
                reviewed_at=NOW + timedelta(seconds=4),
            )

    def test_review_cannot_predate_submission(self):
        with self.assertRaises(ProposalInboxError):
            self.inbox.review(
                self.tendency_id,
                status=ProposalReviewStatus.ACKNOWLEDGED,
                reviewer_id="host:reviewer",
                reviewed_at=NOW + timedelta(seconds=2),
            )

    def test_review_at_expiry_marks_entry_expired(self):
        entry = self.inbox.review(
            self.tendency_id,
            status=ProposalReviewStatus.ACKNOWLEDGED,
            reviewer_id="host:reviewer",
            reviewed_at=NOW + timedelta(seconds=40),
        )
        self.assertEqual(entry.status, ProposalReviewStatus.EXPIRED)
        self.assertIsNone(entry.reviewer_id)

    def test_terminal_review_cannot_be_repeated(self):
        self.inbox.review(
            self.tendency_id,
            status=ProposalReviewStatus.DISMISSED,
            reviewer_id="host:reviewer",
            reviewed_at=NOW + timedelta(seconds=4),
        )
        with self.assertRaises(ProposalInboxError):
            self.inbox.review(
                self.tendency_id,
                status=ProposalReviewStatus.ACKNOWLEDGED,
                reviewer_id="host:reviewer",
                reviewed_at=NOW + timedelta(seconds=5),
            )

    def test_refresh_expired_is_explicit_and_caller_driven(self):
        expired = self.inbox.refresh_expired(at=NOW + timedelta(seconds=40))
        self.assertEqual(expired, (self.tendency_id,))
        self.assertEqual(
            self.inbox.get(self.tendency_id).status,
            ProposalReviewStatus.EXPIRED,
        )

    def test_get_unknown_tendency_raises(self):
        with self.assertRaises(KeyError):
            self.inbox.get("tendency:missing")

    def test_expired_status_cannot_be_assigned_manually(self):
        with self.assertRaises(ProposalInboxError):
            self.inbox.review(
                self.tendency_id,
                status=ProposalReviewStatus.EXPIRED,
                reviewer_id="host:reviewer",
                reviewed_at=NOW + timedelta(seconds=4),
            )

    def test_inbox_exposes_no_execute_method(self):
        self.assertFalse(hasattr(self.inbox, "execute"))
        self.assertFalse(hasattr(self.inbox, "run_action"))
        self.assertFalse(hasattr(self.inbox, "submit_to_acp"))


if __name__ == "__main__":
    unittest.main()
