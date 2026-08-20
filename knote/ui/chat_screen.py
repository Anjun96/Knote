"""Chat view: conversation stream + retrieval context + input."""
from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Key
from textual.screen import Screen
from textual.widgets import Input, Markdown, Static

from .overlays import NotePicker
from .widgets import StatusBar, TopBar


class ChatScreen(Screen):
    BINDINGS = [
        Binding("at", "pick_ref", "引用笔记", show=False, priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._messages: list[dict] = []
        self._streaming_buf = ""
        self._streaming = False
        self._manual_refs: list[str] = []

    def compose(self) -> ComposeResult:
        yield TopBar(id="topbar")
        with Horizontal(id="body"):
            with Vertical(id="chat-main"):
                with VerticalScroll(id="chat-scroll"):
                    yield Markdown(id="chat-log")
                yield Input(placeholder="输入消息…  (@ 引用笔记 · Shift+Enter 换行)", id="chat-input")
            yield Static(id="chat-context")
        yield StatusBar(id="statusbar")

    def on_mount(self) -> None:
        self._load_transcript()
        self.refresh_bars()
        self.query_one("#chat-input", Input).focus()

    def on_screen_resume(self, event) -> None:
        self._load_transcript()
        self.refresh_bars()
        self.query_one("#chat-input", Input).focus()

    def _load_transcript(self) -> None:
        session = self.app.chat.ensure_session()
        self._messages = [
            {"role": m.role, "content": m.content, "citations": m.citations}
            for m in session.messages
        ]
        self._streaming_buf = ""
        self._streaming = False
        self._manual_refs = []
        self._render_transcript()
        self._render_context()

    # -- rendering -------------------------------------------------------
    def _reset_transcript(self) -> None:
        self._messages = []
        self._streaming_buf = ""
        self._streaming = False
        self._manual_refs = []
        self._render_transcript()
        self._render_context()

    def _render_transcript(self) -> None:
        parts: list[str] = []
        for m in self._messages:
            if m["role"] == "user":
                parts.append(f"### 🧑 我\n\n{m['content']}\n")
            else:
                cite = ", ".join(self._cite_label(c) for c in m.get("citations", []))
                block = f"### 🤖 knote\n\n{m['content']}"
                if cite:
                    block += f"\n\n[引用: {cite}]"
                parts.append(block)
        if self._streaming:
            parts.append(f"### 🤖 knote\n\n{self._streaming_buf}")
        self.query_one("#chat-log", Markdown).update("\n\n---\n\n".join(parts))
        self.query_one("#chat-scroll", VerticalScroll).scroll_end(animate=False)

    def _render_context(self) -> None:
        app = self.app
        hits = app.chat.last_retrieval
        if not hits:
            self.query_one("#chat-context", Static).update("检索上下文\n\n（暂无）")
            return
        lines = ["检索上下文", ""]
        for rel, score, source in hits:
            title = self._cite_label(rel)
            mark = "📌" if source == "manual" else "  "
            lines.append(f"{mark} {title}   {score:.2f}")
        lines.append("")
        lines.append("top-k: " + str(app.config.llm.get("top_k", 5)))
        self.query_one("#chat-context", Static).update("\n".join(lines))

    def refresh_bars(self) -> None:
        app = self.app
        session = app.chat.ensure_session()
        self.query_one(TopBar).render_top(app.vault.root.name, "chat", app.mode)
        self.query_one(StatusBar).render_status(
            "CHAT",
            f"会话: {session.title}",
            llm_state=self._llm_state(),
        )

    def _llm_state(self) -> str:
        return "offline" if not self.app.chat.llm.ready else "ready"

    @staticmethod
    def _cite_label(rel: str) -> str:
        return rel.rsplit("/", 1)[-1].removesuffix(".md")

    # -- send / receive --------------------------------------------------
    @on(Input.Submitted, "#chat-input")
    def _on_submit(self, event: Input.Submitted) -> None:
        query = event.value
        if not query.strip():
            return
        self._send(query.strip())

    def _send(self, query: str) -> None:
        app = self.app
        app.set_mode("CHAT")
        self._messages.append({"role": "user", "content": query})
        manual = list(self._manual_refs)
        self._manual_refs = []
        self._render_transcript()
        self._render_context()

        inp = self.query_one("#chat-input", Input)
        inp.value = ""
        inp.disabled = True

        async def _run():
            self._streaming = True
            self._streaming_buf = ""
            app.chat.last_retrieval = []
            async for chunk in app.chat.respond(query, manual_refs=manual, on_status=self._on_status):
                self._streaming_buf += chunk
                self._render_transcript()
            self._streaming = False
            self._streaming_buf = ""
            # sync transcript with chat manager's session messages
            session = app.chat.ensure_session()
            self._messages = [
                {"role": m.role, "content": m.content, "citations": m.citations}
                for m in session.messages
            ]
            self._render_transcript()
            self._render_context()
            self.refresh_bars()
            inp.disabled = False
            inp.focus()

        self.run_worker(_run)

    def _on_status(self, status: str) -> None:
        self.query_one(StatusBar).render_status(
            "CHAT",
            f"会话: {self.app.chat.ensure_session().title}",
            llm_state=status,
        )

    # -- actions ---------------------------------------------------------
    def _save_reply(self) -> None:
        app = self.app
        session = app.chat.ensure_session()
        replies = [m for m in session.messages if m.role == "assistant"]
        if not replies:
            app.notify("暂无 AI 回复可保存", severity="warning")
            return
        rel = app.chat.save_reply_as_note(replies[-1])
        app.notify(f"已存为笔记：{rel}")

    def _new_session(self) -> None:
        self.app.chat.new_session()
        self._reset_transcript()
        self.refresh_bars()
        self.app.notify("已开启新会话")

    def action_pick_ref(self) -> None:
        async def _run():
            rel = await self.app.push_screen_wait(NotePicker())
            if rel:
                if rel not in self._manual_refs:
                    self._manual_refs.append(rel)
                self._render_context()
                self.query_one("#chat-input", Input).focus()

        self.app.run_worker(_run)

    def _show_retrieval(self) -> None:
        app = self.app
        hits = app.chat.last_retrieval
        if not hits:
            app.notify("本轮无检索记录", severity="warning")
            return
        lines = ["检索详情（本轮）", ""]
        for rel, score, source in hits:
            lines.append(f"- {rel}  分数={score:.3f}  来源={source}")
        from .overlays import ConfirmDialog

        app.push_screen(ConfirmDialog("检索详情", "\n".join(lines), ["关闭"]))

    # -- keys ------------------------------------------------------------
    def on_key(self, event: Key) -> None:
        key = event.key
        if key == "escape":
            self.app.set_mode("NORMAL")
            self.app.pop_screen()
            event.stop()
            return
        if key == "ctrl+r":
            self._show_retrieval()
            event.stop()
            return
        if key == "ctrl+y":
            self._save_reply()
            event.stop()
            return
        if key == "ctrl+n":
            self._new_session()
            event.stop()
            return
        if key in ("ctrl+k", "ctrl+j"):
            # history browsing is a no-op for MVP; session history is linear.
            event.stop()
            return
