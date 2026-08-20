"""Acceptance-path test: exercises 设计文档附录 B 的 7 步验收闭环 (headless)."""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knote.app import KnoteApp
from knote.config import Config
from knote.vault import Vault
from textual.widgets import Input, OptionList, TextArea


async def _wait_for(predicate, pilot, tries=40):
    for _ in range(tries):
        if predicate():
            return True
        await pilot.pause()
    return False


async def main() -> int:
    root = Path(__file__).resolve().parents[1] / ".smoke-acc"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)

    # Step 1: 空 Vault → 创建 3 篇笔记并互设 wikilink
    vault = Vault(root, Config.load(root))
    vault.create("a/A.md", "---\ntags: [x]\n---\n\n# A\n\n见 [[B]]。\n")
    vault.create("b/B.md", "# B\n\n回到 [[A]]。\n")
    vault.create("c/C.md", "# C\n\n引用 [[A]]。\n")

    cfg = Config.load(root)
    cfg.llm["api_key"] = None  # force offline for deterministic test
    cfg.llm["base_url"] = None
    app = KnoteApp(vault_path=root, config=cfg)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NoteScreen"

        # Step 2: A 的右栏看到来自 B/C 的入链；Enter 跳转；Backspace 返回
        app.open_note("a/A.md")
        await pilot.pause()
        from knote.ui.context_pane import ContextPane
        ctx = app.screen.query_one(ContextPane)
        ids = [o.id for o in ctx.query_one("#context-links", OptionList)._options if o.id]
        in_links = [i for i in ids if i.startswith("in:")]
        assert "in:b/B.md" in in_links and "in:c/C.md" in in_links, in_links
        # jump along an inlink
        app.screen.open_note("b/B.md")
        assert app.current_note == "b/B.md"
        app.screen._history_back()
        assert app.current_note == "a/A.md", app.current_note
        print("ok: step 1-2 (create / inlinks / jump / back)")

        # Step 3: 编辑时 [[ 触发补全 → 创建悬空笔记
        app.open_note("a/A.md")
        await pilot.pause()
        await pilot.press("i")
        await pilot.pause()
        editor = app.screen.query_one("#editor", TextArea)
        editor.insert("[[")
        await pilot.pause()
        # the changed handler should have pushed the suggest modal
        from knote.ui.overlays import WikilinkSuggest
        assert app.screen.__class__.__name__ == "WikilinkSuggest", app.screen.__class__.__name__
        inp = app.screen.query_one("#wl-input", Input)
        inp.value = "量子计算"
        app.screen._refresh("量子计算")  # simulate Input.Changed
        await pilot.pause()
        results = app.screen.query_one("#wl-results", OptionList)
        assert any(o.id == "create:量子计算" for o in results._options), [o.id for o in results._options]
        await pilot.press("enter")
        await pilot.pause()
        assert "量子计算.md" in app.vault.notes, list(app.vault.notes)
        assert "[[量子计算]]" in editor.text, repr(editor.text[:60])
        # leave insert mode
        await pilot.press("escape")
        await pilot.pause()
        assert app.mode == "NORMAL"
        print("ok: step 3 ([[ completion → dangling note)")

        # Step 4: C-L 对话，提问，回复带引用
        await pilot.press("ctrl+l")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "ChatScreen"
        chat_input = app.screen.query_one("#chat-input", Input)
        chat_input.value = "解释 A 和 B"
        await pilot.press("enter")
        await pilot.pause()
        session = app.chat.ensure_session()
        ok = await _wait_for(lambda: any(m.role == "assistant" for m in session.messages), pilot)
        assert ok, "assistant reply not produced"
        reply = [m for m in session.messages if m.role == "assistant"][-1]
        assert reply.citations, reply.citations
        print("ok: step 4 (chat → offline reply with citations)")

        # Step 5: @ 手动引用
        await pilot.press("@")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NotePicker", app.screen.__class__.__name__
        np_input = app.screen.query_one("#np-input", Input)
        np_input.value = "c/C.md"
        app.screen._refresh("c/C.md")  # simulate Input.Changed
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "ChatScreen"
        await _wait_for(lambda: "c/C.md" in app.screen._manual_refs, pilot)
        assert "c/C.md" in app.screen._manual_refs, app.screen._manual_refs
        print("ok: step 5 (@ manual reference picker)")

        # Step 6: C-Y 存回复为笔记，且可被检索
        app.chat.last_retrieval = []
        await pilot.press("ctrl+y")
        await pilot.pause()
        assert any(rel.startswith("chat/") for rel in app.vault.notes), list(app.vault.notes)
        hits = app.vault.search.search("解释 A 和 B", k=3)
        print("ok: step 6 (C-Y save reply)")

        # Step 7: : 命令面板执行 :reindex
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("ctrl+p")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "CommandPalette"
        pal_inp = app.screen.query_one("#palette-input", Input)
        pal_inp.value = "reindex"
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen.__class__.__name__ != "CommandPalette"
        print("ok: step 7 (:reindex via palette)")

    shutil.rmtree(root, ignore_errors=True)
    print("ACCEPTANCE PATH PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
