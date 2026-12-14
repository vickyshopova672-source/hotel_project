import { Text } from "@mantine/core";
import { IconArrowBackUp, IconKey, IconUserX, IconX } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ResourcePage, type RowAction } from "../../crud/ResourcePage";
import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { toIso } from "../pricing/dates";
import {
  cancelRoom,
  isOpen,
  markNoShow,
  type Reservation,
  type ReservedRoom,
  reservedRooms,
  reopenRoom,
} from "./api";
import { AssignRoomForm } from "./AssignRoomForm";
import { CancelForm } from "./CancelForm";
import { ReservedRoomForm } from "./ReservedRoomForm";
import { StatusBadge } from "./StatusBadge";
import { useGuestsText } from "./useGuestsText";

type Dialog = { type: "assign" | "cancel"; room: ReservedRoom } | null;

export function ReservedRoomsTab({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const guestsText = useGuestsText();
  const [dialog, setDialog] = useState<Dialog>(null);
  const close = () => setDialog(null);
  const noShow = useAction((room: ReservedRoom) => markNoShow(room.id), {
    successMessage: t("crud.saved"),
  });
  const reopen = useAction((room: ReservedRoom) => reopenRoom(room.id), {
    successMessage: t("reservations.reopened"),
  });

  const actions = (room: ReservedRoom): RowAction[] => {
    if (room.status === "cancelled" || room.status === "no_show") {
      return [
        {
          label: t("reservations.reopen"),
          icon: <IconArrowBackUp size={16} />,
          onClick: () => reopen.mutate(room),
        },
      ];
    }
    if (!isOpen(room.status)) return [];
    const isDue = room.status === "confirmed" && room.arrival <= toIso(new Date());
    return [
      {
        label: t("reservations.assignRoom"),
        icon: <IconKey size={16} />,
        onClick: () => setDialog({ type: "assign", room }),
      },
      ...(isDue
        ? [
            {
              label: t("reservations.markNoShow"),
              icon: <IconUserX size={16} />,
              onClick: () => noShow.mutate(room),
            },
          ]
        : []),
      {
        label: t("reservations.cancelRoom"),
        icon: <IconX size={16} />,
        onClick: () => setDialog({ type: "cancel", room }),
      },
    ];
  };

  return (
    <>
      <ResourcePage
        resource={reservedRooms}
        filter={{ reservation: reservation.id }}
        title={t("reservations.rooms")}
        createLabel={t("reservations.addRoom")}
        columns={[
          {
            key: "type",
            header: t("fields.room_type"),
            sortBy: "room_type__name",
            render: (room) => (
              <>
                {room.room_type_name}
                <Text size="xs" c="dimmed">
                  {room.rate_plan_name}
                </Text>
              </>
            ),
          },
          {
            key: "room",
            header: t("fields.room"),
            sortBy: "room__number_key",
            render: (room) => room.room_number ?? "—",
          },
          {
            key: "arrival",
            header: t("fields.arrival"),
            sortBy: "arrival",
            render: (room) => formatDate(room.arrival),
          },
          {
            key: "departure",
            header: t("fields.departure"),
            sortBy: "departure",
            render: (room) => formatDate(room.departure),
          },
          { key: "guests", header: t("fields.guests"), render: guestsText },
          {
            key: "status",
            header: t("fields.status"),
            sortBy: "status",
            render: (room) => (
              <>
                <StatusBadge status={room.status} expired={reservation.is_expired} />
                {room.cancellation_reason && (
                  <Text size="xs" c="dimmed">
                    {room.cancellation_reason}
                  </Text>
                )}
              </>
            ),
          },
          {
            key: "price",
            header: t("fields.price"),
            sortBy: "price",
            render: (room) => (
              <>
                {formatMoney(room.price)}
                {room.manual_price !== null && (
                  <Text size="xs" c="dimmed">
                    {t("reservations.agreed", { reason: room.manual_price_reason })}
                  </Text>
                )}
              </>
            ),
          },
        ]}
        nameOf={(room) => `${room.room_type_name}, ${formatDate(room.arrival)}`}
        canEdit={(room) => isOpen(room.status)}
        canDelete={(room) => isOpen(room.status) || room.status === "cancelled"}
        extraActions={actions}
        renderForm={(room, onClose) => (
          <ReservedRoomForm reservation={reservation} room={room} onClose={onClose} />
        )}
      />
      {dialog?.type === "assign" && <AssignRoomForm room={dialog.room} onClose={close} />}
      {dialog?.type === "cancel" && (
        <CancelForm
          message={t("reservations.cancelRoomMessage", { name: dialog.room.room_type_name })}
          onSubmit={(reason) => cancelRoom(dialog.room.id, reason)}
          onClose={close}
        />
      )}
    </>
  );
}
