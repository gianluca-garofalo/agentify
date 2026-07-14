# Contributing

## Setup

```bash
uv pip install -e ".[dev]"
```

## Testing

```bash
pytest           # unit tests
ruff check .     # lint
```

## Conventions

- **Language**: Python >= 3.10
- **Testing**: pytest (test files in tests/)
- **TDD**: Write tests before implementation
- **Style**: Keep it simple, no unnecessary comments
- **Dependencies**: Minimal, only add what's needed

## Commit discipline

- Conventional prefixes: `feat:` `fix:` `refactor:` `docs:` `test:` `chore:`
- Every commit is **green** — `pytest` and `ruff check .` pass
- One logical change per commit

## Numbers

Every number in any `.md` file must be produced by a script in `plans/measurements/` and cited beside the figure. Never state a number you have not measured.
