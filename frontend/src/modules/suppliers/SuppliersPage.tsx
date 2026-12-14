import { NumberInput, Select, SimpleGrid, Switch, Textarea, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { FormModal } from "../../crud/FormModal";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { ContactFields, contactValues, withFullWebsite } from "../organizations/ContactFields";
import { type Supplier, suppliers } from "./api";
import { useSupplierCategoryOptions } from "./options";

export function SuppliersPage() {
  const { t } = useTranslation();
  const categories = useSupplierCategoryOptions();
  return (
    <ResourcePage
      resource={suppliers}
      title={t("nav.suppliers")}
      createLabel={t("suppliers.create")}
      selects={[{ name: "category", label: t("fields.category"), data: categories }]}
      columns={[
        {
          key: "name",
          header: t("fields.name"),
          sortBy: "name",
          render: (supplier) => <RecordLink to={`/suppliers/${supplier.id}`}>{supplier.name}</RecordLink>,
        },
        {
          key: "category",
          header: t("fields.category"),
          sortBy: "category__name",
          render: (supplier) => categories.find(({ value }) => value === supplier.category)?.label ?? "—",
        },
        {
          key: "eik",
          header: t("fields.eik"),
          sortBy: "eik",
          render: (supplier) => supplier.eik || "—",
        },
        { key: "phone", header: t("fields.phone"), render: (supplier) => supplier.phone || "—" },
        {
          key: "status",
          header: t("crud.status"),
          sortBy: "is_active",
          render: (supplier) => <ActiveBadge active={supplier.is_active} />,
        },
      ]}
      nameOf={(supplier) => supplier.name}
      renderForm={(supplier, onClose) => <SupplierForm supplier={supplier} onClose={onClose} />}
    />
  );
}

function SupplierForm({ supplier, onClose }: { supplier: Supplier | null; onClose: () => void }) {
  const { t } = useTranslation();
  const categories = useSupplierCategoryOptions();
  const form = useForm({
    initialValues: {
      name: supplier?.name ?? "",
      category: supplier?.category ?? null,
      eik: supplier?.eik ?? "",
      vat_number: supplier?.vat_number ?? "",
      manager_name: supplier?.manager_name ?? "",
      ...contactValues(supplier),
      payment_term_days: (supplier?.payment_term_days ?? "") as number | string,
      notes: supplier?.notes ?? "",
      is_active: supplier?.is_active ?? true,
    },
    validate: { name: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={supplier ? t("crud.editTitle", { name: supplier.name }) : t("suppliers.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={(values) => {
        const days = values.payment_term_days;
        const input = {
          ...withFullWebsite(values),
          payment_term_days: days === "" ? null : Number(days),
        };
        return supplier ? suppliers.update(supplier.id, input) : suppliers.create(input);
      }}
    >
      <TextInput
        label={t("fields.name")}
        required
        maxLength={200}
        data-autofocus
        {...form.getInputProps("name")}
      />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <TextInput
          label={t("fields.eik")}
          placeholder={t("suppliers.eikHint")}
          {...form.getInputProps("eik")}
        />
        <TextInput
          label={t("fields.vat_number")}
          placeholder={t("companies.vatPlaceholder")}
          {...form.getInputProps("vat_number")}
        />
        <TextInput label={t("fields.manager_name")} {...form.getInputProps("manager_name")} />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <Select
          label={t("fields.category")}
          searchable
          clearable
          data={categories}
          {...form.getInputProps("category")}
        />
        <NumberInput
          label={t("fields.payment_term_days")}
          min={0}
          max={365}
          allowDecimal={false}
          allowNegative={false}
          {...form.getInputProps("payment_term_days")}
        />
      </SimpleGrid>
      <ContactFields form={form} />
      <Textarea label={t("fields.notes")} rows={2} {...form.getInputProps("notes")} />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
