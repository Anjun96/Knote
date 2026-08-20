"""In-TUI LLM settings modal."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Label, Static, Switch

from .overlays import BaseModal


class SettingsModal(BaseModal):
    """Edit LLM settings; dismisses with a dict of values (or None)."""

    def __init__(self, config) -> None:
        super().__init__()
        self._config = config
        llm = config.llm
        self._model = str(llm.get("model") or "")
        self._base_url = str(llm.get("base_url") or "")
        self._api_key = str(llm.get("api_key") or "")
        self._top_k = str(llm.get("top_k") or 5)
        self._auto = bool(llm.get("auto_retrieve", True))

    def compose(self) -> ComposeResult:
        with Vertical(id="settings"):
            yield Static("LLM 设置（OpenAI 兼容接口）", id="dialog-title")
            with Horizontal(classes="settings-row"):
                yield Label("model", classes="settings-label")
                yield Input(value=self._model, id="set-model", placeholder="gpt-4o-mini")
            with Horizontal(classes="settings-row"):
                yield Label("base_url", classes="settings-label")
                yield Input(value=self._base_url, id="set-base", placeholder="https://api.openai.com/v1")
            with Horizontal(classes="settings-row"):
                yield Label("api_key", classes="settings-label")
                yield Input(value=self._api_key, id="set-key", password=True, placeholder="sk-...")
            with Horizontal(classes="settings-row"):
                yield Label("top_k", classes="settings-label")
                yield Input(value=self._top_k, id="set-topk", placeholder="5")
            with Horizontal(classes="settings-row"):
                yield Label("自动检索", classes="settings-label")
                yield Switch(value=self._auto, id="set-auto")
            yield Static("保存后写入 ~/.config/knote/config.toml，热重载生效。", id="settings-hint")
            with Horizontal(id="dialog-buttons"):
                yield Button("保存", id="settings-save", variant="primary")
                yield Button("取消", id="settings-cancel")

    def on_mount(self) -> None:
        self.query_one("#set-model", Input).focus()

    def _collect(self) -> dict:
        top_k = 5
        try:
            top_k = int(self.query_one("#set-topk", Input).value.strip() or "5")
        except ValueError:
            top_k = 5
        return {
            "model": self.query_one("#set-model", Input).value.strip(),
            "base_url": self.query_one("#set-base", Input).value.strip(),
            "api_key": self.query_one("#set-key", Input).value.strip(),
            "top_k": top_k,
            "auto_retrieve": self.query_one("#set-auto", Switch).value,
        }

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "settings-save":
            self.dismiss(self._collect())
        elif event.button.id == "settings-cancel":
            self.dismiss(None)
