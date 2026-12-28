"""Versioned event contracts and strict payload validation."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from types import MappingProxyType
from typing import Any, Mapping


class EventContractError(ValueError):
    """Raised when an event does not satisfy its registered contract."""


def _matches_type(value: Any, expected: type | tuple[type, ...]) -> bool:
    expected_types = expected if isinstance(expected, tuple) else (expected,)
    if isinstance(value, bool) and bool not in expected_types:
        return False
    return isinstance(value, expected_types)


@dataclass(frozen=True, slots=True)
class EventContract:
    event_type: str
    schema_version: int = 1
    required_fields: Mapping[str, type | tuple[type, ...]] = field(default_factory=dict)
    optional_fields: Mapping[str, type | tuple[type, ...]] = field(default_factory=dict)
    allow_extra_fields: bool = False
    max_payload_bytes: int = 65_536

    def __post_init__(self) -> None:
        if not isinstance(self.event_type, str) or not self.event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(self.schema_version, int) or isinstance(self.schema_version, bool) or self.schema_version < 1:
            raise ValueError("schema_version must be a positive integer")
        if not isinstance(self.max_payload_bytes, int) or isinstance(self.max_payload_bytes, bool) or self.max_payload_bytes < 1:
            raise ValueError("max_payload_bytes must be a positive integer")
        if set(self.required_fields) & set(self.optional_fields):
            raise ValueError("A field cannot be both required and optional")
        for field_name, expected in {**self.required_fields, **self.optional_fields}.items():
            if not isinstance(field_name, str) or not field_name:
                raise ValueError("Contract field names must be non-empty strings")
            expected_types = expected if isinstance(expected, tuple) else (expected,)
            if not expected_types or any(not isinstance(item, type) for item in expected_types):
                raise ValueError(f"Invalid type declaration for field '{field_name}'")
        object.__setattr__(self, "required_fields", MappingProxyType(dict(self.required_fields)))
        object.__setattr__(self, "optional_fields", MappingProxyType(dict(self.optional_fields)))

    def validate(self, payload: Mapping[str, Any]) -> None:
        if not isinstance(payload, Mapping):
            raise EventContractError("Event payload must be a mapping")

        keys = set(payload)
        missing = set(self.required_fields) - keys
        if missing:
            raise EventContractError(f"Missing required fields: {', '.join(sorted(missing))}")

        known = set(self.required_fields) | set(self.optional_fields)
        extra = keys - known
        if extra and not self.allow_extra_fields:
            raise EventContractError(f"Unexpected fields: {', '.join(sorted(extra))}")

        for field_name, expected in {**self.required_fields, **self.optional_fields}.items():
            if field_name in payload and not _matches_type(payload[field_name], expected):
                expected_name = getattr(expected, "__name__", str(expected))
                raise EventContractError(f"Field '{field_name}' has invalid type; expected {expected_name}")

        try:
            encoded = json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise EventContractError(f"Payload is not JSON-serializable: {exc}") from exc
        if len(encoded) > self.max_payload_bytes:
            raise EventContractError(
                f"Payload too large: {len(encoded)} bytes exceeds {self.max_payload_bytes}"
            )


class ContractRegistry:
    """Immutable-after-startup registry of supported event schemas."""

    def __init__(self) -> None:
        self._contracts: dict[tuple[str, int], EventContract] = {}
        self._sealed = False

    def register(self, contract: EventContract) -> None:
        self.register_many((contract,))

    def register_many(self, contracts: tuple[EventContract, ...] | list[EventContract]) -> None:
        if self._sealed:
            raise EventContractError("Contract registry is sealed")
        pending: dict[tuple[str, int], EventContract] = {}
        for contract in contracts:
            if not isinstance(contract, EventContract):
                raise TypeError("register_many expects EventContract objects")
            key = (contract.event_type, contract.schema_version)
            if key in self._contracts or key in pending:
                raise EventContractError(f"Contract already registered: {key}")
            pending[key] = contract
        # Commit only after the complete batch has passed validation.
        self._contracts.update(pending)

    def seal(self) -> None:
        self._sealed = True

    def validate_event(self, event: Any) -> None:
        key = (event.event_type, event.schema_version)
        contract = self._contracts.get(key)
        if contract is None:
            raise EventContractError(f"No contract registered for {key}")
        contract.validate(event.payload)

    def contracts(self) -> tuple[EventContract, ...]:
        return tuple(self._contracts.values())
