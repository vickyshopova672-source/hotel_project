import { NumberInput, SimpleGrid, Text, Textarea, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { AmenitiesSelect } from "./AmenitiesSelect";
import { roomTypes } from "./api";

type NumberValue = number | string;
const GUEST_FIELDS = ["standard_occupancy", "max_adults", "max_children", "max_occupancy"] as const;

export function RoomTypesTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={roomTypes}
      filter={{ property: hotelId }}
      title={t("rooms.types")}
      createLabel={t("rooms.createType")}
      columns={[
        { key: "code", header: t("fields.code"), sortBy: "code", render: (type) => type.code },
        {
          key: "guests",
          header: t("rooms.guests"),
          sortBy: "max_occupancy",
          render: ({ standard_occupancy: standard, max_occupancy: most }) =>
            most > standard ? `${standard} + ${most - standard}` : standard,
        },
        {
          key: "amenities",
          header: t("fields.amenities"),
          render: (type) => type.amenities?.length || "—",
        },
      ]}
      renderForm={(type, onClose) => (
        <NomenclatureForm
          resource={roomTypes}
          record={type}
          size="xl"
          extra={{
            code: type?.code ?? "",
            description: type?.description ?? "",
            standard_occupancy: (type?.standard_occupancy ?? 2) as NumberValue,
            max_adults: (type?.max_adults ?? 2) as NumberValue,
            max_children: (type?.max_children ?? 0) as NumberValue,
            max_occupancy: (type?.max_occupancy ?? 2) as NumberValue,
            amenities: type?.amenities ?? [],
          }}
          required={["code", ...GUEST_FIELDS]}
          toInput={(values) => ({
            ...values,
            property: hotelId,
            code: values.code.trim().toUpperCase(),
            standard_occupancy: Number(values.standard_occupancy),
            max_adults: Number(values.max_adults),
            max_children: Number(values.max_children),
            max_occupancy: Number(values.max_occupancy),
          })}
          onClose={onClose}
        >
          {(form) => (
            <>
              <TextInput
                label={t("fields.code")}
                description={t("rooms.typeCodeHint")}
                maxLength={10}
                required
                {...form.getInputProps("code")}
              />
              <SimpleGrid cols={{ base: 2, sm: 4 }}>
                {GUEST_FIELDS.map((field) => (
                  <NumberInput
                    key={field}
                    label={t(`fields.${field}`)}
                    required
                    min={field === "max_children" ? 0 : 1}
                    max={50}
                    allowDecimal={false}
                    {...form.getInputProps(field)}
                  />
                ))}
              </SimpleGrid>
              <Text size="xs" c="dimmed">
                {t("rooms.guestsHint")}
              </Text>
              <AmenitiesSelect
                label={t("fields.amenities")}
                description={t("rooms.typeAmenitiesHint")}
                {...form.getInputProps("amenities")}
              />
              <Textarea label={t("fields.description")} rows={2} {...form.getInputProps("description")} />
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}
