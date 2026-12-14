import { ActionIcon, Button, NumberInput, TextInput } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { IconX } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";

import { addDays, toIso } from "./dates";

export interface StayValues {
  arrival: string;
  departure: string;
  adults: number | string;
  children_ages: (number | string)[];
}

/** One night from today for two. */
export const newStay = (): StayValues => ({
  arrival: toIso(new Date()),
  departure: toIso(addDays(new Date(), 1)),
  adults: 2,
  children_ages: [],
});

export const stayInput = ({ arrival, departure, adults, children_ages }: StayValues) => ({
  arrival,
  departure,
  adults: Number(adults),
  children_ages: children_ages.map(Number),
});

/** Errors by field for what is not filled in. */
export function emptyStayFields(stay: StayValues, message: string): Record<string, string> {
  const values = {
    arrival: stay.arrival,
    departure: stay.departure,
    adults: stay.adults,
    ...Object.fromEntries(stay.children_ages.map((age, index) => [`children_ages.${index}`, age])),
  };
  return Object.fromEntries(
    Object.entries(values)
      .filter(([, value]) => value === "")
      .map(([field]) => [field, message]),
  );
}

/** Dates and guests; the caller places the fields in a <Group>. */
export function StayFields<V extends StayValues>({
  form,
  arrived = false,
}: {
  form: UseFormReturnType<V>;
  /** The guests are already in: the arrival cannot change. */
  arrived?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <>
      <TextInput
        type="date"
        label={t("prices.arrival")}
        required
        disabled={arrived}
        {...form.getInputProps("arrival")}
      />
      <TextInput type="date" label={t("prices.departure")} required {...form.getInputProps("departure")} />
      <NumberInput
        label={t("prices.adults")}
        required
        w={110}
        min={1}
        max={50}
        allowDecimal={false}
        {...form.getInputProps("adults")}
      />
      {form.values.children_ages.map((_age, index) => (
        <NumberInput
          key={index}
          label={t("prices.childAge", { number: index + 1 })}
          required
          w={130}
          min={0}
          max={17}
          allowDecimal={false}
          rightSection={
            <ActionIcon
              variant="subtle"
              color="gray"
              aria-label={t("prices.removeChild", { number: index + 1 })}
              onClick={() => form.removeListItem("children_ages", index)}
            >
              <IconX size={14} />
            </ActionIcon>
          }
          {...form.getInputProps(`children_ages.${index}`)}
        />
      ))}
      <Button variant="default" onClick={() => form.insertListItem("children_ages", "" as never)}>
        {t("prices.addChild")}
      </Button>
    </>
  );
}
