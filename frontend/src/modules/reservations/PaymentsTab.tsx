import { NumberInput, Select, SimpleGrid, Switch, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { usePaymentMethodOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { type Payment, payments, type Reservation } from "./api";

export function PaymentsTab({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const amountOf = (payment: Payment) => formatMoney(`${payment.is_refund ? "-" : ""}${payment.amount}`);
  return (
    <ResourcePage
      resource={payments}
      filter={{ reservation: reservation.id }}
      title={t("reservations.payments")}
      createLabel={t("reservations.addPayment")}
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
      renderForm={(payment, onClose) => (
        <PaymentForm reservation={reservation} payment={payment} onClose={onClose} />
      )}
    />
  );
}

interface PaymentFormProps {
  reservation: Reservation;
  payment: Payment | null;
  onClose: () => void;
}

function PaymentForm({ reservation, payment, onClose }: PaymentFormProps) {
  const { t } = useTranslation();
  const methods = usePaymentMethodOptions();
  const required = isNotEmpty(t("validation.required"));
  const form = useForm({
    initialValues: {
      paid_on: payment?.paid_on ?? toIso(new Date()),
      amount: (payment?.amount ?? "") as number | string,
      is_refund: payment?.is_refund ?? false,
      method: payment?.method ?? (null as string | null),
      notes: payment?.notes ?? "",
    },
    validate: { paid_on: required, amount: required, method: required },
  });
  return (
    <FormModal
      title={payment ? t("reservations.editPayment") : t("reservations.addPayment")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = {
          ...values,
          reservation: reservation.id,
          amount: String(values.amount),
          method: values.method ?? "",
        };
        return payment ? payments.update(payment.id, input) : payments.create(input);
      }}
    >
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <NumberInput
          label={t("fields.amount")}
          required
          min={0}
          max={99999999}
          decimalScale={2}
          allowNegative={false}
          suffix=" €"
          {...form.getInputProps("amount")}
        />
        <TextInput
          type="date"
          label={t("fields.paid_on")}
          required
          max={toIso(new Date())}
          {...form.getInputProps("paid_on")}
        />
      </SimpleGrid>
      <Select label={t("fields.method")} required data={methods} {...form.getInputProps("method")} />
      <Switch label={t("fields.is_refund")} {...form.getInputProps("is_refund", { type: "checkbox" })} />
      <TextInput label={t("fields.notes")} maxLength={200} {...form.getInputProps("notes")} />
    </FormModal>
  );
}
