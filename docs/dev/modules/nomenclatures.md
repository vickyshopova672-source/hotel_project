# nomenclatures

Lists shared by all companies and hotels: countries, currencies, VAT categories and rates, payment methods, identity documents,
meal plans, age groups, amenities.

## Rules

* `name` is the Bulgarian name, other languages are in the JSON field `translations`. Show it with `name_in(language)`.
  Search goes through `search_text`, because searching inside JSON differs between databases.
* Countries and currencies are standard codes. Other tables store the **code**, so they are never deleted, only deactivated.
* Refer to a `VatCategory`, never to a percent. The rate for a day is `rate_on(day)`: rates change with the law.
  `is_accommodation` marks the one category for the nights and `is_penalty` the one for penalties.
* A category with 0 % needs a legal ground, which is printed on the invoice.
* Active age groups do not overlap. The one without an end age ("12 and older") are the adults for the price; without it no stay
  can be calculated.
* The initial data comes from migrations and the user may have changed it. Do not overwrite it in a later migration.

## A new list

Model from `Nomenclature`, viewset, `makeResource(...)`, columns, a form for `ResourcePage`, route, menu, texts.
