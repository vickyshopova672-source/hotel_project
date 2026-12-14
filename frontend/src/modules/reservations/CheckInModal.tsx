import { Alert, Button, Group, Loader, Modal, Paper, Stack, Text } from "@mantine/core";
import { IconDoorEnter, IconKey, IconPencil, IconPlus } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { checkIn, type Guest, guests, type ReservedRoom, reservedRooms } from "./api";
import { AssignRoomForm } from "./AssignRoomForm";
import { GuestForm } from "./GuestForm";
import { MissingData } from "./GuestList";
import { useGuestsText } from "./useGuestsText";

interface CheckInModalProps {
  roomId: string;
  client: string;
  onClose: () => void;
}

/** Everything needed at the reception: the room, the guests and the check-in itself. */
export function CheckInModal({ roomId, client, onClose }: CheckInModalProps) {
  const { t } = useTranslation();
  const { data: room } = useQuery({
    queryKey: [reservedRooms.key, roomId],
    queryFn: () => reservedRooms.get(roomId),
  });
  const { data: entered } = useQuery({
    queryKey: [guests.key, "list", { reserved_room: roomId }],
    queryFn: () => guests.list({ page: 1, page_size: 100, reserved_room: roomId, ordering: "id" }),
  });
  return (
    <Modal
      opened
      onClose={onClose}
      size="lg"
      title={t("stays.checkInTitle", { name: room?.room_type_name ?? "" })}
      closeOnClickOutside={false}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      {room && entered ? (
        <CheckIn room={room} entered={entered.results} client={client} onClose={onClose} />
      ) : (
        <Loader />
      )}
    </Modal>
  );
}

interface CheckInProps {
  room: ReservedRoom;
  entered: Guest[];
  client: string;
  onClose: () => void;
}

function CheckIn({ room, entered, client, onClose }: CheckInProps) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  const guestsText = useGuestsText();
  const [dialog, setDialog] = useState<"room" | "new" | Guest | null>(null);
  const close = () => setDialog(null);
  const expected = room.adults + (room.children_ages?.length ?? 0);
  const left = expected - entered.length;
  const save = useAction(() => checkIn(room.id), {
    successMessage: t("stays.checkedIn"),
    onSuccess: onClose,
  });
  return (
    <Stack>
      <Text size="sm">
        {`${formatDate(room.arrival)} – ${formatDate(room.departure)}, ${guestsText(room)}`}
      </Text>
      <Group justify="space-between">
        <Text fw={500}>
          {room.room_number ? t("chart.room", { number: room.room_number }) : t("reservations.noRoomYet")}
        </Text>
        <Button
          variant="default"
          size="xs"
          leftSection={<IconKey size={16} />}
          onClick={() => setDialog("room")}
        >
          {t("reservations.assignRoom")}
        </Button>
      </Group>
      {entered.map((guest) => (
        <Paper key={guest.id} withBorder p="xs">
          <Group justify="space-between" wrap="nowrap">
            <div>
              <Text>{guest.full_name}</Text>
              <MissingData guest={guest} />
            </div>
            <Button
              variant="subtle"
              size="xs"
              leftSection={<IconPencil size={16} />}
              aria-label={t("crud.editNamed", { name: guest.full_name })}
              onClick={() => setDialog(guest)}
            >
              {t("crud.edit")}
            </Button>
          </Group>
        </Paper>
      ))}
      {left > 0 && (
        <Button variant="light" leftSection={<IconPlus size={18} />} onClick={() => setDialog("new")}>
          {t("guests.create")}
        </Button>
      )}
      {left !== 0 && (
        <Alert color="yellow">{t("stays.guestsEntered", { entered: entered.length, expected })}</Alert>
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={onClose}>
          {t("common.close")}
        </Button>
        <Button
          leftSection={<IconDoorEnter size={18} />}
          disabled={left !== 0 || !room.room}
          loading={save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          {t("stays.checkIn")}
        </Button>
      </Group>
      {dialog === "room" && <AssignRoomForm room={room} onClose={close} />}
      {dialog && dialog !== "room" && (
        <GuestForm
          guest={dialog === "new" ? null : dialog}
          rooms={[{ value: room.id, label: room.room_type_name }]}
          client={entered.length === 0 ? client : undefined}
          onClose={close}
        />
      )}
    </Stack>
  );
}
