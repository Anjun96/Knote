"""Default three-panel screen: sidebar / main / context."""
from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.events import Key
from textual.screen import Screen
from textual.widgets import OptionList, Tree

from .context_pane import ContextPane
from .main_pane import MainPane
from .overlays import ConfirmDialog, InputModal, PeekModal
from .sidebar import Sidebar
from .widgets import StatusBar, TopBar


class NoteScreen(Screen):
    def __init__(self) -> None:
        super().__init__()
        self._g_pending = False

    def compose(self) -> ComposeResult:
        yield TopBar(id="topbar")
        with Horizontal(id="body"):
            yield Sidebar()
            yield MainPane(id="main")
            yield ContextPane(id="context")
        yield StatusBar(id="statusbar")

    def on_mount(self) -> None:
        self.refresh_view()
        self.query_one(Sidebar).focus()

    def on_screen_resume(self, event) -> None:
        # Re-render on re-entry (e.g. after returning from chat).
        self.refresh_view()

    # -- rendering -------------------------------------------------------
    def refresh_view(self) -> None:
        app = self.app
        self.query_one(Sidebar).refresh_tree()
        note = app.vault.notes.get(app.current_note)
        main = self.query_one(MainPane)
        if note is not None:
            main.refresh_preview(note)
            self.query_one(ContextPane).refresh_content(note)
        else:
            main.refresh_preview(_empty_note(app))
            self.query_one(ContextPane).refresh_content(None)
        self.refresh_bars()

    def refresh_bars(self) -> None:
        app = self.app
        self.query_one(TopBar).render_top(app.vault.root.name, "note", app.mode)
        note = app.vault.notes.get(app.current_note)
        status = self.query_one(StatusBar)
        if note is None:
            status.render_status(app.mode, "(空 Vault)", llm_state=self._llm_state())
            return
        outn = len(note.outlinks)
        inn = len(app.vault.links.inlinks_of(note.title))
        dirty = app.vault.is_dirty(app.current_note)
        status.render_status(
            app.mode,
            str(note.path),
            links=(outn, inn),
            llm_state=self._llm_state(),
            dirty=dirty,
        )

    def _llm_state(self) -> str:
        return "offline" if not self.app.chat.llm.ready else "ready"

    # -- note operations -------------------------------------------------
    def open_note(self, rel: str, push: bool = True) -> None:
        app = self.app
        rel = rel.replace("\\", "/")
        if rel not in app.vault.notes:
            self.app.notify(f"笔记不存在：{rel}", severity="warning")
            return
        if push:
            app.vault.push_history(rel)
        app.current_note = rel
        app.set_mode("NORMAL")
        self.refresh_view()

    def _enter_edit(self) -> None:
        app = self.app
        note = app.vault.notes.get(app.current_note)
        if note is None:
            return
        app.set_mode("INSERT")
        self.query_one(MainPane).show_editor(note.raw)
        self.refresh_bars()

    def _save_editor(self, keep_insert: bool = False) -> None:
        app = self.app
        rel = app.current_note
        if rel is None:
            return
        editor = self.query_one(MainPane).editor
        app.vault.write_raw(rel, editor.text)
        if not keep_insert:
            app.set_mode("NORMAL")
            self.query_one(MainPane).show_preview()
        self.refresh_view()
        app.notify("已保存")

    def _history_back(self) -> None:
        rel = self.app.vault.history_back()
        if rel:
            self.open_note(rel, push=False)

    def _history_forward(self) -> None:
        rel = self.app.vault.history_forward()
        if rel:
            self.open_note(rel, push=False)

    def _peek(self) -> None:
        app = self.app
        note = app.vault.notes.get(app.current_note)
        if note is None:
            return
        # Peek the target of the current link focus; MVP: peek current note's
        # first outlink if any, else current note itself.
        out = note.outlinks
        if out:
            target = app.vault.links.note_path(app.vault.links.resolve(out[0]))
            if target is not None and str(target) in app.vault.notes:
                self.app.push_screen(PeekModal(app.vault.notes[str(target)]))
                return
        self.app.push_screen(PeekModal(note))

    def _delete(self) -> None:
        app = self.app
        rel = app.current_note
        if rel is None:
            return
        note = app.vault.notes[rel]
        inlinks = app.vault.links.inlinks_of(note.title)
        msg = f"删除「{note.title}」？"
        if inlinks:
            msg += f"\n有 {len(inlinks)} 篇笔记链接到它，删除后链接将失效。"
        buttons = ["删除", "删除并清理失效链接", "取消"] if inlinks else ["删除", "取消"]

        async def _confirm():
            choice = await self.app.push_screen_wait(ConfirmDialog("删除笔记", msg, buttons))
            if choice == "删除":
                app.vault.delete(rel)
                app.current_note = None
                self.refresh_view()
                app.notify("已移入回收站")
            elif choice == "删除并清理失效链接":
                app.vault.delete(rel, clean_links=True)
                app.current_note = None
                self.refresh_view()
                app.notify("已删除并清理失效链接")

        self.app.run_worker(_confirm)

    def _rename(self) -> None:
        app = self.app
        rel = app.current_note
        if rel is None:
            return
        current = app.vault.notes[rel].title

        async def _confirm():
            name = await self.app.push_screen_wait(InputModal("重命名笔记", initial=current))
            if not name:
                return
            try:
                new_rel = app.vault.rename(rel, name)
                app.current_note = new_rel
                self.refresh_view()
                app.notify(f"已重命名为 {name}")
            except FileExistsError:
                app.notify("同名笔记已存在", severity="error")

        self.app.run_worker(_confirm)

    def _new_note(self) -> None:
        async def _confirm():
            name = await self.app.push_screen_wait(InputModal("新建笔记", placeholder="强化学习基础"))
            if not name:
                return
            rel = name.strip().lstrip("/")
            if not rel.endswith(".md"):
                rel += ".md"
            try:
                app = self.app
                app.vault.create(rel)
                self.open_note(rel)
                self._enter_edit()
            except FileExistsError:
                self.app.notify("同名笔记已存在", severity="error")

        self.app.run_worker(_confirm)

    def _copy_link(self) -> None:
        app = self.app
        note = app.vault.notes.get(app.current_note)
        if note is None:
            return
        self.app.copy_to_clipboard(f"[[{note.title}]]")
        app.notify("已复制 wikilink")

    def _tag(self) -> None:
        app = self.app
        note = app.vault.notes.get(app.current_note)
        if note is None:
            return

        async def _confirm():
            tag = await self.app.push_screen_wait(InputModal("添加标签（逗号分隔）", placeholder="ml, math"))
            if not tag:
                return
            existing = list(note.tags)
            for t in tag.split(","):
                t = t.strip().lstrip("#")
                if t and t not in existing:
                    existing.append(t)
            note.frontmatter["tags"] = existing
            app.vault.write_raw(app.current_note, note.raw)
            self.refresh_view()
            app.notify("标签已更新")

        self.app.run_worker(_confirm)

    def _search(self) -> None:
        async def _confirm():
            query = await self.app.push_screen_wait(InputModal("搜索", placeholder="关键词"))
            if not query:
                return
            hits = self.app.vault.search.search(query, k=1)
            if hits:
                self.open_note(hits[0][0])
            else:
                self.app.notify("无匹配结果", severity="warning")

        self.app.run_worker(_confirm)

    # -- context pane operations ----------------------------------------
    def _handle_context_op(self, op_id: str) -> None:
        app = self.app
        kind, _, value = op_id.partition(":")
        if kind in ("note", "out", "in"):
            self.open_note(value)
        elif kind == "dangling":
            try:
                app.vault.create(value)
                self.open_note(value)
            except FileExistsError:
                self.open_note(value)
        elif kind == "tag":
            app.notify(f"标签 #{value}（聚合列表将在后续版本提供）")

    # -- message handlers ------------------------------------------------
    @on(Tree.NodeSelected)
    def _on_tree_select(self, event: Tree.NodeSelected) -> None:
        if event.node.data:
            self.open_note(event.node.data)

    @on(OptionList.OptionSelected)
    def _on_option_select(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self._handle_context_op(event.option.id)

    @on(MainPane.LinkClicked)
    def _on_link_clicked(self, event: MainPane.LinkClicked) -> None:
        href = event.href
        if href.startswith("knote://note/"):
            from urllib.parse import unquote

            self.open_note(unquote(href[len("knote://note/"):]))
        elif href.startswith("knote://tag/"):
            self.app.notify("标签聚合视图将在后续版本提供")

    # -- keys ------------------------------------------------------------
    def _focus_pane(self) -> str:
        f = self.app.focused
        fid = getattr(f, "id", None)
        if fid == "sidebar":
            return "sidebar"
        if fid in ("context-links", "context-meta"):
            return "context"
        return "main"

    def on_key(self, event: Key) -> None:
        app = self.app
        key = event.key

        if app.mode == "INSERT":
            if key == "escape":
                self._save_editor()
                event.stop()
            elif key == "ctrl+s":
                self._save_editor(keep_insert=True)
                event.stop()
            return

        if app.mode != "NORMAL":
            return

        if self._normal_key(key, event):
            event.stop()

    def _normal_key(self, key: str, event: Key) -> bool:
        app = self.app
        pane = self._focus_pane()
        sidebar = self.query_one(Sidebar)
        main = self.query_one(MainPane)
        context = self.query_one(ContextPane)

        # reset gg pending for non-g keys
        if key != "g":
            self._g_pending = False

        if key in ("j", "down"):
            if pane == "sidebar":
                sidebar.action_cursor_down()
            elif pane == "context":
                context.query_one("#context-links", OptionList).action_cursor_down()
            else:
                main.scroll_preview(3)
            return True
        if key in ("k", "up"):
            if pane == "sidebar":
                sidebar.action_cursor_up()
            elif pane == "context":
                context.query_one("#context-links", OptionList).action_cursor_up()
            else:
                main.scroll_preview(-3)
            return True
        if key in ("h", "left"):
            # Collapse/expand folder in sidebar; otherwise no-op.
            if pane == "sidebar":
                sidebar.action_cursor_parent() if False else None
            return True
        if key in ("l", "right"):
            if pane == "sidebar":
                # expand current node
                node = sidebar.cursor_node
                if node is not None and not node.is_expanded:
                    node.expand()
            return True

        if key == "g":
            if self._g_pending:
                self._g_pending = False
                main.scroll_preview(-10_000)
            else:
                self._g_pending = True
            return True
        if key == "G":
            main.scroll_preview(10_000)
            return True
        if key in ("ctrl+d", "ctrl+u"):
            main.scroll_preview(10 if key == "ctrl+d" else -10)
            return True

        if key == "enter":
            if pane == "sidebar":
                rel = sidebar.selected_rel
                if rel:
                    self.open_note(rel)
            elif pane == "context":
                sel = context.selected_id
                if sel:
                    self._handle_context_op(sel)
            else:
                self._enter_edit()
            return True

        if key in ("i", "a"):
            self._enter_edit()
            return True
        if key == "c":
            app.open_chat()
            return True
        if key == "n":
            self._new_note()
            return True
        if key == "d":
            self._delete()
            return True
        if key == "r":
            self._rename()
            return True
        if key == "t":
            self._tag()
            return True
        if key == "y":
            self._copy_link()
            return True
        if key == "slash":
            self._search()
            return True
        if key == "question_mark":
            app.push_screen_help()
            return True
        if key == "tab":
            self._cycle_focus(1)
            return True
        if key == "shift+tab":
            self._cycle_focus(-1)
            return True
        if key == "backspace":
            self._history_back()
            return True
        if key == "shift+backspace":
            self._history_forward()
            return True
        if key == "alt+enter":
            self._peek()
            return True
        if key == "space":
            if pane == "sidebar":
                node = sidebar.cursor_node
                if node is not None:
                    node.toggle()
            return True
        return False

    def _cycle_focus(self, direction: int) -> None:
        order = ["sidebar", "main", "context"]
        try:
            idx = order.index(self._focus_pane())
        except ValueError:
            idx = 0
        nxt = order[(idx + direction) % len(order)]
        if nxt == "sidebar":
            self.query_one(Sidebar).focus()
        elif nxt == "context":
            self.query_one(ContextPane).query_one("#context-links", OptionList).focus()
        else:
            self.query_one(MainPane).query_one("#preview-scroll").focus()


def _empty_note(app):
    from ..note import Note

    return Note(
        path=__import__("pathlib").Path(""),
        title="空 Vault",
        body="# 欢迎使用 knote\n\n按 `n` 新建笔记，或使用 `:vault` 打开已有 Vault。",
    )
