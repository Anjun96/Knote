"""Vault: note collection, tree structure, CRUD, trash, link index."""
from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

from .config import Config
from .note import IGNORED_DIRS, Note, parse_note
from .search import BM25
from .wikilinks import LinkIndex

WIKILINK_ANY = re.compile(r"\[\[([^\[\]]+)\]\]")


class Vault:
    def __init__(self, root: Path, config: Config) -> None:
        self.root = root
        self.config = config
        self.notes: dict[str, Note] = {}  # rel path str -> Note
        self.links = LinkIndex()
        self.search = BM25()
        self._history: list[str] = []  # jump history
        self._history_pos = -1
        self._dirty: set[str] = set()

    # -- filesystem ------------------------------------------------------
    @property
    def trash_dir(self) -> Path:
        return self.root / ".trash"

    def _rel(self, path: Path) -> str:
        return str(path.relative_to(self.root).as_posix())

    def scan(self) -> None:
        self.notes.clear()
        if not self.root.is_dir():
            return
        for path in self._iter_notes():
            rel = self._rel(path)
            try:
                rel_path = path.relative_to(self.root)
                self.notes[rel] = parse_note(rel_path, path.read_text(encoding="utf-8"))
            except Exception:
                continue
        self.reindex()

    def _iter_notes(self):
        for path in self.root.rglob("*.md"):
            if self._is_hidden(path):
                continue
            yield path

    def _is_hidden(self, path: Path) -> bool:
        rel = path.relative_to(self.root)
        return any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts)

    def reindex(self) -> None:
        self.links.rebuild(list(self.notes.values()))
        self.search.index([(p, self._searchable(n)) for p, n in self.notes.items()])

    @staticmethod
    def _searchable(note: Note) -> str:
        fm_tags = " ".join(note.tags)
        return f"{note.title}\n{fm_tags}\n{note.body}"

    # -- tree ------------------------------------------------------------
    def tree(self) -> dict:
        """Nested structure: {'name': str, 'dirs': {...}, 'files': [rel,...]}"""
        root: dict = {"dirs": {}, "files": []}
        for rel in sorted(self.notes.keys()):
            parts = Path(rel).parts
            node = root
            for part in parts[:-1]:
                node = node["dirs"].setdefault(part, {"dirs": {}, "files": []})
            node["files"].append(rel)
        return root

    def tags_index(self) -> list[tuple[str, int]]:
        counts: dict[str, int] = {}
        for note in self.notes.values():
            for tag in set(note.tags) | set(note.body_tags):
                counts[tag] = counts.get(tag, 0) + 1
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))

    def notes_by_tag(self, tag: str) -> list[str]:
        tag = tag.lstrip("#")
        return [
            rel for rel, note in self.notes.items()
            if tag in note.tags or tag in note.body_tags
        ]

    # -- CRUD ------------------------------------------------------------
    def create(self, rel_path: str, content: str | None = None) -> Note:
        rel_path = self._normalize_rel(rel_path)
        target = self.root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(rel_path)
        title = target.stem
        content = content if content is not None else self.config.note_template(title)
        target.write_text(content, encoding="utf-8")
        note = parse_note(target.relative_to(self.root), content)
        self.notes[rel_path] = note
        self.reindex()
        return note

    def read(self, rel: str) -> Note:
        return self.notes[rel]

    def write(self, rel: str, body: str, update_modified: bool = True) -> None:
        note = self.notes[rel]
        if update_modified:
            note.frontmatter["modified"] = date.today().isoformat()
        note.body = body
        path = self.root / rel
        path.write_text(note.raw, encoding="utf-8")
        self.notes[rel] = note
        self._dirty.discard(rel)
        self.reindex()

    def write_raw(self, rel: str, text: str) -> None:
        """Write exact editor text, re-parsing frontmatter for the index."""
        path = self.root / rel
        note = parse_note(path.relative_to(self.root), text)
        path.write_text(text, encoding="utf-8")
        self.notes[rel] = note
        self._dirty.discard(rel)
        self.reindex()

    def mark_dirty(self, rel: str) -> None:
        self._dirty.add(rel)

    def is_dirty(self, rel: str) -> bool:
        return rel in self._dirty

    def delete(self, rel: str, clean_links: bool = False) -> None:
        """Move to .trash; optionally downgrade backlinks to plain text."""
        if clean_links:
            title = self.notes[rel].title
            self._downgrade_links(title)
        src = self.root / rel
        dst = self.trash_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        self.notes.pop(rel, None)
        self.reindex()

    def rename(self, rel: str, new_name: str) -> str:
        """Rename note and update every wikilink across the vault."""
        old_note = self.notes[rel]
        old_title = old_note.title
        new_rel = str((Path(rel).parent / (new_name + ".md")).as_posix())
        if new_rel in self.notes and new_rel != rel:
            raise FileExistsError(new_rel)
        new_title = Path(new_name).stem
        # Update links in all notes.
        for other_rel, note in self.notes.items():
            new_body = re.sub(
                r"\[\[" + re.escape(old_title) + r"(?=[\]|#])",
                f"[[{new_title}",
                note.body,
            )
            if new_body != note.body:
                note.body = new_body
                (self.root / other_rel).write_text(note.raw, encoding="utf-8")
        # Move the file itself.
        src = self.root / rel
        dst = self.root / new_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        self.notes.pop(rel, None)
        self.notes[new_rel] = parse_note(dst.relative_to(self.root), dst.read_text(encoding="utf-8"))
        self.reindex()
        return new_rel

    def _downgrade_links(self, title: str) -> None:
        pattern = re.compile(r"\[\[" + re.escape(title) + r"(?=[\]|#])")
        for rel, note in self.notes.items():
            new_body = pattern.sub(title, note.body)
            if new_body != note.body:
                note.body = new_body
                (self.root / rel).write_text(note.raw, encoding="utf-8")

    # -- history ---------------------------------------------------------
    def push_history(self, rel: str) -> None:
        # Truncate forward branch when pushing after a back-navigation.
        if self._history_pos < len(self._history) - 1:
            self._history = self._history[: self._history_pos + 1]
        self._history.append(rel)
        self._history_pos = len(self._history) - 1

    def history_back(self) -> str | None:
        if self._history_pos > 0:
            self._history_pos -= 1
            return self._history[self._history_pos]
        return None

    def history_forward(self) -> str | None:
        if self._history_pos < len(self._history) - 1:
            self._history_pos += 1
            return self._history[self._history_pos]
        return None

    @staticmethod
    def _normalize_rel(rel: str) -> str:
        rel = rel.replace("\\", "/")
        if not rel.endswith(".md"):
            rel += ".md"
        return rel.lstrip("/")
