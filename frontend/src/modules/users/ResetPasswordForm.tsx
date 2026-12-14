import { Text } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { resetPassword, type User } from "./api";
import { TemporaryPasswordInput } from "./TemporaryPasswordInput";

export function ResetPasswordForm({ user, onClose }: { user: User; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { password: "" },
    validate: { password: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={t("users.resetPasswordTitle", { name: user.full_name })}
      form={form}
      onClose={onClose}
      successMessage={t("users.passwordReset")}
      onSubmit={({ password }) => resetPassword(user.id, password)}
    >
      <Text size="sm">{t("users.resetPasswordIntro")}</Text>
      <TemporaryPasswordInput {...form.getInputProps("password")} />
    </FormModal>
  );
}
