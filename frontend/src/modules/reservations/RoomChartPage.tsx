import {
  ActionIcon,
  Alert,
  Button,
  Center,
  Group,
  Loader,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { IconChevronLeft, IconChevronRight, IconPlus } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router";

import { usePermissions } from "../../auth/permissions";
import { useAction } from "../../crud/useAction";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useHotelOptions } from "../organizations/options";
import { addDays, toIso } from "../pricing/dates";
import { type ChartRoom, type ChartStay, fetchRoomChart, reservedRooms, ROOM_CHART_KEY } from "./api";
import { RoomChart } from "./RoomChart";
import { StatusBadge } from "./StatusBadge";

const PERIODS = [7, 14, 31];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Hotel and period are in the address, so that "back" from a reservation returns to the same place. */
export function RoomChartPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const canManage = usePermissions()("reservations.manage");
  const hotels = useHotelOptions();
  const [params, setParams] = useSearchParams();
  const today = toIso(new Date());
  const hotel = params.get("hotel") ?? hotels[0]?.value ?? null;
  const wanted = params.get("from") ?? "";
  const from = ISO_DATE.test(wanted) && !Number.isNaN(Date.parse(wanted)) ? wanted : today;
  const wantedDays = Number(params.get("days"));
  const count = PERIODS.includes(wantedDays) ? wantedDays : 14;
  const change = (values: Record<string, string>) =>
    setParams({ ...(hotel && { hotel }), from, days: String(count), ...values }, { replace: true });

  const start = new Date(`${from}T00:00`);
  const days = Array.from({ length: count }, (_, index) => toIso(addDays(start, index)));
  const { data, error } = useQuery({
    queryKey: [ROOM_CHART_KEY, hotel, from, count],
    queryFn: async () => ({ chart: await fetchRoomChart(hotel ?? "", from, count), days, hotel }),
    enabled: hotel !== null,
    placeholderData: keepPreviousData,
    // Colleagues make reservations at the same time.
    refetchInterval: 60_000,
  });
  const move = useAction(
    ({ stay, room }: { stay: ChartStay; room: ChartRoom | null }) =>
      reservedRooms.update(stay.id, { room: room?.id ?? null }),
    { successMessage: t("chart.moved") },
  );

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.roomChart")}</Title>
        {canManage && (
          <Button component={Link} to="/reservations/new" leftSection={<IconPlus size={18} />}>
            {t("reservations.create")}
          </Button>
        )}
      </Group>
      <Group align="flex-end">
        <Select
          label={t("fields.property")}
          w={240}
          allowDeselect={false}
          data={hotels}
          value={hotel}
          onChange={(value) => value && change({ hotel: value })}
        />
        <ActionIcon
          variant="default"
          size={36}
          aria-label={t("chart.earlier")}
          onClick={() => change({ from: toIso(addDays(start, -count)) })}
        >
          <IconChevronLeft size={18} />
        </ActionIcon>
        <TextInput
          type="date"
          label={t("chart.from")}
          value={from}
          onChange={({ currentTarget }) => currentTarget.value && change({ from: currentTarget.value })}
        />
        <ActionIcon
          variant="default"
          size={36}
          aria-label={t("chart.later")}
          onClick={() => change({ from: toIso(addDays(start, count)) })}
        >
          <IconChevronRight size={18} />
        </ActionIcon>
        <Button variant="default" onClick={() => change({ from: today })}>
          {t("chart.today")}
        </Button>
        <Select
          label={t("chart.period")}
          w={120}
          allowDeselect={false}
          data={PERIODS.map((total) => ({ value: String(total), label: t("chart.days", { total }) }))}
          value={String(count)}
          onChange={(value) => value && change({ days: value })}
        />
      </Group>
      {error && (
        <Alert color="red" role="alert">
          {errorMessage(error)}
        </Alert>
      )}
      {!data && !error && hotel && (
        <Center p="xl">
          <Loader />
        </Center>
      )}
      {data && data.chart.types.length === 0 && <Alert color="yellow">{t("chart.noRooms")}</Alert>}
      {data && data.chart.types.length > 0 && (
        <RoomChart
          data={data.chart}
          days={data.days}
          today={today}
          canManage={canManage}
          onMove={(stay, room) => move.mutate({ stay, room })}
          onNew={(room, day) => {
            const query = { hotel: data.hotel ?? "", arrival: day, room: room.id, number: room.number };
            void navigate(`/reservations/new?${new URLSearchParams({ ...query, type: room.room_type })}`);
          }}
        />
      )}
      <Group gap="xs">
        {(["inquiry", "confirmed", "checked_in", "checked_out"] as const).map((status) => (
          <StatusBadge key={status} status={status} />
        ))}
      </Group>
      <Text size="sm" c="dimmed">
        {t(canManage ? "chart.hint" : "chart.viewHint")}
      </Text>
    </Stack>
  );
}
