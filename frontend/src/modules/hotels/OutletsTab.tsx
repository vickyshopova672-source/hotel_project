import { Select, Switch, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { type Outlet, outlets } from "../organizations/api";
import { useCompanyOptions } from "../organizations/options";

/** Places where sales are made: reception, spa, restaurant, ... */
export function OutletsTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const columns: Column<Outlet>[] = [
    { key: "name", header: t("fields.name"), sortBy: "name", render: (outlet) => outlet.name },
    {
      key: "type",
      header: t("fields.outlet_type"),
      sortBy: "outlet_type",
      render: (outlet) => formatValue(outlet.outlet_type, "outlet_type"),
    },
    { key: "company", header: t("hotels.seller"), render: (outlet) => outlet.company_name },
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (outlet) => <ActiveBadge active={outlet.is_active} />,
    },
  ];
  return (
    <ResourcePage
      resource={outlets}
      filter={{ property: hotelId }}
      title={t("hotels.outlets")}
      createLabel={t("hotels.createOutlet")}
      columns={columns}
      nameOf={(outlet) => outlet.name}
      renderForm={(outlet, onClose) => <OutletForm outlet={outlet} hotelId={hotelId} onClose={onClose} />}
    />
  );
}

interface OutletFormProps {
  outlet: Outlet | null;
  hotelId: string;
  onClose: () => void;
}

function OutletForm({ outlet, hotelId, onClose }: OutletFormProps) {
  const { t } = useTranslation();
  const companyOptions = useCompanyOptions();
  const types = useChoices("outlet_type");
  const form = useForm({
    initialValues: {
      name: outlet?.name ?? "",
      outlet_type: outlet?.outlet_type ?? ("reception" as const),
      company: outlet?.company ?? "",
      is_active: outlet?.is_active ?? true,
    },
    validate: {
      name: isNotEmpty(t("validation.required")),
      company: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={outlet ? t("crud.editTitle", { name: outlet.name }) : t("hotels.createOutlet")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        outlet ? outlets.update(outlet.id, values) : outlets.create({ ...values, property: hotelId })
      }
    >
      <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
      <Select
        label={t("fields.outlet_type")}
        allowDeselect={false}
        data={types}
        {...form.getInputProps("outlet_type")}
      />
      <Select
        label={t("hotels.seller")}
        description={t("hotels.sellerHint")}
        required
        searchable
        data={companyOptions}
        {...form.getInputProps("company")}
      />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
