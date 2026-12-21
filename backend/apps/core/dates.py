from datetime import date, datetime, time

from django.utils import timezone


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def start_of(day: date) -> datetime:
    """Midnight in our time zone. Works also where the database has no time zone tables (MySQL)."""
    return timezone.make_aware(datetime.combine(day, time.min))
