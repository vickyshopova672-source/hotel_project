import { Alert, Anchor, Button, PasswordInput, Stack, Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";

import { ApiError } from "../api/errors";
import { useLogin } from "../auth/hooks";
import { AuthCard } from "../components/AuthCard";
import { CodeInput } from "../components/CodeInput";
import { useErrorMessage } from "../i18n/useErrorMessage";

const asksForCode = (error: unknown) => error instanceof ApiError && error.code === "two_factor_required";

export function LoginPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const location = useLocation();
  const login = useLogin();
  // The second step: the password was right and the server asks for a code.
  const [codeStep, setCodeStep] = useState(false);

  const form = useForm({
    initialValues: { email: "", password: "", code: "" },
    validate: {
      email: (value) => (/^\S+@\S+\.\S+$/.test(value.trim()) ? null : t("validation.email")),
      password: (value) => (value ? null : t("validation.required")),
      code: (value) => (!codeStep || value.trim() ? null : t("validation.required")),
    },
  });

  const submit = form.onSubmit(({ email, password, code }) => {
    login.mutate(
      { email: email.trim(), password, ...(codeStep && { code: code.trim() }) },
      {
        onSuccess: (user) => {
          const from = (location.state as { from?: string } | null)?.from;
          navigate(user.must_change_password ? "/change-password" : (from ?? "/"), { replace: true });
        },
        onError: (error) => {
          if (asksForCode(error)) setCodeStep(true);
          else form.setFieldValue("code", "");
        },
      },
    );
  });

  const startAgain = () => {
    setCodeStep(false);
    login.reset();
    form.reset();
  };

  return (
    <AuthCard title={t(codeStep ? "login.codeTitle" : "login.title")}>
      <form onSubmit={submit} noValidate>
        <Stack>
          {login.isError && !asksForCode(login.error) && (
            <Alert color="red" role="alert">
              {errorMessage(login.error)}
            </Alert>
          )}
          {codeStep ? (
            <>
              <Text size="sm">{t("login.codeHint")}</Text>
              <CodeInput autoFocus {...form.getInputProps("code")} />
            </>
          ) : (
            <>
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
            </>
          )}
          <Button type="submit" loading={login.isPending} fullWidth>
            {t("login.submit")}
          </Button>
          {codeStep && (
            <Anchor component="button" type="button" size="sm" onClick={startAgain}>
              {t("login.startAgain")}
            </Anchor>
          )}
        </Stack>
      </form>
    </AuthCard>
  );
}
