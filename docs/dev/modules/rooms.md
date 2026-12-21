# rooms

Room types, rooms and periods out of order.

* A room type belongs to one hotel and holds the capacity (`standard_occupancy`, most adults, children and guests) and the
  amenities common to all its rooms. A room adds only what is different.
* Room numbers are unique in a hotel. Adding and changing many rooms at once is all or nothing.
* **No prices here**: they depend on the type, the dates and the guests, see [pricing](pricing.md).
* Out of order: both days are included, no end means "until further notice". It lowers the number of free rooms. It may be
  entered over sold nights: the number then becomes negative and the room chart shows it, because the room really is broken.
