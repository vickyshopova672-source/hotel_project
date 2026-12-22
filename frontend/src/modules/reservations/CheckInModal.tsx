import {
  Alert,
  Button,
  Checkbox,
  Group,
  List,
  Loader,
  Modal,
  Paper,
  Radio,
  Select,
  Stack,
  Text,
} from "@mantine/core";
import { IconDoorEnter, IconKey, IconPencil, IconPlus } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { toIso } from "../pricing/dates";
import {
  type ArrivalToday,
  checkIn,
  fetchArrivalToday,
  type Guest,
  guests,
  type ReservedRoom,
  reservedRooms,
} from "./api";
import { AssignRoomForm } from "./AssignRoomForm";
import { GuestForm } from "./GuestForm";
import { MissingData } from "./GuestList";
import { useGuestsText } from "./useGuestsText";

interface CheckInModalProps {
  roomId: string;
  client: string;
  onClose: () => void;
}

/** Everything needed at the reception: the room, who has come, another day of arrival, the check-in itself. */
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
  const otherDay = room !== undefined && room.arrival !== toIso(new Date());
  const { data: today } = useQuery({
    queryKey: [reservedRooms.key, "arrival-today", roomId],
    queryFn: () => fetchArrivalToday(roomId),
    enabled: otherDay,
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
      {room && entered && (today || !otherDay) ? (
        <CheckIn
          room={room}
          entered={entered.results}
          today={otherDay ? today : undefined}
          client={client}
          onClose={onClose}
        />
      ) : (
        <Loader />
      )}
    </Modal>
  );
}

interface CheckInProps {
  room: ReservedRoom;
  entered: Guest[];
  /** Only when the guests come on another day than agreed. */
  today?: ArrivalToday;
  client: string;
  onClose: () => void;
}

function CheckIn({ room, entered, today, client, onClose }: CheckInProps) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  const guestsText = useGuestsText();
  const [dialog, setDialog] = useState<"room" | "new" | Guest | null>(null);
  const [absent, setAbsent] = useState<string[]>([]);
  const [payMissed, setPayMissed] = useState(true);
  const [otherRoom, setOtherRoom] = useState<string | null>(null);
  const close = () => setDialog(null);

  const expected = room.adults + (room.children_ages?.length ?? 0);
  const arrived = entered.filter(({ id }) => !absent.includes(id));
  const waiting = expected - arrived.length;
  const early = today !== undefined && today.nights > 0;
  const late = today !== undefined && today.nights < 0;
  // The given room may be taken on the added nights.
  const mustChooseRoom = early && !today.problem && !today.free_rooms.some(({ id }) => id === room.room);
  const roomId = mustChooseRoom ? otherRoom : room.room;

  const save = useAction(
    () =>
      checkIn(room.id, {
        guests: arrived.map(({ id }) => id),
        from_today: early || (late && !payMissed),
        ...(mustChooseRoom && otherRoom && { room: otherRoom }),
      }),
    { successMessage: t("stays.checkedIn"), onSuccess: onClose },
  );

  const steps = [
    !roomId && t("stays.needsRoom"),
    entered.length === 0 && t("stays.needsGuest"),
    entered.length > 0 && arrived.length === 0 && t("stays.needsArrived"),
    entered.length > expected && t("stays.tooManyGuests", { entered: entered.length, expected }),
  ].filter((step) => step !== false);
  const blocked = steps.length > 0 || Boolean(today?.problem);

  return (
    <Stack>
      <Text size="sm">
        {`${formatDate(room.arrival)} – ${formatDate(room.departure)}, ${guestsText(room)}`}
      </Text>
      {today?.problem && (
        <Alert color="red" role="alert" title={early ? t("stays.earlyImpossible") : undefined}>
          {today.problem}
        </Alert>
      )}
      {early && !today.problem && <Early room={room} today={today} />}
      {late && !today.problem && (
        <Late room={room} today={today} payMissed={payMissed} onChange={setPayMissed} />
      )}

      {mustChooseRoom ? (
        <Select
          label={t("fields.room")}
          description={
            room.room_number ? t("stays.roomTakenEarlier", { number: room.room_number }) : undefined
          }
          placeholder={t("stays.chooseRoom")}
          required
          data={today.free_rooms.map(({ id, number, amenities }) => ({
            value: id,
            label: [number, ...amenities].join(" · "),
          }))}
          value={otherRoom}
          onChange={setOtherRoom}
        />
      ) : (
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
      )}

      {expected > 1 && (
        <Text size="sm" c="dimmed">
          {t("stays.whoArrived")}
        </Text>
      )}
      {entered.map((guest) => (
        <Paper key={guest.id} withBorder p="xs">
          <Group justify="space-between" wrap="nowrap">
            <Group wrap="nowrap">
              {expected > 1 && (
                <Checkbox
                  aria-label={t("stays.hasArrivedNamed", { name: guest.full_name })}
                  checked={!absent.includes(guest.id)}
                  onChange={({ currentTarget: { checked } }) =>
                    setAbsent((ids) => (checked ? ids.filter((id) => id !== guest.id) : [...ids, guest.id]))
                  }
                />
              )}
              <div>
                <Text>{guest.full_name}</Text>
                <MissingData guest={guest} />
              </div>
            </Group>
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
      {entered.length < expected && (
        <Button variant="light" leftSection={<IconPlus size={18} />} onClick={() => setDialog("new")}>
          {t("guests.create")}
        </Button>
      )}

      {steps.length > 0 ? (
        <Alert color="yellow" title={t("stays.before")}>
          <List size="sm">
            {steps.map((step) => (
              <List.Item key={step}>{step}</List.Item>
            ))}
          </List>
        </Alert>
      ) : (
        waiting > 0 && (
          <Alert color="blue" title={t("stays.waiting", { total: waiting })}>
            {t("stays.waitingHint")}
          </Alert>
        )
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={onClose}>
          {t("common.close")}
        </Button>
        <Button
          leftSection={<IconDoorEnter size={18} />}
          disabled={blocked}
          loading={save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          {early ? t("stays.checkInToday") : t("stays.checkIn")}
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

/** What changes if the guests come before the agreed day. */
function Early({ room, today }: { room: ReservedRoom; today: ArrivalToday }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  return (
    <Alert color="blue" title={t("stays.early", { date: formatDate(room.arrival) })}>
      {t("stays.earlyHint", {
        total: today.nights,
        amount: formatMoney(today.amount),
        price: formatMoney(today.price),
      })}
    </Alert>
  );
}

interface LateProps {
  room: ReservedRoom;
  today: ArrivalToday;
  payMissed: boolean;
  onChange: (payMissed: boolean) => void;
}

/** Whether the nights before the guests came are paid. */
function Late({ room, today, payMissed, onChange }: LateProps) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  return (
    <Alert color="blue" title={t("stays.late", { date: formatDate(room.arrival) })}>
      <Radio.Group
        label={t("stays.missed", { total: -today.nights })}
        value={payMissed ? "pay" : "drop"}
        onChange={(value) => onChange(value === "pay")}
      >
        <Stack gap="xs" mt="xs">
          <Radio
            value="pay"
            label={t("stays.payMissed", { price: formatMoney(room.price) })}
            description={t("stays.payMissedHint")}
          />
          <Radio
            value="drop"
            label={t("stays.dropMissed", { price: formatMoney(today.price) })}
            description={t("stays.dropMissedHint")}
          />
        </Stack>
      </Radio.Group>
    </Alert>
  );
}
