import { Badge } from "@mantine/core";

import { useLabels } from "../../i18n/useLabels";
import type { InvoiceState } from "./api";

const COLORS: Record<InvoiceState, string> = { draft: "yellow", issued: "teal", cancelled: "red" };

export function StateBadge({ state }: { state: InvoiceState }) {
  const { label } = useLabels();
  return (
    <Badge color={COLORS[state]} variant="light" tt="none">
      {label("choices", `state.${state}`)}
    </Badge>
  );
}
