import {
  Alert,
  Badge,
  Button,
  Code,
  CopyButton,
  Group,
  Image,
  List,
  Paper,
  PasswordInput,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as authApi from "../auth/api";
import { useCurrentUser } from "../auth/hooks";
import { CodeInput } from "../components/CodeInput";
import { FormModal } from "../crud/FormModal";
import { useAction } from "../crud/useAction";
import { useErrorMessage } from "../i18n/useErrorMessage";

/** The login with a code from the phone: every user manages their own. */
export function TwoFactorPage() {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
  const state = useQuery({ queryKey: ["auth", "two-factor"], queryFn: authApi.fetchTwoFactor });
  const [setup, setSetup] = useState<authApi.TwoFactorSetup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);

  const showCodes = (next: string[]) => {
    setSetup(null);
    setCodes(next);
  };

  if (!state.data) return null;
  return (
    <Paper withBorder p="xl" maw={560}>
      <Group justify="space-between" mb="lg">
        <Title order={2} size="h3">
          {t("twoFactor.title")}
        </Title>
        <Badge color={state.data.enabled ? "teal" : "gray"} variant="light" tt="none">
          {t(state.data.enabled ? "twoFactor.on" : "twoFactor.off")}
        </Badge>
      </Group>
      <Stack>
        {user?.must_set_up_two_factor && !codes && (
          <Alert color="yellow">{t("twoFactor.forcedNotice")}</Alert>
        )}
        {codes ? (
          <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />
        ) : state.data.enabled ? (
          <Enabled state={state.data} onCodes={showCodes} />
        ) : setup ? (
          <Confirm setup={setup} onCodes={showCodes} />
        ) : (
          <Start onSetup={setSetup} />
        )}
      </Stack>
    </Paper>
  );
}

function Start({ onSetup }: { onSetup: (setup: authApi.TwoFactorSetup) => void }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const form = useForm({
    initialValues: { password: "" },
    validate: { password: isNotEmpty(t("validation.required")) },
  });

  const submit = form.onSubmit(async ({ password }) => {
    setLoading(true);
    try {
      onSetup(await authApi.startTwoFactor(password));
    } catch (failure) {
      setError(failure);
      setLoading(false);
    }
  });

  return (
    <form onSubmit={submit} noValidate>
      <Stack>
        <Text size="sm">{t("twoFactor.intro")}</Text>
        {error !== null && (
          <Alert color="red" role="alert">
            {errorMessage(error)}
          </Alert>
        )}
        <PasswordInput
          label={t("password.current")}
          autoComplete="current-password"
          {...form.getInputProps("password")}
        />
        <Group justify="flex-end">
          <Button type="submit" loading={loading}>
            {t("twoFactor.turnOn")}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

interface ConfirmProps {
  setup: authApi.TwoFactorSetup;
  onCodes: (codes: string[]) => void;
}

function Confirm({ setup, onCodes }: ConfirmProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { code: "" },
    validate: { code: isNotEmpty(t("validation.required")) },
  });
  const confirm = useAction(async (code: string) => onCodes(await authApi.confirmTwoFactor(code)), {
    successMessage: t("twoFactor.turnedOn"),
  });

  return (
    <form onSubmit={form.onSubmit(({ code }) => confirm.mutate(code))} noValidate>
      <Stack>
        <List type="ordered" size="sm" spacing="xs">
          <List.Item>{t("twoFactor.stepApp")}</List.Item>
          <List.Item>{t("twoFactor.stepScan")}</List.Item>
          <List.Item>{t("twoFactor.stepCode")}</List.Item>
        </List>
        <Image
          src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_code)}`}
          alt={t("twoFactor.qrCode")}
          w={200}
          h={200}
          mx="auto"
        />
        <Text size="sm">
          {t("twoFactor.byHand")} <Code>{setup.secret}</Code>
        </Text>
        <CodeInput {...form.getInputProps("code")} />
        <Group justify="flex-end">
          <Button type="submit" loading={confirm.isPending}>
            {t("twoFactor.confirm")}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { t } = useTranslation();
  return (
    <>
      <Alert color="yellow" title={t("twoFactor.codesTitle")}>
        {t("twoFactor.codesHint")}
      </Alert>
      <SimpleGrid cols={2}>
        {codes.map((code) => (
          <Code key={code} fz="md" ta="center">
            {code}
          </Code>
        ))}
      </SimpleGrid>
      <Group justify="flex-end">
        <CopyButton value={codes.join("\n")}>
          {({ copied, copy }) => (
            <Button variant="default" onClick={copy}>
              {t(copied ? "twoFactor.copied" : "twoFactor.copy")}
            </Button>
          )}
        </CopyButton>
        <Button onClick={onDone}>{t("twoFactor.codesSaved")}</Button>
      </Group>
    </>
  );
}

interface EnabledProps {
  state: authApi.TwoFactorState;
  onCodes: (codes: string[]) => void;
}

function Enabled({ state, onCodes }: EnabledProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<"codes" | "off" | null>(null);
  const close = () => setOpen(null);
  return (
    <>
      <Text size="sm">{t("twoFactor.enabledIntro")}</Text>
      <Text size="sm" c={state.recovery_codes_left < 3 ? "red" : undefined}>
        {t("twoFactor.codesLeft", { left: state.recovery_codes_left })}
      </Text>
      {state.required && (
        <Text size="sm" c="dimmed">
          {t("twoFactor.required")}
        </Text>
      )}
      <Group justify="flex-end">
        {!state.required && (
          <Button color="red" variant="light" onClick={() => setOpen("off")}>
            {t("twoFactor.turnOff")}
          </Button>
        )}
        <Button variant="default" onClick={() => setOpen("codes")}>
          {t("twoFactor.newCodes")}
        </Button>
      </Group>
      {open === "off" && (
        <PasswordAndCode
          title={t("twoFactor.turnOff")}
          successMessage={t("twoFactor.turnedOff")}
          onSubmit={authApi.turnOffTwoFactor}
          onClose={close}
        />
      )}
      {open === "codes" && (
        <PasswordAndCode
          title={t("twoFactor.newCodes")}
          hint={t("twoFactor.newCodesHint")}
          onSubmit={async (values) => onCodes(await authApi.renewRecoveryCodes(values))}
          onClose={close}
        />
      )}
    </>
  );
}

interface PasswordAndCodeProps {
  title: string;
  hint?: string;
  successMessage?: string;
  onSubmit: (values: authApi.PasswordAndCode) => Promise<unknown>;
  onClose: () => void;
}

function PasswordAndCode({ hint, ...dialog }: PasswordAndCodeProps) {
  const { t } = useTranslation();
  const required = isNotEmpty(t("validation.required"));
  const form = useForm({
    initialValues: { password: "", code: "" },
    validate: { password: required, code: required },
  });
  return (
    <FormModal {...dialog} form={form} submitLabel={dialog.title} size="md">
      {hint && <Text size="sm">{hint}</Text>}
      <PasswordInput
        label={t("password.current")}
        autoComplete="current-password"
        {...form.getInputProps("password")}
      />
      <CodeInput {...form.getInputProps("code")} />
    </FormModal>
  );
}
