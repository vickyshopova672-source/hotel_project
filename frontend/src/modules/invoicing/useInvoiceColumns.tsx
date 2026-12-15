import { Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { RecordLink } from "../../crud/RecordLink";
import { useLabels } from "../../i18n/useLabels";
import type { InvoiceRow } from "./api";
import { StateBadge } from "./StateBadge";
import { useInvoiceTitle } from "./useInvoiceTitle";

/** The same in the list of all documents and in a reservation. */
export function useInvoiceColumns(): Column<InvoiceRow>[] {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const titleOf = useInvoiceTitle();
  return [
    {
      key: "number",
      header: t("fields.number"),
      sortBy: "number",
      render: (row) => (
        <>
          <RecordLink to={`/invoices/${row.id}`}>{titleOf(row)}</RecordLink>
          {row.is_advance && (
            <Text size="xs" c="dimmed">
              {t("invoices.advance")}
            </Text>
          )}
        </>
      ),
    },
    {
      key: "issued_on",
      header: t("fields.issued_on"),
      sortBy: "issued_on",
      render: (row) => formatDate(row.issued_on),
    },
    {
      key: "recipient",
      header: t("fields.recipient"),
      sortBy: "client__display_name",
      render: (row) => (
        <>
          {row.recipient_name || t("clients.anonymized")}
          <Text size="xs" c="dimmed">
            {row.company_name}
          </Text>
        </>
      ),
    },
    {
      key: "total",
      header: t("fields.total"),
      sortBy: "total",
      render: (row) => formatMoney(row.signed_total),
    },
    { key: "state", header: t("fields.state"), render: (row) => <StateBadge state={row.state} /> },
  ];
}
