import { Button } from "@mantine/core";
import { IconCheck, IconPencil, IconX } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { RecordLink } from "../../crud/RecordLink";
import { RecordPage } from "../../crud/RecordPage";
import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { cancelReservation, confirmReservation, isOpen, type Reservation, reservations } from "./api";
import { CancelForm } from "./CancelForm";
import { PaymentsTab } from "./PaymentsTab";
import { ReservationForm } from "./ReservationForm";
import { ReservedRoomsTab } from "./ReservedRoomsTab";
import { StatusBadge } from "./StatusBadge";

export function ReservationPage() {
  const { t } = useTranslation();
  const { label, formatDate, formatMoney } = useLabels();
  const can = usePermissions();
  const clientLink = (id: string, name: string) => {
    const text = name || t("clients.anonymized");
    return can("clients.view") ? <RecordLink to={`/clients/${id}`}>{text}</RecordLink> : text;
  };
  const deposit = ({ deposit_amount = "0", deposit_due }: Reservation) =>
    Number(deposit_amount) > 0 &&
    [formatMoney(deposit_amount), deposit_due && t("reservations.until", { date: formatDate(deposit_due) })]
      .filter(Boolean)
      .join(" ");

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
        ...(row.hold_until ? [{ label: t("fields.hold_until"), value: formatDate(row.hold_until) }] : []),
        { label: t("reservations.total"), value: formatMoney(row.total) },
        { label: t("fields.deposit_amount"), value: deposit(row) },
        { label: t("reservations.paid"), value: formatMoney(row.paid) },
        { label: t("reservations.balance"), value: formatMoney(row.balance) },
        { label: t("fields.notes"), value: row.notes },
      ]}
      tabs={[
        {
          key: "rooms",
          label: t("reservations.rooms"),
          render: (row) => <ReservedRoomsTab reservation={row} />,
        },
        {
          key: "payments",
          label: t("reservations.payments"),
          render: (row) => <PaymentsTab reservation={row} />,
        },
      ]}
    />
  );
}

function Actions({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const [dialog, setDialog] = useState<"edit" | "cancel" | null>(null);
  const close = () => setDialog(null);
  const confirm = useAction(() => confirmReservation(reservation.id), {
    successMessage: t("reservations.confirmed"),
  });
  return (
    <>
      {reservation.status === "inquiry" && (
        <Button
          leftSection={<IconCheck size={18} />}
          loading={confirm.isPending}
          onClick={() => confirm.mutate(undefined)}
        >
          {t("reservations.confirm")}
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
      {dialog === "cancel" && (
        <CancelForm
          message={t("reservations.cancelMessage", { number: reservation.number })}
          onSubmit={(reason) => cancelReservation(reservation.id, reason)}
          onClose={close}
        />
      )}
    </>
  );
}
