/** The shared list of services and its categories. */
import { Select, SimpleGrid, Textarea } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { useVatCategoryOptions } from "../nomenclatures/options";
import { serviceCategories, services } from "./api";
import { useServiceCategoryOptions } from "./options";

export function ServicesList() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const categories = useServiceCategoryOptions();
  const vatCategories = useVatCategoryOptions();
  const units = useChoices("unit");
  const labelOf = (options: { value: string; label: string }[], id: string) =>
    options.find(({ value }) => value === id)?.label ?? "";
  return (
    <NomenclatureList
      resource={services}
      title={t("nomenclatures.services")}
      columns={[
        {
          key: "category",
          header: t("fields.category"),
          sortBy: "category__name",
          render: (service) => labelOf(categories, service.category),
        },
        {
          key: "unit",
          header: t("fields.unit"),
          sortBy: "unit",
          render: (service) => formatValue(service.unit, "unit"),
        },
        {
          key: "vat",
          header: t("fields.vat_category"),
          render: (service) => labelOf(vatCategories, service.vat_category),
        },
      ]}
      renderForm={(service, onClose) => (
        <NomenclatureForm
          resource={services}
          record={service}
          extra={{
            category: service?.category ?? "",
            unit: service?.unit ?? ("piece" as const),
            vat_category: service?.vat_category ?? "",
            description: service?.description ?? "",
          }}
          required={["category", "vat_category"]}
          toInput={(values) => values}
          onClose={onClose}
        >
          {(form) => (
            <>
              <SimpleGrid cols={2}>
                <Select
                  label={t("fields.category")}
                  required
                  searchable
                  data={categories}
                  {...form.getInputProps("category")}
                />
                <Select
                  label={t("fields.unit")}
                  allowDeselect={false}
                  data={units}
                  {...form.getInputProps("unit")}
                />
              </SimpleGrid>
              <Select
                label={t("fields.vat_category")}
                required
                searchable
                data={vatCategories}
                {...form.getInputProps("vat_category")}
              />
              <Textarea label={t("fields.description")} rows={2} {...form.getInputProps("description")} />
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function ServiceCategoriesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={serviceCategories}
      title={t("nomenclatures.serviceCategories")}
      renderForm={(category, onClose) => (
        <NomenclatureForm
          resource={serviceCategories}
          record={category}
          extra={{}}
          toInput={(values) => values}
          onClose={onClose}
        />
      )}
    />
  );
}
