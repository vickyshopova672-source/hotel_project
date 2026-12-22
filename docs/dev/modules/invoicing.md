# invoicing

Proformas, invoices, debit and credit notes, advances, tourist tax. The legal basis is in the docstrings (VAT Act art. 113-116).

## Rules

* A document is a draft without a number until `issue()`. Issuing checks everything, then takes the number with the book locked
  and copies the data of both sides into the document. A failure gives the number back.
* **An issued document never changes.** A mistake is corrected with a note, or it is cancelled and keeps its number. Proformas
  have numbers of their own, because they are not tax documents.
* Prices include VAT. Net and VAT come only from `calculation.py`, rounded once per rate and not per line.
* The VAT rate comes from the category for the day of the tax event. A company not registered for VAT charges none. A note
  uses the rate of its invoice, a deducted advance the rate with which it was invoiced.
* The price of the room includes the tourist tax, which is printed on a separate line, without VAT. It is for the guests who
  came; an invoice issued during the stay counts the nights ahead by the reservation.
* From a reservation: the nights only for the company that runs the accommodation, and every company its own services. So one
  reservation may have invoices from several companies.
* An advance is deducted from a later invoice, never more than is left of it.
* A penalty uses the VAT category marked `is_penalty`. How it is taxed must be confirmed by an accountant.
* The PDF is made from the copied data. Text typed by users is never read as markup.

`clear_trial_data` is the only code that deletes issued documents. It runs only on the server, before the real work starts.

## Not done

Payments are not linked to invoices. No fiscal receipts. Structured electronic invoices are needed by 1 July 2028
(see the [roadmap](../roadmap.md)).
