import { Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useCurrentUser } from "../auth/hooks";
import { usePermissions } from "../auth/permissions";
import { AwaitedPayments } from "../modules/reservations/AwaitedPayments";

export function DashboardPage() {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
  const can = usePermissions();
  return (
    <Stack>
      <Title order={2}>{t("dashboard.title", { name: user?.first_name ?? "" })}</Title>
      {can("reservations.view") ? <AwaitedPayments /> : <Text c="dimmed">{t("dashboard.intro")}</Text>}
    </Stack>
  );
}
