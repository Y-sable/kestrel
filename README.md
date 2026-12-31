# kestrel

**1-command LLM context packer with priority ranking, token-budget enforcement, and Python AST signature compression.**

## Features
- **Priority-First Packing:** Automatically ranks `README.md`, `pyproject.toml`, and `src/`/`rtl/` files ahead of secondary files.
- **Hard Token Budget (`--max-tokens`):** Never overflows your context window; falls back to AST-compressed Python signatures when a full file exceeds remaining budget.
- **AST Compression (`--signatures-only`):** Strips function bodies via Python `ast` while preserving imports, type signatures, and docstrings.
- **Optional TypeScript/TSX Compression:** With the `typescript` extra, tree-sitter strips known function and method bodies while preserving declarations and imports. Files with parse errors or no compatible parser stay unchanged.

## Install & Usage

```bash
pip install -e ".[dev]"

# Pack repository within a 16k token budget
kestrel . --max-tokens 16000 --out context.md

# Compress Python files to AST signatures & docstrings
kestrel . --signatures-only --out signatures.md

# Also compress TypeScript and TSX signatures
pip install -e ".[typescript]"
kestrel . --signatures-only --out signatures.md
```

## License

MIT License. Copyright (c) 2026 Taki Al Zaki.
