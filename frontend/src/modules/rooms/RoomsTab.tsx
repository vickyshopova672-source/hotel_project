import {
  Alert,
  Badge,
  Button,
  NumberInput,
  Select,
  SimpleGrid,
  Switch,
  Textarea,
  TextInput,
} from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { IconPencil, IconTableImport, IconTool } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { AmenitiesSelect } from "./AmenitiesSelect";
import { type Room, rooms } from "./api";
import { BulkAddModal } from "./BulkAddModal";
import { BulkEditForm } from "./BulkEditForm";
import { useBuildingOptions, useRoomTypes } from "./options";
import { OutageForm } from "./OutagesTab";

type Dialog =
  | { type: "bulkAdd" }
  | { type: "bulkEdit"; rooms: Room[]; clear: () => void }
  | { type: "outage"; room: Room }
  | null;

export function RoomsTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const { options: types, loaded } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const [dialog, setDialog] = useState<Dialog>(null);
  const closeDialog = () => setDialog(null);

  const columns: Column<Room>[] = [
    { key: "number", header: t("fields.number"), sortBy: "number_key", render: (room) => room.number },
    { key: "floor", header: t("fields.floor"), sortBy: "floor", render: (room) => room.floor },
    {
      key: "type",
      header: t("fields.room_type"),
      sortBy: "room_type__name",
      render: (room) => types.find(({ value }) => value === room.room_type)?.label ?? "",
    },
    {
      key: "building",
      header: t("fields.building"),
      sortBy: "building__name",
      render: (room) => room.building_name ?? "—",
    },
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (room) =>
        room.out_of_order ? (
          <Badge color="orange" variant="light" tt="none" miw="max-content">
            {t("rooms.outOfOrder")}
          </Badge>
        ) : (
          <ActiveBadge active={room.is_active} />
        ),
    },
  ];
  const selects = [
    { name: "room_type", label: t("fields.room_type"), data: types },
    ...(buildings.length > 0 ? [{ name: "building", label: t("fields.building"), data: buildings }] : []),
  ];

  if (loaded && types.length === 0) return <Alert>{t("rooms.noTypes")}</Alert>;
  return (
    <>
      <ResourcePage
        resource={rooms}
        filter={{ property: hotelId }}
        title={t("rooms.rooms")}
        createLabel={t("rooms.createRoom")}
        headerActions={
          <Button
            variant="default"
            leftSection={<IconTableImport size={18} />}
            onClick={() => setDialog({ type: "bulkAdd" })}
          >
            {t("rooms.bulkAdd")}
          </Button>
        }
        selects={selects}
        bulkActions={(selected, clear) => (
          <Button
            size="xs"
            leftSection={<IconPencil size={16} />}
            onClick={() => setDialog({ type: "bulkEdit", rooms: selected, clear })}
          >
            {t("rooms.editSelected")}
          </Button>
        )}
        extraActions={(room) => [
          {
            label: t("rooms.outOfOrder"),
            icon: <IconTool size={16} />,
            onClick: () => setDialog({ type: "outage", room }),
          },
        ]}
        columns={columns}
        nameOf={(room) => room.number}
        renderForm={(room, onClose) => <RoomForm room={room} hotelId={hotelId} onClose={onClose} />}
      />
      {dialog?.type === "bulkAdd" && <BulkAddModal hotelId={hotelId} onClose={closeDialog} />}
      {dialog?.type === "bulkEdit" && (
        <BulkEditForm rooms={dialog.rooms} hotelId={hotelId} onSaved={dialog.clear} onClose={closeDialog} />
      )}
      {dialog?.type === "outage" && (
        <OutageForm
          outage={null}
          roomId={dialog.room.id}
          roomNumber={dialog.room.number}
          onClose={closeDialog}
        />
      )}
    </>
  );
}

interface RoomFormProps {
  room: Room | null;
  hotelId: string;
  onClose: () => void;
}

function RoomForm({ room, hotelId, onClose }: RoomFormProps) {
  const { t } = useTranslation();
  const { options: types } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const form = useForm({
    initialValues: {
      number: room?.number ?? "",
      floor: (room?.floor ?? "") as number | string,
      building: room?.building ?? null,
      room_type: room?.room_type ?? "",
      amenities: room?.amenities ?? [],
      notes: room?.notes ?? "",
      is_active: room?.is_active ?? true,
    },
    validate: {
      number: isNotEmpty(t("validation.required")),
      floor: isNotEmpty(t("validation.required")),
      room_type: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={room ? t("crud.editTitle", { name: room.number }) : t("rooms.createRoom")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, floor: Number(values.floor) };
        return room ? rooms.update(room.id, input) : rooms.create({ ...input, property: hotelId });
      }}
    >
      <SimpleGrid cols={2}>
        <TextInput
          label={t("fields.number")}
          maxLength={10}
          required
          data-autofocus
          {...form.getInputProps("number")}
        />
        <NumberInput
          label={t("fields.floor")}
          min={-5}
          max={100}
          allowDecimal={false}
          required
          {...form.getInputProps("floor")}
        />
      </SimpleGrid>
      <Select
        label={t("fields.room_type")}
        required
        searchable
        data={types}
        {...form.getInputProps("room_type")}
      />
      {buildings.length > 0 && (
        <Select label={t("fields.building")} clearable data={buildings} {...form.getInputProps("building")} />
      )}
      <AmenitiesSelect
        label={t("rooms.roomAmenities")}
        description={t("rooms.roomAmenitiesHint")}
        {...form.getInputProps("amenities")}
      />
      <Textarea label={t("fields.notes")} rows={2} {...form.getInputProps("notes")} />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
