# pricing

Rate plans, daily prices, the price of a stay, and when it is paid and what a cancellation costs.

## Model

`RatePlan` (meals, policy) -> `DailyRate` for a room type and a night. A daily price is for the **whole room**
with its regular places taken, in euro with VAT and tourist tax. `OccupancyDiscount` is for fewer guests,
`ExtraPersonCharge` for every guest above the regular places and `ChildDiscount` for children on the regular places, both
by age group. Day x type x plan is also how channel managers work.

## Rules

* `calculator.py` is the only place that calculates a stay; the steps are in its docstring.
* Daily prices are written only by `set_prices()`, which also writes `RateChange`. There is no other history for them.
* No price for a night means that it is not sold. A discount never makes a price negative.
* Of several discounts or charges the more precise wins: by room type first, then by dates.
* `ExtraPersonCharge.free_guests`: so many extra guests **of that age group** are included, the next ones pay. For free children
  use a charge of 0 instead: then they do not take the free places either.
* Children with a charge of 0 are free and take no place in the calculation. Adults always count.
* A child on a regular place gets `ChildDiscount`: a percent of the price of **one place** (room / regular places), rounded once
  to a whole euro. **A stay with children never costs less than for the adults alone**, so without an `OccupancyDiscount` for
  that many adults the child discount changes nothing. On an extra bed only `ExtraPersonCharge` counts.
* `Offer.missing` says what somebody has to enter (a price or a charge), so that the screens can lead there.
* **Without a discount fewer guests pay for the whole room.** The offer then has `full_price_for` and the screen says so. It is
  not an error: the discount is set per plan by the hotel.
* `policies.py` is the only place that calculates and **explains** a `PaymentPolicy`: `describe()` in general, `conditions()`
  with dates and amounts. Screens, e-mails and the booking page show these texts and do not make their own.
* A plan without a policy uses the default one of the hotel, so changing the default is enough. There is always exactly one
  default; a new hotel gets three ready policies (`create_ready_policies`).
* A cancellation later than `days` days before the arrival costs the step with the fewest such days. The day itself is still free.
* The earlier of the two terms for the prepayment counts. If it has passed when booking, the prepayment is paid on arrival.
* `release_unpaid`: the reservation is given up when the prepayment is late. Off in the ready policies, so that no room is freed
  before the owner has chosen it. `rest_days_before` is only a reminder.
* `is_refundable`, `free_cancellation_days` and `late_penalty` of `RatePlan` are **not used** any more. They are kept only
  until the owner agrees to delete the columns.
* Reservations store the agreed price. Changing prices does not change them.
* Whether a room is free is not known here; `reservations.availability` knows it.
