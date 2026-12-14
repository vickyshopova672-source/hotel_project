import { Button, Text } from "@mantine/core";
import { IconPlus } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { useHotelOptions } from "../organizations/options";
import { isOpen, reservations } from "./api";
import { ReservationForm } from "./ReservationForm";
import { StatusBadge } from "./StatusBadge";

export function ReservationsPage() {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const hotels = useHotelOptions();
  const statuses = useChoices("status");
  const periods = useChoices("period");
  return (
    <ResourcePage
      resource={reservations}
      title={t("nav.reservations")}
      headerActions={
        <Button component={Link} to="/reservations/new" leftSection={<IconPlus size={18} />}>
          {t("reservations.create")}
        </Button>
      }
      selects={[
        { name: "period", label: t("reservations.period"), data: periods },
        { name: "status", label: t("fields.status"), data: statuses },
        { name: "property", label: t("fields.property"), data: hotels },
      ]}
      columns={[
        {
          key: "number",
          header: "№",
          sortBy: "number",
          render: (row) => <RecordLink to={`/reservations/${row.id}`}>{String(row.number)}</RecordLink>,
        },
        {
          key: "client",
          header: t("fields.client"),
          sortBy: "client__display_name",
          render: (row) => (
            <>
              {row.client_name || t("clients.anonymized")}
              <Text size="xs" c="dimmed">
                {row.property_name}
              </Text>
            </>
          ),
        },
        {
          key: "arrival",
          header: t("fields.arrival"),
          sortBy: "first_arrival",
          render: (row) => formatDate(row.arrival),
        },
        {
          key: "departure",
          header: t("fields.departure"),
          sortBy: "last_departure",
          render: (row) => formatDate(row.departure),
        },
        { key: "rooms", header: t("reservations.roomCount"), render: (row) => row.rooms.length },
        {
          key: "status",
          header: t("fields.status"),
          render: (row) => <StatusBadge status={row.status} expired={row.is_expired} />,
        },
        { key: "total", header: t("reservations.total"), render: (row) => formatMoney(row.total) },
        { key: "balance", header: t("reservations.balance"), render: (row) => formatMoney(row.balance) },
      ]}
      nameOf={(row) => t("reservations.numbered", { number: row.number })}
      canDelete={(row) => isOpen(row.status) || row.status === "cancelled"}
      renderForm={(row, onClose) => row && <ReservationForm reservation={row} onClose={onClose} />}
    />
  );
}
