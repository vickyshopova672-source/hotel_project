# organizations

Our companies, hotels, buildings, outlets, invoice books, and who may work with what. Screens: `src/modules/companies`,
`src/modules/hotels`, `src/modules/organizations`.

## Rules

* A hotel is `Property` in the code. One company may have many hotels, and several companies may run one hotel, each its own
  activity (`PropertyOperator`, from when until when). Two companies cannot run the same activity at the same time.
* An `Outlet` (reception, spa, restaurant) belongs to a hotel and to the **company that sells there**. The seller of a service
  comes from the outlet. The company must run some activity in the hotel.
* An invoice book is a range of numbers of one company, possibly for one hotel. Ranges of one company never overlap. After the
  first document only the program moves `next_number`. A used book cannot be deleted.
* `take_invoice_number()` runs in the same transaction as the document that takes the number, with the book locked.

* A module that has to prepare something for a new hotel registers `on_property_created` (pricing adds the ready policies).

## Access

Roles say **what** a user may do, `UserAccess` says **for which** companies and hotels. A new user has access to none.
`access.py` is the only place that decides it. An employee works for one company but may issue documents for another if given
access. A limited user cannot create companies or hotels, or give access that they do not have.

Traps: `accessible_*` include deleted rows (for the restore screens), add `.alive()` elsewhere. A record outside the access
gives 404, not 403, so that its existence is not told.
