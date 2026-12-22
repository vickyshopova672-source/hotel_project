import { ActionIcon, Badge, Button, Group, Modal, Stack, Text } from "@mantine/core";
import { IconArrowBackUp, IconDoorEnter, IconDoorExit, IconEye } from "@tabler/icons-react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import type { Column } from "../../crud/DataTable";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { useAction } from "../../crud/useAction";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { notifications } from "@mantine/notifications";
import { useCountryOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { type Guest, guestArrives, guestLeaves, guests, revealGuest, undoGuestArrives } from "./api";
import { GuestForm } from "./GuestForm";

interface GuestListProps {
  title: string;
  /** Inside a reservation: only its guests. */
  filter?: Record<string, string>;
  selects?: { name: string; label: string; data: { value: string; label: string }[] }[];
  /** Where a guest can be added. */
  rooms?: { value: string; label: string }[];
  client?: string;
}

/** The register of guests: of one reservation or of all. */
export function GuestList({ title, filter, selects, rooms = [], client }: GuestListProps) {
  const { t } = useTranslation();
  const { formatDate, formatDateTime } = useLabels();
  const countries = useCountryOptions();
  const country = (code: string) => countries.find(({ value }) => value === code)?.label ?? code;
  const can = usePermissions();
  const canReveal = can("guests.documents");
  const errorMessage = useErrorMessage();
  // Every opening is written in the log, so it happens only on a click and the result is not cached.
  const reveal = useMutation({
    mutationFn: (guest: Guest) => revealGuest(guest.id),
    onError: (error) => notifications.show({ color: "red", message: errorMessage(error) }),
  });
  const leave = useAction((guest: Guest) => guestLeaves(guest.id), { successMessage: t("guests.hasLeft") });

  const arrive = useAction((guest: Guest) => guestArrives(guest.id), {
    successMessage: t("guests.hasArrived"),
  });
  const undoArrive = useAction((guest: Guest) => undoGuestArrives(guest.id), {
    successMessage: t("crud.saved"),
  });
  const isExpected = (guest: Guest) =>
    guest.room_status === "checked_in" && !guest.arrived_at && !guest.is_deleted;

  const columns: Column<Guest>[] = [
    {
      key: "name",
      header: t("fields.name"),
      sortBy: "last_name",
      render: (guest) => (
        <>
          {guest.full_name}
          <Text size="xs" c="dimmed">
            {formatDate(guest.birth_date)}, {country(guest.citizenship)}
          </Text>
        </>
      ),
    },
    {
      key: "room",
      header: t("fields.room"),
      sortBy: "reserved_room__room__number_key",
      render: (guest) => guest.room_number ?? "—",
    },
    ...(filter
      ? []
      : [
          {
            key: "reservation",
            header: t("fields.reservation"),
            render: (guest: Guest) => (
              <RecordLink
                to={`/reservations/${guest.reservation}`}
              >{`№ ${guest.reservation_number}`}</RecordLink>
            ),
          },
        ]),
    {
      key: "numbers",
      header: t("guests.numbers"),
      render: (guest) => (
        <Group gap="xs" wrap="nowrap">
          <div>
            {guest.personal_number_masked || "—"}
            <Text size="xs" c="dimmed">
              {guest.document_number_masked}
            </Text>
          </div>
          {canReveal && (guest.personal_number_masked || guest.document_number_masked) && (
            <ActionIcon
              variant="subtle"
              aria-label={t("guests.revealNamed", { name: guest.full_name })}
              onClick={() => reveal.mutate(guest)}
            >
              <IconEye size={18} />
            </ActionIcon>
          )}
        </Group>
      ),
    },
    {
      key: "arrived",
      header: t("fields.arrived_at"),
      sortBy: "arrived_at",
      render: (guest) =>
        isExpected(guest) ? (
          <Stack gap={4} align="flex-start" w="max-content">
            <Badge variant="light" color="blue" tt="none">
              {t("guests.expected")}
            </Badge>
            {can("guests.manage") && (
              <Button
                size="compact-sm"
                leftSection={<IconDoorEnter size={16} />}
                aria-label={t("guests.arriveNamed", { name: guest.full_name })}
                loading={arrive.isPending && arrive.variables?.id === guest.id}
                onClick={() => arrive.mutate(guest)}
              >
                {t("guests.arrive")}
              </Button>
            )}
          </Stack>
        ) : (
          formatDateTime(guest.arrived_at ?? null)
        ),
    },
    {
      key: "left",
      header: t("fields.left_at"),
      sortBy: "left_at",
      render: (guest) => formatDateTime(guest.left_at ?? null),
    },
    { key: "missing", header: t("guests.register"), render: (guest) => <MissingData guest={guest} /> },
  ];

  return (
    <>
      <ResourcePage
        resource={guests}
        filter={filter}
        selects={selects}
        title={title}
        createLabel={rooms.length > 0 ? t("guests.create") : undefined}
        columns={columns}
        nameOf={(guest) => guest.full_name}
        canDelete={(guest) => !guest.left_at}
        extraActions={(guest) =>
          guest.arrived_at && !guest.left_at
            ? [
                {
                  label: t("guests.leave"),
                  icon: <IconDoorExit size={16} />,
                  onClick: () => leave.mutate(guest),
                },
                ...(guest.room_status === "checked_in" &&
                toIso(new Date(guest.arrived_at)) === toIso(new Date())
                  ? [
                      {
                        label: t("guests.undoArrive"),
                        icon: <IconArrowBackUp size={16} />,
                        onClick: () => undoArrive.mutate(guest),
                      },
                    ]
                  : []),
              ]
            : []
        }
        renderForm={(guest, onClose) => (
          <GuestForm guest={guest} rooms={rooms} client={client} onClose={onClose} />
        )}
      />
      {reveal.data && (
        <Modal
          opened
          onClose={reveal.reset}
          title={reveal.variables?.full_name}
          closeButtonProps={{ "aria-label": t("common.close") }}
        >
          <Stack gap="xs">
            <Text>{`${t("fields.personal_number")}: ${reveal.data.personal_number || "—"}`}</Text>
            <Text>{`${t("fields.document_number")}: ${reveal.data.document_number || "—"}`}</Text>
            <Text size="xs" c="dimmed">
              {t("guests.revealHint")}
            </Text>
          </Stack>
        </Modal>
      )}
    </>
  );
}

/** What the state register requires and is not entered. */
export function MissingData({ guest }: { guest: Guest }) {
  const { t } = useTranslation();
  const { label } = useLabels();
  if (guest.missing.length === 0) {
    return (
      <Badge variant="light" color="teal">
        {t("guests.complete")}
      </Badge>
    );
  }
  return (
    <Text size="xs" c="orange.8">
      {t("guests.missing", { list: guest.missing.map((field) => label("fields", field)).join(", ") })}
    </Text>
  );
}
