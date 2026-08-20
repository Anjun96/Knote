"""CLI entry point.

Running ``knote`` with no arguments launches the TUI.  Subcommands expose
scriptable equivalents of TUI operations (see design doc §9.3).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def default_vault_path() -> Path:
    env = os.environ.get("KNOTE_VAULT")
    if env:
        return Path(env).expanduser()
    return Path.home() / "knote-vault"


def _load_vault(path: str | None):
    from .config import Config
    from .vault import Vault

    root = Path(path).expanduser() if path else default_vault_path()
    vault = Vault(root, Config.load(root))
    vault.scan()
    return vault


def _cmd_new(args) -> int:
    vault = _load_vault(args.vault)
    rel = args.path
    try:
        note = vault.create(rel)
    except FileExistsError:
        print(f"error: note already exists: {rel}", file=sys.stderr)
        return 1
    print(f"created {note.path}")
    return 0


def _cmd_search(args) -> int:
    vault = _load_vault(args.vault)
    for rel, score in vault.search.search(args.query, k=10):
        print(f"{score:.3f}\t{rel}")
    return 0


def _cmd_backlinks(args) -> int:
    vault = _load_vault(args.vault)
    for rel in vault.links.inlinks_of(args.name):
        print(rel)
    return 0


def _cmd_reindex(args) -> int:
    vault = _load_vault(args.vault)
    vault.reindex()
    print(f"indexed {len(vault.notes)} notes")
    return 0


def _cmd_list(args) -> int:
    vault = _load_vault(args.vault)
    for rel in sorted(vault.notes):
        print(rel)
    return 0


def _vault_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--vault", help="path to vault (default: $KNOTE_VAULT or ~/knote-vault)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="knote", description="Terminal Knowledge Base + LLM")
    parser.add_argument("--vault", help="path to vault (default: $KNOTE_VAULT or ~/knote-vault)")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("new", help="create a note")
    p.add_argument("path")
    _vault_arg(p)
    p.set_defaults(func=_cmd_new)

    p = sub.add_parser("search", help="full-text search")
    p.add_argument("query")
    _vault_arg(p)
    p.set_defaults(func=_cmd_search)

    p = sub.add_parser("backlinks", help="list notes linking to a title")
    p.add_argument("name")
    _vault_arg(p)
    p.set_defaults(func=_cmd_backlinks)

    p = sub.add_parser("reindex", help="rebuild index")
    _vault_arg(p)
    p.set_defaults(func=_cmd_reindex)

    p = sub.add_parser("list", help="list all notes")
    _vault_arg(p)
    p.set_defaults(func=_cmd_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command:
        return args.func(args)

    # No subcommand -> launch the TUI.
    from .app import KnoteApp
    from .config import Config

    root = Path(args.vault).expanduser() if args.vault else default_vault_path()
    app = KnoteApp(vault_path=root, config=Config.load(root))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
