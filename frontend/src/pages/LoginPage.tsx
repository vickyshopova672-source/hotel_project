import { Alert, Button, PasswordInput, Stack, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";

import { useLogin } from "../auth/hooks";
import { AuthCard } from "../components/AuthCard";
import { useErrorMessage } from "../i18n/useErrorMessage";

export function LoginPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const location = useLocation();
  const login = useLogin();

  const form = useForm({
    initialValues: { email: "", password: "" },
    validate: {
      email: (value) => (/^\S+@\S+\.\S+$/.test(value.trim()) ? null : t("validation.email")),
      password: (value) => (value ? null : t("validation.required")),
    },
  });

  const submit = form.onSubmit(({ email, password }) => {
    login.mutate(
      { email: email.trim(), password },
      {
        onSuccess: (user) => {
          const from = (location.state as { from?: string } | null)?.from;
          navigate(user.must_change_password ? "/change-password" : (from ?? "/"), { replace: true });
        },
      },
    );
  });

  return (
    <AuthCard title={t("login.title")}>
      <form onSubmit={submit} noValidate>
        <Stack>
          {login.isError && (
            <Alert color="red" role="alert">
              {errorMessage(login.error)}
            </Alert>
          )}
          <TextInput
            label={t("login.email")}
            type="email"
            autoComplete="username"
            autoFocus
            {...form.getInputProps("email")}
          />
          <PasswordInput
            label={t("login.password")}
            autoComplete="current-password"
            {...form.getInputProps("password")}
          />
          <Button type="submit" loading={login.isPending} fullWidth>
            {t("login.submit")}
          </Button>
        </Stack>
      </form>
    </AuthCard>
  );
}
