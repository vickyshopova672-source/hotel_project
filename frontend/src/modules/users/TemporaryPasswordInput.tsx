import { Button, Group, TextInput } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { generatePassword } from "./generatePassword";

interface TemporaryPasswordInputProps {
  value?: string;
  error?: ReactNode;
  onChange: (value: string) => void;
}

/** Visible on purpose: the administrator has to hand it over to the user. */
export function TemporaryPasswordInput({ value, error, onChange }: TemporaryPasswordInputProps) {
  const { t } = useTranslation();
  return (
    <Group align="flex-start" wrap="nowrap">
      <TextInput
        flex={1}
        label={t("users.temporaryPassword")}
        description={t("users.temporaryPasswordHint")}
        inputWrapperOrder={["label", "input", "description", "error"]}
        autoComplete="off"
        spellCheck={false}
        required
        value={value}
        error={error}
        onChange={(event) => onChange(event.currentTarget.value)}
      />
      <Button variant="light" mt={25} onClick={() => onChange(generatePassword())}>
        {t("users.generate")}
      </Button>
    </Group>
  );
}
