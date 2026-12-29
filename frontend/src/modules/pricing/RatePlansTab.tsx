import { Select, SimpleGrid, Text, Textarea, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { useLocalName, useMealPlanOptions } from "../nomenclatures/options";
import { ratePlans } from "./api";
import { Conditions } from "./Conditions";
import { PolicySelect, usePolicies } from "./PolicySelect";

export function RatePlansTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const mealPlans = useMealPlanOptions();
  const localName = useLocalName();
  const standard = usePolicies(hotelId).find(({ is_default }) => is_default);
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
        {
          key: "policy",
          header: t("policies.policy"),
          render: (plan) => (
            <>
              {plan.policy_name}
              <Text component="div" c="dimmed">
                <Conditions lines={plan.conditions} size="xs" />
              </Text>
            </>
          ),
        },
      ]}
      renderForm={(plan, onClose) => (
        <NomenclatureForm
          resource={ratePlans}
          record={plan}
          extra={{
            code: plan?.code ?? "",
            meal_plan: plan?.meal_plan ?? (null as string | null),
            policy: plan?.policy ?? "",
            description: plan?.description ?? "",
          }}
          required={["code", "meal_plan"]}
          toInput={(values) => ({
            ...values,
            property: hotelId,
            code: values.code.trim().toUpperCase(),
            meal_plan: values.meal_plan ?? "",
            policy: values.policy || null,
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
              <PolicySelect
                hotelId={hotelId}
                label={t("policies.policy")}
                description={t("policies.ofPlanHint")}
                usual={
                  standard ? t("policies.usualOfHotel", { name: localName(standard) }) : t("policies.default")
                }
                usualConditions={standard?.description}
                {...form.getInputProps("policy")}
              />
              <Textarea label={t("fields.description")} rows={2} {...form.getInputProps("description")} />
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}
