"""What was submitted to ESTI, the state register of tourists (art. 116 of the Tourism Act)."""

from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from apps.core.encryption import EncryptedTextField
from apps.core.models import AuthoredModel, PublicIdModel, TimeStampedModel
from apps.organizations.models import Property
from apps.reservations.models import Guest


class EstiHotel(TimeStampedModel, AuthoredModel):
    """How a hotel submits its guests. Without this record it does not."""

    property = models.OneToOneField(Property, models.PROTECT, related_name="esti", primary_key=True)
    unique_number = models.CharField(_("unique number in the National Tourist Register"), max_length=500)
    # The earlier guests have been submitted in another way.
    start_on = models.DateField(_("guests who arrived from"))

    history = HistoricalRecords()

    class Meta:
        verbose_name = _("ESTI settings of a hotel")
        verbose_name_plural = _("ESTI settings of the hotels")

    def __str__(self) -> str:
        return f"{self.property}: {self.unique_number}"


class FileState(models.TextChoices):
    WAITING = "waiting", _("Waiting for an answer")
    ACCEPTED = "accepted", _("Accepted by ESTI")
    REJECTED = "rejected", _("Rejected by ESTI")


class EstiFile(PublicIdModel, TimeStampedModel, AuthoredModel):
    """A hotel has at most one waiting file: only its answer tells what has to be submitted next."""

    # Hidden relations ("+"): having been submitted does not keep a hotel or a guest from being deleted.
    property = models.ForeignKey(Property, models.PROTECT, verbose_name=_("hotel"), related_name="+")
    unique_number = models.CharField(max_length=500)
    state = models.CharField(_("status"), max_length=10, choices=FileState.choices, default=FileState.WAITING)
    # Records changed after this moment may differ from what is in the file.
    as_of = models.DateTimeField()
    new_count = models.PositiveIntegerField(default=0)
    changed_count = models.PositiveIntegerField(default=0)
    cancelled_count = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = _("ESTI file")
        verbose_name_plural = _("ESTI files")
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"{self.property} {self.created_at:%Y-%m-%d %H:%M}"


class RowKind(models.TextChoices):
    """The codes of ESTI."""

    NEW = "NEW", _("New")
    CHANGED = "UPD", _("Changed")
    CANCELLED = "DEL", _("Cancelled")


class EstiRow(models.Model):
    """One guest in a file."""

    file = models.ForeignKey(EstiFile, models.CASCADE, related_name="rows")
    guest = models.ForeignKey(Guest, models.PROTECT, related_name="+")
    kind = models.CharField(max_length=3, choices=RowKind.choices)
    # Our number of the stay in ESTI. The same in all rows about it.
    register_number = models.CharField(max_length=60)
    # The columns as JSON. Emptied when the personal data must not be kept any more.
    data = EncryptedTextField(blank=True)

    class Meta:
        verbose_name = _("ESTI record")
        verbose_name_plural = _("ESTI records")
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["file", "guest"], name="esti_row_unique")]

    def __str__(self) -> str:
        return f"{self.kind} {self.register_number}"
