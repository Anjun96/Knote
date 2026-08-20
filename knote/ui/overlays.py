"""Modal overlays: command palette, confirm dialog, input, suggestions, help."""
from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, ScrollableContainer, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Markdown, OptionList, Static
from textual.widgets.option_list import Option

from ..commands import Command
from ..note import Note


class BaseModal(ModalScreen):
    """Modal with Esc-to-dismiss."""

    BINDINGS = [Binding("escape", "dismiss", show=False)]


class ConfirmDialog(BaseModal):
    """Centered confirmation with labeled buttons; dismisses with the label."""

    def __init__(self, title: str, message: str, buttons: list[str]) -> None:
        super().__init__()
        self._title = title
        self._message = message
        self._buttons = buttons

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self._title, id="dialog-title")
            yield Static(self._message, id="dialog-message")
            with Horizontal(id="dialog-buttons"):
                for label in self._buttons:
                    yield Button(label, id=f"dlg-{label}")

    @on(Button.Pressed)
    def _on_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(str(event.button.label))


class InputModal(BaseModal):
    """Single-line text input; Enter submits, Esc cancels."""

    def __init__(self, title: str, placeholder: str = "", initial: str = "") -> None:
        super().__init__()
        self._title = title
        self._placeholder = placeholder
        self._initial = initial

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self._title, id="dialog-title")
            yield Input(value=self._initial, placeholder=self._placeholder, id="dialog-input")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    @on(Input.Submitted)
    def _on_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip())


class CommandPalette(BaseModal):
    """Fuzzy command/note/tag launcher."""

    def compose(self) -> ComposeResult:
        with Vertical(id="palette"):
            yield Input(placeholder=">", id="palette-input")
            yield OptionList(id="palette-results")

    def on_mount(self) -> None:
        self.query_one("#palette-input", Input).focus()
        self._refresh("")

    @on(Input.Changed)
    def _on_changed(self, event: Input.Changed) -> None:
        self._refresh(event.value)

    @on(Input.Submitted)
    def _on_submitted(self, event: Input.Submitted) -> None:
        self._execute_top()

    @on(OptionList.OptionSelected)
    def _on_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self._execute(event.option.id)

    def _refresh(self, query: str) -> None:
        results = self.query_one("#palette-results", OptionList)
        results.clear_options()
        q = query.lstrip(">:@#").strip().casefold()

        app = self.app
        # Commands
        for cmd in app.registry.match(q):
            results.add_option(Option(f"[命令] {cmd.name} — {cmd.description}", id=f"cmd:{cmd.name.lstrip(':')}"))
        # Notes
        for rel, note in sorted(app.vault.notes.items()):
            if q in rel.casefold() or q in note.title.casefold():
                results.add_option(Option(f"[笔记] {note.title} — {rel}", id=f"note:{rel}"))
        # Tags
        for tag, count in app.vault.tags_index():
            if q in tag.casefold():
                results.add_option(Option(f"[标签] #{tag} — {count} 篇", id=f"tag:{tag}"))

        if results.option_count == 0:
            results.add_option(Option("无匹配", disabled=True))

    def _execute_top(self) -> None:
        results = self.query_one("#palette-results", OptionList)
        if results.highlighted is not None and results.highlighted.id:
            self._execute(results.highlighted.id)
        elif results._options and results._options[0].id:
            self._execute(results._options[0].id)

    def _execute(self, op_id: str) -> None:
        self.dismiss()
        self.app.execute_operation(op_id)


class WikilinkSuggest(BaseModal):
    """Inline [[ wikilink completion + one-click link-first creation."""

    def __init__(self, text_area) -> None:
        super().__init__()
        self._ta = text_area
        self._query = ""

    def compose(self) -> ComposeResult:
        with Vertical(id="palette"):
            yield Input(placeholder="笔记名…", id="wl-input")
            yield OptionList(id="wl-results")

    def on_mount(self) -> None:
        self.query_one("#wl-input", Input).focus()
        self._refresh("")

    @on(Input.Changed)
    def _on_changed(self, event: Input.Changed) -> None:
        self._query = event.value
        self._refresh(event.value)

    @on(Input.Submitted)
    def _on_submitted(self, event: Input.Submitted) -> None:
        self._select_top()

    @on(OptionList.OptionSelected)
    def _on_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self._select(event.option.id)

    def _refresh(self, query: str) -> None:
        results = self.query_one("#wl-results", OptionList)
        results.clear_options()
        q = query.strip().casefold()
        app = self.app

        matches: list[str] = []
        for rel, note in sorted(app.vault.notes.items()):
            if not q or q in note.title.casefold() or q in rel.casefold():
                matches.append(note.title)

        # one-click creation when query has no exact title match
        if q and q not in {t.casefold() for t in matches}:
            results.add_option(Option(f"✚ 创建「{query.strip()}」为新笔记", id=f"create:{query.strip()}"))
        for title in matches:
            results.add_option(Option(title, id=f"note:{title}"))

        if results.option_count == 0:
            results.add_option(Option("（无笔记，输入名称创建）", disabled=True))

    def _select_top(self) -> None:
        results = self.query_one("#wl-results", OptionList)
        if results.highlighted is not None and results.highlighted.id:
            self._select(results.highlighted.id)
        elif results._options and results._options[0].id:
            self._select(results._options[0].id)

    def _select(self, op_id: str) -> None:
        if op_id.startswith("create:"):
            name = op_id.split(":", 1)[1]
            try:
                app = self.app
                app.vault.create(name)
                app.vault.push_history(name)
            except FileExistsError:
                pass
            inserted = name
        else:
            inserted = op_id.split(":", 1)[1]
        self._ta.insert(inserted + "]]")
        self.dismiss()


