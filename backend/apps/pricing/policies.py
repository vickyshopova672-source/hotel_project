"""When a stay is paid and what a cancellation costs. The only place where it is calculated and explained.

``Terms`` are the conditions of a ``PaymentPolicy``. A reservation keeps a copy of them (``to_dict``), so a
later change of the policy does not change what the client was told.

The texts are of two kinds: ``describe`` explains the conditions in general, ``conditions`` tells the
dates and the amounts for a certain stay. Every screen, e-mail and page shows them as they come from here.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

CENT = Decimal("0.01")
MAX_STEPS = 3


class ShareKind(models.TextChoices):
    """A part of the price of a stay."""

    NONE = "none", gettext_lazy("Nothing")
    NIGHTS = "nights", gettext_lazy("The first nights")
    PERCENT = "percent", gettext_lazy("Percent of the stay")
    WHOLE = "whole", gettext_lazy("The whole stay")


@dataclass(frozen=True)
class Share:
    kind: str = ShareKind.NONE
    value: int = 0  # nights or percent

    def of(self, nights: list[Decimal]) -> Decimal:
        """``nights`` are the prices of the nights in their order."""
        if self.kind == ShareKind.NIGHTS:
            return sum(nights[: self.value], Decimal(0))
        whole = sum(nights, Decimal(0))
        if self.kind == ShareKind.PERCENT:
            return (whole * self.value / 100).quantize(CENT, ROUND_HALF_UP)
        return whole if self.kind == ShareKind.WHOLE else Decimal(0)

    def __str__(self) -> str:
        if self.kind == ShareKind.NIGHTS:
            if self.value == 1:
                return _("the first night")
            return _("the first %(count)s nights") % {"count": self.value}
        if self.kind == ShareKind.PERCENT:
            return _("%(percent)s%% of the stay") % {"percent": self.value}
        return _("the whole stay") if self.kind == ShareKind.WHOLE else _("nothing")


FIRST_NIGHT = Share(ShareKind.NIGHTS, 1)
WHOLE_STAY = Share(ShareKind.WHOLE)


@dataclass(frozen=True)
class Step:
    """For a cancellation later than ``days`` days before the arrival."""

    days: int
    share: Share


@dataclass(frozen=True)
class Prepayment:
    amount: Decimal
    due: date | None
    # Not paid until the end of that day: the room is free again.
    release: bool = False


@dataclass(frozen=True)
class Terms:
    """Without a policy: paid on arrival, a cancellation is free, a no-show costs the first night."""

    prepay: Share = Share()
    days_after: int | None = None  # after the reservation
    days_before: int | None = None  # before the arrival; of the two the earlier day counts
    release_unpaid: bool = False  # the reservation is given up if the prepayment is not paid in time
    rest_days_before: int | None = None  # the rest of the price; None: on arrival. Only a reminder
    is_refundable: bool = True
    steps: tuple[Step, ...] = field(default=(Step(0, FIRST_NIGHT),))  # the earliest first
    no_show: Share = FIRST_NIGHT

    @classmethod
    def from_dict(cls, data: dict) -> "Terms":
        if not data:
            return cls()
        return cls(
            prepay=Share(**data["prepay"]),
            days_after=data["days_after"],
            days_before=data["days_before"],
            release_unpaid=data.get("release_unpaid", False),  # not in the first reservations with terms
            rest_days_before=data.get("rest_days_before"),
            is_refundable=data["is_refundable"],
            steps=tuple(Step(step["days"], Share(step["kind"], step["value"])) for step in data["steps"]),
            no_show=Share(**data["no_show"]),
        )

    def to_dict(self) -> dict:
        def share(item: Share) -> dict:
            return {"kind": str(item.kind), "value": item.value}

        return {
            "prepay": share(self.prepay),
            "days_after": self.days_after,
            "days_before": self.days_before,
            "release_unpaid": self.release_unpaid,
            "rest_days_before": self.rest_days_before,
            "is_refundable": self.is_refundable,
            "steps": [{"days": step.days, **share(step.share)} for step in self.steps],
            "no_show": share(self.no_show),
        }

    # ----------------------------------------------------------------------
    # Amounts
    # ----------------------------------------------------------------------
    def prepayment(self, nights: list[Decimal], *, arrival: date, booked_on: date) -> Prepayment:
        """If the term has already passed when booking, it is paid on arrival."""
        amount = self.prepay.of(nights)
        if not amount:
            return Prepayment(Decimal(0), None)
        days = []
        if self.days_after is not None:
            days.append(booked_on + timedelta(days=self.days_after))
        if self.days_before is not None:
            days.append(arrival - timedelta(days=self.days_before))
        due = min(days, default=arrival)
        if booked_on <= due < arrival:
            return Prepayment(amount, due, self.release_unpaid)
        return Prepayment(amount, arrival)

    def rest_due(self, *, arrival: date, booked_on: date) -> date | None:
        """None if the rest is paid on arrival."""
        if self.rest_days_before is None or self.prepay.kind not in (ShareKind.NIGHTS, ShareKind.PERCENT):
            return None
        due = arrival - timedelta(days=self.rest_days_before)
        return due if booked_on <= due < arrival else None

    def penalty(self, nights: list[Decimal], *, arrival: date, on: date, no_show: bool = False) -> Decimal:
        if not self.is_refundable:
            return sum(nights, Decimal(0))
        if no_show:
            return self.no_show.of(nights)
        passed = [step for step in self.steps if (arrival - on).days < step.days]
        return min(passed, key=lambda step: step.days).share.of(nights) if passed else Decimal(0)


# --------------------------------------------------------------------------
# In words
# --------------------------------------------------------------------------
def _day(value: date) -> str:
    return date_format(value, "d.m.Y")


def _money(amount: Decimal) -> str:
    decimals = 0 if amount == amount.to_integral_value() else 2
    return f"{number_format(amount, decimals, use_l10n=True)} €"


def _before_arrival(days: int) -> str:
    if days == 0:
        return _("the day of arrival")
    return ngettext("%(days)s day before the arrival", "%(days)s days before the arrival", days) % {
        "days": days
    }


def _prepay_terms(terms: Terms) -> str:
    after = before = ""
    if terms.days_after == 0:
        after = _("on the day of the reservation")
    elif terms.days_after is not None:
        after = ngettext(
            "up to %(days)s day after the reservation",
            "up to %(days)s days after the reservation",
            terms.days_after,
        ) % {"days": terms.days_after}
    if terms.days_before is not None:
        before = _("up to %(when)s") % {"when": _before_arrival(terms.days_before)}
    if after and before:
        return _("%(first)s or %(second)s, whichever is earlier") % {"first": after, "second": before}
    return after or before


def describe(terms: Terms) -> list[str]:
    """The conditions in general, without dates and amounts."""
    if terms.prepay.kind == ShareKind.NONE:
        lines = [_("No prepayment: the stay is paid at the hotel.")]
    else:
        text = _("Prepayment: %(share)s, %(when)s.")
        lines = [text % {"share": terms.prepay, "when": _prepay_terms(terms)}]
        if terms.release_unpaid:
            lines.append(
                _("If it is not paid in time, the reservation is given up and the room is free again.")
            )
        if terms.rest_days_before is not None:
            lines.append(
                _("The rest is paid up to %(when)s.") % {"when": _before_arrival(terms.rest_days_before)}
            )
    if not terms.is_refundable:
        return [*lines, _("Non-refundable: a cancellation or a no-show costs the whole stay.")]
    if terms.steps:
        when = _before_arrival(terms.steps[0].days)
        lines.append(_("Free cancellation up to %(when)s.") % {"when": when})
    for step in terms.steps:
        if step.days:
            text = _("A cancellation later than %(when)s costs: %(share)s.")
            lines.append(text % {"when": _before_arrival(step.days), "share": step.share})
    return [*lines, _("A no-show costs: %(share)s.") % {"share": terms.no_show}]


def prepayment_text(
    prepayment: Prepayment, arrival: date | None, *, paid: Decimal = Decimal(0), on: date | None = None
) -> str:
    """``on`` is today, to say that the term has passed."""
    if not prepayment.amount:
        return _("No prepayment: the stay is paid at the hotel.")
    amount = _money(prepayment.amount)
    if paid >= prepayment.amount:
        return _("The prepayment of %(amount)s is paid.") % {"amount": amount}
    if prepayment.due is None or prepayment.due == arrival:
        return _("Pay %(amount)s on arrival.") % {"amount": amount}
    values = {"amount": amount, "day": _day(prepayment.due)}
    if on and prepayment.due < on:
        if prepayment.release:
            return _("%(amount)s were not paid by %(day)s: the rooms are free again.") % values
        return _("%(amount)s had to be paid by %(day)s.") % values
    if prepayment.release:
        return _("Pay %(amount)s by %(day)s, otherwise the reservation is given up.") % values
    return _("Pay %(amount)s by %(day)s.") % values


def rest_text(due: date) -> str:
    return _("Pay the rest by %(day)s.") % {"day": _day(due)}


def cancellation_text(terms: Terms, nights: list[Decimal], *, arrival: date, on: date) -> list[str]:
    """What a cancellation costs from ``on`` until the arrival. What has already passed is left out."""
    if not terms.is_refundable:
        text = _("Non-refundable: a cancellation or a no-show costs %(amount)s.")
        return [text % {"amount": _money(sum(nights, Decimal(0)))}]
    lines = []
    if terms.steps:
        free_until = arrival - timedelta(days=terms.steps[0].days)
        if free_until >= on:
            lines.append(_("Free cancellation until %(day)s.") % {"day": _day(free_until)})
    for number, step in enumerate(terms.steps):
        start = arrival - timedelta(days=step.days - 1)
        following = terms.steps[number + 1 : number + 2]
        end = arrival - timedelta(days=following[0].days) if following else arrival
        if end < max(start, on):
            continue
        amount = _money(step.share.of(nights))
        if start <= on:
            lines.append(_("A cancellation now costs %(amount)s.") % {"amount": amount})
        else:
            text = _("A cancellation from %(day)s costs %(amount)s.")
            lines.append(text % {"day": _day(start), "amount": amount})
    return [*lines, _("A no-show costs %(amount)s.") % {"amount": _money(terms.no_show.of(nights))}]


def conditions(terms: Terms, nights: list[Decimal], *, arrival: date, booked_on: date) -> list[str]:
    """Everything for a stay that is about to be booked."""
    prepayment = terms.prepayment(nights, arrival=arrival, booked_on=booked_on)
    rest_due = terms.rest_due(arrival=arrival, booked_on=booked_on)
    return [
        prepayment_text(prepayment, arrival),
        *([rest_text(rest_due)] if rest_due else []),
        *cancellation_text(terms, nights, arrival=arrival, on=booked_on),
    ]
