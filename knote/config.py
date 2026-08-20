"""Configuration loading with global + vault-level override.

Global config:  ``~/.config/knote/config.toml``
Vault override: ``<vault>/.knote/config.toml``
"""
from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _global_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "knote" / "config.toml"
    return Path.home() / ".config" / "knote" / "config.toml"


DEFAULTS: dict[str, dict[str, Any]] = {
    "ui": {
        "theme": "dark",
        "font_icons": True,
        "mouse": True,
        "nav_width": 24,
        "context_width": 28,
    },
    "llm": {
        "provider": "openai",
        "model": "gpt-4o-mini",
        "base_url": None,
        "api_key": None,
        "auto_retrieve": True,
        "top_k": 5,
        "scope": "vault",
    },
    "notes": {
        "template": "default",
        "trash_days": 30,
    },
}

DEFAULT_TEMPLATE = """---
created: {created}
modified: {modified}
tags: []
aliases: []
---

# {title}

"""


@dataclass
class Config:
    """Merged configuration view."""

    ui: dict = field(default_factory=dict)
    llm: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)
    keys: dict = field(default_factory=dict)
    vault_path: Path | None = None

    @classmethod
    def load(cls, vault_path: Path | None = None) -> "Config":
        cfg: dict[str, dict] = {section: dict(values) for section, values in DEFAULTS.items()}
        cfg["keys"] = {}

        for source in (_global_config_path(), _vault_config_path(vault_path)):
            data = _read_toml(source)
            if data is None:
                continue
            for section, values in data.items():
                if isinstance(values, dict):
                    cfg.setdefault(section, {}).update(values)

        # Resolve env var overrides for LLM credentials.
        llm = cfg["llm"]
        llm["api_key"] = llm.get("api_key") or os.environ.get("OPENAI_API_KEY") or os.environ.get("KNOTE_API_KEY")
        llm["base_url"] = llm.get("base_url") or os.environ.get("KNOTE_BASE_URL")

        return cls(
            ui=cfg["ui"],
            llm=cfg["llm"],
            notes=cfg["notes"],
            keys=cfg.get("keys", {}),
            vault_path=vault_path,
        )

    # -- conveniences -----------------------------------------------------
    @property
    def theme(self) -> str:
        return self.ui.get("theme", "dark")

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm.get("api_key"))

    def note_template(self, title: str) -> str:
        from datetime import date

        today = date.today().isoformat()
        return DEFAULT_TEMPLATE.format(created=today, modified=today, title=title)


def _vault_config_path(vault_path: Path | None) -> Path | None:
    if vault_path is None:
        return None
    return vault_path / ".knote" / "config.toml"


def _read_toml(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except Exception:
        return None


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if value is None:
        return '""'
    return json.dumps(str(value), ensure_ascii=False)


def _write_toml(path: Path, data: dict) -> None:
    """Minimal TOML serializer for flat section -> str/int/bool dicts."""
    lines: list[str] = []
    for section, values in data.items():
        if not isinstance(values, dict):
            continue
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{key} = {_toml_value(value)}")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def save_llm(values: dict[str, Any]) -> Path:
    """Merge ``values`` into the global config's ``[llm]`` section and write it."""
    path = _global_config_path()
    existing = _read_toml(path) or {}
    llm = dict(existing.get("llm", {}))
    llm.update({k: v for k, v in values.items() if v is not None})
    existing["llm"] = llm
    _write_toml(path, existing)
    return path
