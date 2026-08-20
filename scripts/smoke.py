"""Domain-layer smoke test: run with `py scripts/smoke.py` from repo root.

Validates note parsing, wikilink index, search, and vault CRUD without
launching the TUI.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knote.config import Config
from knote.note import parse_note, parse_wikilinks, extract_tags
from knote.vault import Vault


def main() -> int:
    # 1. Note parsing
    text = """---
created: 2026-08-12
tags: [ml, math]
aliases: [ML 笔记]
---

# 机器学习笔记

机器学习是[[人工智能]]的一个分支，其核心算法依赖[[梯度下降]]。
标签见 #ml/dl 与 #math。
"""
    note = parse_note(Path("ml/机器学习笔记.md"), text)
    assert note.title == "机器学习笔记", note.title
    assert note.tags == ["ml", "math"], note.tags
    assert note.aliases == ["ML 笔记"]
    assert note.outlinks == ["人工智能", "梯度下降"], note.outlinks
    assert extract_tags(note.body) == ["ml/dl", "math"], extract_tags(note.body)
    refs = parse_wikilinks("见[[反向传播|BP]]和[[梯度下降#推导]]")
    assert refs[0].target == "反向传播" and refs[0].display == "BP"
    assert refs[1].target == "梯度下降" and refs[1].section == "推导"
    print("ok: note parsing")

    # 2. Vault + link index
    root = Path(__file__).resolve().parents[1] / ".smoke-vault"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    vault = Vault(root, Config.load(root))
    vault.create("ml/机器学习笔记.md", "---\ncreated: 2026-08-12\ntags: [ml]\naliases: [ML笔记]\n---\n\n# 机器学习笔记\n")
    vault.create("ml/梯度下降.md")
    vault.create("ai/人工智能.md")

    ml = "ml/机器学习笔记.md"
    vault.write(ml, "机器学习依赖[[梯度下降]]，属于[[人工智能]]分支。\n#math")
    vault.write("ml/梯度下降.md", "见[[机器学习笔记|ML]]。")
    vault.write("ai/人工智能.md", "被[[机器学习笔记]]引用。\n#ai")

    assert vault.links.inlinks_of("机器学习笔记") == ["ai/人工智能.md", "ml/梯度下降.md"], \
        vault.links.inlinks_of("机器学习笔记")
    assert vault.links.inlinks_of("梯度下降") == [ml]
    assert "人工智能" in vault.links.outlinks_of(ml)
    # alias resolution
    assert vault.links.resolve("ML笔记") == "机器学习笔记"
    assert vault.links.note_path("ML笔记") is not None

    # 3. Search
    hits = vault.search.search("梯度下降", k=3)
    assert hits and hits[0][0] == "ml/梯度下降.md", hits

    # 4. Rename updates links
    vault.rename("ml/梯度下降.md", "梯度下降法")
    assert "梯度下降法" in vault.read(ml).body
    assert vault.links.exists("梯度下降法")

    # 5. Delete moves to trash
    vault.delete("ai/人工智能.md")
    assert not (root / "ai/人工智能.md").exists()
    assert (root / ".trash/ai/人工智能.md").exists()

    # 6. Tags index
    tags = dict(vault.tags_index())
    assert tags.get("math") == 1, tags

    shutil.rmtree(root, ignore_errors=True)
    print("ok: vault / links / search / crud")
    return 0


if __name__ == "__main__":
    sys.exit(main())
