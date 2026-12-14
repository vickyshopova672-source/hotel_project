import { Stack, Text } from "@mantine/core";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { DataTable } from "../../crud/DataTable";
import { PAGE_SIZE } from "../../crud/useListState";
import { useLabels } from "../../i18n/useLabels";
import { useRoomTypes } from "../rooms/options";
import { fetchRateChanges, RATE_CHANGES_KEY } from "./api";
import { weekdayName } from "./dates";

/** Who set which prices and when: the history of the calendar. */
export function RateChangesTab({ planId, hotelId }: { planId: string; hotelId: string }) {
  const { t, i18n } = useTranslation();
  const { formatDate, formatDateTime, formatMoney } = useLabels();
  const { options: types } = useRoomTypes(hotelId);
  const [page, setPage] = useState(1);
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: [RATE_CHANGES_KEY, planId, page],
    queryFn: () => fetchRateChanges(planId, page),
    placeholderData: keepPreviousData,
  });
  return (
    <Stack gap="xs">
      <DataTable
        columns={[
          { key: "at", header: t("prices.changedAt"), render: (row) => formatDateTime(row.created_at) },
          { key: "by", header: t("prices.changedBy"), render: (row) => row.created_by ?? "—" },
          {
            key: "type",
            header: t("fields.room_type"),
            render: (row) => types.find(({ value }) => value === row.room_type)?.label ?? "—",
          },
          {
            key: "nights",
            header: t("prices.nights"),
            render: (row) => (
              <>
                {formatDate(row.date_from)} – {formatDate(row.date_to)}
                {row.weekdays.length < 7 && (
                  <Text size="xs" c="dimmed">
                    {row.weekdays.map((weekday) => weekdayName(weekday, i18n.language)).join(", ")}
                  </Text>
                )}
              </>
            ),
          },
          {
            key: "price",
            header: t("fields.price"),
            render: (row) => (row.price ? formatMoney(row.price) : t("prices.notSold")),
          },
        ]}
        rows={data?.results}
        rowKey={(row) => row.id}
        count={data?.count ?? 0}
        page={page}
        pageSize={PAGE_SIZE}
        onPageChange={setPage}
        onOrderingChange={() => undefined}
        isFetching={isPlaceholderData}
        error={error}
      />
      <Text size="sm" c="dimmed">
        {t("prices.changesHint")}
      </Text>
    </Stack>
  );
}
