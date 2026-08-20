"""Main workspace: Markdown preview (NORMAL) and TextArea editor (INSERT)."""
from __future__ import annotations

import re
from urllib.parse import quote

from textual import on
from textual.containers import Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Markdown, TextArea

from ..note import Note

_WIKILINK = re.compile(r"\[\[([^\[\]]+)\]\]")
_TAG = re.compile(r"(?<![\w#])#([\w][\w\-/]*)")


def note_to_preview_markdown(note: Note) -> str:
    """Render note body with wikilinks and tags as clickable links."""
    body = note.body

    def _link(m: re.Match) -> str:
        inner = m.group(1).strip()
        target = inner.split("|")[0].split("#")[0].strip()
        return f"[{inner}](knote://note/{quote(target)})"

    body = _WIKILINK.sub(_link, body)

    def _tag(m: re.Match) -> str:
        tag = m.group(1)
        return f"[#{tag}](knote://tag/{quote(tag)})"

    body = _TAG.sub(_tag, body)
    return body


class MainPane(Vertical):
    """Switches between rendered preview and raw editor based on app mode."""

    class LinkClicked(Message):
        """Emitted when a wikilink/tag link is clicked in the preview."""

        def __init__(self, href: str) -> None:
            self.href = href
            super().__init__()

    def compose(self):
        with VerticalScroll(id="preview-scroll"):
            yield Markdown(id="preview")
        yield TextArea("", id="editor", show_line_numbers=True)

    def on_mount(self) -> None:
        self.query_one("#editor", TextArea).display = False

    # -- mode switching --------------------------------------------------
    def show_preview(self) -> None:
        self.query_one("#preview-scroll", VerticalScroll).display = True
        self.query_one("#editor", TextArea).display = False

    def show_editor(self, text: str) -> None:
        editor = self.query_one("#editor", TextArea)
        self.query_one("#preview-scroll", VerticalScroll).display = False
        editor.display = True
        editor.load_text(text)
        editor.focus()

    def refresh_preview(self, note: Note) -> None:
        self.query_one("#preview", Markdown).update(note_to_preview_markdown(note))

    @property
    def editor(self) -> TextArea:
        return self.query_one("#editor", TextArea)

    def scroll_preview(self, amount: int) -> None:
        self.query_one("#preview-scroll", VerticalScroll).scroll_relative(y=amount)

    # -- events ----------------------------------------------------------
    @on(Markdown.LinkClicked)
    def _on_link_clicked(self, event: Markdown.LinkClicked) -> None:
        event.stop()
        self.post_message(self.LinkClicked(event.href))

    @on(TextArea.Changed)
    def _on_editor_changed(self, event: TextArea.Changed) -> None:
        app = self.app
        if app.current_note is not None:
            app.vault.mark_dirty(app.current_note)
            app.refresh_status()
        if self._before_cursor_endswith(event.text_area, "[["):
            event.stop()
            app.open_wikilink_suggest(event.text_area)

    @staticmethod
    def _before_cursor_endswith(ta: TextArea, suffix: str) -> bool:
        try:
            row, col = ta.cursor_location
        except Exception:
            return False
        lines = ta.text.split("\n")
        if row < len(lines):
            before = "\n".join(lines[:row] + [lines[row][:col]])
        else:
            before = ta.text
        return before.endswith(suffix)
