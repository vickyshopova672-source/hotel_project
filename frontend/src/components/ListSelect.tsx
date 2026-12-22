import { Select, type SelectProps } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

/** A searchable list. Only what is in it can be chosen: a text that is not there is cleared on leaving
 *  the field, and the user is told why. */
export function ListSelect({ value, error, onBlur, onChange, ...props }: SelectProps) {
  const { t } = useTranslation();
  const [missed, setMissed] = useState("");
  return (
    <Select
      {...props}
      searchable
      nothingFoundMessage={t("crud.notInList")}
      value={value}
      error={missed ? t("crud.notInListNamed", { name: missed }) : error}
      onChange={(...change) => {
        setMissed("");
        onChange?.(...change);
      }}
      onBlur={(event) => {
        // The field still holds what was typed; Mantine clears it after this.
        setMissed(value ? "" : event.currentTarget.value.trim());
        onBlur?.(event);
      }}
    />
  );
}
