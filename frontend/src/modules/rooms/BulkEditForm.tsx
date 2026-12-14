import { NumberInput, Select, SimpleGrid, Text } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { AmenitiesSelect } from "./AmenitiesSelect";
import { type Room, updateRooms } from "./api";
import { useBuildingOptions, useRoomTypes } from "./options";

interface BulkEditFormProps {
  rooms: Room[];
  hotelId: string;
  onSaved: () => void;
  onClose: () => void;
}

/** "none" is different from "no change", which is null. */
const NO_BUILDING = "none";

/** The same change for all selected rooms; an empty field means "no change". */
export function BulkEditForm({ rooms, hotelId, onSaved, onClose }: BulkEditFormProps) {
  const { t } = useTranslation();
  const { options: types } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const form = useForm({
    initialValues: {
      room_type: null as string | null,
      building: null as string | null,
      floor: "" as number | string,
      is_active: null as string | null,
      add_amenities: [] as string[],
      remove_amenities: [] as string[],
    },
    validate: {
      room_type: (_value, values) =>
        Object.values(values).every(
          (value) => value === null || value === "" || (Array.isArray(value) && !value.length),
        )
          ? t("rooms.nothingChosen")
          : null,
    },
  });
  const placeholder = t("rooms.noChange");
  return (
    <FormModal
      title={t("rooms.bulkEditTitle", { total: rooms.length })}
      form={form}
      onClose={onClose}
      onSubmit={async (values) => {
        await updateRooms({
          rooms: rooms.map(({ id }) => id),
          ...(values.room_type && { room_type: values.room_type }),
          ...(values.building && { building: values.building === NO_BUILDING ? null : values.building }),
          ...(values.floor !== "" && { floor: Number(values.floor) }),
          ...(values.is_active && { is_active: values.is_active === "true" }),
          add_amenities: values.add_amenities,
          remove_amenities: values.remove_amenities,
        });
        onSaved();
      }}
    >
      <Text size="sm" c="dimmed">
        {t("rooms.bulkEditHint")}
      </Text>
      <SimpleGrid cols={2}>
        <Select
          label={t("fields.room_type")}
          placeholder={placeholder}
          clearable
          data={types}
          {...form.getInputProps("room_type")}
        />
        <Select
          label={t("fields.building")}
          placeholder={placeholder}
          clearable
          data={[{ value: NO_BUILDING, label: t("rooms.noBuilding") }, ...buildings]}
          {...form.getInputProps("building")}
        />
        <NumberInput
          label={t("fields.floor")}
          placeholder={placeholder}
          min={-5}
          max={100}
          allowDecimal={false}
          {...form.getInputProps("floor")}
        />
        <Select
          label={t("crud.status")}
          placeholder={placeholder}
          clearable
          data={[
            { value: "true", label: t("crud.active") },
            { value: "false", label: t("crud.inactive") },
          ]}
          {...form.getInputProps("is_active")}
        />
      </SimpleGrid>
      <AmenitiesSelect label={t("rooms.addAmenities")} {...form.getInputProps("add_amenities")} />
      <AmenitiesSelect label={t("rooms.removeAmenities")} {...form.getInputProps("remove_amenities")} />
    </FormModal>
  );
}
