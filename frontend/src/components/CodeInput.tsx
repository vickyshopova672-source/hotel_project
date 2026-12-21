import { TextInput, type TextInputProps } from "@mantine/core";
import { useTranslation } from "react-i18next";

/** The code from the phone, or one of the recovery codes. */
export function CodeInput(props: TextInputProps) {
  const { t } = useTranslation();
  return <TextInput label={t("twoFactor.code")} autoComplete="one-time-code" maxLength={20} {...props} />;
}
