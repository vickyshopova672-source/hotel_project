import { Checkbox, Chip, Group, Input, NumberInput, SimpleGrid, Stack, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { setPrices } from "./api";
import { ALL_WEEK, weekdayName } from "./dates";

interface SetPricesFormProps {
  planId: string;
  roomTypes: { value: string; label: string }[];
  /** Suggested dates. */
  period: { from: string; to: string };
  onClose: () => void;
}

/** A whole season at once: the chosen weekdays of a period, every room type with its price. */
export function SetPricesForm({ planId, roomTypes, period, onClose }: SetPricesFormProps) {
  const { t, i18n } = useTranslation();
  const form = useForm({
    initialValues: {
      date_from: period.from,
      date_to: period.to,
      weekdays: ALL_WEEK.map(String),
      rows: roomTypes.map(({ value, label }) => ({
        type: value,
        label,
        price: "" as number | string,
        stopped: false,
      })),
      nothing: null,
    },
    validate: {
      date_from: isNotEmpty(t("validation.required")),
      date_to: isNotEmpty(t("validation.required")),
      weekdays: (value) => (value.length === 0 ? t("prices.noWeekdays") : null),
      nothing: (_value, { rows }) =>
        rows.every((row) => row.price === "" && !row.stopped) ? t("prices.noPrices") : null,
    },
  });
  return (
    <FormModal
      title={t("prices.setPrices")}
      form={form}
      onClose={onClose}
      onSubmit={({ date_from, date_to, weekdays, rows }) =>
        setPrices(planId, {
          date_from,
          date_to,
          weekdays: weekdays.map(Number).sort(),
          prices: rows
            .filter((row) => row.stopped || row.price !== "")
            .map((row) => ({ room_type: row.type, price: row.stopped ? null : String(row.price) })),
        })
      }
    >
      <SimpleGrid cols={2}>
        <TextInput
          type="date"
          label={t("prices.firstNight")}
          required
          data-autofocus
          {...form.getInputProps("date_from")}
        />
        <TextInput type="date" label={t("prices.lastNight")} required {...form.getInputProps("date_to")} />
      </SimpleGrid>
      <Input.Wrapper label={t("prices.weekdays")} error={form.errors.weekdays}>
        <Chip.Group
          multiple
          value={form.values.weekdays}
          onChange={(value) => form.setFieldValue("weekdays", value)}
        >
          <Group gap="xs" my={4}>
            {ALL_WEEK.map((weekday) => (
              <Chip key={weekday} value={String(weekday)} size="sm">
                {weekdayName(weekday, i18n.language)}
              </Chip>
            ))}
          </Group>
        </Chip.Group>
      </Input.Wrapper>
      <Stack gap="xs">
        {form.values.rows.map((row, index) => (
          <Group key={row.type} align="end">
            <NumberInput
              label={row.label}
              placeholder={t("rooms.noChange")}
              flex={1}
              min={0.01}
              max={99999999}
              decimalScale={2}
              allowNegative={false}
              suffix=" €"
              disabled={row.stopped}
              {...form.getInputProps(`rows.${index}.price`)}
            />
            <Checkbox
              mb={8}
              label={t("prices.notSold")}
              aria-label={t("prices.notSoldNamed", { name: row.label })}
              {...form.getInputProps(`rows.${index}.stopped`, { type: "checkbox" })}
            />
          </Group>
        ))}
      </Stack>
      {form.errors.nothing && (
        <Text size="sm" c="red" role="alert">
          {form.errors.nothing}
        </Text>
      )}
      <Text size="sm" c="dimmed">
        {t("prices.setPricesHint")}
      </Text>
    </FormModal>
  );
}
