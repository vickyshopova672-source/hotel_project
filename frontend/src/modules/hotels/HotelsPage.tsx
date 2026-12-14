import { Select, SimpleGrid, Switch, Textarea, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { type Hotel, hotels } from "../organizations/api";
import { ContactFields, contactValues, withFullWebsite } from "../organizations/ContactFields";

const stars = (count: number) => "★".repeat(count);

export function HotelsPage() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const columns: Column<Hotel>[] = [
    {
      key: "name",
      header: t("fields.name"),
      sortBy: "name",
      render: (hotel) => <RecordLink to={`/hotels/${hotel.id}`}>{hotel.name}</RecordLink>,
    },
    {
      key: "type",
      header: t("fields.property_type"),
      render: (hotel) => formatValue(hotel.property_type, "property_type"),
    },
    {
      key: "stars",
      header: t("fields.stars"),
      sortBy: "stars",
      render: (hotel) => (hotel.stars ? stars(hotel.stars) : "—"),
    },
    { key: "city", header: t("fields.city"), sortBy: "city", render: (hotel) => hotel.city || "—" },
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (hotel) => <ActiveBadge active={hotel.is_active} />,
    },
  ];
  return (
    <ResourcePage
      resource={hotels}
      title={t("nav.hotels")}
      createLabel={t("hotels.create")}
      columns={columns}
      nameOf={(hotel) => hotel.name}
      renderForm={(hotel, onClose) => <HotelForm hotel={hotel} onClose={onClose} />}
    />
  );
}

function HotelForm({ hotel, onClose }: { hotel: Hotel | null; onClose: () => void }) {
  const { t } = useTranslation();
  const types = useChoices("property_type");
  const form = useForm({
    initialValues: {
      name: hotel?.name ?? "",
      name_latin: hotel?.name_latin ?? "",
      property_type: hotel?.property_type ?? ("hotel" as const),
      stars: hotel?.stars ? String(hotel.stars) : null,
      registration_number: hotel?.registration_number ?? "",
      check_in_time: hotel?.check_in_time?.slice(0, 5) ?? "14:00",
      check_out_time: hotel?.check_out_time?.slice(0, 5) ?? "12:00",
      ...contactValues(hotel),
      is_active: hotel?.is_active ?? true,
      notes: hotel?.notes ?? "",
    },
    validate: {
      name: isNotEmpty(t("validation.required")),
      check_in_time: isNotEmpty(t("validation.required")),
      check_out_time: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={hotel ? t("crud.editTitle", { name: hotel.name }) : t("hotels.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...withFullWebsite(values), stars: values.stars ? Number(values.stars) : null };
        return hotel ? hotels.update(hotel.id, input) : hotels.create(input);
      }}
    >
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
        <TextInput label={t("fields.name_latin")} {...form.getInputProps("name_latin")} />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Select
          label={t("fields.property_type")}
          allowDeselect={false}
          data={types}
          {...form.getInputProps("property_type")}
        />
        <Select
          label={t("fields.stars")}
          clearable
          data={[1, 2, 3, 4, 5].map((count) => ({ value: String(count), label: stars(count) }))}
          {...form.getInputProps("stars")}
        />
        <TextInput label={t("fields.registration_number")} {...form.getInputProps("registration_number")} />
      </SimpleGrid>
      <SimpleGrid cols={2}>
        <TextInput
          type="time"
          label={t("fields.check_in_time")}
          required
          {...form.getInputProps("check_in_time")}
        />
        <TextInput
          type="time"
          label={t("fields.check_out_time")}
          required
          {...form.getInputProps("check_out_time")}
        />
      </SimpleGrid>
      <ContactFields form={form} />
      <Textarea label={t("fields.notes")} rows={2} {...form.getInputProps("notes")} />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
