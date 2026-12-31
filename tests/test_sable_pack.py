from pathlib import Path
from sable_pack.packer import compress_python_signatures, pack_repository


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
