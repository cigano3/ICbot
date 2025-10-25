"""Bot core package for modular, safe, and testable automation.

This package provides:
- Async core loop (`bot.core`)
- Plugin host spawning subprocesses (`bot.plugin_host`)
- Plugin API helpers for subprocess plugins (`bot.plugin_api`)
- Async SQLite storage wrapper with migrations (`bot.storage`)
- Config loader (`bot.config`)
- Logging setup (`bot.logging_setup`)
"""

__all__ = [
    "core",
    "plugin_host",
    "plugin_api",
    "storage",
    "config",
    "logging_setup",
]


