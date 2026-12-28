"""Trusted, explicit module registry and deterministic lifecycle manager."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
import logging
import re
from inspect import isawaitable
from typing import Any, Protocol

from hea.core.contracts import EventContract
from hea.core.events import EventBus


MODULE_API_VERSION = 1
_MODULE_ID = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


class ModuleError(RuntimeError):
    """Base class for module registry and lifecycle errors."""


class ModuleRegistrationError(ModuleError):
    """Raised when a module manifest or implementation is invalid."""


class ModuleDependencyError(ModuleError):
    """Raised for missing dependencies or dependency cycles."""


class ModuleStartupError(ModuleError):
    def __init__(self, module_id: str, cause: Exception) -> None:
        super().__init__(f"Module '{module_id}' failed to start: {cause}")
        self.module_id = module_id
        self.cause = cause


class ModuleShutdownError(ModuleError):
    def __init__(self, failures: dict[str, Exception]) -> None:
        details = "; ".join(f"{name}: {error}" for name, error in failures.items())
        super().__init__(f"One or more modules failed to stop: {details}")
        self.failures = dict(failures)


class ModuleState(str, Enum):
    REGISTERED = "REGISTERED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class ModuleManifest:
    module_id: str
    version: str
    api_version: int = MODULE_API_VERSION
    dependencies: frozenset[str] = frozenset()
    event_contracts: tuple[EventContract, ...] = ()
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.module_id, str) or not _MODULE_ID.fullmatch(self.module_id):
            raise ModuleRegistrationError("module_id must match ^[a-z][a-z0-9_.-]{0,63}$")
        if not isinstance(self.version, str) or not _SEMVER.fullmatch(self.version):
            raise ModuleRegistrationError("module version must use MAJOR.MINOR.PATCH")
        if not isinstance(self.api_version, int) or isinstance(self.api_version, bool) or self.api_version < 1:
            raise ModuleRegistrationError("api_version must be a positive integer")
        if self.api_version != MODULE_API_VERSION:
            raise ModuleRegistrationError(
                f"Module API {self.api_version} is incompatible with host API {MODULE_API_VERSION}"
            )
        if isinstance(self.dependencies, str):
            raise ModuleDependencyError("dependencies must be a collection of module IDs, not a string")
        try:
            dependencies = frozenset(self.dependencies)
        except TypeError as exc:
            raise ModuleDependencyError("dependencies must be an iterable of module IDs") from exc
        if self.module_id in dependencies:
            raise ModuleDependencyError("A module cannot depend on itself")
        for dependency in dependencies:
            if not isinstance(dependency, str) or not _MODULE_ID.fullmatch(dependency):
                raise ModuleDependencyError(f"Invalid dependency module ID: {dependency!r}")
        if isinstance(self.event_contracts, EventContract):
            raise ModuleRegistrationError("event_contracts must be a collection, not one EventContract")
        contracts = tuple(self.event_contracts)
        if any(not isinstance(contract, EventContract) for contract in contracts):
            raise ModuleRegistrationError("event_contracts must contain EventContract objects")
        object.__setattr__(self, "dependencies", dependencies)
        object.__setattr__(self, "event_contracts", contracts)


@dataclass(frozen=True, slots=True)
class ModuleContext:
    host_name: str
    event_bus: EventBus
    logger: logging.Logger


class HEAModule(Protocol):
    async def start(self, context: ModuleContext) -> None: ...
    async def stop(self) -> None: ...


@dataclass(slots=True)
class ModuleStatus:
    module_id: str
    state: ModuleState = ModuleState.REGISTERED
    last_error: str | None = None


@dataclass(frozen=True, slots=True)
class _ModuleEntry:
    manifest: ModuleManifest
    implementation: HEAModule


class ModuleRegistry:
    """Explicit registry. It never imports or executes a module by name/path."""

    def __init__(self) -> None:
        self._entries: dict[str, _ModuleEntry] = {}
        self._sealed = False

    @property
    def sealed(self) -> bool:
        return self._sealed

    def validate_registration(self, manifest: ModuleManifest, implementation: HEAModule) -> None:
        if self._sealed:
            raise ModuleRegistrationError("Module registry is sealed")
        if not isinstance(manifest, ModuleManifest):
            raise TypeError("manifest must be a ModuleManifest")
        if manifest.module_id in self._entries:
            raise ModuleRegistrationError(f"Duplicate module ID: {manifest.module_id}")
        if not callable(getattr(implementation, "start", None)):
            raise ModuleRegistrationError("Module implementation must provide start(context)")
        if not callable(getattr(implementation, "stop", None)):
            raise ModuleRegistrationError("Module implementation must provide stop()")

    def register(self, manifest: ModuleManifest, implementation: HEAModule) -> None:
        self.validate_registration(manifest, implementation)
        self._entries[manifest.module_id] = _ModuleEntry(manifest, implementation)

    def seal(self) -> None:
        self.resolve_order()
        self._sealed = True

    def resolve_order(self) -> tuple[str, ...]:
        """Return deterministic topological order, rejecting missing/cyclic deps."""
        for module_id, entry in self._entries.items():
            missing = entry.manifest.dependencies - self._entries.keys()
            if missing:
                raise ModuleDependencyError(
                    f"Module '{module_id}' has missing dependencies: {', '.join(sorted(missing))}"
                )

        visiting: set[str] = set()
        visited: set[str] = set()
        order: list[str] = []

        def visit(module_id: str) -> None:
            if module_id in visited:
                return
            if module_id in visiting:
                raise ModuleDependencyError(f"Dependency cycle detected at '{module_id}'")
            visiting.add(module_id)
            entry = self._entries[module_id]
            for dependency in sorted(entry.manifest.dependencies):
                visit(dependency)
            visiting.remove(module_id)
            visited.add(module_id)
            order.append(module_id)

        for module_id in self._entries:
            visit(module_id)
        return tuple(order)

    def get(self, module_id: str) -> _ModuleEntry:
        try:
            return self._entries[module_id]
        except KeyError as exc:
            raise ModuleRegistrationError(f"Unknown module: {module_id}") from exc

    def entries(self) -> tuple[_ModuleEntry, ...]:
        return tuple(self._entries.values())


class ModuleManager:
    """Starts dependencies first and stops modules in reverse dependency order."""

    def __init__(self, registry: ModuleRegistry, context: ModuleContext) -> None:
        self.registry = registry
        self.context = context
        self._statuses: dict[str, ModuleStatus] = {}
        self._started_order: list[str] = []
        self._has_started = False
        self._running = False
        self._lock = asyncio.Lock()

    @property
    def running(self) -> bool:
        return self._running

    async def _call(self, result: Any) -> None:
        if isawaitable(result):
            await result

    async def start_all(self) -> None:
        async with self._lock:
            if self._running:
                return
            if self._has_started:
                raise ModuleError("ModuleManager cannot be restarted; create a new host")
            self._has_started = True
            order = self.registry.resolve_order()
            self.registry.seal()
            self._statuses = {module_id: ModuleStatus(module_id) for module_id in order}

            for module_id in order:
                entry = self.registry.get(module_id)
                status = self._statuses[module_id]
                status.state = ModuleState.STARTING
                try:
                    await self._call(entry.implementation.start(self.context))
                except Exception as exc:
                    status.state = ModuleState.FAILED
                    status.last_error = f"{type(exc).__name__}: {exc}"
                    self.context.logger.exception("Module failed to start", extra={"module_id": module_id})
                    await self._rollback_started()
                    raise ModuleStartupError(module_id, exc) from exc
                status.state = ModuleState.RUNNING
                self._started_order.append(module_id)
                self.context.logger.info("Module started", extra={"module_id": module_id})
            self._running = True

    async def _rollback_started(self) -> None:
        for module_id in reversed(self._started_order):
            entry = self.registry.get(module_id)
            status = self._statuses[module_id]
            status.state = ModuleState.STOPPING
            try:
                await self._call(entry.implementation.stop())
                status.state = ModuleState.STOPPED
            except Exception as exc:
                status.state = ModuleState.FAILED
                status.last_error = f"rollback: {type(exc).__name__}: {exc}"
        self._started_order.clear()
        self._running = False

    async def stop_all(self) -> None:
        async with self._lock:
            if not self._started_order:
                self._running = False
                return
            failures: dict[str, Exception] = {}
            for module_id in reversed(self._started_order):
                entry = self.registry.get(module_id)
                status = self._statuses[module_id]
                status.state = ModuleState.STOPPING
                try:
                    await self._call(entry.implementation.stop())
                    status.state = ModuleState.STOPPED
                    self.context.logger.info("Module stopped", extra={"module_id": module_id})
                except Exception as exc:
                    status.state = ModuleState.FAILED
                    status.last_error = f"{type(exc).__name__}: {exc}"
                    failures[module_id] = exc
                    self.context.logger.exception("Module failed to stop", extra={"module_id": module_id})
            self._started_order.clear()
            self._running = False
            if failures:
                raise ModuleShutdownError(failures)

    def health(self) -> dict[str, dict[str, str | None]]:
        return {
            module_id: {"state": status.state.value, "last_error": status.last_error}
            for module_id, status in self._statuses.items()
        }
