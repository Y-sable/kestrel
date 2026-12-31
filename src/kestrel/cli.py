from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from .packer import pack_repository


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kestrel",
        description="Pack a repository into a token-budgeted LLM context Markdown or JSON file.",
    )
    p.add_argument("path", nargs="?", default=".", help="Repository path (default: .)")
    p.add_argument("--max-tokens", type=int, default=32000, help="Token budget (default: 32000)")
    p.add_argument("--signatures-only", action="store_true", help="Compress Python files and TypeScript/TSX with the optional typescript extra")
    p.add_argument("--encoding", help="Optional tiktoken encoding (e.g. cl100k_base, o200k_base)")
    p.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format")
    p.add_argument("--out", help="Output path (prints summary if omitted)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    res = pack_repository(
        Path(args.path),
        max_tokens=args.max_tokens,
        signatures_only=args.signatures_only,
        encoding=args.encoding,
    )
    payload = (
        json.dumps(
            {
                "total_tokens": res.total_tokens,
                "budget": res.budget,
                "included": [asdict(f) for f in res.included],
                "skipped": res.skipped,
            },
            indent=2,
        )
        if args.format == "json"
        else res.markdown
    )
    if args.out:
        Path(args.out).write_text(payload, encoding="utf-8")
        print(f"Packed {len(res.included)} files (~{res.total_tokens:,} / {res.budget:,} tokens) -> {args.out}")
    else:
        print(f"Packed {len(res.included)} files (~{res.total_tokens:,} / {res.budget:,} tokens), skipped {len(res.skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
