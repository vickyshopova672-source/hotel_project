# Workflow: run, test, check, finish

The development computer runs Windows 11 with PowerShell 5.1 and Git Bash. MySQL runs locally on port 3306; Docker Desktop
is used for tests. First installation: [README.md](../../README.md). Commands start from the root of the repository unless
said otherwise.

## Run

```powershell
backend\.venv\Scripts\python backend\manage.py runserver 127.0.0.1:8010
npm.cmd --prefix frontend run dev
```

* Open <http://localhost:5173>. The frontend sends `/api` to port 8010 (`BACKEND_URL` changes that). API docs, only in
  development: <http://localhost:8010/api/v1/docs/>.
* In PowerShell write `npm.cmd`: `npm` is blocked there by the execution policy.
* Vite allows one dev server for the folder. If the owner has one running, do not stop it and do not use `--bypass-lock`:
  build into another folder and serve that (see "Check in the browser").
* The login data for development is in `backend/.local/`. Do not repeat it in a chat.

## Test

| What | Command | From |
|---|---|---|
| One module | `.venv\Scripts\python -m pytest -q apps\<module>` | `backend` |
| Style | `.venv\Scripts\ruff check .` and `.venv\Scripts\ruff format .` | `backend` |
| Forgotten migration | `.venv\Scripts\python manage.py makemigrations --check --dry-run` | `backend` |
| Screens | `npm.cmd test` | `frontend` |
| Types and style | `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run format:check` | `frontend` |
| Both databases | `scripts\test-all-dbs.ps1` | root |
| The API types | `npm.cmd run api:generate`, always with the MySQL settings: SQLite gives other limits of the numbers | `frontend` |

While working run the module; before finishing run everything on both databases. The full backend run is slow. In Git Bash
this runs it in four parallel parts, in about 100 seconds:

```bash
cd deploy && docker compose -f compose.test.yml up -d --wait && cd ../backend
run(){ DB_ENGINE=$1 DB_HOST=127.0.0.1 DB_PORT=$2 DB_USER=$3 DB_PASSWORD=test DB_NAME=hotel_$4 \
  .venv/Scripts/python -m pytest -q --create-db -p no:cacheprovider ${@:5} 2>&1 | tail -15; }
A="apps/reservations apps/reports apps/esti apps/accounts apps/audit"
B="tests apps/booking apps/invoicing apps/catalog apps/core apps/nomenclatures apps/organizations apps/parties apps/pricing apps/rooms"
run mysql 53306 root a $A & run mysql 53306 root b $B &
run postgresql 55432 postgres a $A & run postgresql 55432 postgres b $B & wait
cd ../deploy && docker compose -f compose.test.yml down
```

**Add a new module to `A` or `B`**, otherwise its tests are skipped. The two counts together must equal
`pytest --collect-only -q`. The databases in `compose.test.yml` are temporary; the password `test` is only for them.
The frontend can be split the same way: `npx vitest run --shard=1/2` and `--shard=2/2`.

## Check in the browser

Tests do not show how a screen looks. Try every visible change by hand, but **never on the owner's database**:

1. Start the server on another port with a throw-away database: `DB_ENGINE=sqlite` and `DB_NAME=<file outside the repository>`.
   Migrate it and fill it with invented data.
2. Start the screens on another port with `BACKEND_URL` pointing to that server. If port 5173 is in use, build with
   `npx vite build --outDir <other folder>` and serve it with `npx vite preview --outDir <other folder> --port <port>`.
3. Browsers share cookies between ports of `localhost`, so logging in to the trial logs the owner out. Open the trial as
   `http://check.localhost:<port>` and allow that host with `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.
4. Check the main path, one refusal, the English texts and a narrow screen for public pages.
5. Stop what you started, delete the trial database and restore any changed launch configuration.

SQLite is only for this. It is not one of the supported databases.

## After changing models

* Make one migration per change with a readable name. A committed migration is never edited.
* A migration that changes data must work on both databases and on an empty one.
* After the tests, apply it to the development database (`manage.py migrate`) if it only adds something. If it removes or
  changes data, ask the owner first and make a backup.

## Finish

1. Go through "Done means" in [AGENTS.md](../../AGENTS.md).
2. Update `docs/testing.md`: a scenario for the owner and the numbers of tests, if they are mentioned.
3. Give the owner a short summary in Bulgarian and ask whether to commit.
4. Commit after a "yes". The first line says what changed for the user, the text says why. `.claude/` stays out:
   `git add -A -- . ':!.claude'`. Look at the list of files for secrets before you commit.

5. Push only when the owner says "качи": that is a separate yes. The repository is **public**, so everything in a commit can be read
   by anybody, also later in the history. Before a push make sure that there are no secrets and no real people in it.

After a push GitHub runs `.github/workflows/tests.yml`: the server tests on both databases, the screens, style, migrations and
whether the API types are regenerated. It works without `.env`, so a new setting needs a safe default or a value there. A red
result is repaired before anything else.

Before a commit `scripts/docs_reminder.py` names the modules whose code is committed without a change in `docs/dev/modules/`.
Read it: if a rule, a reason or a trap has changed, describe it before you go on. It never stops the commit and nothing has to be
written only to silence it. It is turned on once for every new copy of the repository (worktrees share it):

```bash
git config core.hooksPath .githooks
```

## Shared files and conflicts

When branches are merged, these are the files that clash:

| File | What to do |
|---|---|
| `frontend/openapi/schema.yml`, `frontend/src/api/schema.d.ts` | Take either side, then run `npm run api:generate` |
| `backend/locale/.../django.mo` | Merge the `.po` by hand, then compile |
| Migrations with the same number in one module | Recreate the one that is not merged yet; never the merged one |
| `config/urls.py`, `config/settings/base.py`, `routes.tsx`, `navigation.ts`, `bg.ts`, `en.ts` | Keep both additions |
| `docs/dev/roadmap.md` | Keep both |

After a merge run all tests again on both databases, even if both branches passed alone.

## Traps on this computer

* Git Bash refuses very long commands (around 27 KB). Write files in several steps.
* Printing Cyrillic from Python needs `PYTHONUTF8=1`.
* The antivirus replaces certificates, so a real Docker build of the images fails here when it downloads packages.
  Do not turn it off. The full build is not tested on this computer.
* `npm run dev` started from the wrong folder does not find `package.json`: use `--prefix`.
