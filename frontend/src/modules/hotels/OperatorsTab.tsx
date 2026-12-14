import { Select, SimpleGrid, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { type Operator, operators } from "../organizations/api";
import { useCompanyOptions } from "../organizations/options";

/** Which company runs which activity in the hotel. */
export function OperatorsTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const { formatDate, formatValue } = useLabels();
  const columns: Column<Operator>[] = [
    {
      key: "activity",
      header: t("fields.activity"),
      sortBy: "activity",
      render: (operator) => formatValue(operator.activity, "activity"),
    },
    { key: "company", header: t("fields.company"), render: (operator) => operator.company_name },
    {
      key: "from",
      header: t("fields.valid_from"),
      sortBy: "valid_from",
      render: (operator) => formatDate(operator.valid_from),
    },
    {
      key: "to",
      header: t("fields.valid_to"),
      sortBy: "valid_to",
      render: (operator) => (operator.valid_to ? formatDate(operator.valid_to) : t("hotels.noEnd")),
    },
  ];
  return (
    <ResourcePage
      resource={operators}
      filter={{ property: hotelId }}
      title={t("hotels.operators")}
      createLabel={t("hotels.createOperator")}
      columns={columns}
      nameOf={(operator) => `${operator.company_name} – ${formatValue(operator.activity, "activity")}`}
      renderForm={(operator, onClose) => (
        <OperatorForm operator={operator} hotelId={hotelId} onClose={onClose} />
      )}
    />
  );
}

interface OperatorFormProps {
  operator: Operator | null;
  hotelId: string;
  onClose: () => void;
}

function OperatorForm({ operator, hotelId, onClose }: OperatorFormProps) {
  const { t } = useTranslation();
  const companyOptions = useCompanyOptions();
  const activities = useChoices("activity");
  const form = useForm({
    initialValues: {
      company: operator?.company ?? "",
      activity: operator?.activity ?? ("accommodation" as const),
      valid_from: operator?.valid_from ?? "",
      valid_to: operator?.valid_to ?? "",
    },
    validate: {
      company: isNotEmpty(t("validation.required")),
      valid_from: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={operator ? t("crud.editTitle", { name: operator.company_name }) : t("hotels.createOperator")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, valid_to: values.valid_to || null };
        return operator
          ? operators.update(operator.id, input)
          : operators.create({ ...input, property: hotelId });
      }}
    >
      <Select
        label={t("fields.company")}
        required
        searchable
        data={companyOptions}
        {...form.getInputProps("company")}
      />
      <Select
        label={t("fields.activity")}
        allowDeselect={false}
        data={activities}
        {...form.getInputProps("activity")}
      />
      <SimpleGrid cols={2}>
        <TextInput
          type="date"
          label={t("fields.valid_from")}
          required
          {...form.getInputProps("valid_from")}
        />
        <TextInput
          type="date"
          label={t("fields.valid_to")}
          description={t("hotels.noEndHint")}
          inputWrapperOrder={["label", "input", "description", "error"]}
          {...form.getInputProps("valid_to")}
        />
      </SimpleGrid>
    </FormModal>
  );
}
