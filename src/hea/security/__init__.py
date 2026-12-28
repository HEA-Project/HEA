"""Default-deny capabilities, execution boundaries and audit logging."""

from hea.security.audit import AuditLogError, HashChainAuditLog
from hea.security.capabilities import Capability, PermissionDecision, PermissionGate
from hea.security.execution import (
    ExecutionApprovalCredential,
    ExecutionAuditError,
    ExecutionBoundary,
    ExecutionBoundaryError,
    ExecutionDeniedError,
    ExecutionHandlerError,
    ExecutionRequest,
)

__all__ = [
    "AuditLogError",
    "Capability",
    "ExecutionApprovalCredential",
    "ExecutionAuditError",
    "ExecutionBoundary",
    "ExecutionBoundaryError",
    "ExecutionDeniedError",
    "ExecutionHandlerError",
    "ExecutionRequest",
    "HashChainAuditLog",
    "PermissionDecision",
    "PermissionGate",
]
