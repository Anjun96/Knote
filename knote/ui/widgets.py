"""Shared small widgets: top bar and status bar."""
from __future__ import annotations

from rich.text import Text
from textual.containers import Horizontal
from textual.widgets import Button, Static

from ..note import render_title

# Mode badge colors (kept symbolic; theme maps them in CSS where possible,
# but rich markup gives a reliable terminal-wide fallback).
MODE_BADGE = {
    "NORMAL": "blue",
    "INSERT": "green",
    "CHAT": "magenta",
    "COMMAND": "yellow",
}


class TopBar(Horizontal):
    """Top bar: app title on the left, view tabs + actions on the right."""

    TABS = {
        "tab-note": "note",
        "tab-chat": "chat",
    }

    def compose(self):
        yield Static(id="topbar-title")
        with Horizontal(id="topbar-actions"):
            yield Button("笔记", id="tab-note", classes="tab")
            yield Button("对话", id="tab-chat", classes="tab")
            yield Button("设置", id="topbar-settings", classes="tab topbar-action")
            yield Button("帮助", id="topbar-help", classes="tab topbar-action")
            yield Button("✕", id="topbar-quit", classes="tab topbar-action")

    def render_top(self, vault_name: str, view: str, mode: str) -> None:
        self.query_one("#topbar-title", Static).update(
            f"[b]knote[/b] ▸ Vault: [b]{vault_name}[/b]"
        )
        for btn_id, view_id in self.TABS.items():
            btn = self.query_one(f"#{btn_id}", Button)
            if view_id == view:
                btn.add_class("active")
            else:
                btn.remove_class("active")


class StatusBar(Static):
    """Bottom status bar: mode, file, cursor, links, LLM state, hint."""

    def render_status(
        self,
        mode: str,
        filename: str,
        ln: int | None = None,
        col: int | None = None,
        links: tuple[int, int] | None = None,
        llm_state: str = "ready",
        hint: str = "Ctrl+? 帮助",
        dirty: bool = False,
    ) -> None:
        badge = MODE_BADGE.get(mode, "white")
        segs: list[tuple[str, str]] = []

        # Mode badge
        mark = "●" if dirty else " "
        segs.append((f"[{badge} bold]{mode}[/{badge} bold]{mark}", ""))

        segs.append((f"│ {filename}", ""))

        if ln is not None:
            segs.append((f"│ Ln {ln}, Col {col or 1}", ""))

        if links is not None:
            outn, inn = links
            segs.append((f"│ 链:{outn}/{inn}", ""))

        state_color = {
            "ready": "green",
            "retrieving": "cyan",
            "thinking": "magenta",
            "offline": "red",
        }.get(llm_state, "white")
        segs.append((f"│ 🤖 [bold {state_color}]{llm_state}[/bold {state_color}]", ""))

        segs.append((f"│ {hint}", ""))

        text = Text()
        for content, _ in segs:
            text.append_text(Text.from_markup(content))
        self.update(text)


def title_of(vault, rel: str) -> str:
    note = vault.notes.get(rel)
    if note is None:
        return rel
    return note.title or render_title(note.body, rel)
