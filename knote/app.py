"""knote TUI application (Textual)."""
from __future__ import annotations

from pathlib import Path

from textual import on
from textual.app import App
from textual.binding import Binding
from textual.widgets import Button

from .chat import ChatManager
from .commands import CommandRegistry
from .config import Config, save_llm
from .llm import LLMClient
from .ui.chat_screen import ChatScreen
from .ui.note_screen import NoteScreen
from .ui.overlays import CommandPalette, ConfirmDialog, HelpScreen, WikilinkSuggest
from .ui.settings import SettingsModal
from .vault import Vault


class KnoteApp(App):
    TITLE = "knote"
    SUB_TITLE = "Terminal Knowledge Base + LLM"

    SCREENS = {
        "note": NoteScreen,
        "chat": ChatScreen,
    }

    BINDINGS = [
        Binding("ctrl+q", "quit", "退出", show=False),
        Binding("f1", "help", "帮助", show=False),
        Binding("ctrl+p", "command_palette", "命令", show=False),
        Binding("colon", "command_palette", "命令", show=False),
        Binding("ctrl+l", "toggle_chat", "对话", show=False),
        Binding("ctrl+b", "toggle_nav", "导航栏", show=False),
        Binding("ctrl+o", "toggle_context", "上下文", show=False),
    ]

    CSS = """
    Screen { background: $surface; }

    #topbar {
        height: 3; padding: 0 1;
        background: $panel; color: $text;
    }
    #topbar-title { width: 1fr; content-align: left middle; }
    #topbar-actions { width: auto; }
    #topbar Button {
        height: 1; min-width: 5; margin: 0 0 0 1;
        padding: 0 1; border: none; background: $boost;
    }
    #topbar Button.active { background: $accent; color: $text; }
    #topbar Button.topbar-action { min-width: 3; }
    #topbar #topbar-quit { background: $error; color: $text; }
    #statusbar {
        height: 1; padding: 0 1;
        background: $panel; color: $text-muted;
    }
    #body { height: 1fr; }

    #sidebar {
        width: 26; border: round $primary; background: $surface;
    }
    #main { width: 1fr; }
    #context {
        width: 32; border: round $primary; background: $surface;
    }
    #context-links { height: 1fr; border: none; }
    #context-meta { height: 5; padding: 0 1; color: $text-muted; }

    #preview-scroll { height: 1fr; }
    #preview { padding: 0 1; }
    #editor { height: 1fr; }

    #chat-main { width: 1fr; }
    #chat-scroll { height: 1fr; border: none; padding: 0 1; }
    #chat-log { padding: 0 1; }
    #chat-input { height: 3; border: round $accent; }
    #chat-context {
        width: 32; border: round $primary; padding: 0 1; color: $text;
    }

    #dialog {
        margin: 5 10; padding: 1 2;
        border: thick $primary; background: $panel;
    }
    #dialog-title { text-style: bold; color: $text; }
    #dialog-message { padding: 1 0; color: $text; }
    #dialog-buttons { height: 3; align: center middle; }

    #palette {
        margin: 2 20; padding: 1;
        border: thick $primary; background: $panel;
    }
    #peek {
        margin: 2 10; padding: 1 2;
        border: round $accent; background: $panel;
    }
    #help {
        margin: 2 5; padding: 1 2;
        border: round $primary; background: $panel;
    }
    #settings {
        margin: 3 8; padding: 1 2;
        border: thick $primary; background: $panel;
    }
    .settings-row { height: 3; }
    .settings-label { width: 12; color: $text-muted; }
    #settings-hint { color: $text-muted; }
    """

    def __init__(self, vault_path: Path, config: Config) -> None:
        self.vault = Vault(vault_path, config)
        self.vault.scan()
        self.config = config
        self.chat = ChatManager(self.vault, config)
        self.registry = CommandRegistry()
        self.mode = "NORMAL"
        self.current_note: str | None = None
        super().__init__()

    def on_mount(self) -> None:
        self.push_screen("note")

    # -- state -----------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def refresh_status(self) -> None:
        screen = self.screen
        if hasattr(screen, "refresh_bars"):
            screen.refresh_bars()

    def refresh_note_screen(self) -> None:
        screen = self.screen
        if hasattr(screen, "refresh_view"):
            screen.refresh_view()

    # -- note navigation -------------------------------------------------
    def open_note(self, rel: str) -> None:
        self._ensure_note_base()
        for screen in self.screen_stack:
            if isinstance(screen, NoteScreen):
                screen.open_note(rel)
                return
        self.current_note = rel

    # -- view navigation -------------------------------------------------
    def _ensure_note_base(self) -> None:
        while self.screen.__class__.__name__ == "ChatScreen":
            self.pop_screen()

    def open_note_view(self) -> None:
        self._ensure_note_base()
        self.set_mode("NORMAL")

    def open_chat(self) -> None:
        self._ensure_note_base()
        if self.screen.__class__.__name__ == "ChatScreen":
            return
        self.set_mode("CHAT")
        self.push_screen("chat")

    def toggle_chat(self) -> None:
        if self.mode == "CHAT":
            self.open_note_view()
        else:
            self.open_chat()

    # -- top bar button routing -----------------------------------------
    @on(Button.Pressed)
    def _on_topbar_button(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "tab-note":
            self.open_note_view()
        elif bid == "tab-chat":
            self.open_chat()
        elif bid == "topbar-settings":
            self.open_settings()
        elif bid == "topbar-help":
            self.push_screen_help()
        elif bid == "topbar-quit":
            self.action_quit()

    # -- settings --------------------------------------------------------
    def reload_config(self) -> None:
        self.config = Config.load(self.vault.root)
        self.vault.config = self.config
        self.chat.config = self.config
        self.chat.llm = LLMClient(self.config)
        self.refresh_status()

    def open_settings(self) -> None:
        async def _run():
            result = await self.push_screen_wait(SettingsModal(self.config))
            if result:
                save_llm(result)
                self.reload_config()
                self.notify("LLM 配置已保存并生效")

        self.run_worker(_run)

    # -- overlays --------------------------------------------------------
    def open_wikilink_suggest(self, text_area) -> None:
        self.push_screen(WikilinkSuggest(text_area))

    def push_screen_help(self) -> None:
        self.push_screen(HelpScreen())

    # -- command dispatch ------------------------------------------------
    def execute_operation(self, op_id: str) -> None:
        kind, _, value = op_id.partition(":")
        if kind == "cmd":
            self.run_command(value)
        elif kind == "note":
            self.open_note(value)
        elif kind == "tag":
            self.notify(f"标签 #{value}（聚合视图将在后续版本提供）")

    def run_command(self, name: str) -> None:
        name = name.lstrip(":").strip()
        if name == "q":
            self.action_quit()
        elif name == "reindex":
            self.vault.reindex()
            self.refresh_note_screen()
            self.notify("索引重建完成")
        elif name == "new":
            screen = self.screen
            if hasattr(screen, "_new_note"):
                screen._new_note()
        elif name == "rename":
            screen = self.screen
            if hasattr(screen, "_rename"):
                screen._rename()
        elif name == "delete":
            screen = self.screen
            if hasattr(screen, "_delete"):
                screen._delete()
        elif name in ("chat", "chat-new"):
            if name == "chat-new":
                self.chat.new_session()
            self.open_chat()
        elif name == "chat-list":
            self.notify("会话列表将在后续版本提供")
        elif name == "chat-save":
            screen = self.screen
            if hasattr(screen, "_save_reply"):
                screen._save_reply()
        elif name == "orphans":
            orphans = self.vault.links.orphan_links()
            if orphans:
                total = sum(len(v) for v in orphans.values())
                self.notify(f"发现 {len(orphans)} 个悬空目标（{total} 处引用）")
            else:
                self.notify("无悬空链接")
        elif name == "meta":
            self.notify("frontmatter 编辑将在后续版本提供")
        elif name == "sort":
            self.notify("排序切换将在后续版本提供")
        elif name == "help":
            self.push_screen_help()
        elif name == "set":
            self.open_settings()
        else:
            self.notify(f"命令未实现：{name}", severity="warning")

    # -- global actions --------------------------------------------------
    def action_quit(self) -> None:
        if self.vault._dirty:
            async def _confirm():
                choice = await self.push_screen_wait(
                    ConfirmDialog("退出", "有未保存的修改。", ["保存并退出", "放弃退出", "取消"])
                )
                if choice in ("保存并退出", "放弃退出"):
                    if choice == "保存并退出":
                        self._save_current()
                    self.exit()

            self.run_worker(_confirm)
        else:
            self.exit()

    def _save_current(self) -> None:
        screen = self.screen
        if isinstance(screen, NoteScreen) and self.current_note:
            editor = screen.query_one("#editor")
            try:
                self.vault.write_raw(self.current_note, editor.text)
            except Exception:
                pass

    def action_help(self) -> None:
        self.push_screen_help()

    def action_command_palette(self) -> None:
        self.push_screen(CommandPalette())

    def action_toggle_chat(self) -> None:
        self.toggle_chat()

    def action_toggle_nav(self) -> None:
        screen = self.screen
        if hasattr(screen, "query_one"):
            widget = screen.query_one("#sidebar")
            widget.display = not widget.display

    def action_toggle_context(self) -> None:
        screen = self.screen
        if hasattr(screen, "query_one"):
            for wid in ("#context", "#chat-context"):
                try:
                    widget = screen.query_one(wid)
                    widget.display = not widget.display
                except Exception:
                    continue
