"""Chat sessions and RAG pipeline (BM25 retrieval + LLM generation)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import AsyncIterator

from .config import Config
from .llm import LLMClient, LLMError
from .vault import Vault


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str
    citations: list[str] = field(default_factory=list)
    manual_refs: list[str] = field(default_factory=list)


@dataclass
class ChatSession:
    title: str
    messages: list[ChatMessage] = field(default_factory=list)

    @property
    def rounds(self) -> int:
        return sum(1 for m in self.messages if m.role == "user")


class ChatManager:
    def __init__(self, vault: Vault, config: Config) -> None:
        self.vault = vault
        self.config = config
        self.llm = LLMClient(config)
        self.sessions: list[ChatSession] = []
        self.current: ChatSession | None = None
        self.last_retrieval: list[tuple[str, float, str]] = []  # (rel, score, source)

    def new_session(self, title: str | None = None) -> ChatSession:
        session = ChatSession(title=title or "新会话")
        self.sessions.append(session)
        self.current = session
        return session

    def ensure_session(self) -> ChatSession:
        if self.current is None:
            return self.new_session()
        return self.current

    # -- retrieval -------------------------------------------------------
    def retrieve(self, query: str, k: int | None = None) -> list[tuple[str, float, str]]:
        """BM25 retrieval over the vault. Returns (rel_path, score, source)."""
        k = k if k is not None else int(self.config.llm.get("top_k", 5))
        hits = self.vault.search.search(query, k=k)
        return [(rel, score, "bm25") for rel, score in hits]

    def build_context(self, hits: list[tuple[str, float, str]]) -> str:
        parts = []
        for rel, score, _src in hits:
            note = self.vault.notes.get(rel)
            if note is None:
                continue
            snippet = note.body.strip()[:1200]
            parts.append(f"【笔记：{note.title} ({rel})，相关度 {score:.2f}】\n{snippet}")
        return "\n\n".join(parts)

    # -- generation ------------------------------------------------------
    async def respond(
        self,
        query: str,
        manual_refs: list[str] | None = None,
        on_status: callable = None,
    ) -> AsyncIterator[str]:
        """Yield assistant text chunks; final chunk is the full response."""
        session = self.ensure_session()
        manual_refs = manual_refs or []

        # 1. retrieve (auto) + manual refs
        auto_enabled = bool(self.config.llm.get("auto_retrieve", True))
        hits: list[tuple[str, float, str]] = []
        if auto_enabled and query.strip():
            hits = self.retrieve(query)
        # Manual refs are forced in, regardless of top-k.
        for ref in manual_refs:
            if ref not in {h[0] for h in hits}:
                hits.insert(0, (ref, 1.0, "manual"))
        self.last_retrieval = hits

        if on_status:
            on_status("retrieving" if hits else "thinking")

        session.messages.append(ChatMessage(role="user", content=query, manual_refs=manual_refs))

        if not self.llm.ready:
            text = "⚠️ LLM 未配置。请设置 api_key（KNOTE_API_KEY 或配置 [llm]）后重试。"
            yield text
            session.messages.append(ChatMessage(role="assistant", content=text, citations=[h[0] for h in hits]))
            return

        # 2. assemble messages
        system = (
            "你是 knote 知识库助手。请基于提供的笔记片段回答，"
            "并用 [[笔记名]] 引用相关笔记。若片段不足，可补充通用知识并说明。"
        )
        if hits:
            context = self.build_context(hits)
            system += f"\n\n可参考的笔记片段：\n{context}"

        history = [
            {"role": m.role, "content": m.content}
            for m in session.messages[:-1]
        ]
        messages = [{"role": "system", "content": system}] + history + [{"role": "user", "content": query}]

        if on_status:
            on_status("thinking")

        # 3. stream
        full = ""
        try:
            async for chunk in self.llm.stream_chat(messages):
                full += chunk
                yield chunk
        except LLMError as exc:
            full = f"⚠️ {exc}"
            yield full

        if on_status:
            on_status("ready")
        citations = [h[0] for h in hits]
        session.messages.append(ChatMessage(role="assistant", content=full, citations=citations))

    # -- persistence -----------------------------------------------------
    def save_reply_as_note(self, reply: ChatMessage, title: str | None = None) -> str:
        """Persist an assistant reply as a new note; returns rel path."""
        name = (title or self._slug(reply.content)).strip() or "chat-reply"
        rel = f"chat/{name}.md"
        # Collect wikilinks referenced in the reply.
        links = set(re.findall(r"\[\[([^\[\]]+)\]\]", reply.content))
        body = reply.content + "\n\n"
        if reply.citations:
            body += "## 引用\n" + "\n".join(f"- [[{c.rsplit('/', 1)[-1].removesuffix('.md')}]]" for c in reply.citations) + "\n"
        fm_tags = list(links)
        content = (
            f"---\ncreated: {__import__('datetime').date.today().isoformat()}\n"
            f"source: chat\n"
            f"tags: {fm_tags!r}\n---\n\n# {name}\n\n{body}"
        )
        note = self.vault.create(rel, content)
        return note.path.as_posix()

    @staticmethod
    def _slug(text: str, limit: int = 24) -> str:
        text = re.sub(r"[\[\]#|*/\\]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:limit] or "chat"
