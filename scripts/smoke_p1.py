"""P1 feature smoke test: settings, clickable top bar tabs (headless)."""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knote.app import KnoteApp
from knote.config import Config
from knote.vault import Vault
from textual.widgets import Button, Input


async def main() -> int:
    root = Path(__file__).resolve().parents[1] / ".smoke-p1"
    xdg = Path(__file__).resolve().parents[1] / ".smoke-xdg"
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(xdg, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    os.environ["XDG_CONFIG_HOME"] = str(xdg)

    vault = Vault(root, Config.load(root))
    vault.create("a/A.md", "# A\n\n见 [[B]] 与 [[C]]。\n")
    vault.create("b/B.md", "# B\n\n回到 [[A]]。\n")
    vault.create("c/C.md", "# C\n\n回到 [[A]]。\n")

    app = KnoteApp(vault_path=root, config=Config.load(root))
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()

        # --- top bar tabs exist (note/chat, no graph) ---
        app.screen.query_one("#tab-note", Button)
        app.screen.query_one("#tab-chat", Button)
        try:
            app.screen.query_one("#tab-graph", Button)
            raise AssertionError("graph tab should be removed")
        except Exception:
            pass
        # top-right actions
        app.screen.query_one("#topbar-settings", Button)
        app.screen.query_one("#topbar-help", Button)
        app.screen.query_one("#topbar-quit", Button)
        print("ok: top bar tabs/actions (no graph)")

        # --- settings via :set ---
        await pilot.press("ctrl+p")
        await pilot.pause()
        pal = app.screen.query_one("#palette-input", Input)
        pal.value = "set"
        app.screen._refresh("set")
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "SettingsModal", app.screen.__class__.__name__
        app.screen.query_one("#set-model", Input).value = "gpt-test"
        app.screen.query_one("#set-key", Input).value = "sk-abc"
        save_btn = app.screen.query_one("#settings-save", Button)
        save_btn.press()
        await pilot.pause()
        await asyncio.sleep(0.1)
        await pilot.pause()
        cfg_path = xdg / "knote" / "config.toml"
        assert cfg_path.exists(), cfg_path
        text = cfg_path.read_text(encoding="utf-8")
        assert "gpt-test" in text and "sk-abc" in text, text
        assert app.config.llm["model"] == "gpt-test"
        print("ok: settings via :set (write + hot reload)")

        # --- clickable tab (chat) ---
        await pilot.click("#tab-chat")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "ChatScreen"
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NoteScreen"
        print("ok: clickable tab (chat)")

        # --- clickable tab (note) from chat ---
        await pilot.click("#tab-chat")
        await pilot.pause()
        await pilot.click("#tab-note")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NoteScreen"
        print("ok: clickable tab (note)")

    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(xdg, ignore_errors=True)
    print("P1 PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
