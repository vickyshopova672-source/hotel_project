# Hotel management system: rules for AI agents

A web system for a group of companies that run hotels: rooms, prices, reservations, guests, services, invoices, reports,
the state register ESTI and a public booking page. Django + DRF API, React single-page frontend. One installation, one
database, many users. The interface is in Bulgarian and English.

`CLAUDE.md` only includes this file. Change the rules here.

## Before you start

1. Read [docs/dev/roadmap.md](docs/dev/roadmap.md): what is in progress, planned and waiting for an answer. If the task is
   already under "Сега" and you are not continuing it, ask the owner before you begin.
2. Read [docs/dev/modules/](docs/dev/modules/)`<module>.md` for every module you will change.
3. Working in `backend/` or `frontend/`: read the `AGENTS.md` there too.
4. Then read by need:

| Task | Read |
|---|---|
| A new module | [docs/dev/new-module.md](docs/dev/new-module.md) |
| Running, testing, checking in the browser, finishing | [docs/dev/workflow.md](docs/dev/workflow.md) |
| Changing something basic, or "why is it like this?" | [docs/dev/decisions.md](docs/dev/decisions.md) |
| What the system can do | [docs/dev/features.md](docs/dev/features.md) |
| Installation, HTTPS, backups | [deploy/README.md](deploy/README.md) |
| Guest register and ESTI | [docs/esti.md](docs/esti.md) |

## Working with the owner

* Write to the owner in **Bulgarian**, simply and briefly, without jargon. Code, comments, commit messages and the technical
  docs are in simple **English**.
* The owner decides what the system does. Propose a solution with each question; do not ask about technical details that
  have an obvious answer.
* A bigger task goes in steps that can be tested and committed one by one.
* **Commit only when the owner says so.** Never push, and never create a remote, without a separate explicit request.
* Say plainly what was not tested, and what needs an accountant, a lawyer or an institution. Do not present a guess about
  the law as a fact: check the source and give the link.

## Never

* Delete business records physically. There is soft delete, history and an audit log.
* Change an issued invoice, or reuse or skip its number.
* Calculate a price of a stay, free rooms or VAT anywhere but in the one place for it (table below).
* Put names, personal numbers, documents, e-mails or phones of people in the audit log, server logs, URLs or test data
  copied from the real database. Use invented people.
* Print, copy into a chat or commit secrets: `backend/.env`, `backend/.local/`, `deploy/.env`, encryption keys, passwords.
* Reset, clear or reseed the development database. It holds the owner's data. Ask before any permanent deletion there.
* Edit a migration that is committed, or a generated file (`frontend/openapi/schema.yml`, `frontend/src/api/schema.d.ts`).
* Write raw SQL or use features of one database: everything runs on MySQL **and** PostgreSQL.
* Stop programs you did not start. The owner may be using the system on ports 5173 and 8010.

## The only place for...

| What | Where |
|---|---|
| Price of a stay | `backend/apps/pricing/calculator.py` |
| When a stay is paid, what a cancellation costs, and the words for it | `backend/apps/pricing/policies.py` |
| Which nights are paid | `backend/apps/reservations/folio.py` |
| Which rooms are free | `backend/apps/reservations/availability.py` |
| VAT and net amounts | `backend/apps/invoicing/calculation.py` |
| Taking an invoice number | `take_invoice_number()` in `backend/apps/organizations/services.py`, called by `issue()` |
| Which companies and hotels a user sees | `backend/apps/organizations/access.py` |
| Soft delete and restore | `backend/apps/core/services.py` |
| Encrypting personal numbers | `backend/apps/core/encryption.py` |

## Repository

```
backend/    Django: config/ (settings, urls), apps/<module>/, locale/ (Bulgarian texts of the server)
frontend/   React + TypeScript + Vite + Mantine: src/modules/<module>/, src/crud/ (generic list screens)
deploy/     Docker Compose, nginx, HTTPS, backups
docs/       for people, in Bulgarian: testing.md, full-cycle.md, esti.md, technologies.md, recovery/
docs/dev/   for development: this documentation
```

## Planning a feature

Needed for a new module, a change across several modules, or anything about money, law or personal data. Small fixes need
no spec.

1. An idea is one line in `docs/dev/roadmap.md`.
2. When its turn comes, write `docs/dev/specs/<feature>.md` from [the template](docs/dev/specs/README.md), in Bulgarian.
   No code before the owner approves it.
3. Move the feature to "Сега" in the roadmap, with the date and the branch.
4. Update the spec **as you go**: tick finished steps, write where you stopped, and record every changed decision with the
   reason at once. Another agent must be able to continue from the spec alone.
5. Something dropped goes to "Няма да прави" in the spec. If the whole feature is dropped, write why in `decisions.md`,
   remove it from the roadmap and delete the spec.
6. At the end move what is lasting into the module file, `features.md` and `decisions.md`, take the feature off the
   roadmap and delete the spec. Git keeps the old text; an old spec left behind misleads the next agent.

## Done means

- [ ] The rules are in the service layer and have tests.
- [ ] Backend tests pass on MySQL and PostgreSQL, frontend tests, linters and type checks pass.
- [ ] A visible change was tried in the browser on a throw-away database.
- [ ] Texts exist in Bulgarian and English; the API types are regenerated.
- [ ] The docs are updated: the module file, `features.md`, `roadmap.md`, the scenario in `docs/testing.md`.
- [ ] The owner got a short summary: what changed, how to try it, what was not checked.

How to do each of them is in [docs/dev/workflow.md](docs/dev/workflow.md).

## Several agents at the same time

* Each one works in its own git worktree and branch, on its own module.
* Only one at a time changes `core`, `organizations`, `pricing` or `reservations`: most modules depend on them.
* Others see a change in the roadmap only after it is committed and merged. Ask the owner to let you commit it first.
* Files that everybody touches and how to resolve conflicts in them: see `docs/dev/workflow.md`.

## Keeping these files useful

Each fact lives in one place; link to it instead of repeating it. Write what the code does not show: rules, reasons, traps.
Do not list files or functions. If you find something here that is not true, correct it in the same change and tell the owner.
