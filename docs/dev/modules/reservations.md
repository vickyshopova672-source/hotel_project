# reservations

The centre of the system: reservations, room chart, guests, check-in, payments, services and penalties.

## Reservation and rooms

* `Reservation` -> `ReservedRoom` (a **room type** for some dates, with its own status) -> `ReservedNight` (the agreed price). The
  room number may be chosen later, at the latest on check-in.
* The status belongs to the room, because rooms of one reservation may have different dates.
* Free rooms are counted only in `availability.py`. Anything that takes a room calls `lock_hotel()` first and then checks again.
  Selling more rooms than there are is not possible, on purpose.
* An inquiry keeps its room until the end of `hold_until`. This is decided in the query (`keeping_rooms`), no job changes it.
* The payer may be another client than the one who reserves.

## Price

* Agreed nights keep their price unless the room type, the plan or the guests change; nights already spent keep it always.
* A price given by hand needs `reservations.price` and a reason, and is distributed over the nights to the cent.

## Guests and stays

* Check-in: only confirmed, with a room number, with **at least one** guest who has come, in an empty room. The others are
  expected (`arrived_at` empty) and arrive one by one. Whoever is entered during the stay has arrived.
* On another day than agreed, `check_in(from_today=True)` moves the arrival. Earlier: the added nights are by the price list, also
  with an agreed price. Later: the missed nights are dropped; without it they are paid. `arrival_today()` shows it in advance.
* Who never came by the check-out is forgotten. Undoing the check-out does not bring the data back.
* `guests_on()` says who slept here on a night, for the tax and the meals. Before the check-in, and from tonight on, it goes by the
  reservation, because more people may come. Who comes before 6 o'clock has slept here the previous night.
* Check-out warns about an unpaid amount but does not stop. Leaving earlier frees the rest of the nights; the user chooses
  whether they are paid. After check-in only the departure, the guests and the price can change.
* Check-in, check-out and an arrival can be taken back only on the same day. A moved day of arrival stays moved.
* `Guest` is the register by art. 116 of the Tourism Act. The data is copied for every stay, so the register shows it as it was.
  The first guest is filled in from the client of the reservation.
* Personal and document numbers are encrypted and masked in the API. Only `reveal` gives them, with `guests.documents`, and
  every time is logged.
* `RoomStay` keeps who was in which room when guests are moved.

## Money

* `folio.py` is the only place that says what is paid. Payments belong to the reservation and cover the nights in order (by day, then
  by room), after them the services and penalties. Nothing is stored: a night cannot be marked as paid without a payment.
* `settlement()` in the same file tells before a cancellation or a no-show what is kept and what is returned. The dashboard shows
  overpaid cancelled and finished reservations until somebody records the returned money.
* `Payment` is only a note that money was received or returned. It issues no invoice and no receipt.
* `Charge` is a service or a penalty. The service takes its price from the list; another one needs the right and a reason. It is
  never deleted: it is cancelled with a reason, and once invoiced only a credit note corrects it.
* Cancelling or a no-show proposes a penalty by the agreed terms. An inquiry costs nothing.
* To pay = nights + services + penalties - paid.

## Terms and prepayment

* What was agreed is told in words only by `deposit_text()` and `room_conditions()`, on the screens and in the e-mails.
* `ReservedRoom.terms` is a **copy** of the policy from the day of booking. It is taken again only when the plan or the policy of
  the room changes, never when the policy itself is edited.
* `policy_reason` is filled in only for an exception (another policy than that of the plan). It needs `reservations.price`.
* `deposit_amount` and `deposit_due` follow the terms of the rooms (`_update_deposit`): the sum, by the earliest day. With
  `deposit_manual` they stay as agreed; a reason and the right are needed only if the terms ask for something else.
* An inquiry is asked for a prepayment when it is confirmed; the term is counted from `confirmed_on`.
* **Giving up** (`release_unpaid`): `hold_until` of a confirmed reservation is the last day for the deposit. After it the rooms are
  free, by the query (`not_released`, `keeping_rooms`) and not by a job. The status stays "confirmed" and `is_expired` tells it, so
  **every new query for sold or arriving rooms must use one of the two**.
* Only `_follow_term()` sets that day. There is none when any money was received, when a guest is in, when the prepayment is due on
  arrival, or when not every room would be given up. A day that is already in the past is never set.
* A given up reservation takes its rooms again by `take_back()`, by a payment, or by another agreed term, if there still are rooms.
  Money that came too late is recorded in any case; the reservation then waits on the dashboard for a decision.
* It costs no penalty. The data of guests entered in advance stays until somebody cancels it.
* `awaited_payments()` is the list of the dashboard: terms up to 14 days ahead, whoever pays on arrival from that day on, and
  guests in the hotel with something unpaid. Debts of those who have left are in the reports.

## Connections

Listeners: `services.on_confirmed` (booking sends an e-mail), `retention.on_guests_anonymized` (esti forgets its copy).
A reservation from an outside system must go through `create_reservation()` like the ones from the screens.

## Traps

* A reservation has no status of its own in the database.
* The room chart comes from `selectors.py` and must not make a query per room.
* Test dates relative to today: many rules compare with the current day.
