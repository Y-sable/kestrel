import json
from pathlib import Path
from kestrel.cli import main
from kestrel.packer import compress_python_signatures, compute_import_centrality, pack_repository


def test_typescript_signatures_keep_types_and_remove_implementation(tmp_path: Path):
    source = (
        'import type { Thing } from "./dep";\n'
        '/** Café contract */\n'
        'export interface User { name: string; data: Thing }\n'
        'export type Mapper<T> = (value: T) => T;\n'
        'export function find(value: string): string;\n'
        'export async function run<T>(value: T): Promise<T> {\n'
        '  const example = `implementation-only } ${value}`;\n'
        '  return value;\n'
        '}\n'
        'export function find(value: unknown): unknown {\n'
        '  const nested = { braces: "{not a block}" };\n'
        '  return value;\n'
        '}\n'
        'export const mapper = (value: string): string => value.toUpperCase().trim();\n'
        'export const stable = 7;\n'
        'export class Service {\n'
        '  private name = "public field";\n'
        '  async load(id: number): Promise<number> {\n'
        '    const implementationOnly = id * 1000;\n'
        '    return implementationOnly;\n'
        '  }\n'
        '}\n'
    )
    (tmp_path / "api.ts").write_text(source, encoding="utf-8")
    result = pack_repository(tmp_path, signatures_only=True)
    file = result.included[0]
    assert file.compressed
    assert file.tokens < pack_repository(tmp_path).included[0].tokens
    assert 'import type { Thing }' in file.content
    assert '/** Café contract */' in file.content
    assert 'export interface User { name: string; data: Thing }' in file.content
    assert 'export type Mapper<T> = (value: T) => T;' in file.content
    assert 'export function find(value: string): string;' in file.content
    assert 'export async function run<T>(value: T): Promise<T>' in file.content
    assert 'export const mapper = (value: string): string =>' in file.content
    assert 'export const stable = 7;' in file.content
    assert 'async load(id: number): Promise<number>' in file.content
    assert 'implementation-only' not in file.content
    assert 'implementationOnly' not in file.content
    assert 'value.toUpperCase()' not in file.content
    assert 'const nested' not in file.content
    assert pack_repository(tmp_path).included[0].content == source


def test_tsx_and_default_exports_work_in_cli_json(tmp_path: Path):
    source = (
        'type Props = { name: string };\n'
        'export const View = ({name}: Props) => <section><p>{name}</p><span>implementation</span></section>;\n'
        'export default function ({name}: Props) {\n'
        '  return <View name={name + "additional implementation"} />;\n'
        '}\n'
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "view.tsx").write_text(source, encoding="utf-8")
    out = tmp_path / "output.json"
    assert main([str(repo), "--signatures-only", "--format", "json", "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    packed = data["included"][0]
    assert packed["compressed"]
    assert "type Props = { name: string };" in packed["content"]
    assert "export const View = ({name}: Props) =>" in packed["content"]
    assert "export default function ({name}: Props)" in packed["content"]
    assert "<section>" not in packed["content"]
    assert "additional implementation" not in packed["content"]


def test_typescript_parse_error_preserves_original_and_budget(tmp_path: Path):
    source = "export function broken(x: string): string { return x + ;"
    (tmp_path / "broken.ts").write_text(source, encoding="utf-8")
    packed = pack_repository(tmp_path, signatures_only=True).included[0]
    assert packed.content == source
    assert not packed.compressed
    limited = pack_repository(tmp_path, signatures_only=True, max_tokens=1)
    assert limited.included == []
    assert limited.skipped == ["broken.ts"]
    assert limited.total_tokens <= limited.budget


def test_typescript_missing_parser_is_a_lossless_fallback(tmp_path: Path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "tree_sitter_typescript", None)
    source = "export function run() { return 'a long implementation that must remain unchanged'; }"
    (tmp_path / "api.ts").write_text(source, encoding="utf-8")
    file = pack_repository(tmp_path, signatures_only=True).included[0]
    assert file.content == source
    assert not file.compressed


def test_typescript_signatures_fit_a_smaller_token_budget(tmp_path: Path):
    source = "export function run(x: string): string {\n" + "  x = x.trim();\n" * 50 + "  return x;\n}\n"
    (tmp_path / "api.ts").write_text(source, encoding="utf-8")
    result = pack_repository(tmp_path, max_tokens=40, signatures_only=True)
    assert result.total_tokens <= result.budget
    assert len(result.included) == 1
    assert result.included[0].compressed
    assert "x = x.trim()" not in result.included[0].content


def test_compress_python_signatures_reduces_tokens():
    src = (
        "import os\n\n"
        "def heavy(x: int) -> int:\n"
        '    """Compute square."""\n'
        "    y = x * x\n"
        "    z = y + 42\n"
        "    return z\n"
    )
    comp = compress_python_signatures(src)
    assert "def heavy(x: int) -> int:" in comp
    assert '"""Compute square."""' in comp
    assert "y = x * x" not in comp


def test_pack_respects_token_budget_and_prioritizes_readme(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Demo\nShort readme.", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def run(a: int) -> int:\n    return a + 1\n", encoding="utf-8")
    (tmp_path / "extra.txt").write_text("x " * 5000, encoding="utf-8")

    res = pack_repository(tmp_path, max_tokens=200)
    names = [f.rel_path for f in res.included]
    assert "README.md" in names
    assert "src/app.py" in names
    assert "extra.txt" in res.skipped
    assert res.total_tokens <= 200
    assert "## Repository Map" in res.markdown


def test_import_centrality_and_json_output(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "core.py").write_text("VALUE = 42\n", encoding="utf-8")
    (src / "a.py").write_text("from core import VALUE\nx = VALUE\n", encoding="utf-8")
    (src / "b.py").write_text("import core\ny = core.VALUE\n", encoding="utf-8")

    centrality = compute_import_centrality(tmp_path, ["src/core.py", "src/a.py", "src/b.py"])
    assert centrality["src/core.py"] == 2

    out_json = tmp_path / "pack.json"
    assert main([str(tmp_path), "--format", "json", "--out", str(out_json)]) == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["included"][0]["rel_path"] == "src/core.py"
