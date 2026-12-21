# A new module, step by step

Best examples: `apps/esti` with `src/modules/esti` (settings per hotel, own actions, listener) and `apps/catalog` with
`src/modules/services` (ordinary lists). Read one of them before you start.

Decide first, in the spec: which data it owns, which modules it depends on, which rights it needs, whether it keeps
personal data, and whether it touches money.

## Backend

1. `apps/<module>/` with `apps.py` (`label`, `verbose_name`, `register_permissions(...)` in `ready()`), added to
   `LOCAL_APPS` in `config/settings/base.py`.
2. `models.py` by the rules in [backend/AGENTS.md](../../backend/AGENTS.md); the docstring on top draws how the tables relate.
3. `services.py` with the rules, `tests/` with a test for every rule and every refusal.
4. `api/serializers.py`, `api/views.py`; register in `config/urls.py`. Limit the data to the hotels and companies of the user.
5. Personal data: numbers in `EncryptedTextField` with a `blind_index`; a handler for `parties.privacy` that erases and
   exports; a term after which it is erased.
6. Bulgarian texts, migration, API types.

Tests that every module needs: the main path, each refusal, a user without the right (403), a user of another hotel (404),
delete and restore if there is soft delete.

## Frontend

1. `src/modules/<module>/api.ts`, then the screen: `ResourcePage` for a list, a tab in `HotelPage` or `CompanyPage` for
   something that belongs to one hotel or company.
2. The route with `RequirePermission` in `src/app/routes.tsx`, the menu entry in `src/layout/navigation.ts`.
3. Texts in `bg.ts` and `en.ts`, also the names of the new rights, fields, choices and audit events.
4. `<module>.test.tsx`.

## Connecting to other modules

* Use the services of the other module; do not write to its tables.
* If an older module has to do something in yours, it gets a listener and you register yours. It does not import your module.
* An outside system (channel manager, payments, ESTI) is an adapter around the same services that the screens use. A
  reservation from outside goes through `reservations.services` and takes a room with the same lock.

## Documentation

`docs/dev/modules/<module>.md` (copy the form of the others), rows in `features.md`, a scenario in `docs/testing.md`, the
module in the test commands in [workflow.md](workflow.md).
