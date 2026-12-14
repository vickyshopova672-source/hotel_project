import { SimpleGrid, Stack, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { type RoomOutage, roomOutages } from "./api";

/** Periods in which rooms cannot be sold. New ones are added from the room itself. */
export function OutagesTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  return (
    <Stack gap="xs">
      <ResourcePage
        resource={roomOutages}
        filter={{ property: hotelId }}
        title={t("rooms.outages")}
        columns={[
          {
            key: "room",
            header: t("fields.room"),
            sortBy: "room__number_key",
            render: (outage) => outage.room_number,
          },
          {
            key: "from",
            header: t("fields.valid_from"),
            sortBy: "valid_from",
            render: (outage) => formatDate(outage.valid_from),
          },
          {
            key: "to",
            header: t("fields.valid_to"),
            sortBy: "valid_to",
            render: (outage) => (outage.valid_to ? formatDate(outage.valid_to) : t("rooms.untilNotice")),
          },
          { key: "reason", header: t("fields.reason"), render: (outage) => outage.reason },
        ]}
        nameOf={(outage) => `${outage.room_number} – ${outage.reason}`}
        renderForm={(outage, onClose) => (
          <OutageForm
            outage={outage}
            roomId={outage?.room ?? ""}
            roomNumber={outage?.room_number ?? ""}
            onClose={onClose}
          />
        )}
      />
      <Text size="sm" c="dimmed">
        {t("rooms.outageHint")}
      </Text>
    </Stack>
  );
}

interface OutageFormProps {
  outage: RoomOutage | null;
  roomId: string;
  roomNumber: string;
  onClose: () => void;
}

export function OutageForm({ outage, roomId, roomNumber, onClose }: OutageFormProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      valid_from: outage?.valid_from ?? "",
      valid_to: outage?.valid_to ?? "",
      reason: outage?.reason ?? "",
    },
    validate: {
      valid_from: isNotEmpty(t("validation.required")),
      reason: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={t("rooms.outageTitle", { number: roomNumber })}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, valid_to: values.valid_to || null };
        return outage ? roomOutages.update(outage.id, input) : roomOutages.create({ ...input, room: roomId });
      }}
    >
      <SimpleGrid cols={2}>
        <TextInput
          type="date"
          label={t("fields.valid_from")}
          required
          data-autofocus
          {...form.getInputProps("valid_from")}
        />
        <TextInput
          type="date"
          label={t("fields.valid_to")}
          description={t("rooms.untilNoticeHint")}
          inputWrapperOrder={["label", "input", "description", "error"]}
          {...form.getInputProps("valid_to")}
        />
      </SimpleGrid>
      <TextInput label={t("fields.reason")} maxLength={200} required {...form.getInputProps("reason")} />
    </FormModal>
  );
}
