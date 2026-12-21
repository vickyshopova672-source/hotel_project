import { Select, Text } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { fetchFreeRooms, type ReservedRoom, reservedRooms } from "./api";

/** Chooses which room exactly the guests get; only those free for the whole stay are offered. */
export function AssignRoomForm({ room, onClose }: { room: ReservedRoom; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({ initialValues: { room: room.room ?? null } });
  const { data, isSuccess } = useQuery({
    queryKey: [reservedRooms.key, "free-rooms", room.id],
    queryFn: () => fetchFreeRooms(room.id),
  });
  return (
    <FormModal
      title={t("reservations.assignRoom")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => reservedRooms.update(room.id, values)}
    >
      <Select
        label={t("fields.room")}
        placeholder={t("reservations.noRoomYet")}
        searchable
        clearable
        data={(data ?? []).map(({ id, number, amenities }) => ({
          value: id,
          label: [number, ...amenities].join(" · "),
        }))}
        {...form.getInputProps("room")}
      />
      {isSuccess && data.length === 0 && (
        <Text size="sm" c="orange.8">
          {t("reservations.noFreeNumbers")}
        </Text>
      )}
    </FormModal>
  );
}
