# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

aierol — project tracking + service monitoring platform. FastAPI/SQLModel backend (`backend/`), React 19 + Vite SPA (`frontend/`). User-facing strings, API error `detail` messages, docstrings and docs are in **Turkish**; keep new ones Turkish. Backend `logger` messages are kept ASCII (Windows console encoding). `PLAN.md` holds scope, data model, roadmap and design trade-offs — update it (and the README API table) when adding features/endpoints.

## Commands

Run from repo root (Windows/PowerShell is the primary dev environment; Python deps via `uv`):

| Task | Command |
| --- | --- |
| Install | `npm install && npm run install:all` |
| Dev (API :8000 + web :3000) | `npm run dev` (or `dev:api` / `dev:web`) |
| Backend tests | `npm test` (= `cd backend && uv run pytest`) |
| Single test | `cd backend && uv run pytest tests/test_tasks.py::test_name` (or `-k pattern`) |
| Lint | `npm run lint` (Ruff + `tsc --noEmit`) |
| Format Python | `npm run format` |
| Build frontend | `npm run build` (typecheck + `vite build` → `frontend/dist`) |
| New migration | `npm run db:revision -- "aciklama" --rev-id 0003` (autogenerate; next number, review the file) |
| Migration tests on Postgres | `TEST_POSTGRES_URL=postgresql+psycopg://... uv run pytest tests/test_migrations.py` (resets the `public` schema — use a throwaway DB) |

There are no frontend tests; frontend verification is `npm --prefix frontend run typecheck` / build. Swagger at `http://localhost:8000/api/docs`. Demo login: `demo@aierol.dev / demo1234`.

## Backend architecture (`backend/app`)

- **Entry**: `main.py` lifespan → `init_db()` → optional `seed_demo_data()` → starts `monitoring_loop` as an in-process asyncio task (single-instance assumption). All routers are aggregated in `api/__init__.py` under `settings.api_prefix` (`/api`). New router modules must be registered there.
- **Layers**: `api/routes/*` = HTTP only (validation, authz, response model); `services/*` = business logic; `models/*` = SQLModel tables; `schemas/*` = Pydantic API contracts (separate `Create`/`Update`/`Read` classes).
- **Authorization** is centralized in `api/deps.py`: `CurrentUser` / `DbSession` annotated deps, and `get_project_for_user(session, project_id, user, min_role)` / `get_task_for_user(...)`. Role hierarchy `viewer < member < admin < owner` (`ROLE_LEVEL` in `models/project.py`); project owner is implicit `OWNER`. Non-members get **404**, insufficient role gets **403**.
- **Serialization**: Read schemas are built explicitly via `services/serializers.py` (`task_to_read`, `project_to_read`, `service_to_read`, ...), not by returning ORM objects. Add new `*_to_read` helpers there. For lists of tasks use the batch `tasks_to_read(session, tasks)` (constant query count; `tests/test_pagination.py` guards against N+1).
- **Pagination**: list endpoints for tasks, activity, notifications and service checks return `Page[T]` (`schemas/pagination.py`: `{items, next_cursor, total}`) via `services/pagination.py::paginate` (keyset over an ordered column tuple ending in `id`, opaque base64 cursor, invalid cursor → 422) and `count_rows` (only on the first page). Frontend consumes them with `useInfiniteQuery` + `flattenPages` + `components/ui/load-more.tsx`; `api.tasks.listAll` loops pages when a view truly needs every task.
- **Side effects in mutations**: routes call `log_activity(...)` (`services/activity.py`) and `notify(...)` / `mentioned_users(...)` (`services/notifications.py`). These only `session.add`; **the caller commits**.
- **Schema/migrations**: Alembic (`backend/migrations/`, config `backend/alembic.ini`). `init_db()` runs `upgrade head` via `db/upgrade.py::upgrade_database` on startup — so a running `npm run dev` server (`--reload`) migrates the dev DB as soon as `app/` changes. Every model must be imported in `models/__init__.py` (env.py reads `SQLModel.metadata`). Any model change (column, table, index, or a new value in an enum such as `notificationtype` — on Postgres that needs `ALTER TYPE ... ADD VALUE`) needs a new revision: `npm run db:revision -- "aciklama"`, then review the file (autogenerate renders `sqlmodel.sql.sqltypes.*` types; Postgres enum changes are not detected). `tests/test_migrations.py::test_migrations_match_models` fails if one is missing. `0001` is frozen: it also adopts pre-Alembic `create_all` databases (old `ensure_legacy_columns` logic lives there) — never edit it, add a revision. Keep each revision's first docstring line ASCII (Alembic logs it on startup).
- **Monitoring** (`services/monitoring.py`): `run_due_checks` → `check_service`. Outbound requests are SSRF-hardened: DNS resolved via `_resolve_public_ip` (public IPs only), IP-pinned connection, redirects re-validated manually, env proxies disabled. Consecutive failures raise `alert_active` and send `SERVICE_DOWN` / `SERVICE_RECOVERED` notifications. Preserve these protections when changing the checker.
- **Incident tasks** (`services/incidents.py`): when an alert is raised `check_service` → `_raise_alert` opens an `urgent` task linked via `Task.incident_service_id` (if `Project.incident_tasks_enabled`), or comments on the service's open incident ("open" = linked and not `done`; one per service, enforced by query under the single-instance assumption). Recovery comments the outage duration from `MonitoredService.down_since`. Alert notifications carry the incident's `task_id`. On a new alert `suspect_release` looks for the latest `production` + `deployed` release of the project deployed within 30 min before `down_since`; if found it is written into the notification/incident (`Task.suspected_release_id`) and flagged `Release.rollback_candidate` (cleared on `rolled_back` or manually), independent of `incident_tasks_enabled`. Tasks belong to at most one release (`Task.release_id`); `services/changelog.py` collects done tasks since the previous same-environment release and builds the Markdown changelog (incidents and `hata`/`bug` labels → "Düzeltmeler"). `POST /tasks/{id}/postmortem` (`services/postmortem.py`) drafts a Markdown `ProjectNote` linked via `incident_task_id` (unique; suggested, not required), with timeline/impact computed from `servicecheck` rows. The frontend Markdown renderer (`lib/markdown.tsx`) only supports `*italic*`, not `_italic_`. Task numbering/position helpers live in `services/tasks.py` (shared by routes and monitoring — services must not import route modules).
- **Telegram bot** (`app/telegram/`): a second interface next to HTTP, started in the lifespan only when `TELEGRAM_BOT_TOKEN` is set. `runtime.py` long-polls `getUpdates` and runs a delivery loop; `bot.py` is the sync, network-free core (`handle_update`, `pending_deliveries`) and implements commands by **calling route functions directly** (`create_task`, `move_task`, `list_all_services`...) so authz/activity/notifications stay identical to the web UI. Accounts link via a one-time code (`POST /api/telegram/link-code` → bot `/start <code>`); notifications reach Telegram through a per-user cursor (`TelegramLink.last_notification_id`) over the existing `notification` table, so anything that calls `notify()` is delivered automatically. Route modules must not import `app.telegram.bot` (circular import via `app.api`); shared state lives in `telegram/state.py`. The token is part of request URLs: keep the `httpx` logger at WARNING (`main.py`) and pass errors through `TelegramClient.redact`.
- **Config**: `core/config.py` (`pydantic-settings`, reads `backend/.env`; see `.env.example`). Timestamps are UTC (`core/security.utcnow`).

