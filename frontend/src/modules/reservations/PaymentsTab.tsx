import { Button, Stack } from "@mantine/core";
import { IconArrowBackUp } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { type Payment, payments, type Reservation } from "./api";
import { FolioCard } from "./FolioCard";
import { AcceptPaymentForm, EditPaymentForm, RefundForm } from "./PaymentForms";

/** The account: what is covered, and the payments themselves. */
export function PaymentsTab({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const [refunding, setRefunding] = useState(false);
  const amountOf = (payment: Payment) => formatMoney(`${payment.is_refund ? "-" : ""}${payment.amount}`);
  return (
    <Stack gap="xl">
      <FolioCard reservation={reservation} />
      <ResourcePage
        resource={payments}
        filter={{ reservation: reservation.id }}
        title={t("reservations.payments")}
        createLabel={t("folio.accept")}
        headerActions={
          Number(reservation.paid) > 0 && (
            <Button
              variant="default"
              leftSection={<IconArrowBackUp size={18} />}
              onClick={() => setRefunding(true)}
            >
              {t("folio.refund")}
            </Button>
          )
        }
        columns={[
          {
            key: "paid_on",
            header: t("fields.paid_on"),
            sortBy: "paid_on",
            render: (payment) => formatDate(payment.paid_on),
          },
          { key: "amount", header: t("fields.amount"), sortBy: "amount", render: amountOf },
          {
            key: "method",
            header: t("fields.method"),
            sortBy: "method__name",
            render: (payment) => payment.method_name,
          },
          { key: "notes", header: t("fields.notes"), render: (payment) => payment.notes },
        ]}
        nameOf={(payment) => `${formatDate(payment.paid_on)}, ${amountOf(payment)}`}
        renderForm={(payment, onClose) =>
          payment ? (
            <EditPaymentForm reservation={reservation} payment={payment} onClose={onClose} />
          ) : (
            <AcceptPaymentForm reservation={reservation} onClose={onClose} />
          )
        }
      />
      {refunding && <RefundForm reservation={reservation} onClose={() => setRefunding(false)} />}
    </Stack>
  );
}
