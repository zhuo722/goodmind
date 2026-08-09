# Repository Guidelines

## Project Structure & Module Organization

`app/` contains the FastAPI application. Keep HTTP endpoints in `app/api/`, configuration and persistence setup in `app/core/`, orchestration in `app/agents/`, and domain integrations in `app/services/`. Database entities and Pydantic DTOs live in `app/models/` and `app/schemas/`. Static HTML, CSS, JavaScript, and images are under `app/static/`; curated RAG content is under `app/knowledge/`. Runtime skills use one `skills/<skill_name>/SKILL.md` file per skill. Put regression tests in `tests/`, model metadata in `models/`, and operational helpers in `scripts/`. Generated databases, reports, Chroma data, and model weights belong in ignored `data/` or `target/` paths.

## Build, Test, and Development Commands

- `python -m venv .venv && source .venv/bin/activate`: create an isolated environment.
- `pip install -r requirements.txt`: install Python dependencies.
- `cp .env.example .env`: create local configuration; use `AI_PROVIDER=mock` when no model service is available.
- `./scripts/run-dev.sh`: serve the app at `http://127.0.0.1:8080` with Uvicorn.
- `docker compose up -d --build`: run the app with MySQL and Redis.
- `python -m unittest discover -s tests`: run the fast regression suite.
- `python -m app.harness.runner`: exercise routing, safety, skills, RAG, API, and tool-queue flows using mock AI and SQLite.
- `python -m compileall app tests`: match CI's syntax/import compilation check.

## Coding Style & Naming Conventions

Use Python 3.12 conventions, four-space indentation, type hints for public boundaries, and small single-purpose functions. Follow `snake_case` for modules, functions, variables, and skill directories; `PascalCase` for classes; and `UPPER_SNAKE_CASE` for constants. Keep API routes thin and place reusable business logic in services. No formatter or linter is configured, so follow PEP 8 and preserve the surrounding style. Never expose internal risk metadata in student-facing responses.

## Testing Guidelines

Tests use standard-library `unittest`. Name files `test_<area>.py`, classes `<Feature>Tests`, and methods `test_<expected_behavior>`. Add focused tests for every behavior change, especially safety guards, privacy redaction, agent routing, and tool authorization. There is no enforced coverage threshold; meaningful regression coverage is required.

## Commit & Pull Request Guidelines

This checkout does not include Git history. Use short, imperative commit subjects, optionally scoped, such as `agents: enforce safety review`. Keep commits focused. Pull requests should explain the user-visible change, configuration or migration impact, and verification commands; link relevant issues and attach screenshots for `app/static/` changes. Never commit `.env`, credentials, personal data, GGUF weights, local databases, or generated reports.