class NotePicker(BaseModal):
    """Pick a note by fuzzy name; dismisses with its rel path."""

    def __init__(self, placeholder: str = "引用笔记…") -> None:
        super().__init__()
        self._placeholder = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(id="palette"):
            yield Input(placeholder=self._placeholder, id="np-input")
            yield OptionList(id="np-results")

    def on_mount(self) -> None:
        self.query_one("#np-input", Input).focus()
        self._refresh("")

    @on(Input.Changed)
    def _on_changed(self, event: Input.Changed) -> None:
        self._refresh(event.value)

    @on(Input.Submitted)
    def _on_submitted(self, event: Input.Submitted) -> None:
        self._pick_top()

    @on(OptionList.OptionSelected)
    def _on_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            self.dismiss(event.option.id)

    def _refresh(self, query: str) -> None:
        results = self.query_one("#np-results", OptionList)
        results.clear_options()
        q = query.strip().casefold()
        for rel, note in sorted(self.app.vault.notes.items()):
            if not q or q in note.title.casefold() or q in rel.casefold():
                results.add_option(Option(f"{note.title}  —  {rel}", id=rel))
        if results.option_count == 0:
            results.add_option(Option("无匹配", disabled=True))

    def _pick_top(self) -> None:
        results = self.query_one("#np-results", OptionList)
        if results.highlighted is not None and results.highlighted.id:
            self.dismiss(results.highlighted.id)
        elif results._options and results._options[0].id:
            self.dismiss(results._options[0].id)


class PeekModal(BaseModal):
    """Non-committal preview of a link target."""

    def __init__(self, note: Note) -> None:
        super().__init__()
        self._note = note

    def compose(self) -> ComposeResult:
        with ScrollableContainer(id="peek"):
            lines = self._note.body.splitlines()[:40]
            content = f"# {self._note.title}\n\n" + "\n".join(lines)
            yield Markdown(content)


class HelpScreen(BaseModal):
    """Full-screen keybinding cheat sheet."""

    HELP_TEXT = """# knote 快捷键

## 全局
- `Ctrl+P` / `:`  命令面板      - `F1`             帮助
- `Ctrl+L`        对话视图      - `Ctrl+B`         折叠/展开导航栏
- `Ctrl+O`        折叠/展开上下文栏 - `Ctrl+Q`      退出

## NORMAL（浏览/导航）
- `j k h l` / 方向键  移动      - `Enter`          打开/跳转
- `Alt+Enter`        Peek 预览  - `Backspace`      跳转历史后退
- `Shift+Backspace`  历史前进   - `Tab` / `Shift+Tab`  焦点切换
- `gg` / `G`         文档首/尾  - `/`              搜索并打开
- `n` 新建  `d` 删除  `r` 重命名  `t` 标签  `y` 复制链接  `c` 对话
- `i` / `a`          进入编辑

## INSERT（编辑）
- `Esc` 保存并返回    - `Ctrl+S` 仅保存    - `[[` 触发链接补全

## CHAT（对话）
- `Enter` 发送  `Shift+Enter` 换行  `@` 引用笔记
- `Ctrl+R` 检索详情  `Ctrl+Y` 存为笔记  `Ctrl+N` 新会话  `Esc` 返回

## 命令
- `:set` 设置 LLM（写回配置并热重载）  `:reindex` 重建索引  `:q` 退出
"""

    def compose(self) -> ComposeResult:
        with ScrollableContainer(id="help"):
            yield Markdown(self.HELP_TEXT)

    def on_mount(self) -> None:
        self.query_one(ScrollableContainer).focus()
