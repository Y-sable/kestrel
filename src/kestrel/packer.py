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


def estimate_tokens(text: str, encoding: str | None = None) -> int:
    """Estimate token count using tiktoken when available, else ~4 chars/token."""
    if not text:
        return 0
    if encoding:
        try:
            import tiktoken  # type: ignore

            enc = tiktoken.get_encoding(encoding)
            return max(1, len(enc.encode(text)))
        except Exception:
            pass
    return max(1, math.ceil(len(text) / 4))


def compute_import_centrality(root: Path, rel_paths: list[str]) -> dict[str, int]:
    """Compute Python module in-degree (how many repo files import each module)."""
    module_to_rel: dict[str, str] = {}
    for rel in rel_paths:
        if not rel.endswith(".py"):
            continue
        parts = Path(rel).with_suffix("").parts
        if parts and parts[0] == "src" and len(parts) > 1:
            parts = parts[1:]
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        if parts:
            module_to_rel[".".join(parts)] = rel
            module_to_rel[parts[-1]] = rel

    indegree: dict[str, int] = {rel: 0 for rel in rel_paths}
    for rel in rel_paths:
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        seen_targets: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = module_to_rel.get(alias.name) or module_to_rel.get(alias.name.split(".")[-1])
                    if target and target != rel:
                        seen_targets.add(target)
            elif isinstance(node, ast.ImportFrom) and node.module:
                target = module_to_rel.get(node.module) or module_to_rel.get(node.module.split(".")[-1])
                if target and target != rel:
                    seen_targets.add(target)
        for target in seen_targets:
            indegree[target] = indegree.get(target, 0) + 1
    return indegree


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


def _priority_score(rel: str, indegree: int = 0) -> tuple[int, int, str]:
    name = Path(rel).name.lower()
    if name in ("readme.md", "pyproject.toml", "package.json", "cargo.toml"):
        return (0, -indegree, rel)
    if rel.startswith(("src/", "rtl/", "lib/", "app/")):
        return (1, -indegree, rel)
    if rel.startswith(("tests/", "tb/")):
        return (2, -indegree, rel)
    return (3, -indegree, rel)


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


def compress_typescript_signatures(text: str, *, tsx: bool = False) -> str:
    """Keep TypeScript declarations and signatures, replacing known function bodies.

    The optional tree-sitter parser handles nested braces, templates, generics, and JSX.
    Unsupported syntax or unavailable grammars leave the entire source unchanged.
    Byte offsets, not Python character offsets, preserve non-ASCII source.
    """
    try:
        from tree_sitter import Language, Parser
        from tree_sitter_typescript import language_tsx, language_typescript

        language = Language(language_tsx() if tsx else language_typescript())
        data = text.encode("utf-8")
        root = Parser(language).parse(data).root_node
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        return text
    if root.has_error:
        return text

    bodies: list[tuple[int, int]] = []
    function_types = {
        "function_declaration", "generator_function_declaration",
        "function_expression", "generator_function", "arrow_function",
        "method_definition",
    }

    def collect(node) -> None:
        if node.type in function_types:
            body = node.child_by_field_name("body")
            if body is not None:
                bodies.append((body.start_byte, body.end_byte))
        elif node.type == "export_statement":
            declared = node.child_by_field_name("declaration") or node.child_by_field_name("value")
            if declared is not None:
                collect(declared)
        elif node.type in {"lexical_declaration", "variable_declaration"}:
            for child in node.named_children:
                if child.type == "variable_declarator":
                    value = child.child_by_field_name("value")
                    if value is not None and value.type in function_types:
                        collect(value)
        elif node.type in {"class_declaration", "abstract_class_declaration"}:
            body = node.child_by_field_name("body")
            if body is not None:
                for member in body.named_children:
                    if member.type == "method_definition":
                        collect(member)

    for node in root.named_children:
        collect(node)

    # Replace right to left so the parser's byte offsets stay valid. Keep other
    # declarations/imports verbatim rather than guessing at their API surface.
    for start, end in sorted(bodies, reverse=True):
        data = data[:start] + b"{ /*...*/ }" + data[end:]
    compressed = data.decode("utf-8")
    return compressed if len(compressed) < len(text) else text


def pack_repository(
    root: Path,
    max_tokens: int = 32000,
    signatures_only: bool = False,
    encoding: str | None = None,
) -> PackResult:
    root = root.resolve()
    patterns = _load_gitignore(root)

    raw_files: list[tuple[Path, str]] = []
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if not p.is_file() or p.suffix.lower() in SKIP_EXTS:
            continue
        rel = p.relative_to(root).as_posix()
        if _is_ignored(rel, patterns):
            continue
        raw_files.append((p, rel))

    centrality = compute_import_centrality(root, [rel for _, rel in raw_files])
    candidates = [(_priority_score(rel, centrality.get(rel, 0)), p, rel) for p, rel in raw_files]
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
        if signatures_only:
            if path.suffix == ".py":
                content = compress_python_signatures(raw)
            elif path.suffix in {".ts", ".tsx"}:
                content = compress_typescript_signatures(raw, tsx=path.suffix == ".tsx")
            compressed = content != raw

        tok = estimate_tokens(content, encoding=encoding)
        if total_tokens + tok <= max_tokens:
            included.append(PackedFile(rel, tok, compressed, content))
            total_tokens += tok
        elif path.suffix == ".py" and not compressed:
            sig = compress_python_signatures(raw)
            sig_tok = estimate_tokens(sig, encoding=encoding)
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
        "## Repository Map",
    ]
    for pf in included:
        mode = "signatures" if pf.compressed else "full"
        md_parts.append(f"- `{pf.rel_path}` ({mode}, ~{pf.tokens:,} tok)")
    if skipped:
        md_parts.append(f"- *Skipped ({len(skipped)}):* " + ", ".join(f"`{s}`" for s in skipped[:10]))
    md_parts.append("")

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
