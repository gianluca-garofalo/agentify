# agentify

Tests whether your Claude Code skills actually fire, and fixes the ones that don't.

## Conventions

- **Language**: Python >= 3.10
- **Testing**: pytest (test files in tests/)
- **TDD**: Write tests before implementation
- **Style**: Keep it simple, no unnecessary comments
- **Dependencies**: Minimal, only add what's needed

## Commands

```bash
uv pip install -e ".[dev]"
pytest
ruff check .
```
