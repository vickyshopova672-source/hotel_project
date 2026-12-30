# Hotel Management System

Companies, hotels, rooms, prices, reservations, guests, invoices, reports and a public booking page. Django + DRF API and a
React frontend. Runs on MySQL or PostgreSQL. In Bulgarian and English.

| To | Read |
|---|---|
| see what the system can do (Bulgarian) | [docs/dev/features.md](docs/dev/features.md) |
| see what is planned (Bulgarian) | [docs/dev/roadmap.md](docs/dev/roadmap.md) |
| try it, step by step (Bulgarian) | [docs/testing.md](docs/testing.md), [docs/full-cycle.md](docs/full-cycle.md) |
| understand what it is built with (Bulgarian) | [docs/technologies.md](docs/technologies.md) |
| install it on a server (Bulgarian) | [deploy/README.md](deploy/README.md) |
| recover the superadmin (Bulgarian) | [docs/recovery/README.md](docs/recovery/README.md) |
| **change the code**, for people and AI agents | [AGENTS.md](AGENTS.md) |

## First setup on Windows

Needed: Python 3.12, Node.js LTS, MySQL 8, and Docker Desktop for the tests on both databases.

Backend. Create an empty MySQL database and a user for it first, then:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements\dev.txt
copy .env.example .env                              # fill in the values
.venv\Scripts\python manage.py generate_data_keys   # two lines for .env; keep a copy elsewhere
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py bootstrap_superadmin --email you@example.com --first-name Name --last-name Surname
```

Frontend:

```powershell
cd frontend
npm.cmd install
```

The reminder about the documentation before a commit, once:

```powershell
git config core.hooksPath .githooks
```

## Start

In two terminals, from this folder:

```powershell
backend\.venv\Scripts\python backend\manage.py runserver 127.0.0.1:8010
```

```powershell
npm.cmd --prefix frontend run dev
```

Then open <http://localhost:5173>. Tests and other commands: [docs/dev/workflow.md](docs/dev/workflow.md).
