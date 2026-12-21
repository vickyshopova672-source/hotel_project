# pricing

Rate plans, daily prices and the price of a stay.

## Model

`RatePlan` (meals, cancellation rules) -> `DailyRate` for a room type and a night. A daily price is for the **whole room**
with its regular places taken, in euro with VAT and tourist tax. `OccupancyDiscount` is for fewer guests,
`ExtraPersonCharge` for every guest above the regular places and `ChildDiscount` for children on the regular places, both
by age group. Day x type x plan is also how channel managers work.

## Rules

* `calculator.py` is the only place that calculates a stay; the steps are in its docstring.
* Daily prices are written only by `set_prices()`, which also writes `RateChange`. There is no other history for them.
* No price for a night means that it is not sold. A discount never makes a price negative.
* Of several discounts or charges the more precise wins: by room type first, then by dates.
* Children with a charge of 0 are free and take no place in the calculation. Adults always count.
* A child on a regular place gets `ChildDiscount`: a percent of the price of **one place** (room / regular places), rounded once
  to a whole euro. **A stay with children never costs less than for the adults alone**, so without an `OccupancyDiscount` for
  that many adults the child discount changes nothing. On an extra bed only `ExtraPersonCharge` counts.
* **Without a discount fewer guests pay for the whole room.** The offer then has `full_price_for` and the screen says so. It is
  not an error: the discount is set per plan by the hotel.
* Reservations store the agreed price. Changing prices does not change them.
* Whether a room is free is not known here; `reservations.availability` knows it.
