"""The text file of ESTI.

From "Описание на интерфейсите за комуникация с ЕСТИ", Ministry of Tourism, 13 February 2023:
a .CSV file in UTF-8, separated by semicolons, with the names of the columns in the first row.
"Accomodation" is spelled so there. The issue date of the document is not submitted.
"""

import csv
import io
from datetime import datetime, time

from django.utils import timezone

from apps.organizations.models import Property
from apps.reservations.models import Guest

COLUMNS = (
    "AccomodationPlaceUin",
    "AccomodationRegisterUin",
    "RegistrationDate",
    "IdentityNumber",
    "FirstName",
    "MiddleName",
    "LastName",
    "BirthDate",
    "GenderTypeCode",
    "IdentityDocumentTypeCode",
    "IdentityDocumentNumber",
    "IdentityDocumentCountryCode",
    "Floor",
    "Room",
    "CheckInDate",
    "CheckOutDate",
    "TouristPackage",  # optional, left empty
    "AvgNightPrice",  # optional, left empty: it is not said if it is for the room or for the guest
    "RegistrationTypeCode",
)
DATE = "%d.%m.%Y"
DATE_TIME = "%d.%m.%Y %H:%M"
MAX_DOCUMENT_NUMBER = 20


def _moment(value: datetime) -> str:
    return timezone.localtime(value).strftime(DATE_TIME)


def _departure(guest: Guest, check_out_time: time) -> str:
    """The planned one while the guest is still here: the column is obligatory from the beginning."""
    if guest.left_at:
        return _moment(guest.left_at)
    return datetime.combine(guest.reserved_room.departure, check_out_time).strftime(DATE_TIME)


def guest_data(guest: Guest, hotel: Property) -> dict[str, str]:
    room = guest.reserved_room.room
    return {
        "RegistrationDate": _moment(guest.arrived_at),
        "IdentityNumber": guest.personal_number,
        "FirstName": guest.first_name,
        "MiddleName": guest.middle_name,
        "LastName": guest.last_name,
        "BirthDate": guest.birth_date.strftime(DATE),
        "GenderTypeCode": guest.sex,
        "IdentityDocumentTypeCode": guest.document_type,
        "IdentityDocumentNumber": guest.document_number,
        "IdentityDocumentCountryCode": guest.document_country,
        "Floor": str(room.floor),
        "Room": room.number[:10],
        "CheckInDate": _moment(guest.arrived_at),
        "CheckOutDate": _departure(guest, hotel.check_out_time),
    }


def is_same(first: dict[str, str], second: dict[str, str]) -> bool:
    """Leaving on the planned day, but at another hour, is not a change worth submitting."""

    def facts(data):
        return {**data, "CheckOutDate": data["CheckOutDate"].split()[0]}

    return facts(first) == facts(second)


def missing_fields(guest: Guest) -> list[str]:
    """What ESTI does not accept a guest without. A foreigner has a personal number or a document."""
    missing = [field for field in ("document_type", "document_country") if not getattr(guest, field)]
    if guest.citizenship == "BG":
        if not guest.personal_number:
            missing.insert(0, "personal_number")
    elif not guest.personal_number and not guest.document_number:
        missing.append("document_number")
    if len(guest.document_number) > MAX_DOCUMENT_NUMBER:
        missing.append("document_number")
    return missing


def to_csv(rows: list[dict[str, str]]) -> bytes:
    output = io.StringIO()
    writer = csv.DictWriter(output, COLUMNS, restval="", delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({name: " ".join(value.split()) for name, value in row.items()})
    return output.getvalue().encode()
