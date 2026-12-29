import { Button } from "@mantine/core";
import {
  IconArrowBackUp,
  IconCash,
  IconCheck,
  IconDoorEnter,
  IconDoorExit,
  IconPencil,
  IconX,
} from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { RecordLink } from "../../crud/RecordLink";
import { RecordPage } from "../../crud/RecordPage";
import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { InvoicesTab } from "../invoicing/InvoicesTab";
import { Conditions } from "../pricing/Conditions";
import { addDays, toIso } from "../pricing/dates";
import {
  cancelReservation,
  confirmReservation,
  isOpen,
  type Reservation,
  type ReservedRoom,
  reservations,
  takeBack,
} from "./api";
import { CancelForm, penaltyRoom } from "./CancelForm";
import { ChargesTab } from "./ChargesTab";
import { CheckInModal } from "./CheckInModal";
import { GuestList } from "./GuestList";
import { AcceptPaymentForm, RefundForm } from "./PaymentForms";
import { PaymentsTab } from "./PaymentsTab";
import { ReservationForm } from "./ReservationForm";
import { ReservedRoomsTab } from "./ReservedRoomsTab";
import { StatusBadge } from "./StatusBadge";
import { CheckOutForm } from "./StayForms";

/** Nobody comes any more, so whatever is overpaid has to be returned. */
const isFinished = ({ status }: Reservation) =>
  status === "cancelled" || status === "no_show" || status === "checked_out";

export function ReservationPage() {
  const { t } = useTranslation();
  const { label, formatDate, formatMoney } = useLabels();
  const can = usePermissions();
  const clientLink = (id: string, name: string) => {
    const text = name || t("clients.anonymized");
    return can("clients.view") ? <RecordLink to={`/clients/${id}`}>{text}</RecordLink> : text;
  };
  /** What was agreed with the client, in words. Rooms with the same conditions are told once. */
  const conditions = ({ status, is_expired, deposit_text, deposit_reason, rooms }: Reservation) => {
    const open = rooms.filter((room) => room.conditions.length > 0);
    if (status === "confirmed" && is_expired) return deposit_text; // no cancellation costs any more
    if (open.length === 0) return null;
    const texts = new Set(open.map((room) => room.conditions.join(" ")));
    return (
      <>
        {deposit_text && <Conditions lines={[[deposit_text, deposit_reason].filter(Boolean).join(" ")]} />}
        {texts.size === 1 ? (
          <Conditions lines={open[0]!.conditions} />
        ) : (
          <Conditions lines={open.map((room) => `${room.room_type_name}: ${room.conditions.join(" ")}`)} />
        )}
      </>
    );
  };

  return (
    <RecordPage
      resource={reservations}
      listPath="/reservations"
      listLabel={t("nav.reservations")}
      title={({ number }) => t("reservations.numbered", { number })}
      badge={(row) => <StatusBadge status={row.status} expired={row.is_expired} />}
      actions={(row) => can("reservations.manage") && !row.is_deleted && <Actions reservation={row} />}
      summary={(row) => [
        { label: t("fields.property"), value: row.property_name },
        { label: t("fields.client"), value: clientLink(row.client, row.client_name) },
        { label: t("fields.payer"), value: row.payer && clientLink(row.payer, row.payer_name ?? "") },
        { label: t("fields.source"), value: label("choices", `source.${row.source}`) },
        { label: t("fields.arrival"), value: formatDate(row.arrival) },
        { label: t("fields.departure"), value: formatDate(row.departure) },
        { label: t("fields.external_reference"), value: row.external_reference },
        ...(row.status === "inquiry" && row.hold_until
          ? [{ label: t("fields.hold_until"), value: formatDate(row.hold_until) }]
          : []),
        { label: t("reservations.total"), value: formatMoney(row.total) },
        { label: t("reservations.paid"), value: formatMoney(row.paid) },
        ...(Number(row.charged)
          ? [{ label: t("charges.withPenalties"), value: formatMoney(row.charged) }]
          : []),
        Number(row.balance) < 0
          ? {
              label: isFinished(row) ? t("settlement.toReturn") : t("reservations.overpaid"),
              value: formatMoney(String(-Number(row.balance))),
            }
          : { label: t("reservations.balance"), value: formatMoney(row.balance) },
        { label: t("policies.conditions"), value: conditions(row) },
        { label: t("fields.notes"), value: row.notes },
      ]}
      tabs={[
        {
          key: "rooms",
          label: t("reservations.rooms"),
          render: (row) => <ReservedRoomsTab reservation={row} />,
        },
        ...(can("guests.view")
          ? [{ key: "guests", label: t("fields.guests"), render: (row: Reservation) => <Guests row={row} /> }]
          : []),
        {
          key: "charges",
          label: t("charges.title"),
          render: (row) => <ChargesTab reservation={row} />,
        },
        {
          key: "payments",
          label: t("folio.tab"),
          render: (row) => <PaymentsTab reservation={row} />,
        },
        ...(can("invoices.view")
          ? [
              {
                key: "invoices",
                label: t("nav.invoices"),
                render: (row: Reservation) => <InvoicesTab reservation={row} />,
              },
            ]
          : []),
      ]}
    />
  );
}

