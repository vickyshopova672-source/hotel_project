import { Button, Group, NumberInput, Stack, Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { FormModal } from "../../crud/FormModal";
import { SettlementBox } from "./SettlementBox";

/** A room that is dropped, with the penalty that the rate plan proposes for it. */
export interface PenaltyRoom {
  id: string;
  name: string;
  proposed: string;
}

export const penaltyRoom = (
  room: { id: string; room_number?: string | null; room_type_name: string },
  proposed: string | null,
): PenaltyRoom => ({
  id: room.id,
  name: [room.room_number, room.room_type_name].filter(Boolean).join(" · "),
  proposed: proposed ?? "0",
});

export interface CancelValues {
  reason: string;
  /** Only the changed ones; the others get the proposed penalty. */
  penalties: Record<string, string>;
  penaltyReason: string;
}

interface CancelFormProps {
  reservationId: string;
  title?: string;
  message: string;
  /** A no-show has no reason of its own. */
  withReason?: boolean;
  rooms: PenaltyRoom[];
  onSubmit: (values: CancelValues) => Promise<unknown>;
  onClose: () => void;
}

type Amounts = Record<string, number | string>;

const changedRooms = (rooms: PenaltyRoom[], amounts: Amounts) =>
  rooms.filter(({ id, proposed }) => Number(amounts[id] || 0) !== Number(proposed));

export function CancelForm(props: CancelFormProps) {
  const { reservationId, title, message, withReason = true, rooms, onSubmit, onClose } = props;
  const { t } = useTranslation();
  const mayChange = usePermissions()("reservations.price");
  const form = useForm({
    initialValues: {
      reason: "",
      amounts: Object.fromEntries(rooms.map(({ id, proposed }) => [id, Number(proposed)])) as Amounts,
      penalty_reason: "",
    },
    validate: {
      penalty_reason: (value, { amounts }) =>
        changedRooms(rooms, amounts).length > 0 && !value.trim() ? t("validation.required") : null,
    },
  });
  const changed = changedRooms(rooms, form.values.amounts);
  const setAll = (amountOf: (room: PenaltyRoom) => number) =>
    form.setFieldValue("amounts", Object.fromEntries(rooms.map((room) => [room.id, amountOf(room)])));
  const isWaived = rooms.every(({ id }) => !Number(form.values.amounts[id]));
  // Nothing to show when there is no penalty and it cannot be set.
  const shown = rooms.filter(({ proposed }) => mayChange || Number(proposed) > 0);
  return (
    <FormModal
      title={title ?? t("reservations.cancelTitle")}
      form={form}
      successMessage={title ? t("crud.saved") : t("reservations.cancelled")}
      submitLabel={title ?? t("reservations.cancel")}
      closeLabel={t("common.back")}
      onClose={onClose}
      onSubmit={({ reason, amounts, penalty_reason }) =>
        onSubmit({
          reason: reason.trim(),
          penalties: Object.fromEntries(
            changedRooms(rooms, amounts).map(({ id }) => [id, String(amounts[id] || 0)]),
          ),
          penaltyReason: penalty_reason.trim(),
        })
      }
    >
      <Text>{message}</Text>
      {withReason && (
        <TextInput label={t("fields.reason")} maxLength={200} {...form.getInputProps("reason")} />
      )}
      {shown.length > 0 && (
        <Stack gap="xs">
          <div>
            <Text fw={600}>{t("charges.penalty")}</Text>
            <Text size="xs" c="dimmed">
              {t("charges.penaltyHint")}
            </Text>
          </div>
          {shown.map((room) => (
            <NumberInput
              key={room.id}
              label={shown.length > 1 ? room.name : t("fields.amount")}
              min={0}
              decimalScale={2}
              allowNegative={false}
              suffix=" €"
              disabled={!mayChange}
              {...form.getInputProps(`amounts.${room.id}`)}
            />
          ))}
          {mayChange && (
            <Group gap="xs">
              {!isWaived && (
                <Button size="compact-sm" variant="light" onClick={() => setAll(() => 0)}>
                  {t("settlement.waive")}
                </Button>
              )}
              {changed.length > 0 && (
                <Button
                  size="compact-sm"
                  variant="subtle"
                  onClick={() => setAll(({ proposed }) => Number(proposed))}
                >
                  {t("settlement.byConditions")}
                </Button>
              )}
            </Group>
          )}
          {changed.length > 0 && (
            <TextInput
              label={t("charges.penaltyReason")}
              required
              maxLength={200}
              {...form.getInputProps("penalty_reason")}
            />
          )}
        </Stack>
      )}
      <SettlementBox reservationId={reservationId} amounts={form.values.amounts} />
    </FormModal>
  );
}
