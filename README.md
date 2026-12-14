# Hotel Management System

Django + DRF backend (API-first) and a React single-page frontend.

```
backend/    Django project (config/ = settings, apps/ = business modules)
frontend/   React + TypeScript + Vite + Mantine
docs/       operating documentation (e.g. docs/recovery/ - superadmin recovery)
deploy/     Docker Compose, nginx - see deploy/README.md
scripts/    developer scripts (test-all-dbs.ps1: tests on MySQL and PostgreSQL)
```

Production / server installation: [deploy/README.md](deploy/README.md).

## Backend architecture

Each module in `backend/apps/<module>/` follows the same layers:

| File / folder  | Responsibility |
|----------------|----------------|
| `models.py`    | data structure and database constraints only |
| `services.py`  | business operations (writes, transactions, rules) |
| `selectors.py` | read queries used by the API and reports |
| `api/`         | serializers and views: validation of input, no business logic |
| `tests/`       | pytest tests |

Rules:

* All business models inherit `apps.core.models.BaseModel` (UUID `public_id`, timestamps,
  created/updated by, soft delete, change history).
* Records are never deleted physically from the application: use
  `apps.core.services.soft_delete()` / `restore()`. Unique fields use `unique_alive(...)`.
* No raw SQL and no engine-specific features in business code: the same code must run on
  MySQL and PostgreSQL (`DB_ENGINE` in `.env`).
* Money is always `DecimalField`; datetimes are stored in UTC.
* CRUD endpoints inherit `apps.core.api.viewsets.BaseModelViewSet` (list, search, ordering, soft delete,
  restore, history) and set `permission_module`.
* Permissions are defined in code: each app calls `register_permissions("module", "view", "manage")` in
  `AppConfig.ready()`. Roles are data and are edited in the UI. Nobody can grant rights they do not have.
* Messages for users go through gettext; Bulgarian texts are in `backend/locale/bg/LC_MESSAGES/django.po`
  (compile after editing, the command is at the top of the file, and commit the `.mo`).
* API errors always have the form `{"error": {"code", "message", "details"}}`.

## Frontend architecture

| Folder            | Responsibility |
|-------------------|----------------|
| `src/api/`        | typed API client (`schema.d.ts` is generated - never edit it) |
| `src/auth/`       | session, login/logout hooks, route guards |
| `src/i18n/`       | translations (`locales/bg.ts` is the reference, other languages must match it) |
| `src/layout/`     | application shell and main menu (`navigation.ts`) |
| `src/crud/`       | generic list screen, form dialog, change history - used by every module |
| `src/modules/`    | one folder per business module (users, roles, audit, ...) |
| `src/pages/`      | general screens (login, dashboard, ...) |
| `src/components/` | shared UI pieces |

Rules:

* Server data goes through TanStack Query hooks; no `fetch` calls in components.
* Every visible text comes from `t("...")`; backend errors are translated by their `code`.
* A new nomenclature = a `Resource` (API calls) + columns + a form passed to `ResourcePage`,
  a route with `RequirePermission`, a menu entry and its texts.
* After any backend API change run `npm run api:generate` and commit the regenerated files.

## Local setup (Windows)

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements\dev.txt
copy .env.example .env      # then fill in the values
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py bootstrap_superadmin --email you@example.com --first-name Name --last-name Surname
.venv\Scripts\python manage.py runserver 127.0.0.1:8010
.venv\Scripts\python -m pytest
```

Frontend (in a second terminal; the dev server proxies `/api` to Django on port 8010,
override with `BACKEND_URL`):

```powershell
cd frontend
npm install
npm run dev          # http://localhost:5173
npm test
npm run lint
npm run build
```

MySQL: create the database and user once (see `backend/.local/create_dev_db.sql`, generated locally
and not committed), then set `DB_ENGINE=mysql` in `.env`.
