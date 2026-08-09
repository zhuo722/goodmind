# Repository Guidelines

## Project Structure & Module Organization

`backend/` contains the Python service. Keep FastAPI routes in `backend/app/api/`, configuration and persistence in `backend/app/core/`, agent orchestration in `backend/app/agents/`, and business logic in `backend/app/services/`. SQLAlchemy entities and Pydantic DTOs belong in `backend/app/models/` and `backend/app/schemas/`. Runtime skills use `backend/skills/<skill_name>/SKILL.md`; backend regression tests live in `backend/tests/`.

`frontend/` is a Next.js App Router application. Pages live in `frontend/src/app/`, domain UI in `frontend/src/features/`, shared API/SSE helpers in `frontend/src/lib/`, interface types in `frontend/src/types/`, and assets in `frontend/public/`. Keep generated data under ignored `data/` or `target/` paths.

## Build, Test, and Development Commands

- `pip install -r backend/requirements.txt`: install backend dependencies.
- `npm --prefix frontend install`: install pinned frontend dependencies.
- `docker compose up -d mysql redis`: start local persistence services.
- `./scripts/run-dev.sh`: run FastAPI on port 8080.
- `npm --prefix frontend run dev`: run Next.js on port 3000 with API rewrites.
- `docker compose up -d --build`: run the complete stack.
- `PYTHONPATH=backend python -m unittest discover -s backend/tests`: run backend regressions.
- `npm --prefix frontend run lint && npm --prefix frontend run typecheck && npm --prefix frontend run build`: validate the frontend. Do not add a frontend test framework unless requirements change.

## Coding Style & Naming Conventions

Use four-space indentation and type hints in Python; use two spaces, strict TypeScript, and React function components in the frontend. Follow `snake_case` for Python functions/modules and skill directories, `PascalCase` for classes and React components, and `camelCase` for TypeScript values. Reuse Ant Design primitives and the shared theme before adding global CSS. Keep API routes thin and use `frontend/src/lib/api.ts` for authenticated calls. Never expose internal risk metadata in student-facing replies.

## Testing Guidelines

Backend tests use `unittest`. Name files `test_<area>.py`, classes `<Feature>Tests`, and methods `test_<expected_behavior>`. Cover safety guards, privacy redaction, agent routing, and tool authorization. Frontend changes must pass lint, type checking, and a production build.

## Commit & Pull Request Guidelines

Use short imperative subjects, optionally scoped, such as `frontend: migrate student chat`. Keep commits focused. Pull requests should describe user-visible behavior, configuration or migration effects, and verification commands; link issues and include screenshots for UI changes. Never commit `.env`, credentials, personal data, GGUF weights, databases, or generated reports.
