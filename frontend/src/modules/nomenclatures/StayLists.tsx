/** Meal plans, age groups and amenities. */
import { Checkbox, Group, Input, NumberInput, Select, SimpleGrid, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { type AgeGroup, ageGroups, amenities, amenityCategories, type MealPlan, mealPlans } from "./api";
import { NomenclatureForm } from "./NomenclatureForm";
import { NomenclatureList } from "./NomenclatureList";
import { useAmenityCategoryOptions } from "./options";

const MEALS = ["breakfast", "lunch", "dinner"] as const;

export function MealPlansList() {
  const { t } = useTranslation();
  const mealsOf = (plan: MealPlan) =>
    MEALS.filter((meal) => plan[meal])
      .map((meal) => t(`fields.${meal}`))
      .join(", ");
  return (
    <NomenclatureList
      resource={mealPlans}
      title={t("nomenclatures.mealPlans")}
      columns={[
        { key: "code", header: t("fields.code"), sortBy: "code", render: (plan) => plan.code },
        { key: "meals", header: t("nomenclatures.meals"), render: (plan) => mealsOf(plan) || "—" },
      ]}
      renderForm={(plan, onClose) => (
        <NomenclatureForm
          resource={mealPlans}
          record={plan}
          extra={{
            code: plan?.code ?? "",
            breakfast: plan?.breakfast ?? false,
            lunch: plan?.lunch ?? false,
            dinner: plan?.dinner ?? false,
          }}
          required={["code"]}
          toInput={(values) => ({ ...values, code: values.code.trim().toUpperCase() })}
          onClose={onClose}
        >
          {(form) => (
            <>
              <TextInput
                label={t("fields.code")}
                description={t("nomenclatures.mealCodeHint")}
                maxLength={5}
                required
                {...form.getInputProps("code")}
              />
              <Input.Wrapper label={t("nomenclatures.meals")}>
                <Group mt={4}>
                  {MEALS.map((meal) => (
                    <Checkbox
                      key={meal}
                      label={t(`fields.${meal}`)}
                      {...form.getInputProps(meal, { type: "checkbox" })}
                    />
                  ))}
                </Group>
              </Input.Wrapper>
            </>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function AgeGroupsList() {
  const { t } = useTranslation();
  const agesOf = ({ from_age, to_age }: AgeGroup) =>
    to_age === null || to_age === undefined
      ? t("nomenclatures.andOlder", { age: from_age })
      : `${from_age} – ${to_age}`;
  const numberProps = { min: 0, max: 120, allowDecimal: false, allowNegative: false };
  return (
    <NomenclatureList
      resource={ageGroups}
      title={t("nomenclatures.ageGroups")}
      columns={[{ key: "ages", header: t("nomenclatures.ages"), sortBy: "from_age", render: agesOf }]}
      renderForm={(group, onClose) => (
        <NomenclatureForm
          resource={ageGroups}
          record={group}
          extra={{
            from_age: (group?.from_age ?? "") as number | string,
            to_age: (group?.to_age ?? "") as number | string,
          }}
          required={["from_age"]}
          toInput={(values) => ({
            ...values,
            from_age: Number(values.from_age),
            to_age: values.to_age === "" ? null : Number(values.to_age),
          })}
          onClose={onClose}
        >
          {(form) => (
            <SimpleGrid cols={2}>
              <NumberInput
                label={t("fields.from_age")}
                description={t("nomenclatures.ageHint")}
                required
                {...numberProps}
                {...form.getInputProps("from_age")}
              />
              <NumberInput
                label={t("fields.to_age")}
                description={t("nomenclatures.toAgeHint")}
                {...numberProps}
                {...form.getInputProps("to_age")}
              />
            </SimpleGrid>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function AmenitiesList() {
  const { t } = useTranslation();
  const categories = useAmenityCategoryOptions();
  const categoryName = (id: string) => categories.find(({ value }) => value === id)?.label ?? "";
  return (
    <NomenclatureList
      resource={amenities}
      title={t("nomenclatures.amenities")}
      columns={[
        {
          key: "category",
          header: t("fields.category"),
          sortBy: "category__name",
          render: (amenity) => categoryName(amenity.category),
        },
      ]}
      renderForm={(amenity, onClose) => (
        <NomenclatureForm
          resource={amenities}
          record={amenity}
          extra={{ category: amenity?.category ?? "" }}
          required={["category"]}
          toInput={(values) => values}
          onClose={onClose}
        >
          {(form) => (
            <Select
              label={t("fields.category")}
              required
              searchable
              data={categories}
              {...form.getInputProps("category")}
            />
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function AmenityCategoriesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={amenityCategories}
      title={t("nomenclatures.amenityCategories")}
      renderForm={(category, onClose) => (
        <NomenclatureForm
          resource={amenityCategories}
          record={category}
          extra={{}}
          toInput={(values) => values}
          onClose={onClose}
        />
      )}
    />
  );
}
