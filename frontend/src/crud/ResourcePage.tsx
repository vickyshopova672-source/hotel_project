import {
  ActionIcon,
  Button,
  Group,
  Menu,
  Paper,
  Select,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import {
  IconDots,
  IconHistory,
  IconPencil,
  IconPlus,
  IconRestore,
  IconSearch,
  IconTrash,
} from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../auth/permissions";
import { ConfirmModal } from "./ConfirmModal";
import { type Column, DataTable } from "./DataTable";
import { HistoryModal } from "./HistoryModal";
import type { RecordBase, Resource } from "./resource";
import { useAction } from "./useAction";
import { PAGE_SIZE, useListState } from "./useListState";

export interface RowAction {
  label: string;
  icon: ReactNode;
  onClick: () => void;
}

interface ResourcePageProps<T extends RecordBase> {
  resource: Omit<Resource<T>, "create" | "update">;
  title: string;
  /** Inside the page of another record: smaller title, only the records matching `filter`. */
  filter?: Record<string, string>;
  /** Without it the records are created elsewhere. */
  createLabel?: string;
  /** More buttons next to "create"; shown only with the right to manage. */
  headerActions?: ReactNode;
  /** Drop-down filters; `name` is the query parameter. */
  selects?: { name: string; label: string; data: { value: string; label: string }[] }[];
  /** Enables selecting rows; renders the buttons for what can be done with them. */
  bulkActions?: (selected: T[], clear: () => void) => ReactNode;
  columns: Column<T>[];
  nameOf: (record: T) => string;
  /** The create/edit dialog; `record` is null when creating. */
  renderForm: (record: T | null, onClose: () => void) => ReactNode;
  extraActions?: (record: T) => RowAction[];
  canEdit?: (record: T) => boolean;
  canDelete?: (record: T) => boolean;
}

type Dialog<T> = { type: "form"; record: T | null } | { type: "delete" | "history"; record: T } | null;

/** Complete screen of a nomenclature: search, sorting, pages, create, edit,
 *  delete, deleted records with restore, change history. */
export function ResourcePage<T extends RecordBase>(props: ResourcePageProps<T>) {
  const { t } = useTranslation();
  const { resource, nameOf } = props;
  const canManage = usePermissions()(`${resource.module}.manage`);
  const list = useListState();
  const [dialog, setDialog] = useState<Dialog<T>>(null);
  const closeDialog = () => setDialog(null);
  const [selected, setSelected] = useState<Map<string, T>>(new Map());
  const selectable = props.bulkActions && canManage && !list.deleted;
  const toggle = (rows: T[], on: boolean) =>
    setSelected((previous) => {
      const next = new Map(previous);
      for (const row of rows) {
        if (on) next.set(row.id, row);
        else next.delete(row.id);
      }
      return next;
    });

  const query = useQuery({
    queryKey: [resource.key, "list", props.filter, list.params],
    queryFn: () => resource.list({ ...props.filter, ...list.params }),
    placeholderData: keepPreviousData,
  });

  const leaveEmptyPage = () => {
    if (query.data?.results.length === 1 && list.params.page > 1) list.setPage(list.params.page - 1);
  };
  const remove = useAction((record: T) => resource.remove(record.id), {
    successMessage: t("crud.deleted"),
    onSuccess: () => {
      if (dialog?.type === "delete") toggle([dialog.record], false);
      closeDialog();
      leaveEmptyPage();
    },
  });
  const restore = useAction((record: T) => resource.restore(record.id), {
    successMessage: t("crud.restored"),
    onSuccess: leaveEmptyPage,
  });

  const rowActions = (record: T) => {
    const editable = canManage && !record.is_deleted;
    return (
      <Group gap={4} wrap="nowrap" justify="flex-end">
        {editable && (props.canEdit?.(record) ?? true) && (
          <ActionIcon
            variant="subtle"
            aria-label={t("crud.editNamed", { name: nameOf(record) })}
            onClick={() => setDialog({ type: "form", record })}
          >
            <IconPencil size={18} />
          </ActionIcon>
        )}
        <Menu position="bottom-end" withinPortal>
          <Menu.Target>
            <ActionIcon
              variant="subtle"
              color="gray"
              aria-label={t("crud.moreNamed", { name: nameOf(record) })}
            >
              <IconDots size={18} />
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            {editable &&
              props.extraActions?.(record).map((action) => (
                <Menu.Item key={action.label} leftSection={action.icon} onClick={action.onClick}>
                  {action.label}
                </Menu.Item>
              ))}
            <Menu.Item
              leftSection={<IconHistory size={16} />}
              onClick={() => setDialog({ type: "history", record })}
            >
              {t("crud.history")}
            </Menu.Item>
            {canManage && record.is_deleted && (
              <Menu.Item leftSection={<IconRestore size={16} />} onClick={() => restore.mutate(record)}>
                {t("crud.restore")}
              </Menu.Item>
            )}
            {editable && (props.canDelete?.(record) ?? true) && (
              <Menu.Item
                color="red"
                leftSection={<IconTrash size={16} />}
                onClick={() => setDialog({ type: "delete", record })}
              >
                {t("crud.delete")}
              </Menu.Item>
            )}
          </Menu.Dropdown>
        </Menu>
      </Group>
    );
  };

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={props.filter ? 3 : 2}>{props.title}</Title>
        {canManage && (
          <Group>
            {props.headerActions}
            {props.createLabel && (
              <Button
                leftSection={<IconPlus size={18} />}
                onClick={() => setDialog({ type: "form", record: null })}
              >
                {props.createLabel}
              </Button>
            )}
          </Group>
        )}
      </Group>

      <Group>
        <TextInput
          aria-label={t("crud.search")}
          placeholder={t("crud.search")}
          leftSection={<IconSearch size={16} />}
          value={list.search}
          onChange={(event) => list.setSearch(event.currentTarget.value)}
          w={props.selects ? 220 : 320}
        />
        {props.selects?.map(({ name, label, data }) => (
          <Select
            key={name}
            aria-label={label}
            placeholder={label}
            clearable
            searchable
            w={190}
            data={data}
            value={list.filters[name] ?? null}
            onChange={(value) => list.setFilter({ name, value })}
          />
        ))}
        {canManage && (
          <Switch
            label={t("crud.showDeleted")}
            checked={list.deleted}
            onChange={(event) => list.setDeleted(event.currentTarget.checked)}
          />
        )}
      </Group>

      {selectable && selected.size > 0 && (
        <Paper withBorder p="xs">
          <Group>
            <Text size="sm">{t("crud.selected", { total: selected.size })}</Text>
            {props.bulkActions?.([...selected.values()], () => setSelected(new Map()))}
            <Button variant="subtle" size="xs" color="gray" onClick={() => setSelected(new Map())}>
              {t("crud.clearSelection")}
            </Button>
          </Group>
        </Paper>
      )}

      <DataTable
        selection={selectable ? { has: (row) => selected.has(row.id), toggle, labelOf: nameOf } : undefined}
        columns={props.columns}
        rows={query.data?.results}
        rowKey={(record) => record.id}
        count={query.data?.count ?? 0}
        page={list.params.page}
        pageSize={PAGE_SIZE}
        onPageChange={list.setPage}
        ordering={list.params.ordering}
        onOrderingChange={list.setOrdering}
        isFetching={query.isPlaceholderData}
        error={query.error}
        rowActions={rowActions}
      />

      {dialog?.type === "form" && props.renderForm(dialog.record, closeDialog)}
      {dialog?.type === "history" && (
        <HistoryModal
          title={nameOf(dialog.record)}
          queryKey={[resource.key, "history", dialog.record.id]}
          load={() => resource.history(dialog.record.id)}
          onClose={closeDialog}
        />
      )}
      {dialog?.type === "delete" && (
        <ConfirmModal
          title={t("crud.deleteTitle")}
          message={t("crud.deleteMessage", { name: nameOf(dialog.record) })}
          confirmLabel={t("crud.delete")}
          loading={remove.isPending}
          onConfirm={() => remove.mutate(dialog.record)}
          onClose={closeDialog}
        />
      )}
    </Stack>
  );
}
