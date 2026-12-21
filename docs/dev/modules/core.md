# core

The base of all modules. It imports no other module, and that must stay so.

## Rules

* `BaseModel` gives `public_id`, timestamps, authors, soft delete and history. Internal integer ids never leave the server.
* A deleted row keeps its values. `deleted_marker` is 0 while it is alive and its own id after that; `unique_alive()` adds it
  to the index, so a new room "101" may exist next to a deleted one. This works the same on MySQL and PostgreSQL.
* `soft_delete()` refuses while alive records depend on the row; `restore()` refuses if a parent is deleted or a unique value
  has been taken meanwhile. Both check and lock by themselves: do not set `is_deleted` or `deleted_marker` by hand.
* `ensure_unique()` gives a friendly error and ignores case on every database. `conflict_on_duplicate` catches two people who
  saved at the same moment. Use both.
* Encrypted fields cannot be searched. Store `blind_index(value)` next to them for an exact search. The keys are only in the
  environment; a lost key means lost data, so keys are kept separately from the backups.
* `X-Forwarded-For` is trusted only for `NUM_PROXIES` proxies of ours.

## Traps

* `backend/tests/testapp` is an invented module for testing this base. It does not exist in the real database.
* `related_name="+"` hides a relation from the check on deleting. Use it only for bookkeeping.
* Bulk updates (`queryset.update`, `bulk_create`) skip history and authors.
* A change here touches everything: run all tests on both databases.
