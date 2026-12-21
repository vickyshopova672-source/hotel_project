# audit

The log of security and business events. Append only: the application never changes or deletes an event.

* Log = what happened (login, invoice issued, personal number opened). History = how the fields of one record changed; it comes
  from `django-simple-history` and is shown by `core.history`. An ordinary edit needs no event.
* **No names, numbers or contacts of people** in an event, because it can never be erased. Point to the record with `target`.
* A new type of event goes in `AuditEventType` and gets texts in `bg.ts` and `en.ts`.
