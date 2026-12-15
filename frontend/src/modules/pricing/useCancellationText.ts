import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";
import type { RatePlan } from "./api";

export function useCancellationText() {
  const { t } = useTranslation();
  const { label } = useLabels();
  return (plan: RatePlan) =>
    plan.is_refundable === false
      ? t("prices.nonRefundable")
      : t("prices.freeCancellationThen", {
          total: plan.free_cancellation_days ?? 0,
          penalty: label("choices", `late_penalty.${plan.late_penalty ?? "first_night"}`),
        });
}
