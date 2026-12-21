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

* Check-in: only confirmed, on or after the day of arrival, with a room number, with **all** guests entered, in an empty room.
* Check-out warns about an unpaid amount but does not stop. Leaving earlier frees the rest of the nights; the user chooses
  whether they are paid. After check-in only the departure, the guests and the price can change.
* Check-in and check-out can be taken back only on the same day.
* `Guest` is the register by art. 116 of the Tourism Act. The data is copied for every stay, so the register shows it as it was.
  The first guest is filled in from the client of the reservation.
* Personal and document numbers are encrypted and masked in the API. Only `reveal` gives them, with `guests.documents`, and
  every time is logged.
* `RoomStay` keeps who was in which room when guests are moved.

## Money

* `Payment` is only a note that money was received or returned. It issues no invoice and no receipt.
* `Charge` is a service or a penalty. The service takes its price from the list; another one needs the right and a reason. It is
  never deleted: it is cancelled with a reason, and once invoiced only a credit note corrects it.
* Cancelling or a no-show proposes a penalty from the rate plan. An inquiry costs nothing.
* To pay = nights + services + penalties - paid.

## Connections

Listeners: `services.on_confirmed` (booking sends an e-mail), `retention.on_guests_anonymized` (esti forgets its copy).
A reservation from an outside system must go through `create_reservation()` like the ones from the screens.

## Traps

* A reservation has no status of its own in the database.
* The room chart comes from `selectors.py` and must not make a query per room.
* Test dates relative to today: many rules compare with the current day.