function Guests({ row }: { row: Reservation }) {
  const { t } = useTranslation();
  // Those who have not all been entered yet.
  const rooms = row.rooms
    .filter(({ status }) => isOpen(status) || status === "checked_in")
    .filter((room) => room.guest_count < room.adults + (room.children_ages?.length ?? 0))
    .map((room) => ({
      value: room.id,
      label: [room.room_number, room.room_type_name].filter(Boolean).join(" · "),
    }));
  return (
    <GuestList
      title={t("fields.guests")}
      filter={{ reservation: row.id }}
      rooms={row.is_deleted ? [] : rooms}
      client={row.client}
    />
  );
}

function Actions({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const canEnterGuests = usePermissions()("guests.manage");
  const [dialog, setDialog] = useState<"edit" | "cancel" | "pay" | "refund" | "checkIn" | "checkOut" | null>(
    null,
  );
  const today = toIso(new Date());
  // In the week before the arrival the guests may come earlier.
  const soon = toIso(addDays(new Date(), 7));
  const isReleased = reservation.status === "confirmed" && reservation.is_expired;
  const arriving = isReleased
    ? undefined
    : reservation.rooms.find(({ status, arrival }) => status === "confirmed" && arrival <= soon);
  const isEarly = arriving !== undefined && arriving.arrival > today;
  const leaving = reservation.rooms.find(
    ({ status, departure }) => status === "checked_in" && departure <= today,
  );
  const close = () => setDialog(null);
  const confirm = useAction(() => confirmReservation(reservation.id), {
    successMessage: t("reservations.confirmed"),
  });
  const back = useAction(() => takeBack(reservation.id), { successMessage: t("reservations.takenBack") });
  return (
    <>
      {isReleased && (
        <Button
          leftSection={<IconArrowBackUp size={18} />}
          loading={back.isPending}
          onClick={() => back.mutate(undefined)}
        >
          {t("reservations.takeBack")}
        </Button>
      )}
      {reservation.status === "inquiry" && (
        <Button
          leftSection={<IconCheck size={18} />}
          loading={confirm.isPending}
          onClick={() => confirm.mutate(undefined)}
        >
          {t("reservations.confirm")}
        </Button>
      )}
      {arriving && canEnterGuests && (
        <Button
          variant={isEarly ? "default" : "filled"}
          leftSection={<IconDoorEnter size={18} />}
          onClick={() => setDialog("checkIn")}
        >
          {isEarly ? t("stays.cameEarlier") : t("stays.checkIn")}
        </Button>
      )}
      {leaving && (
        <Button leftSection={<IconDoorExit size={18} />} onClick={() => setDialog("checkOut")}>
          {t("stays.checkOut")}
        </Button>
      )}
      {isFinished(reservation) && Number(reservation.balance) < 0 && (
        <Button leftSection={<IconArrowBackUp size={18} />} onClick={() => setDialog("refund")}>
          {t("folio.refund")}
        </Button>
      )}
      {Number(reservation.balance) > 0 && (
        <Button variant="light" leftSection={<IconCash size={18} />} onClick={() => setDialog("pay")}>
          {t("folio.accept")}
        </Button>
      )}
      <Button variant="default" leftSection={<IconPencil size={18} />} onClick={() => setDialog("edit")}>
        {t("crud.edit")}
      </Button>
      {reservation.rooms.some(({ status }) => isOpen(status)) && (
        <Button
          color="red"
          variant="light"
          leftSection={<IconX size={18} />}
          onClick={() => setDialog("cancel")}
        >
          {t("reservations.cancel")}
        </Button>
      )}
      {dialog === "edit" && <ReservationForm reservation={reservation} onClose={close} />}
      {dialog === "pay" && <AcceptPaymentForm reservation={reservation} onClose={close} />}
      {dialog === "refund" && <RefundForm reservation={reservation} onClose={close} />}
      {dialog === "checkIn" && arriving && (
        <CheckInModal roomId={arriving.id} client={reservation.client} onClose={close} />
      )}
      {dialog === "checkOut" && leaving && (
        <CheckOutForm reservation={reservation} room={leaving as ReservedRoom} onClose={close} />
      )}
      {dialog === "cancel" && (
        <CancelForm
          reservationId={reservation.id}
          message={t("reservations.cancelMessage", { number: reservation.number })}
          rooms={reservation.rooms
            .filter(({ status }) => isOpen(status))
            .map((room) => penaltyRoom(room, room.cancellation_penalty))}
          onSubmit={(values) => cancelReservation(reservation.id, values)}
          onClose={close}
        />
      )}
    </>
  );
}
