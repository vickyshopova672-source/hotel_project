import { ActionIcon, Group, Select } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { IconUserPlus } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { type Client, clients } from "../clients/api";
import { ClientForm } from "../clients/ClientForm";
import { useClientName } from "../clients/useClientName";

interface ClientSelectProps {
  label: string;
  description?: string;
  required?: boolean;
  /** The client chosen earlier: it may not be among the found ones. */
  current?: { id: string; name: string } | null;
  value?: string | null;
  onChange?: (value: string | null) => void;
  error?: ReactNode;
}

/** Finds a client by name, phone or e-mail while typing; a new one can be added at once. */
export function ClientSelect({ current, value, onChange, label, ...input }: ClientSelectProps) {
  const { t } = useTranslation();
  const nameOf = useClientName();
  const canCreate = usePermissions()("clients.manage");
  const [chosen, setChosen] = useState(current ?? null);
  const [search, setSearch] = useState(current?.name ?? "");
  const [creating, setCreating] = useState(false);
  const [debounced] = useDebouncedValue(search.trim(), 300);
  const term = debounced === chosen?.name ? "" : debounced;
  const { data } = useQuery({
    queryKey: [clients.key, "select", term],
    queryFn: () => clients.list({ page: 1, page_size: 20, is_active: true, ...(term && { search: term }) }),
    placeholderData: keepPreviousData,
  });

  const textOf = (client: Client) =>
    [nameOf(client), client.phone || client.email].filter(Boolean).join(" · ");
  const found = (data?.results ?? []).map((client) => ({ value: client.id, label: textOf(client) }));
  const options =
    chosen && !found.some((option) => option.value === chosen.id)
      ? [{ value: chosen.id, label: chosen.name }, ...found]
      : found;

  const choose = (id: string | null, name = "") => {
    setChosen(id ? { id, name } : null);
    onChange?.(id);
  };
  return (
    <>
      <Group align="flex-end" wrap="nowrap" gap="xs">
        <Select
          {...input}
          label={label}
          placeholder={t("reservations.findClient")}
          flex={1}
          searchable
          clearable
          nothingFoundMessage={t("reservations.noClients")}
          data={options}
          // The server searches; here everything found is shown.
          filter={({ options }) => options}
          value={value ?? null}
          onChange={(id, option) => choose(id, option?.label)}
          searchValue={search}
          onSearchChange={setSearch}
        />
        {canCreate && (
          <ActionIcon
            variant="default"
            size={36}
            aria-label={`${label}: ${t("clients.create")}`}
            title={t("clients.create")}
            onClick={() => setCreating(true)}
          >
            <IconUserPlus size={18} />
          </ActionIcon>
        )}
      </Group>
      {creating && (
        <ClientForm
          client={null}
          onCreated={(client) => {
            choose(client.id, textOf(client));
            setSearch(textOf(client));
          }}
          onClose={() => setCreating(false)}
        />
      )}
    </>
  );
}
