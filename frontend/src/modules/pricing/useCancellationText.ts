import { useTranslation } from "react-i18next";

import type { RatePlan } from "./api";

export function useCancellationText() {
  const { t } = useTranslation();
  return (plan: RatePlan) =>
    plan.is_refundable === false
      ? t("prices.nonRefundable")
      : t("prices.freeCancellation", { total: plan.free_cancellation_days ?? 0 });
}
