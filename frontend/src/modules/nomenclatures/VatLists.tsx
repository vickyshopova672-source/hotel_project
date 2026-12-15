import { Badge, NumberInput, SimpleGrid, Switch, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { FormModal } from "../../crud/FormModal";
import { RecordPage } from "../../crud/RecordPage";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { vatCategories, type VatRate, vatRates } from "./api";
import { NomenclatureForm } from "./NomenclatureForm";
import { NomenclatureList } from "./NomenclatureList";
import { useLocalName } from "./options";

const LIST_PATH = "/nomenclatures/vat";
/** "9.00" -> "9%" */
const formatPercent = (rate: string) => `${Number(rate)}%`;

export function VatCategoriesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={vatCategories}
      title={t("nomenclatures.vat")}
      linkTo={(category) => `${LIST_PATH}/${category.id}`}
      columns={[
        {
          key: "rate",
          header: t("nomenclatures.currentRate"),
          render: (category) =>
            category.current_rate === null ? (
              <Badge color="orange" variant="light" tt="none">
                {t("nomenclatures.noRate")}
              </Badge>
            ) : (
              formatPercent(category.current_rate)
            ),
        },
      ]}
      renderForm={(category, onClose) => (
        <NomenclatureForm
          resource={vatCategories}
          record={category}
          extra={{
            legal_ground: category?.legal_ground ?? "",
            is_accommodation: category?.is_accommodation ?? false,
            is_penalty: category?.is_penalty ?? false,
          }}
          toInput={(values) => values}
          onClose={onClose}
        >
          {(form) => (
            <>
              <TextInput
                label={t("fields.legal_ground")}
                description={t("nomenclatures.legalGroundHint")}
                maxLength={200}
                {...form.getInputProps("legal_ground")}
              />
              <Switch
                label={t("fields.is_accommodation")}
                description={t("invoices.accommodationHint")}
                {...form.getInputProps("is_accommodation", { type: "checkbox" })}
              />
              <Switch
                label={t("fields.is_penalty")}
                description={t("charges.penaltyVatHint")}
                {...form.getInputProps("is_penalty", { type: "checkbox" })}
              />
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function VatCategoryPage() {
  const { t } = useTranslation();
  const localName = useLocalName();
  return (
    <RecordPage
      resource={vatCategories}
      listPath={LIST_PATH}
      listLabel={t("nomenclatures.vat")}
      title={localName}
      badge={(category) => <ActiveBadge active={category.is_active} />}
      summary={(category) => [
        {
          label: t("nomenclatures.currentRate"),
          value: category.current_rate === null ? "" : formatPercent(category.current_rate),
        },
        { label: t("fields.legal_ground"), value: category.legal_ground },
        {
          label: t("fields.is_accommodation"),
          value: category.is_accommodation ? t("common.yes") : t("common.no"),
        },
        {
          label: t("fields.is_penalty"),
          value: category.is_penalty ? t("common.yes") : t("common.no"),
        },
      ]}
      tabs={[
        {
          key: "rates",
          label: t("nomenclatures.rates"),
          render: (category) => <VatRates categoryId={category.id} />,
        },
      ]}
    />
  );
}

function VatRates({ categoryId }: { categoryId: string }) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  return (
    <ResourcePage
      resource={vatRates}
      filter={{ category: categoryId }}
      title={t("nomenclatures.rates")}
      createLabel={t("nomenclatures.createRate")}
      columns={[
        { key: "rate", header: t("fields.rate"), sortBy: "rate", render: (r) => formatPercent(r.rate) },
        {
          key: "from",
          header: t("fields.valid_from"),
          sortBy: "valid_from",
          render: (r) => formatDate(r.valid_from),
        },
      ]}
      nameOf={(r) => formatPercent(r.rate)}
      renderForm={(rate, onClose) => <VatRateForm rate={rate} categoryId={categoryId} onClose={onClose} />}
    />
  );
}

interface VatRateFormProps {
  rate: VatRate | null;
  categoryId: string;
  onClose: () => void;
}

function VatRateForm({ rate, categoryId, onClose }: VatRateFormProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      rate: (rate ? Number(rate.rate) : "") as number | string,
      valid_from: rate?.valid_from ?? "",
    },
    validate: {
      rate: isNotEmpty(t("validation.required")),
      valid_from: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={rate ? t("crud.editTitle", { name: formatPercent(rate.rate) }) : t("nomenclatures.createRate")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, rate: String(values.rate) };
        return rate ? vatRates.update(rate.id, input) : vatRates.create({ ...input, category: categoryId });
      }}
    >
      <SimpleGrid cols={2}>
        <NumberInput
          label={t("fields.rate")}
          required
          min={0}
          max={100}
          decimalScale={2}
          allowNegative={false}
          data-autofocus
          {...form.getInputProps("rate")}
        />
        <TextInput
          type="date"
          label={t("fields.valid_from")}
          description={t("nomenclatures.rateFromHint")}
          inputWrapperOrder={["label", "input", "description", "error"]}
          required
          {...form.getInputProps("valid_from")}
        />
      </SimpleGrid>
    </FormModal>
  );
}
