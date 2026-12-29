import { Text } from "@mantine/core";
import {
  IconArrowBackUp,
  IconDoorEnter,
  IconDoorExit,
  IconKey,
  IconTransfer,
  IconUserX,
  IconX,
} from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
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
  undoCheckIn,
  undoCheckOut,
} from "./api";
import { AssignRoomForm } from "./AssignRoomForm";
import { CancelForm, penaltyRoom } from "./CancelForm";
import { CheckInModal } from "./CheckInModal";
import { ReservedRoomForm } from "./ReservedRoomForm";
import { StatusBadge } from "./StatusBadge";
import { CheckOutForm, MoveForm } from "./StayForms";
import { useGuestsText } from "./useGuestsText";

type Dialog = {
  type: "assign" | "cancel" | "noShow" | "checkIn" | "move" | "checkOut";
  room: ReservedRoom;
} | null;

const isToday = (moment: string | null | undefined) =>
  Boolean(moment) && toIso(new Date(moment ?? "")) === toIso(new Date());

export function ReservedRoomsTab({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const { formatDate, formatDateTime, formatMoney } = useLabels();
  const canEnterGuests = usePermissions()("guests.manage");
  const guestsText = useGuestsText();
  const [dialog, setDialog] = useState<Dialog>(null);
  const close = () => setDialog(null);
  const reopen = useAction((room: ReservedRoom) => reopenRoom(room.id), {
    successMessage: t("reservations.reopened"),
  });

  const undo = useAction(
    (room: ReservedRoom) => (room.status === "checked_in" ? undoCheckIn(room.id) : undoCheckOut(room.id)),
    { successMessage: t("crud.saved") },
  );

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
    const undoAction = (label: string): RowAction => ({
      label,
      icon: <IconArrowBackUp size={16} />,
      onClick: () => undo.mutate(room),
    });
    if (room.status === "checked_out") {
      return isToday(room.checked_out_at) ? [undoAction(t("stays.undoCheckOut"))] : [];
    }
    if (room.status === "checked_in") {
      return [
        {
          label: t("stays.checkOut"),
          icon: <IconDoorExit size={16} />,
          onClick: () => setDialog({ type: "checkOut", room }),
        },
        {
          label: t("stays.move"),
          icon: <IconTransfer size={16} />,
          onClick: () => setDialog({ type: "move", room }),
        },
        ...(isToday(room.checked_in_at) ? [undoAction(t("stays.undoCheckIn"))] : []),
      ];
    }
    const cancelAction: RowAction = {
      label: t("reservations.cancelRoom"),
      icon: <IconX size={16} />,
      onClick: () => setDialog({ type: "cancel", room }),
    };
    // Given up because the prepayment was not paid: first the reservation has to be taken back.
    if (room.status === "confirmed" && reservation.is_expired) return [cancelAction];
    const isDue = room.status === "confirmed" && room.arrival <= toIso(new Date());
    return [
      ...(room.status === "confirmed" && canEnterGuests
        ? [
            {
              label: isDue ? t("stays.checkIn") : t("stays.cameEarlier"),
              icon: <IconDoorEnter size={16} />,
              onClick: () => setDialog({ type: "checkIn", room }),
            },
          ]
        : []),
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
              onClick: () => setDialog({ type: "noShow", room }),
            },
          ]
        : []),
      cancelAction,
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
                {room.policy_reason && (
                  <Text size="xs" c="dimmed">
                    {t("reservations.otherPolicy", {
                      name: room.policy_name ?? "",
                      reason: room.policy_reason,
                    })}
                  </Text>
                )}
              </>
            ),
          },
          {
            key: "room",
            header: t("fields.room"),
            sortBy: "room__number_key",
            render: (room) => (
              <>
                {room.room_number ?? "—"}
                {room.room_stays.slice(0, -1).map(({ number, end }) => (
                  <Text key={end} size="xs" c="dimmed">
                    {t("stays.earlierRoom", { number, until: formatDateTime(end ?? null) })}
                  </Text>
                ))}
              </>
            ),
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
          {
            key: "guests",
            header: t("fields.guests"),
            render: (room) => (
              <>
                {guestsText(room)}
                <Text size="xs" c="dimmed">
                  {room.status === "checked_in"
                    ? t("guests.present", { total: room.present_count })
                    : t("guests.entered", { total: room.guest_count })}
                </Text>
              </>
            ),
          },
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
        canEdit={(room) => isOpen(room.status) || room.status === "checked_in"}
        canDelete={(room) => isOpen(room.status) || room.status === "cancelled"}
        extraActions={actions}
        renderForm={(room, onClose) => (
          <ReservedRoomForm reservation={reservation} room={room} onClose={onClose} />
        )}
      />
      {dialog?.type === "assign" && <AssignRoomForm room={dialog.room} onClose={close} />}
      {dialog?.type === "checkIn" && (
        <CheckInModal roomId={dialog.room.id} client={reservation.client} onClose={close} />
      )}
      {dialog?.type === "move" && <MoveForm room={dialog.room} onClose={close} />}
      {dialog?.type === "checkOut" && (
        <CheckOutForm reservation={reservation} room={dialog.room} onClose={close} />
      )}
      {dialog?.type === "cancel" && (
        <CancelForm
          reservationId={reservation.id}
          message={t("reservations.cancelRoomMessage", { name: dialog.room.room_type_name })}
          rooms={[penaltyRoom(dialog.room, dialog.room.cancellation_penalty)]}
          onSubmit={(values) => cancelRoom(dialog.room.id, values)}
          onClose={close}
        />
      )}
      {dialog?.type === "noShow" && (
        <CancelForm
          reservationId={reservation.id}
          title={t("reservations.markNoShow")}
          message={t("reservations.noShowMessage", { name: dialog.room.room_type_name })}
          withReason={false}
          rooms={[penaltyRoom(dialog.room, dialog.room.no_show_penalty)]}
          onSubmit={(values) => markNoShow(dialog.room.id, values)}
          onClose={close}
        />
      )}
    </>
  );
}
