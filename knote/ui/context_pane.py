"""Right context panel: outlinks, inlinks, tags, metadata."""
from __future__ import annotations

from textual.containers import Vertical
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from ..note import Note
from ..vault import Vault


class ContextPane(Vertical):
    """Card-style view of the current note's outlinks, inlinks, tags, metadata."""

    def compose(self):
        yield OptionList(id="context-links")
        yield Static(id="context-meta")

    def refresh_content(self, note: Note | None) -> None:
        links = self.query_one("#context-links", OptionList)
        links.clear_options()

        if note is None:
            links.add_option(Option("—", disabled=True))
            self.query_one("#context-meta", Static).update("")
            return

        vault: Vault = self.app.vault

        # Outlinks
        outlinks = note.outlinks
        links.add_option(Option(f"出链 ({len(outlinks)})", disabled=True))
        if not outlinks:
            links.add_option(Option("  —", disabled=True))
        for target in outlinks:
            canonical = vault.links.resolve(target)
            rel = vault.links.note_path(canonical)
            if rel is not None:
                links.add_option(Option(f"  → {canonical}", id=f"out:{rel.as_posix()}"))
            else:
                links.add_option(Option(f"  → {canonical}  ✚", id=f"dangling:{canonical}"))

        # Inlinks
        inlinks = vault.links.inlinks_of(note.title)
        links.add_option(Option(f"入链/反向链接 ({len(inlinks)})", disabled=True))
        if not inlinks:
            links.add_option(Option("  还没有笔记链接到这里", disabled=True))
        for rel in inlinks:
            src = vault.notes.get(rel)
            label = f"  ← {src.title if src else rel}"
            links.add_option(Option(label, id=f"in:{rel}"))

        # Tags
        tags = sorted(set(note.tags) | set(note.body_tags))
        links.add_option(Option(f"标签 ({len(tags)})", disabled=True))
        if not tags:
            links.add_option(Option("  —", disabled=True))
        for tag in tags:
            links.add_option(Option(f"  #{tag}", id=f"tag:{tag}"))

        # Metadata
        meta = note.frontmatter
        created = meta.get("created", "—")
        modified = meta.get("modified", "—")
        words = note.word_count()
        self.query_one("#context-meta", Static).update(
            f"created: {created}\nmodified: {modified}\nwords: {words}"
        )

    @property
    def selected_id(self) -> str | None:
        links = self.query_one("#context-links", OptionList)
        if links.highlighted is not None:
            return links.highlighted.id
        return None
