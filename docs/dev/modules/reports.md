# reports

Reports on the screen and in Excel. No models of its own.

* A report is a function that returns `Table`s with typed columns, listed in `registry.py` with its right. The screen and the
  Excel file are made from them, so **a new report needs no screen**, only the texts.
* `reports.view` opens the reports without money, `reports.finance` the others. A report shows only the hotels or companies the
  user may see.
* Turnover is by the day on which the service is given, not when it is paid or invoiced. Invoices are by the day of issue, and
  cancelled ones are listed, because they keep their number.
* A reservation that was given up because the prepayment is late keeps the status "confirmed" but sells nothing. Count sold rooms
  only through `sold_nights()` or with `not_released()`.
* Tourist tax counts only nights already stayed, by the guests who came. The report warns if the reservations are for more
  people: somebody may not have been entered.
* Do sums in the database: a hotel has many old reservations.
