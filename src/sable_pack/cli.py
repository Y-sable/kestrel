from __future__ import annotations

import argparse
from pathlib import Path

from .packer import pack_repository


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sable-pack",
        description="Pack a repository into a token-budgeted LLM context Markdown file.",
    )
    p.add_argument("path", nargs="?", default=".", help="Repository path (default: .)")
    p.add_argument("--max-tokens", type=int, default=32000, help="Token budget (default: 32000)")
    p.add_argument("--signatures-only", action="store_true", help="Compress Python files to AST signatures & docstrings")
    p.add_argument("--out", help="Output Markdown path (prints summary if omitted)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    res = pack_repository(
        Path(args.path),
        max_tokens=args.max_tokens,
        signatures_only=args.signatures_only,
    )
    if args.out:
        Path(args.out).write_text(res.markdown, encoding="utf-8")
        print(f"Packed {len(res.included)} files (~{res.total_tokens:,} / {res.budget:,} tokens) -> {args.out}")
    else:
        print(f"Packed {len(res.included)} files (~{res.total_tokens:,} / {res.budget:,} tokens), skipped {len(res.skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
