import { Group, Paper, Stack, Text } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";
import { fetchSettlement, settlementKey } from "./api";

interface SettlementBoxProps {
  reservationId: string;
  /** What is due for every dropped room. */
  amounts: Record<string, number | string>;
}

/** Before a room is dropped: how much of the received money is kept and how much is returned. */
export function SettlementBox({ reservationId, amounts }: SettlementBoxProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const [asked] = useDebouncedValue(JSON.stringify(amounts), 300);
  const { data } = useQuery({
    queryKey: [...settlementKey(reservationId), asked],
    queryFn: () => fetchSettlement(reservationId, JSON.parse(asked) as Record<string, number | string>),
    placeholderData: keepPreviousData,
  });
  if (!data) return null;
  const line = (label: string, amount: string, strong = false) => (
    <Group justify="space-between">
      <Text size="sm" fw={strong ? 700 : undefined}>
        {label}
      </Text>
      <Text size="sm" fw={strong ? 700 : undefined}>
        {formatMoney(amount)}
      </Text>
    </Group>
  );
  const isReturned = Number(data.to_return) > 0;
  const isOwed = Number(data.left_to_pay) > 0;
  return (
    <Paper
      withBorder
      p="sm"
      bg="var(--mantine-color-gray-light)"
      component="section"
      aria-label={t("settlement.title")}
      aria-live="polite"
    >
      <Stack gap={4}>
        {line(t("settlement.paid"), data.paid)}
        {Number(data.other) > 0 && line(t("settlement.other"), data.other)}
        {line(t("settlement.kept"), data.kept)}
        {isReturned && line(t("settlement.toReturn"), data.to_return, true)}
        {isOwed && line(t("settlement.leftToPay"), data.left_to_pay, true)}
        <Text size="xs" c="dimmed">
          {isReturned
            ? t("settlement.returnHint")
            : isOwed
              ? t("settlement.owedHint")
              : t("settlement.nothingToReturn")}
        </Text>
      </Stack>
    </Paper>
  );
}
