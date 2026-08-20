"""Command registry: canonical command list for palette, help and CLI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Command:
    name: str
    description: str
    args_hint: str = ""
    handler: Callable | None = None

    @property
    def label(self) -> str:
        return self.name


# Handlers are bound to a KnoteApp at runtime; the registry below is the
# canonical catalogue. A missing handler means "not yet implemented".
BUILTIN_COMMANDS: list[Command] = [
    Command(":new", "新建笔记", "[path]"),
    Command(":rename", "重命名并全库更新链接", "<name>"),
    Command(":delete", "删除当前笔记", ""),
    Command(":sort", "切换排序（name/mtime/links）", "<mode>"),
    Command(":meta", "编辑当前笔记 frontmatter", ""),
    Command(":tags", "标签管理浮层", ""),
    Command(":chat", "进入对话视图", ""),
    Command(":chat-new", "开启新会话", ""),
    Command(":chat-list", "会话列表", ""),
    Command(":chat-save", "会话归档为笔记", ""),
    Command(":reindex", "重建搜索与链接索引", ""),
    Command(":orphans", "扫描悬空链接", ""),
    Command(":vault", "切换 Vault", "<path>"),
    Command(":set", "修改配置", "<key> <value>"),
    Command(":help", "帮助视图", ""),
    Command(":q", "退出", ""),
]

COMMAND_MAP: dict[str, Command] = {c.name.lstrip(":"): c for c in BUILTIN_COMMANDS}


class CommandRegistry:
    def __init__(self) -> None:
        self.commands: list[Command] = list(BUILTIN_COMMANDS)

    def all(self) -> list[Command]:
        return self.commands

    def match(self, query: str) -> list[Command]:
        q = query.lstrip(":").casefold()
        if not q:
            return list(self.commands)
        scored: list[tuple[int, Command]] = []
        for c in self.commands:
            name = c.name.lstrip(":").casefold()
            desc = c.description.casefold()
            if name.startswith(q):
                score = 0
            elif q in name:
                score = 1
            elif q in desc:
                score = 2
            else:
                continue
            scored.append((score, c))
        scored.sort(key=lambda kv: (kv[0], kv[1].name))
        return [c for _, c in scored]

    def get(self, name: str) -> Command | None:
        return COMMAND_MAP.get(name.lstrip(":"))
