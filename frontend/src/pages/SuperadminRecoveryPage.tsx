import { Alert, Anchor, Button, Stack, Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { ApiError } from "../api/errors";
import { useSuperadminRecovery } from "../auth/hooks";
import { AuthCard } from "../components/AuthCard";
import { NewPasswordFields, newPasswordRules } from "../components/NewPasswordFields";
import { useErrorMessage } from "../i18n/useErrorMessage";

export function SuperadminRecoveryPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const recovery = useSuperadminRecovery();

  const form = useForm({
    initialValues: { code: "", newPassword: "", confirmPassword: "" },
    validate: {
      code: (value) => (value.trim() ? null : t("validation.required")),
      ...newPasswordRules(t),
    },
  });

  const submit = form.onSubmit(({ code, newPassword }) => {
    recovery.mutate(
      { code: code.trim(), password: newPassword },
      {
        onError: (error) => {
          if (error instanceof ApiError && error.code === "validation_error") {
            form.setFieldError("newPassword", error.allMessages.join(" "));
          }
        },
      },
    );
  });

  if (recovery.isSuccess) {
    return (
      <AuthCard title={t("recovery.title")}>
        <Stack>
          <Alert color="teal">{t("recovery.success")}</Alert>
          <Anchor component={Link} to="/login">
            {t("recovery.toLogin")}
          </Anchor>
        </Stack>
      </AuthCard>
    );
  }

  const showAlert =
    recovery.isError && !(recovery.error instanceof ApiError && recovery.error.code === "validation_error");

  return (
    <AuthCard title={t("recovery.title")}>
      <form onSubmit={submit} noValidate>
        <Stack>
          <Text size="sm" c="dimmed">
            {t("recovery.intro")}
          </Text>
          {showAlert && (
            <Alert color="red" role="alert">
              {errorMessage(recovery.error)}
            </Alert>
          )}
          <TextInput
            label={t("recovery.code")}
            autoComplete="one-time-code"
            spellCheck={false}
            {...form.getInputProps("code")}
          />
          <NewPasswordFields form={form} />
          <Button type="submit" loading={recovery.isPending} fullWidth>
            {t("recovery.submit")}
          </Button>
        </Stack>
      </form>
    </AuthCard>
  );
}
