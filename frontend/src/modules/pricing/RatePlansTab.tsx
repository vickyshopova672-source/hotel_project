import { NumberInput, Select, SimpleGrid, Switch, Text, Textarea, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useChoices } from "../../i18n/useChoices";

import { NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { useMealPlanOptions } from "../nomenclatures/options";
import { type LatePenalty, ratePlans } from "./api";
import { useCancellationText } from "./useCancellationText";

export function RatePlansTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const mealPlans = useMealPlanOptions();
  const cancellation = useCancellationText();
  const penalties = useChoices("late_penalty");
  return (
    <NomenclatureList
      resource={ratePlans}
      filter={{ property: hotelId }}
      title={t("prices.plans")}
      createLabel={t("prices.createPlan")}
      linkTo={(plan) => `/hotels/${hotelId}/rate-plans/${plan.id}`}
      columns={[
        {
          key: "code",
          header: t("fields.code"),
          sortBy: "code",
          render: (plan) => plan.code,
        },
        {
          key: "meal",
          header: t("fields.meal_plan"),
          sortBy: "meal_plan__name",
          render: (plan) => mealPlans.find(({ value }) => value === plan.meal_plan)?.label ?? "—",
        },
        { key: "cancellation", header: t("prices.cancellation"), render: cancellation },
      ]}
      renderForm={(plan, onClose) => (
        <NomenclatureForm
          resource={ratePlans}
          record={plan}
          extra={{
            code: plan?.code ?? "",
            meal_plan: plan?.meal_plan ?? (null as string | null),
            is_refundable: plan?.is_refundable ?? true,
            free_cancellation_days: (plan?.free_cancellation_days ?? 1) as number | string,
            late_penalty: plan?.late_penalty ?? "first_night",
            description: plan?.description ?? "",
          }}
          required={["code", "meal_plan", "free_cancellation_days"]}
          toInput={(values) => ({
            ...values,
            property: hotelId,
            code: values.code.trim().toUpperCase(),
            meal_plan: values.meal_plan ?? "",
            free_cancellation_days: Number(values.free_cancellation_days),
            late_penalty: values.late_penalty as LatePenalty,
          })}
          onClose={onClose}
        >
          {(form) => (
            <>
              <SimpleGrid cols={2}>
                <TextInput
                  label={t("fields.code")}
                  placeholder="BB"
                  maxLength={10}
                  required
                  {...form.getInputProps("code")}
                />
                <Select
                  label={t("fields.meal_plan")}
                  required
                  data={mealPlans}
                  {...form.getInputProps("meal_plan")}
                />
              </SimpleGrid>
              <Switch
                label={t("fields.is_refundable")}
                {...form.getInputProps("is_refundable", { type: "checkbox" })}
              />
              {form.values.is_refundable ? (
                <SimpleGrid cols={2}>
                  <NumberInput
                    label={t("fields.free_cancellation_days")}
                    required
                    min={0}
                    max={365}
                    allowDecimal={false}
                    allowNegative={false}
                    {...form.getInputProps("free_cancellation_days")}
                  />
                  <Select
                    label={t("fields.late_penalty")}
                    description={t("prices.latePenaltyHint")}
                    allowDeselect={false}
                    data={penalties}
                    {...form.getInputProps("late_penalty")}
                  />
                </SimpleGrid>
              ) : (
                <Text size="sm" c="dimmed">
                  {t("prices.nonRefundableHint")}
                </Text>
              )}
              <Textarea label={t("fields.description")} rows={2} {...form.getInputProps("description")} />
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}
