import { Alert, NumberInput, Radio, Select, SimpleGrid, Stack, Switch, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm, type UseFormReturnType } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { useLabels } from "../../i18n/useLabels";
import { usePaymentMethodOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { fetchFolio, type Folio, folioKey, type Payment, payments, type Reservation } from "./api";

interface Money {
  amount: number | string;
  paid_on: string;
  method: string | null;
  notes: string;
}

const newMoney = (amount: string): Money => ({ amount, paid_on: toIso(new Date()), method: null, notes: "" });

function useMoneyRules() {
  const { t } = useTranslation();
  const required = isNotEmpty(t("validation.required"));
  return { paid_on: required, amount: required, method: required };
}

const asInput = (
  reservation: Reservation,
  is_refund: boolean,
  { amount, paid_on, method, notes }: Money,
) => ({
  reservation: reservation.id,
  amount: String(amount),
  is_refund,
  method: method ?? "",
  paid_on,
  notes,
});

/** Amount, date, method and notes: the same for received and returned money. */
function MoneyFields<V extends Money>({
  form,
  onAmount,
}: {
  form: UseFormReturnType<V>;
  onAmount?: () => void;
}) {
  const { t } = useTranslation();
  const methods = usePaymentMethodOptions();
  const amount = form.getInputProps("amount");
  return (
    <>
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <NumberInput
          label={t("fields.amount")}
          required
          min={0}
          max={99999999}
          decimalScale={2}
          allowNegative={false}
          suffix=" €"
          {...amount}
          onChange={(value) => {
            // Also called when a choice fills in the amount: only typing makes it another one.
            const isTyped = Number(value) !== Number(form.getValues().amount);
            amount.onChange(value);
            if (isTyped) onAmount?.();
          }}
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
      <TextInput label={t("fields.notes")} maxLength={200} {...form.getInputProps("notes")} />
    </>
  );
}

interface FormProps {
  reservation: Reservation;
  onClose: () => void;
}

/** Asks what the client pays for and fills in the amount. */
export function AcceptPaymentForm(props: FormProps) {
  const { data, isFetchedAfterMount } = useQuery({
    queryKey: folioKey(props.reservation.id),
    queryFn: () => fetchFolio(props.reservation.id),
  });
  // Amounts from before the last payment must not be proposed.
  return data && isFetchedAfterMount ? <Accept folio={data} {...props} /> : null;
}

type What = "deposit" | "nights" | "all" | "other";

function Accept({ folio, reservation, onClose }: FormProps & { folio: Folio }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const { deposit, balance, next_nights: nextNights } = folio;
  const [first] = nextNights;
  // One last night is the same as everything.
  const offersNights = first !== undefined && !(nextNights.length === 1 && first.amount === balance);
  const amounts: Partial<Record<What, string>> = {
    ...(deposit && { deposit }),
    ...(offersNights && { nights: first.amount }),
    ...(Number(balance) > 0 && { all: balance }),
  };
  const isHere = reservation.status === "checked_in" || reservation.status === "checked_out";
  const usual: What = deposit && !isHere ? "deposit" : amounts.all ? "all" : "other";
  const form = useForm({
    initialValues: { ...newMoney(amounts[usual] ?? ""), what: usual as What, nights: "1" },
    validate: useMoneyRules(),
  });
  const { what, amount, nights } = form.values;
  const choose = (value: What) => {
    form.setValues({ what: value, nights: "1", amount: amounts[value] ?? "" });
    form.clearFieldError("amount");
  };
  const extra = Number(amount) - Math.max(Number(balance), 0);
  const withAmount = (key: "payDeposit" | "payNights" | "payAll", value: string) => (
    <>
      {t(`folio.${key}`)} – <b>{formatMoney(value)}</b>
    </>
  );
  return (
    <FormModal
      title={t("folio.accept")}
      form={form}
      onClose={onClose}
      submitLabel={t("folio.acceptSubmit")}
      successMessage={t("folio.accepted")}
      onSubmit={(values) => payments.create(asInput(reservation, false, values))}
    >
      {Object.keys(amounts).length > 0 && (
        <Radio.Group label={t("folio.whatFor")} value={what} onChange={(value) => choose(value as What)}>
          <Stack gap="xs" mt="xs">
            {amounts.deposit && <Radio value="deposit" label={withAmount("payDeposit", amounts.deposit)} />}
            {amounts.nights && <Radio value="nights" label={t("folio.payNights")} />}
            {what === "nights" && (
              <Select
                ml={30}
                aria-label={t("folio.howManyNights")}
                allowDeselect={false}
                data={nextNights.map((item) => ({
                  value: String(item.nights),
                  label: t("folio.nightsUntil", {
                    count: item.nights,
                    day: formatDate(item.until),
                    amount: formatMoney(item.amount),
                  }),
                }))}
                value={nights}
                onChange={(value) => {
                  const chosen = nextNights.find((item) => String(item.nights) === value);
                  if (chosen) form.setValues({ nights: String(chosen.nights), amount: chosen.amount });
                }}
              />
            )}
            {amounts.all && <Radio value="all" label={withAmount("payAll", amounts.all)} />}
            <Radio value="other" label={t("folio.payOther")} />
          </Stack>
        </Radio.Group>
      )}
      <MoneyFields form={form} onAmount={() => form.setFieldValue("what", "other")} />
      {extra > 0 && (
        <Alert color="yellow">{t("folio.moreThanDue", { amount: formatMoney(String(extra)) })}</Alert>
      )}
    </FormModal>
  );
}

export function RefundForm({ reservation, onClose }: FormProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const overpaid = -Number(reservation.balance);
  const form = useForm({
    initialValues: newMoney(overpaid > 0 ? overpaid.toFixed(2) : ""),
    validate: useMoneyRules(),
  });
  return (
    <FormModal
      title={t("folio.refund")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => payments.create(asInput(reservation, true, values))}
    >
      <Text size="sm">{t("folio.refundHint", { amount: formatMoney(reservation.paid) })}</Text>
      <MoneyFields form={form} />
    </FormModal>
  );
}

/** Corrects a payment that was entered wrongly. */
export function EditPaymentForm({ reservation, payment, onClose }: FormProps & { payment: Payment }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      paid_on: payment.paid_on,
      amount: payment.amount as number | string,
      is_refund: payment.is_refund ?? false,
      method: payment.method as string | null,
      notes: payment.notes ?? "",
    },
    validate: useMoneyRules(),
  });
  return (
    <FormModal
      title={t("reservations.editPayment")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => payments.update(payment.id, asInput(reservation, values.is_refund, values))}
    >
      <MoneyFields form={form} />
      <Switch label={t("fields.is_refund")} {...form.getInputProps("is_refund", { type: "checkbox" })} />
    </FormModal>
  );
}
