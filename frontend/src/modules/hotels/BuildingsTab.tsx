import { Textarea, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { type Building, buildings } from "../organizations/api";

export function BuildingsTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const columns: Column<Building>[] = [
    { key: "name", header: t("fields.name"), sortBy: "name", render: (building) => building.name },
    { key: "description", header: t("fields.description"), render: (building) => building.description },
  ];
  return (
    <ResourcePage
      resource={buildings}
      filter={{ property: hotelId }}
      title={t("hotels.buildings")}
      createLabel={t("hotels.createBuilding")}
      columns={columns}
      nameOf={(building) => building.name}
      renderForm={(building, onClose) => (
        <BuildingForm building={building} hotelId={hotelId} onClose={onClose} />
      )}
    />
  );
}

interface BuildingFormProps {
  building: Building | null;
  hotelId: string;
  onClose: () => void;
}

function BuildingForm({ building, hotelId, onClose }: BuildingFormProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { name: building?.name ?? "", description: building?.description ?? "" },
    validate: { name: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={building ? t("crud.editTitle", { name: building.name }) : t("hotels.createBuilding")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        building ? buildings.update(building.id, values) : buildings.create({ ...values, property: hotelId })
      }
    >
      <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
      <Textarea label={t("fields.description")} rows={2} {...form.getInputProps("description")} />
    </FormModal>
  );
}
