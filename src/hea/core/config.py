"""Validated, dependency-free configuration loading for HEA."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import tomllib


class ConfigurationError(ValueError):
    """Raised when the HEA configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class HostConfig:
    name: str = "HEA"
    shutdown_timeout_seconds: float = 5.0


@dataclass(frozen=True, slots=True)
class EventBusConfig:
    queue_capacity: int = 128
    publish_timeout_seconds: float = 1.0


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    level: str = "INFO"
    json: bool = True


@dataclass(frozen=True, slots=True)
class SecurityConfig:
    audit_log_path: str = "logs/security-audit.jsonl"
    audit_required: bool = False


@dataclass(frozen=True, slots=True)
class LLMConfig:
    base_url: str = "http://127.0.0.1:9931"
    model: str = "local-model"
    timeout_seconds: float = 60.0
    max_response_bytes: int = 1_048_576


@dataclass(frozen=True, slots=True)
class KPSPConfig:
    enabled: bool = True
    heartbeat_interval_seconds: float = 2.0
    heartbeat_timeout_seconds: float = 15.0
    startup_timeout_seconds: float = 30.0
    shutdown_timeout_seconds: float = 5.0
    show_gui: bool = True
    incident_dir: str = "logs/kpsp/incidents"


@dataclass(frozen=True, slots=True)
class HEAConfig:
    host: HostConfig = HostConfig()
    event_bus: EventBusConfig = EventBusConfig()
    logging: LoggingConfig = LoggingConfig()
    security: SecurityConfig = SecurityConfig()
    llm: LLMConfig = LLMConfig()
    kpsp: KPSPConfig = KPSPConfig()


def _section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ConfigurationError(f"Section [{name}] must be a TOML table")
    return value


