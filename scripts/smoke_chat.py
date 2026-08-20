"""Chat-layer smoke test (offline, no LLM): retrieval + context + offline reply."""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knote.chat import ChatManager, ChatMessage
from knote.config import Config
from knote.vault import Vault


def main() -> int:
    root = Path(__file__).resolve().parents[1] / ".smoke-chat"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)

    config = Config.load(root)
    config.llm["api_key"] = None  # force offline for deterministic test
    config.llm["base_url"] = None
    vault = Vault(root, config)
    vault.create("ml/梯度下降.md", "# 梯度下降\n\n梯度下降是优化损失函数的核心算法。\n")
    vault.create("ml/反向传播.md", "# 反向传播\n\n反向传播用于计算梯度。\n")

    chat = ChatManager(vault, config)

    # retrieval (BM25)
    hits = chat.retrieve("损失函数")
    assert hits and hits[0][0] == "ml/梯度下降.md", hits
    ctx = chat.build_context(hits)
    assert "梯度下降" in ctx, ctx

    # offline respond yields a notice and records citations
    async def run():
        chunks = []
        async for c in chat.respond("解释梯度下降"):
            chunks.append(c)
        return "".join(chunks)

    text = asyncio.run(run())
    assert "LLM 未配置" in text, text
    session = chat.ensure_session()
    assert len(session.messages) == 2  # user + assistant
    assert session.messages[-1].citations, session.messages[-1].citations

    # save reply as note
    reply = ChatMessage(role="assistant", content="梯度下降见 [[反向传播]]。", citations=["ml/梯度下降.md"])
    rel = chat.save_reply_as_note(reply, title="回复-梯度下降")
    assert rel in vault.notes, rel
    assert "source: chat" in vault.notes[rel].raw

    shutil.rmtree(root, ignore_errors=True)
    print("ok: chat retrieval / offline reply / save-as-note")
    return 0


if __name__ == "__main__":
    sys.exit(main())