## Tests (`backend/tests`)

`conftest.py` sets env vars **before** importing the app: separate SQLite DB in `backend/.test-artifacts/`, seed, monitoring loop and Telegram bot (`TELEGRAM_BOT_TOKEN=""`) disabled. A single session-scoped `TestClient` is shared; isolation comes from unique data per test (`register_user()` makes random emails, `project` fixture makes random keys) — don't assume an empty DB. Fixtures: `client`, `auth` → `(headers, user)`, `project`. Monitoring tests stub `httpx.AsyncClient` and `monitoring._resolve_public_ip` via `monkeypatch` (no real network); Telegram tests drive `handle_update` directly and use a fake client for delivery.

## Frontend architecture (`frontend/src`)

- All HTTP goes through `lib/api.ts` (`request<T>` + the `api` object grouped by resource). It uses relative `/api` (Vite proxies to `127.0.0.1:8000` in dev/preview), attaches the JWT from `localStorage` (`aierol.token`), and on 401 clears it and dispatches `aierol:unauthorized` (handled by `lib/auth.tsx`).
- `lib/types.ts` mirrors backend `schemas/*` by hand — keep both in sync when changing API contracts.
- TanStack Query: shared `queryClient` and the `queryKeys` factory in `lib/query.ts`; use these keys for queries and invalidations.
- API dates are UTC without offset; parse with `parseApiDate` in `lib/utils.ts`.
- Routing in `App.tsx` (`ProtectedRoute` + `AppShell`); project page tabs live in `features/project/*`; primitives in `components/ui/*`. Styling is Tailwind v4 (no tailwind config file), forms are react-hook-form + Zod.

## Conventions

- Ruff: line length 100, rules `E,F,I,UP,B,SIM`, target py312. `.editorconfig`: LF, 2-space indent (4 for Python).
- PostgreSQL is optional: `docker compose up -d`, `uv sync --extra postgres`, set `DATABASE_URL=postgresql+psycopg://...`.
