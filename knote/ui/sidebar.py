"""Left navigation sidebar: the vault note tree."""
from __future__ import annotations

from textual.widgets import Tree

from ..vault import Vault


class Sidebar(Tree):
    """Directory tree of notes. Each leaf's ``data`` holds its rel path."""

    def __init__(self) -> None:
        super().__init__("📁 笔记", id="sidebar")
        self.show_root = True
        self.guide_depth = 3

    @property
    def vault(self) -> Vault:
        return self.app.vault

    def refresh_tree(self) -> None:
        self.clear()
        tree = self.vault.tree()
        root = self.root
        root.label = "📁 笔记"
        self._add_level(root, tree)

    def _add_level(self, parent, node: dict) -> None:
        for name in sorted(node.get("dirs", {})):
            sub = node["dirs"][name]
            branch = parent.add(name, expand=False)
            self._add_level(branch, sub)
        for rel in sorted(node.get("files", [])):
            label = rel.rsplit("/", 1)[-1]
            parent.add_leaf(label, data=rel)

    @property
    def selected_rel(self) -> str | None:
        if self.cursor_node is not None and self.cursor_node.data is not None:
            return self.cursor_node.data
        return None
