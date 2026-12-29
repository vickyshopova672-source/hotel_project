import { NumberInput, Select, SimpleGrid, Switch, Textarea, TextInput } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { useChoices } from "../../i18n/useChoices";
import type { Reservation } from "./api";
import { ClientSelect } from "./ClientSelect";
import type { DetailsValues } from "./details";

interface DetailsFieldsProps<V extends DetailsValues> {
  form: UseFormReturnType<V>;
  reservation?: Reservation;
  isInquiry: boolean;
}

export function DetailsFields<V extends DetailsValues>(props: DetailsFieldsProps<V>) {
  const { t } = useTranslation();
  const { form, reservation, isInquiry } = props;
  const sources = useChoices("source");
  return (
    <>
      {isInquiry && (
        <TextInput
          type="date"
          label={t("fields.hold_until")}
          description={t("reservations.holdHint")}
          required
          {...form.getInputProps("hold_until")}
        />
      )}
      <ClientSelect
        label={t("fields.client")}
        required
        current={reservation && { id: reservation.client, name: reservation.client_name }}
        {...form.getInputProps("client")}
      />
      <ClientSelect
        label={t("fields.payer")}
        description={t("reservations.payerHint")}
        current={reservation?.payer ? { id: reservation.payer, name: reservation.payer_name ?? "" } : null}
        {...form.getInputProps("payer")}
      />
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <Select
          label={t("fields.source")}
          allowDeselect={false}
          data={sources}
          {...form.getInputProps("source")}
        />
        <TextInput
          label={t("fields.external_reference")}
          maxLength={50}
          {...form.getInputProps("external_reference")}
        />
      </SimpleGrid>
      <Switch
        label={t("reservations.otherDeposit")}
        description={t("reservations.otherDepositHint")}
        {...form.getInputProps("deposit_manual", { type: "checkbox" })}
      />
      {form.values.deposit_manual && (
        <>
          <SimpleGrid cols={{ base: 1, xs: 2 }}>
            <NumberInput
              label={t("fields.deposit_amount")}
              min={0}
              max={99999999}
              decimalScale={2}
              allowNegative={false}
              suffix=" €"
              {...form.getInputProps("deposit_amount")}
            />
            <TextInput
              type="date"
              label={t("fields.deposit_due")}
              disabled={!form.values.deposit_amount}
              {...form.getInputProps("deposit_due")}
            />
          </SimpleGrid>
          {form.values.deposit_amount && form.values.deposit_due && (
            <Switch
              label={t("fields.release_unpaid")}
              description={t("reservations.releaseHint")}
              {...form.getInputProps("release_unpaid", { type: "checkbox" })}
            />
          )}
          <TextInput
            label={t("fields.deposit_reason")}
            description={t("reservations.depositReasonHint")}
            maxLength={200}
            {...form.getInputProps("deposit_reason")}
          />
        </>
      )}
      <Textarea label={t("fields.notes")} rows={2} {...form.getInputProps("notes")} />
    </>
  );
}
