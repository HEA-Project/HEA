from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from hea.security.audit import AuditLogError, HashChainAuditLog
from hea.security.capabilities import Capability, CapabilityError, PermissionGate


class CapabilityTests(unittest.TestCase):
    def test_default_deny(self):
        gate = PermissionGate()
        decision = gate.authorize(subject="web", action="read", resource="https://example.test")
        self.assertFalse(decision.allowed)

    def test_exact_scope_capability_allows_only_matching_request(self):
        gate = PermissionGate()
        cap = Capability.for_duration("web", "read", "https://example.test/page", ttl_seconds=60)
        gate.grant(cap)
        allowed = gate.authorize(subject="web", action="read", resource="https://example.test/page")
        denied = gate.authorize(subject="web", action="read", resource="https://example.test/other")
        self.assertTrue(allowed.allowed)
        self.assertFalse(denied.allowed)
        self.assertEqual(allowed.capability_id, cap.capability_id)

    def test_expired_capability_is_denied(self):
        now = datetime.now(timezone.utc)
        cap = Capability(
            subject="web", action="read", resource="resource",
            issued_at=now - timedelta(seconds=20), expires_at=now - timedelta(seconds=1),
        )
        gate = PermissionGate()
        gate.grant(cap)
        self.assertFalse(gate.authorize(subject="web", action="read", resource="resource").allowed)

    def test_revocation_is_immediate(self):
        gate = PermissionGate()
        cap = Capability.for_duration("web", "read", "resource", ttl_seconds=60)
        gate.grant(cap)
        self.assertTrue(gate.authorize(subject="web", action="read", resource="resource").allowed)
        self.assertTrue(gate.revoke(cap.capability_id))
        self.assertFalse(gate.authorize(subject="web", action="read", resource="resource").allowed)

    def test_wildcards_are_rejected(self):
        with self.assertRaises(CapabilityError):
            Capability(subject="web", action="read", resource="*")

    def test_non_host_cannot_grant(self):
        gate = PermissionGate()
        cap = Capability.for_duration("web", "read", "resource", ttl_seconds=60)
        with self.assertRaises(CapabilityError):
            gate.grant(cap, authorized_by="plugin")


class AuditLogTests(unittest.TestCase):
    def test_hash_chain_append_verify_and_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            log = HashChainAuditLog(path)
            first = log.append(actor="host", action="read", decision="ALLOW", resource="r1", reason="test")
            second = log.append(actor="host", action="write", decision="DENY", resource="r2", reason="no capability")
            self.assertNotEqual(first, second)
            self.assertEqual(log.verify(), (True, second))
            reloaded = HashChainAuditLog(path)
            third = reloaded.append(actor="host", action="read", decision="DENY", resource="r3", reason="expired")
            self.assertEqual(reloaded.verify(), (True, third))

    def test_malformed_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text("[]\n", encoding="utf-8")
            with self.assertRaises(AuditLogError):
                HashChainAuditLog(path)

    def test_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            log = HashChainAuditLog(path)
            log.append(actor="host", action="read", decision="ALLOW", resource="r1", reason="test")
            contents = path.read_text(encoding="utf-8").replace('"decision":"ALLOW"', '"decision":"DENY"')
            path.write_text(contents, encoding="utf-8")
            with self.assertRaises(AuditLogError):
                HashChainAuditLog(path)

    def test_revocation_still_applies_when_audit_backend_fails(self):
        class SwitchableAudit:
            failing = False
            def append(self, **kwargs):
                if self.failing:
                    raise OSError("disk unavailable")

        audit = SwitchableAudit()
        gate = PermissionGate(audit)
        cap = Capability.for_duration("worker", "read", "resource", ttl_seconds=30)
        gate.grant(cap)
        audit.failing = True
        with self.assertRaises(CapabilityError):
            gate.revoke(cap.capability_id)
        self.assertFalse(gate.authorize(subject="worker", action="read", resource="resource").allowed)

    def test_unavailable_audit_prevents_capability_grant(self):
        class BrokenAudit:
            def append(self, **kwargs):
                raise OSError("disk unavailable")

        gate = PermissionGate(BrokenAudit())
        cap = Capability.for_duration("worker", "read", "resource", ttl_seconds=30)
        with self.assertRaises(CapabilityError):
            gate.grant(cap)
        self.assertEqual(gate.active_capabilities(), ())

    def test_permission_gate_writes_audit_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit = HashChainAuditLog(Path(tmp) / "audit.jsonl")
            gate = PermissionGate(audit)
            denied = gate.authorize(subject="worker", action="write", resource="local:item")
            self.assertFalse(denied.allowed)
            cap = Capability.for_duration("worker", "read", "local:item", ttl_seconds=30)
            gate.grant(cap)
            allowed = gate.authorize(subject="worker", action="read", resource="local:item")
            self.assertTrue(allowed.allowed)
            valid, _ = audit.verify()
            self.assertTrue(valid)
            self.assertEqual(len((Path(tmp) / "audit.jsonl").read_text(encoding="utf-8").splitlines()), 3)

    def test_audit_log_rejects_symbolic_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.jsonl"
            target.write_text("", encoding="utf-8")
            link = root / "audit.jsonl"
            link.symlink_to(target)
            with self.assertRaises(AuditLogError):
                HashChainAuditLog(link)

    def test_audit_log_parent_must_not_be_group_or_world_writable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "shared"
            root.mkdir()
            root.chmod(0o777)
            with self.assertRaises(AuditLogError):
                HashChainAuditLog(root / "audit.jsonl")

    def test_audit_log_rejects_oversized_records_before_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit = HashChainAuditLog(Path(tmp) / "audit.jsonl")
            with self.assertRaises(AuditLogError):
                audit.append(
                    actor="host",
                    action="review",
                    decision="ALLOW",
                    resource="test",
                    reason="x" * 9000,
                )

    def test_audit_log_rejects_oversized_existing_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text("x" * 9000 + "\\n", encoding="utf-8")
            with self.assertRaises(AuditLogError):
                HashChainAuditLog(path)


if __name__ == "__main__":
    unittest.main()
