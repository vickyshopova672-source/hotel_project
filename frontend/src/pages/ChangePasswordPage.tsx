import { Alert, Button, Group, Paper, PasswordInput, Stack, Title } from "@mantine/core";
import { useForm } from "@mantine/form";
import { notifications } from "@mantine/notifications";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { ApiError } from "../api/errors";
import { useChangePassword, useCurrentUser } from "../auth/hooks";
import { NewPasswordFields, newPasswordRules } from "../components/NewPasswordFields";
import { useErrorMessage } from "../i18n/useErrorMessage";

export function ChangePasswordPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const { data: user } = useCurrentUser();
  const changePassword = useChangePassword();
  const forced = user?.must_change_password ?? false;

  const form = useForm({
    initialValues: { currentPassword: "", newPassword: "", confirmPassword: "" },
    validate: {
      currentPassword: (value) => (value ? null : t("validation.required")),
      ...newPasswordRules(t),
    },
  });

  const submit = form.onSubmit(({ currentPassword, newPassword }) => {
    changePassword.mutate(
      { current: currentPassword, next: newPassword },
      {
        onSuccess: () => {
          notifications.show({ color: "teal", message: t("password.changed") });
          navigate("/", { replace: true });
        },
        onError: (error) => {
          // Password strength messages come from the backend, already translated.
          if (error instanceof ApiError && error.code === "validation_error") {
            form.setFieldError("newPassword", error.allMessages.join(" "));
          }
        },
      },
    );
  });

  const showAlert =
    changePassword.isError &&
    !(changePassword.error instanceof ApiError && changePassword.error.code === "validation_error");

  return (
    <Paper withBorder p="xl" maw={480}>
      <Title order={2} size="h3" mb="lg">
        {t("password.title")}
      </Title>
      <form onSubmit={submit} noValidate>
        <Stack>
          {forced && <Alert color="yellow">{t("password.forcedNotice")}</Alert>}
          {showAlert && (
            <Alert color="red" role="alert">
              {errorMessage(changePassword.error)}
            </Alert>
          )}
          <PasswordInput
            label={t("password.current")}
            autoComplete="current-password"
            {...form.getInputProps("currentPassword")}
          />
          <NewPasswordFields form={form} />
          <Group justify="flex-end">
            {!forced && (
              <Button variant="default" onClick={() => navigate(-1)}>
                {t("common.cancel")}
              </Button>
            )}
            <Button type="submit" loading={changePassword.isPending}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}
