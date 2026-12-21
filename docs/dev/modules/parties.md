# parties

Clients (people and companies) and suppliers, shared by all our companies. Screens: `src/modules/clients`,
`src/modules/suppliers`.

* Clients and suppliers are separate tables with separate rights.
* Only what is needed is kept. Personal number, identity document and sex belong to the stay (`reservations.Guest`), not here.
* `anonymize_client()` cannot be undone: it erases the record **and its history**. It needs the right `clients.privacy`. The row
  stays, because documents refer to it. Issued invoices keep their data, because the law requires them.
* A module that keeps personal data of a client registers a handler with `privacy.register_personal_data`: may it be erased now,
  erase, export, and since when the client is used. Without it the data stays after anonymizing.
* Old data: `manage.py anonymize_old_data` (daily in Docker) with `GUEST_RETENTION_YEARS` and `CLIENT_RETENTION_YEARS`. 0 means
  off, and that is the default: the terms must come from a lawyer.
* Marketing needs a consent with its time and source.
