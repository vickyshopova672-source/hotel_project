import { SimpleGrid, Switch, Textarea, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { companies, type Company } from "../organizations/api";
import { ContactFields, contactValues, withFullWebsite } from "../organizations/ContactFields";

export function CompaniesPage() {
  const { t } = useTranslation();
  const columns: Column<Company>[] = [
    {
      key: "name",
      header: t("fields.name"),
      sortBy: "name",
      render: (company) => <RecordLink to={`/companies/${company.id}`}>{company.name}</RecordLink>,
    },
    { key: "eik", header: t("fields.eik"), sortBy: "eik", render: (company) => company.eik },
    { key: "vat", header: t("fields.vat_number"), render: (company) => company.vat_number || "—" },
    { key: "city", header: t("fields.city"), sortBy: "city", render: (company) => company.city || "—" },
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (company) => <ActiveBadge active={company.is_active} />,
    },
  ];
  return (
    <ResourcePage
      resource={companies}
      title={t("nav.companies")}
      createLabel={t("companies.create")}
      columns={columns}
      nameOf={(company) => company.name}
      renderForm={(company, onClose) => <CompanyForm company={company} onClose={onClose} />}
    />
  );
}

function CompanyForm({ company, onClose }: { company: Company | null; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      name: company?.name ?? "",
      name_latin: company?.name_latin ?? "",
      eik: company?.eik ?? "",
      vat_number: company?.vat_number ?? "",
      manager_name: company?.manager_name ?? "",
      ...contactValues(company),
      is_active: company?.is_active ?? true,
      notes: company?.notes ?? "",
    },
    validate: { name: isNotEmpty(t("validation.required")), eik: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={company ? t("crud.editTitle", { name: company.name }) : t("companies.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={(values) => {
        const input = withFullWebsite(values);
        return company ? companies.update(company.id, input) : companies.create(input);
      }}
    >
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
        <TextInput label={t("fields.name_latin")} {...form.getInputProps("name_latin")} />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <TextInput label={t("fields.eik")} required {...form.getInputProps("eik")} />
        <TextInput
          label={t("fields.vat_number")}
          placeholder={t("companies.vatPlaceholder")}
          {...form.getInputProps("vat_number")}
        />
        <TextInput label={t("fields.manager_name")} {...form.getInputProps("manager_name")} />
      </SimpleGrid>
      <ContactFields form={form} />
      <Textarea label={t("fields.notes")} rows={2} {...form.getInputProps("notes")} />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
