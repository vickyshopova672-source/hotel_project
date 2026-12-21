import { Alert, Button, Group, Stack, Text, Title } from "@mantine/core";
import { useForm } from "@mantine/form";
import { IconCalculator } from "@tabler/icons-react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { ApiError } from "../../api/errors";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { calculatePrice } from "./api";
import { OfferCard } from "./OfferCard";
import { emptyStayFields, newStay, StayFields, stayInput } from "./StayFields";

/** What a stay costs in every room type under every plan, and how the price adds up. */
export function CalculatorTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const form = useForm({
    initialValues: newStay(),
    validate: (values) => emptyStayFields(values, t("validation.required")),
  });
  const calculation = useMutation({
    mutationFn: (values: typeof form.values) => calculatePrice({ ...stayInput(values), property: hotelId }),
  });
  const { error, data: offers } = calculation;
  const fieldErrors = error instanceof ApiError ? Object.values(error.fieldErrors).flat() : [];

  return (
    <Stack>
      <Title order={3}>{t("prices.calculator")}</Title>
      <form noValidate onSubmit={form.onSubmit((values) => calculation.mutate(values))}>
        <Group align="flex-end">
          <StayFields form={form} />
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
        <OfferCard key={`${offer.room_type} ${offer.rate_plan}`} offer={offer} hotelId={hotelId} />
      ))}
      <Text size="sm" c="dimmed">
        {t("prices.calculatorHint")}
      </Text>
    </Stack>
  );
}
