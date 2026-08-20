"""Bidirectional link index (outlinks / inlinks / alias resolution)."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .note import Note


class LinkIndex:
    """Maps between note paths, wikilink targets and aliases.

    * ``outlinks``: path (str) -> ordered list of target names referenced.
    * ``inlinks``:  normalized target name -> set of paths linking to it.
    * ``aliases``:  normalized alias -> canonical note title.
    * ``titles``:   normalized title -> note path (for resolution).
    """

    def __init__(self) -> None:
        self.outlinks: dict[str, list[str]] = defaultdict(list)
        self.inlinks: dict[str, set[str]] = defaultdict(set)
        self.titles: dict[str, Path] = {}
        self.aliases: dict[str, str] = {}

    @staticmethod
    def _norm(name: str) -> str:
        return name.strip().casefold()

    @staticmethod
    def _p(path: str | Path) -> str:
        """Normalize a note path to a forward-slash string key."""
        if isinstance(path, Path):
            return path.as_posix()
        return str(path).replace("\\", "/")

    def rebuild(self, notes: list[Note]) -> None:
        self.outlinks.clear()
        self.inlinks.clear()
        self.titles.clear()
        self.aliases.clear()

        for note in notes:
            key = self._norm(note.title)
            self.titles[key] = note.path
            for alias in note.aliases:
                self.aliases[self._norm(alias)] = note.title

        # Second pass: build outlinks/inlinks, resolving aliases to titles.
        for note in notes:
            rel = self._p(note.path)
            targets: list[str] = []
            for target in note.outlinks:
                canonical = self.resolve(target)
                targets.append(canonical)
                self.inlinks[self._norm(canonical)].add(rel)
            self.outlinks[rel] = targets

    def resolve(self, name: str) -> str:
        """Resolve a wikilink target to its canonical title (or keep as-is)."""
        key = self._norm(name)
        if key in self.titles:
            return self.titles[key].stem
        if key in self.aliases:
            return self.aliases[key]
        return name

    def note_path(self, name: str) -> Path | None:
        """Resolve a wikilink target to a note path, if it exists."""
        key = self._norm(name)
        if key in self.titles:
            return self.titles[key]
        if key in self.aliases:
            canonical = self.aliases[key]
            return self.titles.get(self._norm(canonical))
        return None

    def exists(self, name: str) -> bool:
        return self.note_path(name) is not None

    def outlinks_of(self, path: str | Path) -> list[str]:
        return self.outlinks.get(self._p(path), [])

    def inlinks_of(self, title: str) -> list[str]:
        return sorted(self.inlinks.get(self._norm(title), []))

    def orphan_links(self) -> dict[str, set[str]]:
        """Dangling targets -> set of source paths."""
        orphans: dict[str, set[str]] = defaultdict(set)
        for path, targets in self.outlinks.items():
            for target in targets:
                if not self.exists(target):
                    orphans[target].add(path)
        return dict(orphans)
