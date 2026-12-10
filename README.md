# JobAgent

A local-first internship workspace for Fedora. Phase 1 provides the dashboard, API health and persistent activity. Future modules have navigable empty states. No personal account setup is needed.

## Start

From the project root with Node 24, npm, uv and Python 3.12 installed:

```sh
./scripts/setup
./scripts/dev
```

Setup installs the locked dependencies. Development startup applies pending migrations and runs Vite and FastAPI on loopback. Stop both with Ctrl+C. The dashboard is at http://127.0.0.1:5173 and API documentation is at http://127.0.0.1:8000/docs. Check readiness at http://127.0.0.1:8000/api/health. Ports 5173 and 8000 must be available.

SQLite lives in data/ by default. Copy .env.example to .env to set a private data location. Treat .env as a trusted local shell file. Keep backups of the data directory with the services stopped. The development launcher is intended for a single local user.

## Verify

Run ./scripts/check for backend tests, frontend tests, ESLint, strict TypeScript checking and a production build. The tests use temporary SQLite databases. See ARCHITECTURE.md for dependency decisions, ROADMAP.md for acceptance criteria and AGENTS.md for engineering constraints.

## Phase 1 verification on Fedora 44

Verified on Python 3.12.16, uv 0.13.13, Node 24.19.0 and npm 11.17.0. The lock files include FastAPI 0.166.0, SQLAlchemy 2.0.59, Alembic 1.20.1, React 19.3.1, Vite 7.3.8 and Tailwind 4.3.5.

Three backend tests cover migrations, readiness, restart persistence, cursor pagination, host/origin checks and WebSocket activity. Two frontend tests cover the live status display, service failure and module navigation. ESLint, TypeScript and the Vite production build passed. A separate headless Chrome run rendered a persisted startup event and the connected status. A socket client received an activity notification through the Vite proxy.

A single warmed development snapshot showed approximately 65 MiB RSS for Uvicorn and 135 MiB for the Vite process. These are process readings, excluding the browser, helper processes and any future inference. Model and document-generation peaks require separate measurement in their respective phases. Starlette currently emits a test-client deprecation warning for HTTPX. The npm install also reports an end-of-support warning for ESLint 9. Review the lint and test toolchain during the next dependency update.
