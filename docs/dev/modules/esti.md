# esti

Submits the guests to ESTI, the state register of tourists. For people, with the sources and open questions:
[docs/esti.md](../../esti.md).

* `find_changes()` compares each guest with the last row that ESTI **accepted** and gives NEW, UPD or DEL. Nothing counts as
  submitted until the user marks the file as accepted. After a refusal the same guests go in the next file.
* A hotel has at most one waiting file. A hotel without `EstiHotel` does not submit; `start_on` says from which day.
* The format is only in `file_format.py`. The odd spelling "Accomodation" is theirs.
* `EstiRow.data` is an encrypted copy. It is needed to cancel a guest whose data we have changed, and is erased together with
  the guest's data.
* A cancelled register number is not used again. The files hold whole personal numbers: every download is logged.
* Right: `guests.esti`.

The format was never tried in the real or the test ESTI. Direct sending through RegiX is not made: only the sending would be
new, the rules for what has changed stay.
