# Modules

One file per module: what it is for, the rules that must stay true, how it connects to others, the traps. The code itself is
in `backend/apps/<module>/` and mostly in `frontend/src/modules/<module>/` (differences are named in the file).

| Module | Owns | Depends on (besides `core`) |
|---|---|---|
| [core](core.md) | base models, soft delete, encryption, API base | nothing |
| [accounts](accounts.md) | users, roles, login | audit |
| [audit](audit.md) | log of events | – |
| [nomenclatures](nomenclatures.md) | shared lists | – |
| [organizations](organizations.md) | companies, hotels, outlets, invoice books, access | accounts, audit, nomenclatures |
| [rooms](rooms.md) | room types, rooms, out of order | nomenclatures, organizations |
| [catalog](catalog.md) | services and their prices | nomenclatures, organizations |
| [parties](parties.md) | clients, suppliers | audit, nomenclatures, organizations |
| [pricing](pricing.md) | rate plans, daily prices, price of a stay | nomenclatures, organizations, rooms |
| [reservations](reservations.md) | reservations, guests, check-in, payments, charges | almost all, and invoicing |
| [invoicing](invoicing.md) | invoices, notes, tourist tax | almost all, and reservations |
| [esti](esti.md) | files for the state register | audit, organizations, reservations |
| [reports](reports.md) | reports and Excel | invoicing, nomenclatures, organizations, reservations, rooms |
| [booking](booking.md) | public booking page | organizations, parties, pricing, reservations, rooms |

`reservations` and `invoicing` know each other: the services of a reservation ask whether they are invoiced, and an invoice is
made from a reservation. Do not add other circles; use a listener.

A new file has these parts, each only if there is something to say: purpose, rules, connections, traps, not done.
