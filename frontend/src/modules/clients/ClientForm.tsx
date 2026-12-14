import { SegmentedControl, Select, SimpleGrid, Switch, Textarea, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { useChoices } from "../../i18n/useChoices";
import { useCountryOptions } from "../nomenclatures/options";
import { ContactFields, contactValues, withFullWebsite } from "../organizations/ContactFields";
import { type Client, clients } from "./api";
import { useClientName } from "./useClientName";

interface ClientFormProps {
  client: Client | null;
  onCreated?: (client: Client) => void;
  onClose: () => void;
}

/** A person and a company have different fields; the kind is chosen only when creating. */
export function ClientForm({ client, onCreated, onClose }: ClientFormProps) {
  const { t } = useTranslation();
  const nameOf = useClientName();
  const kinds = useChoices("client_kind");
  const languages = useChoices("language");
  const countries = useCountryOptions();
  const form = useForm({
    initialValues: {
      kind: client?.kind ?? ("person" as const),
      first_name: client?.first_name ?? "",
      middle_name: client?.middle_name ?? "",
      last_name: client?.last_name ?? "",
      birth_date: client?.birth_date ?? "",
      citizenship: client?.citizenship ?? "",
      company_name: client?.company_name ?? "",
      eik: client?.eik ?? "",
      vat_number: client?.vat_number ?? "",
      manager_name: client?.manager_name ?? "",
      ...contactValues(client),
      language: client?.language ?? ("bg" as const),
      marketing_consent: client?.marketing_consent ?? false,
      marketing_consent_source: client?.marketing_consent_source ?? "",
      notes: client?.notes ?? "",
      is_active: client?.is_active ?? true,
    },
    validate: (values) => {
      const required: (keyof typeof values)[] =
        values.kind === "person" ? ["first_name", "last_name"] : ["company_name"];
      if (values.kind === "company" && values.country === "BG") required.push("eik");
      if (values.marketing_consent) required.push("marketing_consent_source");
      return Object.fromEntries(
        required.filter((field) => !values[field]).map((field) => [field, t("validation.required")]),
      );
    },
  });
  const { kind, country, marketing_consent } = form.values;

  return (
    <FormModal
      title={client ? t("crud.editTitle", { name: nameOf(client) }) : t("clients.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={async ({ kind, ...values }) => {
        const input = {
          ...withFullWebsite(values),
          birth_date: values.birth_date || null,
          citizenship: values.citizenship ?? "",
        };
        if (client) await clients.update(client.id, input);
        else {
          const created = await clients.create({ ...input, kind });
          onCreated?.(created);
        }
      }}
    >
      {!client && (
        <SegmentedControl aria-label={t("fields.kind")} data={kinds} {...form.getInputProps("kind")} />
      )}
      {kind === "person" ? (
        <>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <TextInput
              label={t("fields.first_name")}
              required
              maxLength={100}
              data-autofocus
              {...form.getInputProps("first_name")}
            />
            <TextInput
              label={t("fields.middle_name")}
              maxLength={100}
              {...form.getInputProps("middle_name")}
            />
            <TextInput
              label={t("fields.last_name")}
              required
              maxLength={100}
              {...form.getInputProps("last_name")}
            />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <TextInput type="date" label={t("fields.birth_date")} {...form.getInputProps("birth_date")} />
            <Select
              label={t("fields.citizenship")}
              searchable
              clearable
              data={countries}
              {...form.getInputProps("citizenship")}
            />
          </SimpleGrid>
        </>
      ) : (
        <>
          <TextInput
            label={t("fields.company_name")}
            required
            maxLength={200}
            data-autofocus
            {...form.getInputProps("company_name")}
          />
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <TextInput label={t("fields.eik")} required={country === "BG"} {...form.getInputProps("eik")} />
            <TextInput
              label={t("fields.vat_number")}
              placeholder={t("companies.vatPlaceholder")}
              {...form.getInputProps("vat_number")}
            />
            <TextInput label={t("fields.manager_name")} {...form.getInputProps("manager_name")} />
          </SimpleGrid>
        </>
      )}
      <ContactFields form={form} />
      <Select
        label={t("fields.language")}
        allowDeselect={false}
        data={languages}
        {...form.getInputProps("language")}
      />
      <Switch
        label={t("fields.marketing_consent")}
        {...form.getInputProps("marketing_consent", { type: "checkbox" })}
      />
      {marketing_consent && (
        <TextInput
          label={t("fields.marketing_consent_source")}
          description={t("clients.consentSourceHint")}
          required
          maxLength={200}
          {...form.getInputProps("marketing_consent_source")}
        />
      )}
      <Textarea
        label={t("fields.notes")}
        description={t("clients.notesHint")}
        rows={2}
        {...form.getInputProps("notes")}
      />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
