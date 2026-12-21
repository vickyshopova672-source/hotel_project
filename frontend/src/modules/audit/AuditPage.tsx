import { Badge, Group, Select, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconSearch } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type Schemas, unwrap } from "../../api/client";
import { type Column, DataTable } from "../../crud/DataTable";
import { PAGE_SIZE, useListState } from "../../crud/useListState";
import { useLabels } from "../../i18n/useLabels";

type AuditEvent = Schemas["AuditEvent"];
type EventType = AuditEvent["event_type"];

// Written as a record so that the compiler reports event types added on the backend.
const EVENT_TYPES = Object.keys({
  "auth.login_succeeded": true,
  "auth.login_failed": true,
  "auth.logout": true,
  "auth.account_locked": true,
  "auth.password_changed": true,
  "auth.two_factor_enabled": true,
  "auth.two_factor_disabled": true,
  "users.two_factor_reset": true,
  "users.password_reset": true,
  "users.unlocked": true,
  "users.roles_changed": true,
  "users.access_changed": true,
  "roles.permissions_changed": true,
  "clients.anonymized": true,
  "clients.data_exported": true,
  "guests.documents_viewed": true,
  "guests.anonymized": true,
  "guests.esti_file_downloaded": true,
  "system.trial_data_cleared": true,
  "invoices.issued": true,
  "invoices.cancelled": true,
  "superadmin.created": true,
  "superadmin.recovered": true,
  "superadmin.recovery_failed": true,
} satisfies Record<EventType, true>) as EventType[];

export function AuditPage() {
  const { t } = useTranslation();
  const { label, formatDateTime } = useLabels();
  const list = useListState();
  const [filters, setFilters] = useState({ type: null as EventType | null, from: "", to: "" });
  const changeFilter = (change: Partial<typeof filters>) => {
    setFilters({ ...filters, ...change });
    list.setPage(1);
  };

  const query = {
    ...list.params,
    ...(filters.type && { event_type: filters.type }),
    ...(filters.from && { occurred_from: filters.from }),
    ...(filters.to && { occurred_to: filters.to }),
  };
  const events = useQuery({
    queryKey: ["audit", "list", query],
    queryFn: () => unwrap(api.GET("/api/v1/audit-events/", { params: { query } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<AuditEvent>[] = [
    {
      key: "at",
      header: t("audit.time"),
      sortBy: "occurred_at",
      render: (event) => formatDateTime(event.occurred_at),
    },
    {
      key: "type",
      header: t("audit.event"),
      render: (event) => (
        <Badge variant="light" color={event.success ? "teal" : "red"} tt="none" miw="max-content">
          {label("eventTypes", event.event_type)}
        </Badge>
      ),
    },
    { key: "actor", header: t("audit.actor"), render: (event) => event.actor_email || "—" },
    { key: "ip", header: t("audit.ip"), render: (event) => event.ip_address ?? "—" },
    { key: "data", header: t("audit.details"), render: (event) => <Details data={event.data} /> },
  ];

  return (
    <Stack>
      <Title order={2}>{t("nav.audit")}</Title>
      <Group align="flex-end">
        <TextInput
          label={t("crud.search")}
          placeholder={t("audit.searchPlaceholder")}
          leftSection={<IconSearch size={16} />}
          value={list.search}
          onChange={(event) => list.setSearch(event.currentTarget.value)}
          w={260}
        />
        <Select
          label={t("audit.event")}
          placeholder={t("audit.allEvents")}
          clearable
          searchable
          data={EVENT_TYPES.map((value) => ({ value, label: label("eventTypes", value) }))}
          value={filters.type}
          onChange={(type) => changeFilter({ type })}
          w={280}
        />
        <TextInput
          type="date"
          label={t("audit.from")}
          value={filters.from}
          onChange={(event) => changeFilter({ from: event.currentTarget.value })}
        />
        <TextInput
          type="date"
          label={t("audit.to")}
          value={filters.to}
          onChange={(event) => changeFilter({ to: event.currentTarget.value })}
        />
      </Group>
      <DataTable
        columns={columns}
        rows={events.data?.results}
        rowKey={(event) => event.id}
        count={events.data?.count ?? 0}
        page={list.params.page}
        pageSize={PAGE_SIZE}
        onPageChange={list.setPage}
        ordering={list.params.ordering}
        onOrderingChange={list.setOrdering}
        isFetching={events.isPlaceholderData}
        error={events.error}
      />
    </Stack>
  );
}

function Details({ data }: { data: unknown }) {
  const { label, formatValue } = useLabels();
  const entries = Object.entries((data ?? {}) as Record<string, unknown>).filter(
    ([, value]) => !(Array.isArray(value) && value.length === 0),
  );
  return (
    <>
      {entries.map(([name, value]) => (
        <Text key={name} size="sm">
          <Text span inherit c="dimmed">
            {label("auditData", name)}:
          </Text>{" "}
          {name === "document" ? label("choices", `invoice_kind.${String(value)}`) : formatValue(value, name)}
        </Text>
      ))}
    </>
  );
}
