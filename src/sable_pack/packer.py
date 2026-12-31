from __future__ import annotations

import ast
from dataclasses import dataclass
import fnmatch
import math
from pathlib import Path

SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", "dist", "build", ".mypy_cache", ".ruff_cache",
}

SKIP_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".docx",
    ".zip", ".tar", ".gz", ".exe", ".dll", ".so", ".pyc", ".vvp", ".vcd",
}


@dataclass
class PackedFile:
    rel_path: str
    tokens: int
    compressed: bool
    content: str


@dataclass
class PackResult:
    included: list[PackedFile]
    skipped: list[str]
    total_tokens: int
    budget: int
    markdown: str


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (~4 chars/token, clamped >= 1 for non-empty)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _load_gitignore(root: Path) -> list[str]:
    gi = root / ".gitignore"
    if not gi.is_file():
        return []
    return [
        line.strip()
        for line in gi.read_text(encoding="utf-8", errors="ignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _is_ignored(rel: str, patterns: list[str]) -> bool:
    for pat in patterns:
        clean = pat.rstrip("/")
        if fnmatch.fnmatch(rel, clean) or fnmatch.fnmatch(Path(rel).name, clean):
            return True
    return False


def _priority_score(rel: str) -> tuple[int, str]:
    name = Path(rel).name.lower()
    if name in ("readme.md", "pyproject.toml", "package.json", "cargo.toml"):
        return (0, rel)
    if rel.startswith(("src/", "rtl/", "lib/", "app/")):
        return (1, rel)
    if rel.startswith(("tests/", "tb/")):
        return (2, rel)
    return (3, rel)


def compress_python_signatures(text: str) -> str:
    """Compress a Python module to imports, class/function signatures, and docstrings."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text

    out: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            out.append(ast.unparse(node))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node)
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            args = ast.unparse(node.args)
            ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
            out.append(f"{prefix} {node.name}({args}){ret}:")
            out.append(f'    """{doc}"""' if doc else "    ...")
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node)
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            out.append(f"class {node.name}({bases}):" if bases else f"class {node.name}:")
            if doc:
                out.append(f'    """{doc}"""')
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for m in methods:
                args = ast.unparse(m.args)
                ret = f" -> {ast.unparse(m.returns)}" if m.returns else ""
                out.append(f"    def {m.name}({args}){ret}: ...")
            if not methods and not doc:
                out.append("    ...")
    return "\n".join(out) if out else text


def pack_repository(
    root: Path,
    max_tokens: int = 32000,
    signatures_only: bool = False,
) -> PackResult:
    root = root.resolve()
    patterns = _load_gitignore(root)

    candidates: list[tuple[tuple[int, str], Path, str]] = []
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if not p.is_file() or p.suffix.lower() in SKIP_EXTS:
            continue
        rel = p.relative_to(root).as_posix()
        if _is_ignored(rel, patterns):
            continue
        candidates.append((_priority_score(rel), p, rel))

    candidates.sort(key=lambda x: x[0])

    included: list[PackedFile] = []
    skipped: list[str] = []
    total_tokens = 0

    for _, path, rel in candidates:
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        compressed = False
        content = raw
        if signatures_only and path.suffix == ".py":
            content = compress_python_signatures(raw)
            compressed = content != raw

        tok = estimate_tokens(content)
        if total_tokens + tok <= max_tokens:
            included.append(PackedFile(rel, tok, compressed, content))
            total_tokens += tok
        elif path.suffix == ".py" and not compressed:
            sig = compress_python_signatures(raw)
            sig_tok = estimate_tokens(sig)
            if total_tokens + sig_tok <= max_tokens:
                included.append(PackedFile(rel, sig_tok, True, sig))
                total_tokens += sig_tok
                continue
            skipped.append(rel)
        else:
            skipped.append(rel)

    md_parts = [
        f"# Context Pack: `{root.name}`",
        f"- **Files packed:** {len(included)} ({len(skipped)} skipped by token budget)",
        f"- **Estimated tokens:** {total_tokens:,} / {max_tokens:,}",
        "",
    ]
    for pf in included:
        tag = " (AST signatures)" if pf.compressed else ""
        lang = Path(pf.rel_path).suffix.lstrip(".") or "text"
        md_parts.append(f"## `{pf.rel_path}`{tag} — ~{pf.tokens:,} tokens")
        md_parts.append(f"```{lang}\n{pf.content.rstrip()}\n```\n")

    return PackResult(
        included=included,
        skipped=skipped,
        total_tokens=total_tokens,
        budget=max_tokens,
        markdown="\n".join(md_parts),
    )
