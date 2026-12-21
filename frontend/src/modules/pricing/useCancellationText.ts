import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";
import type { RatePlan } from "./api";

type Terms = Pick<RatePlan, "is_refundable" | "free_cancellation_days" | "late_penalty">;

export function useCancellationText() {
  const { t } = useTranslation();
  const { label } = useLabels();
  return (plan: Terms) => {
    if (plan.is_refundable === false) return t("prices.nonRefundable");
    const total = plan.free_cancellation_days ?? 0;
    const penalty = label("choices", `late_penalty.${plan.late_penalty ?? "first_night"}`);
    return total
      ? t("prices.freeCancellationThen", { total, penalty })
      : t("prices.freeCancellationOnArrival", { penalty });
  };
}
