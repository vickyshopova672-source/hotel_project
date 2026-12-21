# catalog

Services besides the nights. Screens: `src/modules/services`.

* `Service` is shared by everybody -> `HotelService` is the service in an outlet -> `ServicePrice` by period and age group.
* Prices are in euro and include VAT; 0 is free, no price means that it cannot be sold.
* Get a price only with `HotelService.price_on(day, age_group)`. A price without an age group is for everyone else.
* A new price without an end closes the previous one of the same kind on the day before. Other overlaps are refused.
* Rights: the shared list is changed with `nomenclatures.manage`, services and prices of a hotel with `services.manage`.

Not done: a schedule of therapists and spa rooms, a restaurant. Both would sell through an `Outlet`, which exists for that.
