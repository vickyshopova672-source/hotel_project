import { Alert, Badge, Paper, Stack, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { fetchFolio, folioKey, type FolioLine, type Reservation } from "./api";

const COLORS: Record<FolioLine["state"], string> = { paid: "teal", partial: "yellow", unpaid: "gray" };

/** Which nights and services are covered by the payments. */
export function FolioCard({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { data, error } = useQuery({
    queryKey: folioKey(reservation.id),
    queryFn: () => fetchFolio(reservation.id),
  });
  if (error) return <Alert color="red">{errorMessage(error)}</Alert>;
  if (!data) return null;
  return (
    <Stack>
      <div>
        <Title order={3}>{t("folio.title")}</Title>
        <Text size="sm" c="dimmed">
          {t("folio.order")}
        </Text>
      </div>
      <Paper withBorder>
        <Table.ScrollContainer minWidth={480} mah={460}>
          <Table stickyHeader>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("fields.date")}</Table.Th>
                <Table.Th>{t("fields.description")}</Table.Th>
                <Table.Th ta="right">{t("fields.amount")}</Table.Th>
                <Table.Th>{t("fields.state")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              <Lines lines={data.nights} isNight />
              <Lines lines={data.charges} />
              {data.nights.length + data.charges.length === 0 && (
                <Table.Tr>
                  <Table.Td colSpan={4}>{t("folio.empty")}</Table.Td>
                </Table.Tr>
              )}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Paper>
    </Stack>
  );
}

function Lines({ lines, isNight = false }: { lines: FolioLine[]; isNight?: boolean }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  return lines.map((line, index) => (
    // The lines have no identity of their own: they are calculated in a fixed order.
    <Table.Tr key={index}>
      <Table.Td>{formatDate(line.day)}</Table.Td>
      <Table.Td>
        {isNight
          ? [t("folio.night"), line.room_number, line.description].filter(Boolean).join(" · ")
          : line.description}
      </Table.Td>
      <Table.Td ta="right">{formatMoney(line.amount)}</Table.Td>
      <Table.Td>
        <Badge color={COLORS[line.state]} variant="light" tt="none" miw="max-content">
          {line.state === "partial"
            ? t("folio.partial", { paid: formatMoney(line.paid), amount: formatMoney(line.amount) })
            : t(`folio.${line.state}`)}
        </Badge>
      </Table.Td>
    </Table.Tr>
  ));
}
