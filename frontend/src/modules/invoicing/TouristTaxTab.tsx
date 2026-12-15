import { NumberInput, SimpleGrid, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { type TouristTaxRate, touristTaxRates } from "./api";

export function TouristTaxTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  return (
    <>
      <Text size="sm" c="dimmed" mb="sm">
        {t("invoices.touristTaxHint")}
      </Text>
      <ResourcePage
        resource={touristTaxRates}
        filter={{ property: hotelId }}
        title={t("invoices.touristTax")}
        createLabel={t("invoices.addTouristTax")}
        columns={[
          {
            key: "amount",
            header: t("invoices.touristTaxAmount"),
            sortBy: "amount",
            render: (rate) => formatMoney(rate.amount),
          },
          {
            key: "from",
            header: t("fields.valid_from"),
            sortBy: "valid_from",
            render: (rate) => formatDate(rate.valid_from),
          },
        ]}
        nameOf={(rate) => formatMoney(rate.amount)}
        renderForm={(rate, onClose) => <TouristTaxForm rate={rate} hotelId={hotelId} onClose={onClose} />}
      />
    </>
  );
}

interface TouristTaxFormProps {
  rate: TouristTaxRate | null;
  hotelId: string;
  onClose: () => void;
}

function TouristTaxForm({ rate, hotelId, onClose }: TouristTaxFormProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const required = t("validation.required");
  const form = useForm({
    initialValues: {
      amount: (rate ? Number(rate.amount) : "") as number | string,
      valid_from: rate?.valid_from ?? "",
    },
    validate: { amount: isNotEmpty(required), valid_from: isNotEmpty(required) },
  });
  return (
    <FormModal
      title={rate ? t("crud.editTitle", { name: formatMoney(rate.amount) }) : t("invoices.addTouristTax")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, amount: String(values.amount) };
        return rate
          ? touristTaxRates.update(rate.id, input)
          : touristTaxRates.create({ ...input, property: hotelId });
      }}
    >
      <SimpleGrid cols={2}>
        <NumberInput
          label={t("invoices.touristTaxAmount")}
          required
          decimalScale={2}
          allowNegative={false}
          suffix=" €"
          data-autofocus
          {...form.getInputProps("amount")}
        />
        <TextInput
          type="date"
          label={t("fields.valid_from")}
          required
          {...form.getInputProps("valid_from")}
        />
      </SimpleGrid>
    </FormModal>
  );
}
