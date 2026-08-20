"""Headless UI smoke test using Textual's run_test pilot."""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knote.app import KnoteApp
from knote.config import Config
from knote.vault import Vault


async def main() -> int:
    root = Path(__file__).resolve().parents[1] / ".smoke-ui"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)

    vault = Vault(root, Config.load(root))
    vault.create("ml/机器学习.md", "---\ntags: [ml]\n---\n\n# 机器学习\n\n依赖[[梯度下降]]。\n")
    vault.create("ml/梯度下降.md", "# 梯度下降\n\n见[[机器学习|ML]]。\n")

    app = KnoteApp(vault_path=root, config=Config.load(root))
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.mode == "NORMAL", app.mode
        assert app.screen.__class__.__name__ == "NoteScreen", app.screen.__class__.__name__

        # open a note
        app.open_note("ml/机器学习.md")
        await pilot.pause()
        assert app.current_note == "ml/机器学习.md"

        # enter INSERT and exit
        await pilot.press("i")
        await pilot.pause()
        assert app.mode == "INSERT", app.mode
        await pilot.press("escape")
        await pilot.pause()
        assert app.mode == "NORMAL", app.mode

        # command palette
        await pilot.press("ctrl+p")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "CommandPalette", app.screen.__class__.__name__
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NoteScreen"

        # chat view toggle
        await pilot.press("ctrl+l")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "ChatScreen", app.screen.__class__.__name__
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen.__class__.__name__ == "NoteScreen"

        print("ok: ui smoke (mount / note / insert / palette / chat)")

    shutil.rmtree(root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
