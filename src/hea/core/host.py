"""Deterministic host lifecycle for HEA v0.1."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
from enum import Enum
import logging

from hea.core.config import HEAConfig
from hea.core.events import Event, EventBus, EventQueueFull
from hea.core.contracts import ContractRegistry, EventContract
from hea.core.modules import (
    ModuleContext, ModuleManager, ModuleManifest, ModuleRegistry,
)
from hea.security.audit import HashChainAuditLog
from hea.security.capabilities import PermissionGate
from hea.security.execution import (
    ExecutionApprovalCredential, ExecutionBoundary, ExecutionRequest,
)


class HostState(str, Enum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    FAILED = "FAILED"


class Host:
    def __init__(
        self, config: HEAConfig, *, logger: logging.Logger | None = None,
        audit_log: HashChainAuditLog | None = None,
    ) -> None:
        self.config = config
        self.logger = logger or logging.getLogger("hea.host")
        self.audit_log = audit_log
        self.permission_gate = PermissionGate(audit_log)
        self.execution_boundary = ExecutionBoundary(
            self.permission_gate, audit_log=audit_log
        )
        self.contract_registry = ContractRegistry()
        self.contract_registry.register(EventContract(
            "core.started", required_fields={"host_name": str}, max_payload_bytes=4096
        ))
        self.contract_registry.register(EventContract(
            "core.stopping", required_fields={"host_name": str}, max_payload_bytes=4096
        ))
        self.event_bus = EventBus(
            queue_capacity=config.event_bus.queue_capacity,
            publish_timeout_seconds=config.event_bus.publish_timeout_seconds,
            contracts=self.contract_registry,
        )
        self.module_registry = ModuleRegistry()
        self.module_manager = ModuleManager(
            self.module_registry,
            ModuleContext(host_name=config.host.name, event_bus=self.event_bus, logger=self.logger),
        )
        self._state = HostState.STOPPED
        self._has_started = False
        self._lifecycle_lock = asyncio.Lock()
        self._proposal_inbox_adapter = None
        self._efes_integration_adapter = None

    @property
    def state(self) -> HostState:
        return self._state

    def register_proposal_inbox(
        self,
        inbox,
        *,
        clock: Callable[[], datetime] | None = None,
        state_persistence=None,
    ) -> None:
        """Attach one bounded EFES proposal inbox before Host startup.

        The optional clock is a trusted dependency-injection seam for deterministic
        testing. Production callers should leave it unset so the Host owns time.
        An optional EFESStatePersistence restores and checkpoints the credential-free
        inbox snapshot; reviewer bearer credentials are intentionally never stored.
        """
        if self._has_started or self._state is not HostState.STOPPED:
            raise RuntimeError("EFES proposal inbox must be registered before host startup")
        if self._proposal_inbox_adapter is not None:
            raise RuntimeError("An EFES proposal inbox is already registered")

        from hea.efes.host import ProposalInboxHostAdapter

        adapter = ProposalInboxHostAdapter(
            inbox,
            self.permission_gate,
            clock=clock,
            state_persistence=state_persistence,
        )
        manifest = ModuleManifest(
            module_id=adapter.module_id,
            version=adapter.module_version,
            event_contracts=adapter.event_contracts,
            description="Host-managed, review-only EFES proposal inbox",
        )
        # register_module validates the module before committing event contracts.
        self.register_module(manifest, adapter)
        self._proposal_inbox_adapter = adapter

    def register_efes_integration(self, *, state_persistence=None, clock=None) -> None:
        """Attach the I5-I7 output adapter before Host startup.

        Persistence is optional and uses the existing explicit P10 allowlist.
        This adapter publishes metadata-only events and never applies regulation
        proposals or dispatches operational needs.
        """
        if self._has_started or self._state is not HostState.STOPPED:
            raise RuntimeError("EFES integration must be registered before host startup")
        if self._efes_integration_adapter is not None:
            raise RuntimeError("EFES integration is already registered")
        from hea.efes.integration import EFESIntegrationHostAdapter
        adapter = EFESIntegrationHostAdapter(
            state_persistence=state_persistence,
            clock=clock,
        )
        manifest = ModuleManifest(
            module_id=adapter.module_id,
            version=adapter.module_version,
            event_contracts=adapter.event_contracts,
            description="Host-managed I5-I7 EFES snapshot, proposal and need integration",
        )
        self.register_module(manifest, adapter)
        self._efes_integration_adapter = adapter

    async def submit_efes_representation(self, state):
        if self._efes_integration_adapter is None:
            raise RuntimeError("No EFES integration adapter is configured")
        return await self._efes_integration_adapter.submit_representation(state)

    async def submit_efes_regulation_result(self, state):
        if self._efes_integration_adapter is None:
            raise RuntimeError("No EFES integration adapter is configured")
        return await self._efes_integration_adapter.submit_regulation_result(state)

    async def submit_efes_operational_needs(self, state):
        if self._efes_integration_adapter is None:
            raise RuntimeError("No EFES integration adapter is configured")
        return await self._efes_integration_adapter.submit_operational_needs(state)

    def get_efes_integration_state(self, kind):
        if self._efes_integration_adapter is None:
            raise RuntimeError("No EFES integration adapter is configured")
        return self._efes_integration_adapter.latest(kind)

    def grant_efes_proposal_reviewer(self, reviewer_id: str, *, ttl_seconds: float = 3600):
        """Host-owner operation: mint a short-lived reviewer bearer credential."""
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return self._proposal_inbox_adapter.grant_reviewer(
            reviewer_id, ttl_seconds=ttl_seconds
        )

    def revoke_efes_proposal_reviewer(self, credential) -> bool:
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return self._proposal_inbox_adapter.revoke_reviewer(credential)

    async def submit_efes_proposals(self, result):
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return await self._proposal_inbox_adapter.submit(result)

    def list_efes_proposals(self, *, status=None):
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return self._proposal_inbox_adapter.list_entries(status=status)

    async def review_efes_proposal(
        self, tendency_id: str, *, credential, status
    ):
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return await self._proposal_inbox_adapter.review(
            tendency_id,
            credential=credential,
            status=status,
        )

    async def refresh_efes_proposals(self):
        if self._proposal_inbox_adapter is None:
            raise RuntimeError("No EFES proposal inbox is configured")
        return await self._proposal_inbox_adapter.refresh_expired()

    def register_execution_handler(self, action: str, handler: Callable) -> None:
        """Register trusted, fixed action code before Host startup.

        The registry is sealed at startup. EFES, the LLM and proposal review
        APIs receive no reference to this boundary or its handler registry.
        """
        if self._has_started or self._state is not HostState.STOPPED:
            raise RuntimeError("Execution handlers must be registered before host startup")
        self.execution_boundary.register_handler(action, handler)

    def approve_execution_request(
        self,
        request: ExecutionRequest,
        *,
        approver_id: str,
        human_confirmed: bool,
        ttl_seconds: float = 60.0,
    ) -> ExecutionApprovalCredential:
        """Issue a one-shot approval after the trusted app confirms with a human."""
        if self._state is not HostState.RUNNING:
            raise RuntimeError("Execution approval requires a RUNNING Host")
        return self.execution_boundary.approve(
            request,
            approver_id=approver_id,
            human_confirmed=human_confirmed,
            ttl_seconds=ttl_seconds,
        )

    async def execute_approved_request(
        self,
        request: ExecutionRequest,
        credential: ExecutionApprovalCredential,
    ):
        """Dispatch an exact request through its pre-registered trusted handler."""
        if self._state is not HostState.RUNNING:
            raise RuntimeError("Execution requires a RUNNING Host")
        return await self.execution_boundary.execute(request, credential)

    def revoke_execution_approval(
        self, credential: ExecutionApprovalCredential
    ) -> bool:
        """Revoke an unused execution approval immediately."""
        return self.execution_boundary.revoke(credential)

    def register_event_contract(self, contract: EventContract) -> None:
        """Register a module's event schema before the host starts."""
        if self._has_started or self._state is not HostState.STOPPED:
            raise RuntimeError("Event contracts must be registered before host startup")
        self.contract_registry.register(contract)

    def register_module(self, manifest: ModuleManifest, implementation) -> None:
        """Register trusted module code and its event schemas before startup."""
        if self._has_started or self._state is not HostState.STOPPED:
            raise RuntimeError("Modules must be registered before host startup")
        self.module_registry.validate_registration(manifest, implementation)
        self.contract_registry.register_many(manifest.event_contracts)
        self.module_registry.register(manifest, implementation)

    async def start(self) -> None:
        async with self._lifecycle_lock:
            if self._state is HostState.RUNNING:
                return
            if self._state is not HostState.STOPPED or self._has_started:
                raise RuntimeError(f"Cannot start host from state {self._state.value}; create a new Host instance")
            self._has_started = True
            self._state = HostState.STARTING
            try:
                self.execution_boundary.seal()
                self.contract_registry.seal()
                await self.event_bus.start()
                await self.module_manager.start_all()
                self._state = HostState.RUNNING
                await self.event_bus.publish(Event.create(
                    "core.started", {"host_name": self.config.host.name}, producer="host"
                ))
                self.logger.info("HEA host started", extra={"state": self._state.value})
            except Exception:
                self._state = HostState.FAILED
                try:
                    await self.module_manager.stop_all()
                except Exception:
                    self.logger.exception("Module rollback failed after host startup error")
                try:
                    await self.execution_boundary.close()
                except Exception:
                    self.logger.exception("Execution approvals could not be fully audited during startup rollback")
                await self.event_bus.close()
                self.logger.exception("HEA host failed during startup")
                raise

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            if self._state is HostState.STOPPED:
                return
            if self._state not in {HostState.RUNNING, HostState.FAILED}:
                raise RuntimeError(f"Cannot stop host from state {self._state.value}")
            previous = self._state
            self._state = HostState.STOPPING
            try:
                # Publish before closing so active subscribers can observe shutdown.
                if previous is HostState.RUNNING:
                    try:
                        await self.event_bus.publish(Event.create(
                            "core.stopping", {"host_name": self.config.host.name}, producer="host"
                        ))
                    except EventQueueFull:
                        # Shutdown must not hang behind a subscriber that stopped consuming.
                        self.logger.warning("A subscriber queue was full during shutdown")
                shutdown_error = None
                try:
                    await self.module_manager.stop_all()
                except Exception as exc:
                    shutdown_error = exc
                try:
                    await self.execution_boundary.close()
                except Exception as exc:
                    if shutdown_error is None:
                        shutdown_error = exc
                await self.event_bus.close()
                if shutdown_error is not None:
                    self._state = HostState.FAILED
                    raise shutdown_error
                self._state = HostState.STOPPED
                self.logger.info("HEA host stopped", extra={"state": self._state.value})
            except Exception:
                self._state = HostState.FAILED
                self.logger.exception("HEA host failed during shutdown")
                raise

    def health(self) -> dict[str, object]:
        module_health = self.module_manager.health()
        modules_healthy = all(item["state"] == "RUNNING" for item in module_health.values())
        host_running = self._state is HostState.RUNNING
        return {
            "name": self.config.host.name,
            "state": self._state.value,
            "event_bus_running": host_running,
            "modules": module_health,
            "efes_proposal_inbox": (
                self._proposal_inbox_adapter.health()
                if self._proposal_inbox_adapter is not None
                else {"configured": False, "running": False, "pending": 0}
            ),
            "efes_integration": (
                self._efes_integration_adapter.health()
                if self._efes_integration_adapter is not None
                else {"configured": False, "running": False, "latest_snapshots": 0}
            ),
            "execution_boundary": self.execution_boundary.health(),
            "healthy": host_running and modules_healthy,
        }
