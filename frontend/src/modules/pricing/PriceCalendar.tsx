import { ActionIcon, Alert, Button, Group, Paper, Stack, Table, Text, Title } from "@mantine/core";
import { IconCalendarDollar, IconChevronLeft, IconChevronRight } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { usePermissions } from "../../auth/permissions";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { useRoomTypes } from "../rooms/options";
import { fetchPrices, ratePlans } from "./api";
import { daysOfMonth, isoWeekday, startOfMonth, toIso, weekdayName } from "./dates";
import { SetPricesForm } from "./SetPricesForm";

/** The prices of one month: a row for a room type, a column for a night. */
export function PriceCalendar({ planId, hotelId }: { planId: string; hotelId: string }) {
  const { t, i18n } = useTranslation();
  const errorMessage = useErrorMessage();
  const { formatMoney } = useLabels();
  const canManage = usePermissions()("prices.manage");
  const { types, options, loaded } = useRoomTypes(hotelId);
  // ?month=2027-01 from a search that found no price.
  const asked = useSearchParams()[0].get("month") ?? "";
  const [month, setMonth] = useState(() =>
    startOfMonth(/^\d{4}-(0[1-9]|1[0-2])$/.test(asked) ? new Date(`${asked}-01T00:00`) : new Date()),
  );
  const [editing, setEditing] = useState(false);

  const days = daysOfMonth(month).map((date) => ({ date, iso: toIso(date), weekday: isoWeekday(date) }));
  const first = toIso(month);
  const last = days[days.length - 1]!.iso;
  const { data: rates, error } = useQuery({
    queryKey: [ratePlans.key, "prices", planId, first],
    queryFn: () => fetchPrices(planId, first, last),
  });
  const prices = new Map(rates?.map((rate) => [`${rate.room_type} ${rate.day}`, rate.price]));
  const priceOf = (type: string, day: string) => prices.get(`${type} ${day}`);

  if (loaded && types.length === 0) return <Alert color="yellow">{t("rooms.noTypes")}</Alert>;
  const monthName = new Intl.DateTimeFormat(i18n.language, { month: "long", year: "numeric" }).format(month);

  const number = new Intl.NumberFormat(i18n.language);

  return (
    <Stack>
      <Group>
        <ActionIcon
          variant="default"
          size="lg"
          aria-label={t("prices.previousMonth")}
          onClick={() => setMonth(startOfMonth(month, -1))}
        >
          <IconChevronLeft size={18} />
        </ActionIcon>
        <Title order={4} miw={160} ta="center">
          {monthName}
        </Title>
        <ActionIcon
          variant="default"
          size="lg"
          aria-label={t("prices.nextMonth")}
          onClick={() => setMonth(startOfMonth(month, 1))}
        >
          <IconChevronRight size={18} />
        </ActionIcon>
        {canManage && (
          <Button
            ml="auto"
            leftSection={<IconCalendarDollar size={18} />}
            disabled={!loaded}
            onClick={() => setEditing(true)}
          >
            {t("prices.setPrices")}
          </Button>
        )}
      </Group>
      {error && (
        <Alert color="red" role="alert">
          {errorMessage(error)}
        </Alert>
      )}
      <Paper withBorder>
        <Table.ScrollContainer minWidth={days.length * 52 + 180}>
          <Table withColumnBorders fz="xs" ta="center">
            <Table.Thead>
              <Table.Tr>
                <Table.Th miw={180}>{t("fields.room_type")}</Table.Th>
                {days.map(({ date, iso, weekday }) => (
                  <Table.Th key={iso} ta="center" px={4} bg={weekday >= 6 ? "gray.1" : undefined}>
                    {date.getDate()}
                    <Text size="xs" c="dimmed">
                      {weekdayName(weekday, i18n.language)}
                    </Text>
                  </Table.Th>
                ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {options.map(({ value: type, label }) => (
                <Table.Tr key={type}>
                  <Table.Th ta="left">{label}</Table.Th>
                  {days.map(({ iso, weekday }) => {
                    const price = priceOf(type, iso);
                    return (
                      <Table.Td
                        key={iso}
                        px={4}
                        bg={weekday >= 6 ? "gray.1" : undefined}
                        title={price ? formatMoney(price) : t("prices.notSold")}
                      >
                        {price ? number.format(Number(price)) : "—"}
                      </Table.Td>
                    );
                  })}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Paper>
      <Text size="sm" c="dimmed">
        {t("prices.calendarHint")}
      </Text>
      {editing && (
        <SetPricesForm
          planId={planId}
          roomTypes={options}
          period={{ from: first, to: last }}
          onClose={() => setEditing(false)}
        />
      )}
    </Stack>
  );
}
