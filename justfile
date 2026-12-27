default:
    @just --list

sync *args:
    uv run scripts/sync.py {{args}}

test *args:
    uv run pytest {{args}}

# Every check that CI runs on Linux and macOS.
check:
    uv run ruff check .
    uv run ruff format --check .
    uv run pyright scripts hooks tests
    uv run pytest
    uv run python scripts/prompt_lint.py .
