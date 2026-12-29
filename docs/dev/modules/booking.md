# booking

The public page `/book/<slug>` of a hotel. The only part that works without login, so everything here is seen by strangers.

## Rules

* It shows only the rate plans chosen in `BookingPage` and only what can be booked now. It never tells how many rooms are left.
* A request becomes an inquiry (`source=website`) that keeps the room for `hold_days`. The reception confirms it.
* The conditions for payment and cancellation are the texts of `pricing.policies`, with dates and amounts for the stay.
* The visitor sends the total that they saw. If the price has changed, the request is refused.
* Against blocking the hotel with invented requests: limits in `services.py` (nights, days ahead, unanswered requests per hotel
  and per e-mail) and per address in the settings (`booking_search`, `booking_request`).
* The e-mails tell the same conditions as the page, by `reservations.folio`. The dates are final only in the one for the
  confirmation: a term may be counted from that day.
* E-mails never contain what the visitor typed: otherwise the page could be used to send foreign texts from our address.
* A known client is matched silently by name and e-mail and is **never changed**, and the visitor is not told.
* The request runs in `acting_as(None)`, even if an employee is logged in on the same computer.
* The settings need `properties.manage`. The page cannot be put in an iframe; the site of the hotel links to it (`?lang=en`).

## Before a hotel opens it

Real mail settings (`EMAIL_*`), a link to its privacy policy, prices and at least one plan.

Not done: payment by card, photos, Booking.com and channel managers.