def load_config(path: str | Path) -> HEAConfig:
    """Load and validate a TOML configuration file."""
    config_path = Path(path).expanduser()
    try:
        with config_path.open("rb") as handle:
            raw = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ConfigurationError(f"Configuration file not found: {config_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigurationError(f"Invalid TOML in {config_path}: {exc}") from exc

    host_raw = _section(raw, "host")
    bus_raw = _section(raw, "event_bus")
    log_raw = _section(raw, "logging")
    security_raw = _section(raw, "security")
    llm_raw = _section(raw, "llm")
    kpsp_raw = _section(raw, "kpsp")

    name = host_raw.get("name", "HEA")
    shutdown_timeout = host_raw.get("shutdown_timeout_seconds", 5.0)
    queue_capacity = bus_raw.get("queue_capacity", 128)
    publish_timeout = bus_raw.get("publish_timeout_seconds", 1.0)
    log_level = log_raw.get("level", "INFO")
    json_logs = log_raw.get("json", True)
    audit_log_path = security_raw.get("audit_log_path", "logs/security-audit.jsonl")
    audit_required = security_raw.get("audit_required", False)
    base_url = llm_raw.get("base_url", "http://127.0.0.1:9931")
    model = llm_raw.get("model", "local-model")
    llm_timeout = llm_raw.get("timeout_seconds", 60.0)
    max_response_bytes = llm_raw.get("max_response_bytes", 1_048_576)

    kpsp_enabled = kpsp_raw.get("enabled", True)
    kpsp_heartbeat_interval = kpsp_raw.get("heartbeat_interval_seconds", 2.0)
    kpsp_heartbeat_timeout = kpsp_raw.get("heartbeat_timeout_seconds", 15.0)
    kpsp_startup_timeout = kpsp_raw.get("startup_timeout_seconds", 30.0)
    kpsp_shutdown_timeout = kpsp_raw.get("shutdown_timeout_seconds", 5.0)
    kpsp_show_gui = kpsp_raw.get("show_gui", True)
    kpsp_incident_dir = kpsp_raw.get("incident_dir", "logs/kpsp/incidents")

    if not isinstance(name, str) or not name.strip():
        raise ConfigurationError("host.name must be a non-empty string")
    if isinstance(shutdown_timeout, bool) or not isinstance(shutdown_timeout, (int, float)) or shutdown_timeout <= 0:
        raise ConfigurationError("host.shutdown_timeout_seconds must be a positive number")
    if isinstance(queue_capacity, bool) or not isinstance(queue_capacity, int) or queue_capacity < 1:
        raise ConfigurationError("event_bus.queue_capacity must be a positive integer")
    if isinstance(publish_timeout, bool) or not isinstance(publish_timeout, (int, float)) or publish_timeout <= 0:
        raise ConfigurationError("event_bus.publish_timeout_seconds must be a positive number")
    if not isinstance(log_level, str) or log_level.upper() not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigurationError("logging.level must be DEBUG, INFO, WARNING, ERROR or CRITICAL")
    if not isinstance(json_logs, bool):
        raise ConfigurationError("logging.json must be a boolean")
    if not isinstance(audit_log_path, str) or not audit_log_path.strip():
        raise ConfigurationError("security.audit_log_path must be a non-empty string")
    if not isinstance(audit_required, bool):
        raise ConfigurationError("security.audit_required must be a boolean")
    if not isinstance(base_url, str):
        raise ConfigurationError("llm.base_url must be a string")
    try:
        parsed = urlsplit(base_url)
        _ = parsed.port
    except ValueError as exc:
        raise ConfigurationError("llm.base_url has invalid host or port") from exc
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.path not in {"", "/"} or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ConfigurationError("llm.base_url must be a local loopback HTTP URL without path/query/user-info")
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise ConfigurationError("llm.model must be a non-empty string of at most 128 characters")
    if isinstance(llm_timeout, bool) or not isinstance(llm_timeout, (int, float)) or not 0.1 <= llm_timeout <= 600:
        raise ConfigurationError("llm.timeout_seconds must be between 0.1 and 600")
    if isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int) or not 1024 <= max_response_bytes <= 16_777_216:
        raise ConfigurationError("llm.max_response_bytes must be between 1024 and 16777216")

    if not isinstance(kpsp_enabled, bool) or not isinstance(kpsp_show_gui, bool):
        raise ConfigurationError("kpsp.enabled and kpsp.show_gui must be booleans")
    kpsp_numbers = (
        ("heartbeat_interval_seconds", kpsp_heartbeat_interval, 0.1, 30.0),
        ("heartbeat_timeout_seconds", kpsp_heartbeat_timeout, 0.2, 300.0),
        ("startup_timeout_seconds", kpsp_startup_timeout, 1.0, 300.0),
        ("shutdown_timeout_seconds", kpsp_shutdown_timeout, 0.1, 60.0),
    )
    for key, value, low, high in kpsp_numbers:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ConfigurationError(f"kpsp.{key} must be between {low} and {high}")
    if kpsp_heartbeat_timeout < kpsp_heartbeat_interval * 2:
        raise ConfigurationError("kpsp.heartbeat_timeout_seconds must be at least twice the heartbeat interval")
    if not isinstance(kpsp_incident_dir, str) or not kpsp_incident_dir.strip() or len(kpsp_incident_dir) > 512:
        raise ConfigurationError("kpsp.incident_dir must be a non-empty path of at most 512 characters")

    return HEAConfig(
        host=HostConfig(name=name.strip(), shutdown_timeout_seconds=float(shutdown_timeout)),
        event_bus=EventBusConfig(queue_capacity=queue_capacity, publish_timeout_seconds=float(publish_timeout)),
        logging=LoggingConfig(level=log_level.upper(), json=json_logs),
        security=SecurityConfig(audit_log_path=audit_log_path, audit_required=audit_required),
        llm=LLMConfig(base_url=base_url.rstrip("/"), model=model.strip(), timeout_seconds=float(llm_timeout), max_response_bytes=max_response_bytes),
        kpsp=KPSPConfig(
            enabled=kpsp_enabled,
            heartbeat_interval_seconds=float(kpsp_heartbeat_interval),
            heartbeat_timeout_seconds=float(kpsp_heartbeat_timeout),
            startup_timeout_seconds=float(kpsp_startup_timeout),
            shutdown_timeout_seconds=float(kpsp_shutdown_timeout),
            show_gui=kpsp_show_gui,
            incident_dir=kpsp_incident_dir,
        ),
    )
