import { Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useChoices } from "../../i18n/useChoices";
import { useHotelOptions } from "../organizations/options";
import { GuestList } from "./GuestList";

/** The register required by the Tourism Act, with what is still missing in it. */
export function GuestsPage() {
  const { t } = useTranslation();
  return (
    <Stack>
      <GuestList
        title={t("nav.guests")}
        selects={[
          { name: "state", label: t("fields.status"), data: useChoices("guest_state") },
          {
            name: "incomplete",
            label: t("guests.register"),
            data: [{ value: "true", label: t("guests.incomplete") }],
          },
          { name: "property", label: t("fields.property"), data: useHotelOptions() },
        ]}
      />
      <Text size="sm" c="dimmed">
        {t("guests.esti")}
      </Text>
    </Stack>
  );
}
