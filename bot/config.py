from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional

import tomli


DEFAULT_FORBIDDEN_CAPABILITIES: List[str] = [
    "memory_read",
    "process_injection",
    "anti_cheat_bypass",
    "network_raw_socket",
]


@dataclass(slots=True)
class RestartPolicy:
    policy: str = "never"  # never|always|on-failure
    max_restarts: int = 0
    cooldown_seconds: int = 5


@dataclass(slots=True)
class Timeouts:
    event_ms: int = 1000
    startup_ms: int = 2000


@dataclass(slots=True)
class HostLimits:
    max_message_bytes: int = 64 * 1024
    timeouts: Timeouts = field(default_factory=Timeouts)
    restart: RestartPolicy = field(default_factory=RestartPolicy)


@dataclass(slots=True)
class Config:
    log_json: bool = False
    tick_interval_ms: int = 1000
    database_path: str = os.path.join("data", "bot.sqlite3")
    forbidden_capabilities: List[str] = field(
        default_factory=lambda: list(DEFAULT_FORBIDDEN_CAPABILITIES)
    )
    host_limits: HostLimits = field(default_factory=HostLimits)


def load_config(path: Optional[str] = None) -> Config:
    """Load configuration from TOML file; fall back to defaults when missing."""
    config = Config()
    file_candidates = [
        path,
        os.path.join("config.toml"),
        os.path.join("config", "config.toml"),
    ]
    cfg_path = next((p for p in file_candidates if p and os.path.exists(p)), None)
    if not cfg_path:
        return config

    with open(cfg_path, "rb") as f:
        data = tomli.load(f)

    core = data.get("core", {})
    config.log_json = bool(core.get("log_json", config.log_json))
    config.tick_interval_ms = int(core.get("tick_interval_ms", config.tick_interval_ms))
    config.database_path = str(core.get("database_path", config.database_path))

    security = data.get("security", {})
    forbidden = security.get("forbidden_capabilities")
    if isinstance(forbidden, list):
        config.forbidden_capabilities = [str(x) for x in forbidden]

    limits = data.get("host_limits", {})
    to = limits.get("timeouts", {})
    config.host_limits.timeouts.event_ms = int(
        to.get("event_ms", config.host_limits.timeouts.event_ms)
    )
    config.host_limits.timeouts.startup_ms = int(
        to.get("startup_ms", config.host_limits.timeouts.startup_ms)
    )
    config.host_limits.max_message_bytes = int(
        limits.get("max_message_bytes", config.host_limits.max_message_bytes)
    )
    rp = limits.get("restart", {})
    config.host_limits.restart.policy = str(rp.get("policy", config.host_limits.restart.policy))
    config.host_limits.restart.max_restarts = int(
        rp.get("max_restarts", config.host_limits.restart.max_restarts)
    )
    config.host_limits.restart.cooldown_seconds = int(
        rp.get("cooldown_seconds", config.host_limits.restart.cooldown_seconds)
    )

    return config


