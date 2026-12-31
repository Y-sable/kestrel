import json
from pathlib import Path
from kestrel.cli import main
from kestrel.packer import compress_python_signatures, compute_import_centrality, pack_repository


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


def test_kestrelignore_is_merged_with_gitignore(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("generated.txt\n# comment only\n", encoding="utf-8")
    (tmp_path / ".kestrelignore").write_text("fixtures/*\n*.lock\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "core.py").write_text("VALUE = 42\n", encoding="utf-8")
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "fixtures" / "noise.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "generated.txt").write_text("generated\n", encoding="utf-8")
    (tmp_path / "poetry.lock").write_text("lock\n", encoding="utf-8")

    res = pack_repository(tmp_path, max_tokens=4000)
    names = [f.rel_path for f in res.included]
    assert "src/core.py" in names
    assert "fixtures/noise.json" not in names
    assert "generated.txt" not in names
    assert "poetry.lock" not in names
