"""Note model: frontmatter parsing, wikilink/tag extraction."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# [[name]], [[name|alias]], [[name#section]], [[name#section|alias]]
WIKILINK_RE = re.compile(r"\[\[([^\[\]]+)\]\]")
# A tag starts at a word boundary (not preceded by a word char) and is not
# itself part of a URL or heading marker.
TAG_RE = re.compile(r"(?<![\w#])#([\w][\w\-/]*)")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)

IGNORED_DIRS = {".git", ".trash", ".knote", ".obsidian", "node_modules"}


@dataclass
class LinkRef:
    """A parsed wikilink reference."""

    target: str  # canonical note name (no alias/section)
    display: str | None = None
    section: str | None = None
    raw: str = ""


@dataclass
class Note:
    path: Path  # relative to vault root
    title: str
    frontmatter: dict = field(default_factory=dict)
    body: str = ""  # content without frontmatter

    @property
    def raw(self) -> str:
        """Full file content (frontmatter + body)."""
        if not self.frontmatter:
            return self.body
        fm = yaml.safe_dump(self.frontmatter, allow_unicode=True, sort_keys=False, default_flow_style=False)
        return f"---\n{fm}---\n{self.body}"

    @property
    def tags(self) -> list[str]:
        fm_tags = self.frontmatter.get("tags") or []
        if isinstance(fm_tags, str):
            fm_tags = [t.strip() for t in fm_tags.split(",") if t.strip()]
        return [str(t).lstrip("#") for t in fm_tags]

    @property
    def aliases(self) -> list[str]:
        al = self.frontmatter.get("aliases") or []
        if isinstance(al, str):
            return [al]
        return [str(a) for a in al]

    @property
    def outlinks(self) -> list[str]:
        return [ref.target for ref in parse_wikilinks(self.body)]

    @property
    def body_tags(self) -> list[str]:
        return extract_tags(self.body)

    def word_count(self) -> int:
        return len(re.findall(r"\S+", self.body))

    def with_body(self, body: str) -> "Note":
        self.body = body
        return self


def parse_wikilinks(text: str) -> list[LinkRef]:
    """Extract ordered wikilink references from text."""
    refs: list[LinkRef] = []
    for m in WIKILINK_RE.finditer(text):
        inner = m.group(1).strip()
        if not inner:
            continue
        display = None
        section = None
        target = inner
        if "|" in inner:
            target, display = inner.split("|", 1)
        if "#" in target:
            target, section = target.split("#", 1)
        target = target.strip()
        if not target:
            continue
        refs.append(LinkRef(target=target, display=display.strip() if display else None,
                            section=section.strip() if section else None, raw=inner))
    return refs


def extract_tags(text: str) -> list[str]:
    seen: list[str] = []
    for m in TAG_RE.finditer(text):
        tag = m.group(1)
        if tag not in seen:
            seen.append(tag)
    return seen


def parse_note(path: Path, text: str) -> Note:
    fm: dict = {}
    body = text
    m = FRONTMATTER_RE.match(text)
    if m:
        raw_fm = m.group(1)
        body = text[m.end():]
        try:
            loaded = yaml.safe_load(raw_fm)
            if isinstance(loaded, dict):
                fm = loaded
        except Exception:
            fm = {}
    title = fm.get("title") or path.stem
    if not isinstance(title, str):
        title = path.stem
    return Note(path=path, title=title, frontmatter=fm, body=body)


def render_title(body: str, fallback: str) -> str:
    """First H1 heading in body, else fallback."""
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback
