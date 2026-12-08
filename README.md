# Hotel Management System

Django + DRF backend (API-first), React SPA frontend (coming in step 1c).

```
backend/    Django project (config/ = settings, apps/ = business modules)
frontend/   React + TypeScript + Vite (not created yet)
deploy/     docker-compose, nginx (not created yet)
```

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

## Local setup (Windows)

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements\dev.txt
copy .env.example .env      # then fill in the values
.venv\Scripts\python manage.py migrate
.venv\Scripts\python -m pytest
```

MySQL: create the database and user once (see `backend/.local/create_dev_db.sql`, generated locally
and not committed), then set `DB_ENGINE=mysql` in `.env`.
