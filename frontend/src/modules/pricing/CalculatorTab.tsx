import {
  ActionIcon,
  Alert,
  Anchor,
  Button,
  Group,
  NumberInput,
  Paper,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import { IconCalculator, IconX } from "@tabler/icons-react";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../../api/errors";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { calculatePrice, type Offer } from "./api";
import { addDays, toIso } from "./dates";

/** What a stay costs in every room type under every plan, and how the price adds up. */
export function CalculatorTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const form = useForm({
    initialValues: {
      arrival: toIso(new Date()),
      departure: toIso(addDays(new Date(), 1)),
      adults: 2 as number | string,
      children_ages: [] as (number | string)[],
    },
    validate: ({ children_ages, ...values }) => {
      const required = {
        ...values,
        ...Object.fromEntries(children_ages.map((age, index) => [`children_ages.${index}`, age])),
      };
      return Object.fromEntries(
        Object.entries(required)
          .filter(([, value]) => value === "")
          .map(([field]) => [field, t("validation.required")]),
      );
    },
  });
  const calculation = useMutation({
    mutationFn: (values: typeof form.values) =>
      calculatePrice({
        ...values,
        property: hotelId,
        adults: Number(values.adults),
        children_ages: values.children_ages.map(Number),
      }),
  });
  const { error, data: offers } = calculation;
  const fieldErrors = error instanceof ApiError ? Object.values(error.fieldErrors).flat() : [];

  return (
    <Stack>
      <Title order={3}>{t("prices.calculator")}</Title>
      <form noValidate onSubmit={form.onSubmit((values) => calculation.mutate(values))}>
        <Group align="flex-end">
          <TextInput type="date" label={t("prices.arrival")} required {...form.getInputProps("arrival")} />
          <TextInput
            type="date"
            label={t("prices.departure")}
            required
            {...form.getInputProps("departure")}
          />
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
          <Button variant="default" onClick={() => form.insertListItem("children_ages", "")}>
            {t("prices.addChild")}
          </Button>
          <Button type="submit" leftSection={<IconCalculator size={18} />} loading={calculation.isPending}>
            {t("prices.calculate")}
          </Button>
        </Group>
      </form>
      {error && (
        <Alert color="red" role="alert">
          {fieldErrors.join(" ") || errorMessage(error)}
        </Alert>
      )}
      {offers?.length === 0 && <Alert color="yellow">{t("prices.nothingToSell")}</Alert>}
      {offers?.map((offer) => (
        <OfferCard key={`${offer.room_type} ${offer.rate_plan}`} offer={offer} />
      ))}
      <Text size="sm" c="dimmed">
        {t("prices.calculatorHint")}
      </Text>
    </Stack>
  );
}

function OfferCard({ offer }: { offer: Offer }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const [open, setOpen] = useState(false);

  const lineText = (line: Offer["nights"][number]["lines"][number]) => {
    if (line.kind === "discount") return t("prices.lineDiscount", { total: line.guests ?? 0 });
    if (line.kind === "extra") return t("prices.lineExtra", { name: line.age_group_name ?? "" });
    return t("prices.lineRoom");
  };
  return (
    <Paper
      withBorder
      p="md"
      component="section"
      aria-label={`${offer.room_type_name}, ${offer.rate_plan_name}`}
    >
      <Group justify="space-between">
        <div>
          <Text fw={600}>{offer.room_type_name}</Text>
          <Text size="sm" c="dimmed">
            {offer.rate_plan_name}
          </Text>
        </div>
        {offer.total !== null && (
          <Group>
            <Anchor component="button" type="button" size="sm" onClick={() => setOpen(!open)}>
              {open ? t("prices.hideDetails") : t("prices.showDetails")}
            </Anchor>
            <Text fw={700} size="xl">
              {formatMoney(offer.total)}
            </Text>
          </Group>
        )}
      </Group>
      {offer.problems.map((problem) => (
        <Text key={problem} size="sm" c="orange.8" mt="xs">
          {problem}
        </Text>
      ))}
      {open && (
        <Table mt="sm">
          <Table.Tbody>
            {offer.nights.map((night) => (
              <Table.Tr key={night.day}>
                <Table.Td>{formatDate(night.day)}</Table.Td>
                <Table.Td>
                  {night.lines.map((line, index) => (
                    <Text key={index} size="sm">
                      {lineText(line)}: {formatMoney(line.amount)}
                    </Text>
                  ))}
                </Table.Td>
                <Table.Td ta="right" fw={600}>
                  {formatMoney(night.total)}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Paper>
  );
}
