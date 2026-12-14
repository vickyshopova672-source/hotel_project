import { Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";

interface CancelFormProps {
  message: string;
  onSubmit: (reason: string) => Promise<unknown>;
  onClose: () => void;
}

export function CancelForm({ message, onSubmit, onClose }: CancelFormProps) {
  const { t } = useTranslation();
  const form = useForm({ initialValues: { reason: "" } });
  return (
    <FormModal
      title={t("reservations.cancelTitle")}
      form={form}
      successMessage={t("reservations.cancelled")}
      onClose={onClose}
      onSubmit={({ reason }) => onSubmit(reason.trim())}
    >
      <Text>{message}</Text>
      <TextInput label={t("fields.reason")} maxLength={200} {...form.getInputProps("reason")} />
    </FormModal>
  );
}
