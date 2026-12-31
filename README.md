# sable-pack

**1-command LLM context packer with priority ranking, token-budget enforcement, and Python AST signature compression.**

## Features
- **Priority-First Packing:** Automatically ranks `README.md`, `pyproject.toml`, and `src/`/`rtl/` files ahead of secondary files.
- **Hard Token Budget (`--max-tokens`):** Never overflows your context window; falls back to AST-compressed Python signatures when a full file exceeds remaining budget.
- **AST Compression (`--signatures-only`):** Strips function bodies via Python `ast` while preserving imports, type signatures, and docstrings.

## Install & Usage

```bash
pip install -e ".[dev]"

# Pack repository within a 16k token budget
sable-pack . --max-tokens 16000 --out context.md

# Compress Python files to AST signatures & docstrings
sable-pack . --signatures-only --out signatures.md
```

## License

MIT License. Copyright (c) 2026 Taki Al Zaki.
