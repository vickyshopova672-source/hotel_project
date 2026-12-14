import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

import type { Status } from "./api";

const COLORS: Record<Status, string> = {
  inquiry: "yellow",
  confirmed: "teal",
  checked_in: "blue",
  checked_out: "gray",
  cancelled: "red",
  no_show: "red",
};

/** An inquiry whose term has passed no longer keeps its rooms. */
export function StatusBadge({ status, expired = false }: { status: Status; expired?: boolean }) {
  const { t } = useTranslation();
  const lapsed = expired && status === "inquiry";
  return (
    <Badge variant="light" color={lapsed ? "gray" : COLORS[status]} tt="none" miw="max-content">
      {lapsed ? t("reservations.expired") : t(`choices.status.${status}`)}
    </Badge>
  );
}
