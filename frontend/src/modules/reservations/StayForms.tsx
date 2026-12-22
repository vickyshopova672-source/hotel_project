import { Alert, Checkbox, Select, Text } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { FormModal } from "../../crud/FormModal";
import { useLabels } from "../../i18n/useLabels";
import { toIso } from "../pricing/dates";
import {
  checkOut,
  fetchFreeRooms,
  guests,
  moveGuests,
  type Reservation,
  type ReservedRoom,
  reservedRooms,
} from "./api";

/** To another room during the stay. */
export function MoveForm({ room, onClose }: { room: ReservedRoom; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { room: null as string | null },
    validate: { room: isNotEmpty(t("validation.required")) },
  });
  const { data = [] } = useQuery({
    queryKey: [reservedRooms.key, "free-rooms", room.id],
    queryFn: () => fetchFreeRooms(room.id),
  });
  return (
    <FormModal
      title={t("stays.moveTitle", { number: room.room_number ?? "" })}
      form={form}
      submitLabel={t("stays.move")}
      successMessage={t("stays.moved")}
      onClose={onClose}
      onSubmit={(values) => moveGuests(room.id, values.room ?? "")}
    >
      <Select
        label={t("stays.newRoom")}
        required
        searchable
        data={data
          .filter(({ id }) => id !== room.room)
          .map(({ id, number, room_type_name }) => ({ value: id, label: `${number} · ${room_type_name}` }))}
        nothingFoundMessage={t("reservations.noFreeNumbers")}
        {...form.getInputProps("room")}
      />
      <Text size="sm" c="dimmed">
        {t("stays.moveHint")}
      </Text>
    </FormModal>
  );
}

interface CheckOutFormProps {
  reservation: Reservation;
  room: ReservedRoom;
  onClose: () => void;
}

export function CheckOutForm({ reservation, room, onClose }: CheckOutFormProps) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const form = useForm({ initialValues: { charge_unused: false } });
  const isEarlier = toIso(new Date()) < room.departure;
  const unpaid = Number(reservation.balance);
  const { data: expected } = useQuery({
    queryKey: [guests.key, "list", { reserved_room: room.id, state: "expected" }],
    queryFn: () => guests.list({ page: 1, page_size: 100, reserved_room: room.id, state: "expected" }),
    enabled: usePermissions()("guests.view"),
  });
  const neverCame = (expected?.results ?? []).map(({ full_name }) => full_name).join(", ");
  return (
    <FormModal
      title={t("stays.checkOutTitle", { number: room.room_number ?? "" })}
      form={form}
      submitLabel={t("stays.checkOut")}
      successMessage={t("stays.checkedOut")}
      onClose={onClose}
      onSubmit={(values) => checkOut(room.id, values.charge_unused)}
    >
      {neverCame && (
        <Alert color="orange" title={t("stays.neverCame", { names: neverCame })}>
          {t("stays.neverCameHint")}
        </Alert>
      )}
      {unpaid > 0 && (
        <Alert color="orange" role="alert">
          {t("stays.unpaid", { amount: formatMoney(reservation.balance) })}
        </Alert>
      )}
      {isEarlier && (
        <>
          <Text>{t("stays.earlier", { date: formatDate(room.departure) })}</Text>
          <Checkbox
            label={t("stays.chargeUnused")}
            description={t("stays.chargeUnusedHint")}
            {...form.getInputProps("charge_unused", { type: "checkbox" })}
          />
        </>
      )}
      {!isEarlier && unpaid <= 0 && <Text>{t("stays.checkOutMessage")}</Text>}
    </FormModal>
  );
}
