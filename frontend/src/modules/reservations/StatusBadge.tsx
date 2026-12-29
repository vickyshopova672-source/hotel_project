import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { type Status, STATUS_COLORS } from "./api";

/** After its term an inquiry, or a reservation without the prepayment, no longer keeps its rooms. */
export function StatusBadge({ status, expired = false }: { status: Status; expired?: boolean }) {
  const { t } = useTranslation();
  const lapsed = expired && (status === "inquiry" || status === "confirmed");
  const text = status === "inquiry" ? t("reservations.expired") : t("reservations.released");
  return (
    <Badge variant="light" color={lapsed ? "gray" : STATUS_COLORS[status]} tt="none" miw="max-content">
      {lapsed ? text : t(`choices.status.${status}`)}
    </Badge>
  );
}
