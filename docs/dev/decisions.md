# Decisions

Why things are the way they are. Read before changing something basic. Add an entry when a decision is hard to reverse or its
reason is not visible in the code; if a decision is changed, correct its entry and say what it replaced and why. The rules that
follow from the decisions are in `AGENTS.md` and in the module files.

## Architecture

* **API and a separate frontend, not Django templates.** Outside systems (site, channel manager) will use the same services.
  The owner accepted the more complicated setup for that.
* **A static React application (Vite) behind nginx, not Next.js or Express.** The system is internal and needs no indexing by
  search engines; there is no Node server to protect. Vite runs only during development.
* **MySQL now, PostgreSQL possible.** The owner wants to be able to change. So no raw SQL, no partial indexes, and tests on both.
* **One application with modules, not separate services.** One database transaction covers a reservation, a room and a number of
  an invoice. Modules talk through services and listeners.
* **Session cookies, not tokens in the browser.** The frontend and the API are on one address, and scripts cannot read the cookie.
* **Own hosting or cloud with the same Docker files.** The place is not decided yet.

## Data

* **Nothing is deleted from the screens.** The owner wants everything to be restorable and every action to be visible. The only
  exceptions: anonymizing personal data and clearing trial data on the server.
* **UUID outside, integer ids inside.** Addresses do not tell how many records there are.
* **Everything is in euro, prices include VAT.** That is how guests see them; net amounts are calculated.
* **VAT categories instead of percents**, because rates change by law while old documents keep theirs.
* **Translations in a JSON field**, so a new language needs no migration. Search uses a separate text column.

## Business

* **Several companies in one installation with shared clients and suppliers.** A company may run several hotels and several
  companies one hotel, each for its activity. The seller of a service is the company of the outlet.
* **An employee belongs to one company but may work with documents of another**, so roles and access are two separate things.
* **The price is not in the room.** It is by day, room type and rate plan, like in Booking.com and the channel managers.
* **The price is per room, lower for fewer guests by a discount in the plan.** The program does not invent a discount: without one
  the whole room is paid, and the screen says so.
* **A child on a regular place is cheaper by a percent of the price of one place, in whole euro**, and a family never pays less
  than the adults alone. Without that rule two adults in a triple room would pay more than the same two with a child.
* **A reservation is for a room type, the number is given later.** Moving guests around is easier, and it fits outside systems.
* **No overbooking.** Refused by the program.
* **An inquiry frees the room by itself** after its term, by the query and not by a job, so nothing depends on a job that has
  stopped.
* **One guest is enough for the check-in, and the price does not change**: the room is kept for all of them. The tourist tax and
  the meals follow those who really came. That must be confirmed by an accountant.
* **Missed nights are paid unless the reception says otherwise**, because the room was kept.
* **A guest does not have to pay before leaving.** The program warns, the reception decides.
* **Payment and invoice are separate.** They often do not match one to one (advances, several companies).
* **Services and penalties are never deleted**, only cancelled with a reason.
* **An unpaid reservation is given up by the day, not by a job, and only if the hotel has chosen it.** Any received money stops it:
  a program must not decide what happens with the money of a client.
* **The ready policies only remind and the default one asks for nothing in advance**, so that nothing changes for a hotel that has
  not chosen.
* **A client can pay any time and nobody takes money from a card.** The system has no connection with a bank and only notes payments.
* **The terms are copied into the reservation**, because what the client was told must not change with the policy.
* **The policy is apart from the rate plan and explained by the server in words**, so that it is set once and everybody understands
  it. One text for all screens cannot say different things.
* **The amount and the VAT of a penalty** come from the agreed terms and the category; the final word is the accountant's.

## Personal data and security

* **Personal numbers are encrypted in the database** and masked on the screen; opening one is a separate right and is logged.
* **Data of a guest is copied for every stay.** The register must show it as it was then.
* **The superadmin is recovered from the database**, because that is the last resort when nobody can log in. Only a hash of a
  short-lived one-time code is stored, so reading the database does not give access.
* **Two-step login with TOTP**, not SMS or e-mail: no other company and no price per message.
* **Retention is off until a lawyer gives the terms**, because it cannot be undone.

## Outside systems

* **ESTI by a file, uploaded by hand.** Direct sending needs a certificate for RegiX that the hotel does not have, so it could not
  be tested.
* **Site reservations are requests that the reception confirms**, because no payment protects against invented ones.
* **The booking page is a link, not a frame in the site.** Frames are forbidden for the whole system as protection against
  clickjacking.
* **Booking.com is far away.** Direct access is for approved partners; the usual way is a paid channel manager.

## Development

* **Documentation for agents is in the repository**, in `AGENTS.md` and `docs/dev/`, because the work goes on in different chats.
  A list of all files (`docs/files.md`) was dropped: it repeated the code and went out of date.
* **The repository is public on GitHub**, by decision of the owner. The history was searched for real passwords, keys and personal
  data before the first push and nothing was found. There is no licence.
* **Specs are temporary.** They live while the feature is made; lasting rules move to the module files.
* **Technical files are in English, plans and features in Bulgarian**, because the owner reads and approves the latter.
