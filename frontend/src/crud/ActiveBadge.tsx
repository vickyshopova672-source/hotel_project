import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

export function ActiveBadge({ active }: { active?: boolean }) {
  const { t } = useTranslation();
  return (
    <Badge variant="dot" color={active ? "teal" : "gray"} tt="none" miw="max-content">
      {active ? t("crud.active") : t("crud.inactive")}
    </Badge>
  );
}
