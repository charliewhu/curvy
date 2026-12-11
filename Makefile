.PHONY: run test lint

run:
	uv run streamlit run src/curvy/main.py

test:
	uv run pytest

lint:
	uv run ruff check .
