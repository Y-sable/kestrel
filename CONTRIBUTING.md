# Contributing to kestrel

Thanks for your interest in contributing to **kestrel**!

## Development Setup

```bash
git clone https://github.com/Y-sable/kestrel.git
cd kestrel
python -m pip install -e ".[dev]"
pytest
```

## Ideas & Good First Issues

Check our [GitHub Issues](https://github.com/Y-sable/kestrel/issues) for `good first issue` and `enhancement` tasks (TypeScript/Rust signature compression, `.kestrelignore` support, token-budget heuristics, etc.).

## Pull Request Checklist

- Add or update unit tests in `tests/`
- Keep changes focused and dependency-light
- Ensure `pytest` passes locally before opening a PR
