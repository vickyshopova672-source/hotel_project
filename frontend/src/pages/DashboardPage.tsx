import { Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useCurrentUser } from "../auth/hooks";

export function DashboardPage() {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
  return (
    <Stack>
      <Title order={2}>{t("dashboard.title", { name: user?.first_name ?? "" })}</Title>
      <Text c="dimmed">{t("dashboard.intro")}</Text>
    </Stack>
  );
}
