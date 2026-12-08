import { PasswordInput } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

interface Values {
  newPassword: string;
  confirmPassword: string;
}

/** "New password" + "repeat" pair shared by password change and recovery. */
export function NewPasswordFields<T extends Values>({ form }: { form: UseFormReturnType<T> }) {
  const { t } = useTranslation();
  return (
    <>
      <PasswordInput
        label={t("password.new")}
        description={t("password.hint")}
        autoComplete="new-password"
        {...form.getInputProps("newPassword")}
      />
      <PasswordInput
        label={t("password.confirm")}
        autoComplete="new-password"
        {...form.getInputProps("confirmPassword")}
      />
    </>
  );
}

export function newPasswordRules(t: (key: "validation.required" | "password.mismatch") => string) {
  return {
    newPassword: (value: string) => (value ? null : t("validation.required")),
    confirmPassword: (value: string, values: Values) =>
      value === values.newPassword ? null : t("password.mismatch"),
  };
}
