# Hotel Management System

Django + DRF backend (API-first) and a React single-page frontend.

```
backend/    Django project (config/ = settings, apps/ = business modules)
frontend/   React + TypeScript + Vite + Mantine
docs/       files.md (what every file is for), technologies.md (what it is built with), testing.md (how to test), esti.md (the state register of guests), recovery/ (superadmin recovery)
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
* Roles say *what* a user may do, `apps.organizations.access` says *for which* companies and hotels.
  Views of data that belongs to a company or hotel must limit it in `scope_queryset()`
  (`accessible_companies` / `accessible_properties`). A new user has access to none.
* Rules that compare several rows (overlaps, "only one default") lock the parent row first.
* `apps.nomenclatures` holds the shared lists. `name` is Bulgarian, other languages are in the JSON field
  `translations`; `name_in(language)` gives the right one. Services refer to a `VatCategory`, never to a percentage.
* `apps.rooms`: a room type belongs to one hotel and holds the capacity and the common amenities; a room adds only
  what is different. Room numbers are unique per hotel. Bulk operations are all or nothing. No prices here.
* `apps.catalog`: shared `Service` -> `HotelService` (sold in an outlet, whose company is the seller) ->
  `ServicePrice` by period and age group. Use `HotelService.price_on(day, age_group)`, never read prices directly.
  Prices are in euro and include VAT.
* `apps.pricing`: `RatePlan` -> `DailyRate` per room type and night (the whole room, standard occupancy), plus
  `OccupancyDiscount` and `ExtraPersonCharge`. The price of a stay comes only from `calculator.py`;
  daily prices are written only by `services.set_prices()`, which logs a `RateChange`. Reservations store the
  calculated amounts, because prices change later.
* `apps.parties`: shared `Client` (person or company) and `Supplier`, in separate tables with separate permissions.
  Personal data: `anonymize_client()` erases the record **and its history**. A module that stores personal data of a
  client registers a handler (`parties/privacy.py`) that erases and exports it. Never put names in audit events.
* `apps.reservations`: `Reservation` -> `ReservedRoom` (a room type for some dates, own status) -> `ReservedNight` (the
  agreed price). Free rooms are counted only in `availability.py`. Whatever takes a room locks the `Property` row and
  checks again. The room chart data comes from `selectors.py`. An inquiry stops keeping its rooms after `hold_until`; this is decided in the query, not by a job.
  Guests (`guests.py`) and check-in, moves and check-out (`stays.py`) are in the same app. `RoomStay` keeps who was
  in which room. Personal numbers and document numbers are in `core.encryption.EncryptedTextField` columns, with a
  keyed hash next to them for exact search; the API returns them masked, except `guests/{id}/reveal/`, which needs
  `guests.documents` and writes an audit event. The fields follow the ministry's ESTI interface description
  (February 2023) and art. 116 of the Tourism Act.
  `Charge` (`charges.py`) is a service or a penalty on a reservation. A service takes its price from the hotel's
  price list; another price needs `reservations.price` and a reason. A charge is never deleted: it is cancelled with
  a reason, and once invoiced only a credit note corrects it. Cancelling or a no-show proposes a penalty from the
  rate plan (`late_penalty`); it is invoiced with the VAT category marked `is_penalty` (0 %, art. 26(2) VAT Act).
  "Invoice from the reservation" takes the nights only for the company that runs the accommodation, and each
  company's own services.
* `apps.esti`: the guests for the state register. `services.find_changes()` compares every guest with the last row that
  ESTI accepted and gives NEW, UPD or DEL; nothing counts as submitted until the user marks the file as accepted, and a
  hotel has at most one waiting file. The format is only in `file_format.py`. `EstiRow.data` is an encrypted copy,
  needed for DEL after our data is erased. The file is uploaded by hand; direct sending (RegiX) is not made, see
  `docs/esti.md`.
* `apps.booking`: the public page `/book/<slug>` of a hotel, the only part that works without login. It shows only the
  rate plans chosen in `BookingPage` and never how many rooms are left. A request becomes an inquiry (`source=website`)
  that keeps the room for `hold_days`; the reception confirms it. Limits: requests per address (throttle scopes
  `booking_search`, `booking_request`), unanswered requests per hotel and per e-mail (`services.py`). The e-mails never
  contain what the visitor typed. A known client is matched silently and never changed.
* `apps.invoicing`: an `Invoice` (proforma, invoice, debit or credit note) is a draft until `services.issue()` takes the
  number from the `InvoiceBook` (locked) and stores snapshots of both sides. Issued documents never change: they are
  corrected by a note or cancelled, and the number stays. Line prices include VAT; net and VAT come only from
  `calculation.py`. The room price includes the tourist tax, which is a separate line (`TouristTaxRate`). Nights use
  the `VatCategory` with `is_accommodation`. Issued invoices are kept when a client is anonymized.
* Login: `accounts.services.login_user()` checks the password, the lockout and the second step (`two_factor.py`, TOTP).
  `TWO_FACTOR_REQUIRED` makes it required; `AccountReady` then blocks the API until it is set up. The Django admin has
  no login of its own.
* Old personal data: `anonymize_old_data` (daily, `GUEST_RETENTION_YEARS` / `CLIENT_RETENTION_YEARS`, off by default).
  A module that uses clients says since when in `used_since()` of its `parties/privacy.py` handler.
  `clear_trial_data` is the only code that deletes issued documents; it is for the day before the real work starts.
* `apps.reports` has no models. A report is a function that returns `Table`s (typed columns, rows, total), listed in
  `registry.py` with the right it needs. The screen and the Excel file are made from the tables, so a new report
  needs no frontend code. `reports.view` opens the reports without money, `reports.finance` the others.
* A record that lives and dies with another one sets `part_of`, so that parts of a deleted record do not block others.
* Many-to-many fields listed in `_history_m2m_fields` are kept in the history; `BaseModelViewSet` stores them.
* Countries and currencies are stored by their ISO code and checked with `require_listed()`.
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
* A new nomenclature = `makeResource<"SchemaName">(url, module)` + columns + a form passed to `ResourcePage`,
  a route with `RequirePermission`, a menu entry and its texts.
* After any backend API change run `npm run api:generate` and commit the regenerated files.

## Local setup (Windows)

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements\dev.txt
copy .env.example .env      # then fill in the values
.venv\Scripts\python manage.py generate_data_keys   # two lines for .env; keep a copy elsewhere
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
