# Backend rules

Python 3.12, Django 5.2, DRF, drf-spectacular, django-simple-history, pytest, ruff (line 110).

## Layers

| File | Responsibility |
|---|---|
| `models.py` | data structure and database constraints only |
| `services.py` | business operations: rules, transactions, writes |
| `selectors.py` | read queries for the API and reports, when they are more than a filter |
| `api/` | serializers and views: format of the input, rights, calling a service. No business rules |
| `apps.py` | registers rights and listeners in `ready()` |
| `tests/` | pytest; fixtures shared by modules are in `apps/conftest.py` |

`save_*` services take an instance with the new values already set, validate it and save it.

## Models

* Business models inherit `apps.core.models.BaseModel`: `public_id` (UUID, the only id outside the server), timestamps,
  authors, soft delete, history. Shared lists inherit `apps.nomenclatures.models.Nomenclature`.
* `objects` hides deleted rows, `all_objects` includes them. `.delete()` raises: use `core.services.soft_delete()` / `restore()`.
* Uniqueness is `unique_alive(...)`, not `unique=True`: MySQL has no partial indexes.
* A record that lives and dies with another sets `part_of`. Reverse relations that must not block deletion go in
  `soft_delete_ignored_relations`; a relation with `related_name="+"` never blocks.
* Many-to-many fields that belong in the history are listed in `_history_m2m_fields`.
* Money is `DecimalField`, in euro, and includes VAT. Datetimes are in UTC. Countries and currencies are ISO codes checked
  with `require_listed()`.
* In a class with a foreign key named `property` the builtin `@property` is hidden. Do not use it there.

## Rules in services

* A rule that compares rows (overlaps, "only one default", the last free room) locks the parent row first.
* Refuse with `ValidationError({"field": message})` or an error from `core.exceptions` with a stable `code`.
* `core.context.get_current_user()` is the author. Jobs and code without a user run in `acting_as(...)`.
* A module that others depend on does not import them. They register listeners in `AppConfig.ready()`:
  `parties.privacy.register_personal_data`, `reservations.services.on_confirmed`,
  `reservations.retention.on_guests_anonymized`, `accounts.user_services.register_manage_check`,
  `organizations.services.on_property_created`.
* Security and business events go through `audit.services.record_event`, without personal data.
* What must happen after saving (e-mail) goes in `transaction.on_commit`, and its failure must not spoil the operation.
* A filter like `__date` on a datetime needs time zone tables that MySQL may not have: use `core.dates.start_of`.

## API

* CRUD inherits `core.api.viewsets.BaseModelViewSet` and sets `permission_module`; other rights go in `action_permissions`.
  Hooks: `scope_queryset`, `save_record`, `perform_soft_delete`, `perform_restore`.
* **Every view of data of a company or hotel limits it** in `scope_queryset()` with `accessible_companies` /
  `accessible_properties`, and related fields with `PublicIdRelatedField(scope=...)`. Test it with a user of another hotel.
* Rights are registered in code: `register_permissions("module", "view", "manage")`. Roles are data.
* Errors always look like `{"error": {"code", "message", "details"}}`.
* Avoid queries per row: prefetch, and test the number of queries where a list is calculated.
* Two enums with the same field name get random names in the schema: add one to `ENUM_NAME_OVERRIDES` in
  `config/settings/base.py`.

## Texts

Messages for users go through gettext, in English in the code. Add the Bulgarian text to
`locale/bg/LC_MESSAGES/django.po` (first search if the `msgid` is there: a duplicate breaks the build), then compile and
commit the `.mo` too:

```
.venv\Scripts\pybabel compile -D django -d locale -l bg
```

## Settings

`config/settings/`: `base`, `dev`, `test`, `prod`; the database is chosen in `database.py` by `DB_ENGINE`. A new setting
comes from the environment with a safe default, and goes in `backend/.env.example` or `deploy/.env.example` if somebody
has to fill it in.
