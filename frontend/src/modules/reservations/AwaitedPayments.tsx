import { Alert, Badge, Group, Paper, Stack, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { RecordLink } from "../../crud/RecordLink";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { AWAITED_KEY, type AwaitedPayment, fetchAwaitedPayments } from "./api";

const COLORS: Record<AwaitedPayment["kind"], string> = {
  released: "red",
  releases: "orange",
  deposit: "blue",
  rest: "gray",
  arrival: "teal",
  in_house: "violet",
  refund: "pink",
};

/** For the dashboard: which clients have to pay before they come, and what is given up. */
export function AwaitedPayments() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { formatDate, formatMoney } = useLabels();
  const { data, error } = useQuery({ queryKey: AWAITED_KEY, queryFn: fetchAwaitedPayments });
  if (error) return <Alert color="red">{errorMessage(error)}</Alert>;
  if (!data) return null;
  const severalHotels = new Set(data.map((item) => item.property_name)).size > 1;
  return (
    <Stack>
      <div>
        <Title order={3}>{t("dashboard.awaited")}</Title>
        <Text size="sm" c="dimmed">
          {data.length > 0 ? t("dashboard.awaitedHint") : t("dashboard.nothingAwaited")}
        </Text>
      </div>
      {data.length > 0 && (
        <Paper withBorder>
          <Table.ScrollContainer minWidth={640}>
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("dashboard.deadline")}</Table.Th>
                  <Table.Th>{t("fields.client")}</Table.Th>
                  <Table.Th>{t("fields.arrival")}</Table.Th>
                  <Table.Th ta="right">{t("dashboard.amountDue")}</Table.Th>
                  <Table.Th>{t("fields.state")}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.map((item) => (
                  <Table.Tr key={item.reservation}>
                    <Table.Td>{formatDate(item.due)}</Table.Td>
                    <Table.Td>
                      <RecordLink to={`/reservations/${item.reservation}?tab=payments`}>
                        {`№ ${item.number} · ${item.client_name || t("clients.anonymized")}`}
                      </RecordLink>
                      {severalHotels && (
                        <Text size="xs" c="dimmed">
                          {item.property_name}
                        </Text>
                      )}
                    </Table.Td>
                    <Table.Td>{formatDate(item.arrival)}</Table.Td>
                    <Table.Td ta="right">{formatMoney(item.amount)}</Table.Td>
                    <Table.Td>
                      <Group gap="xs">
                        <Badge color={COLORS[item.kind]} variant="light" tt="none" miw="max-content">
                          {t(`dashboard.kinds.${item.kind}`)}
                        </Badge>
                        {item.is_late && item.kind !== "released" && (
                          <Badge color="red" variant="light" tt="none" miw="max-content">
                            {t("dashboard.late")}
                          </Badge>
                        )}
                      </Group>
                      {item.kind === "released" && Number(item.paid) > 0 && (
                        <Text size="xs" c="red">
                          {t("dashboard.paidAnyway", { amount: formatMoney(item.paid) })}
                        </Text>
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Paper>
      )}
    </Stack>
  );
}
