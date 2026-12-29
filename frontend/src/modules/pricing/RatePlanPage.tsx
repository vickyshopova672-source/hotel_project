import { useTranslation } from "react-i18next";
import { useParams } from "react-router";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordPage } from "../../crud/RecordPage";
import { useLocalName, useMealPlanOptions } from "../nomenclatures/options";
import { ChildDiscountsTab, DiscountsTab, ExtraChargesTab } from "./AdjustmentTabs";
import { ratePlans } from "./api";
import { Conditions } from "./Conditions";
import { PriceCalendar } from "./PriceCalendar";
import { RateChangesTab } from "./RateChangesTab";

/** One rate plan: its prices by day and how they change with the guests. */
export function RatePlanPage() {
  const { t } = useTranslation();
  const { hotelId = "" } = useParams();
  const localName = useLocalName();
  const mealPlans = useMealPlanOptions();
  return (
    <RecordPage
      resource={ratePlans}
      listPath={`/hotels/${hotelId}?tab=prices`}
      listLabel={t("prices.plans")}
      title={localName}
      badge={(plan) => <ActiveBadge active={plan.is_active} />}
      summary={(plan) => [
        { label: t("fields.code"), value: plan.code },
        {
          label: t("fields.meal_plan"),
          value: mealPlans.find(({ value }) => value === plan.meal_plan)?.label,
        },
        { label: t("policies.policy"), value: plan.policy_name },
        { label: t("policies.conditions"), value: <Conditions lines={plan.conditions} /> },
        { label: t("fields.description"), value: plan.description },
      ]}
      tabs={[
        {
          key: "calendar",
          label: t("prices.calendar"),
          render: (plan) => <PriceCalendar planId={plan.id} hotelId={plan.property} />,
        },
        {
          key: "extra",
          label: t("prices.extraCharges"),
          render: (plan) => <ExtraChargesTab planId={plan.id} hotelId={plan.property} />,
        },
        {
          key: "discounts",
          label: t("prices.discounts"),
          render: (plan) => <DiscountsTab planId={plan.id} hotelId={plan.property} />,
        },
        {
          key: "children",
          label: t("prices.childDiscounts"),
          render: (plan) => <ChildDiscountsTab planId={plan.id} hotelId={plan.property} />,
        },
        {
          key: "changes",
          label: t("prices.changes"),
          render: (plan) => <RateChangesTab planId={plan.id} hotelId={plan.property} />,
        },
      ]}
    />
  );
}
