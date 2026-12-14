import {
  Alert,
  Center,
  Checkbox,
  Group,
  LoadingOverlay,
  Pagination,
  Paper,
  Table,
  Text,
  UnstyledButton,
} from "@mantine/core";
import { IconArrowsSort, IconSortAscending, IconSortDescending } from "@tabler/icons-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useErrorMessage } from "../i18n/useErrorMessage";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  /** Backend ordering field; without it the column is not sortable. */
  sortBy?: string;
}

/** Check boxes in front of the rows. The selection is kept by the caller, across pages. */
export interface Selection<T> {
  has: (row: T) => boolean;
  toggle: (rows: T[], selected: boolean) => void;
  labelOf: (row: T) => string;
}

interface DataTableProps<T> {
  selection?: Selection<T>;
  columns: Column<T>[];
  rows: T[] | undefined;
  rowKey: (row: T) => string | number;
  count: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  ordering?: string;
  onOrderingChange: (ordering: string | undefined) => void;
  isFetching: boolean;
  error: unknown;
  rowActions?: (row: T) => ReactNode;
}

function nextOrdering(current: string | undefined, field: string): string | undefined {
  if (current === field) return `-${field}`;
  if (current === `-${field}`) return undefined;
  return field;
}

export function DataTable<T>(props: DataTableProps<T>) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { columns, rows, ordering, rowActions, selection } = props;
  const pages = Math.max(1, Math.ceil(props.count / props.pageSize));

  if (props.error) {
    return (
      <Alert color="red" role="alert">
        {errorMessage(props.error)}
      </Alert>
    );
  }

  return (
    <Paper withBorder pos="relative">
      <LoadingOverlay visible={props.isFetching} loaderProps={{ size: "sm" }} zIndex={10} />
      <Table.ScrollContainer minWidth={640}>
        <Table highlightOnHover verticalSpacing="sm">
          <Table.Thead>
            <Table.Tr>
              {selection && (
                <Table.Th w={1}>
                  <Checkbox
                    aria-label={t("crud.selectPage")}
                    checked={!!rows?.length && rows.every(selection.has)}
                    indeterminate={!!rows?.some(selection.has) && !rows.every(selection.has)}
                    onChange={(event) => selection.toggle(rows ?? [], event.currentTarget.checked)}
                  />
                </Table.Th>
              )}
              {columns.map((column) => (
                <HeaderCell
                  key={column.key}
                  column={column}
                  ordering={ordering}
                  onOrderingChange={props.onOrderingChange}
                />
              ))}
              {rowActions && <Table.Th w={1} aria-label={t("crud.actions")} />}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows?.map((row) => (
              <Table.Tr key={props.rowKey(row)}>
                {selection && (
                  <Table.Td>
                    <Checkbox
                      aria-label={t("crud.selectNamed", { name: selection.labelOf(row) })}
                      checked={selection.has(row)}
                      onChange={(event) => selection.toggle([row], event.currentTarget.checked)}
                    />
                  </Table.Td>
                )}
                {columns.map((column) => (
                  <Table.Td key={column.key}>{column.render(row)}</Table.Td>
                ))}
                {rowActions && <Table.Td>{rowActions(row)}</Table.Td>}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      {rows?.length === 0 && (
        <Center p="xl">
          <Text c="dimmed">{t("crud.empty")}</Text>
        </Center>
      )}
      {!rows && <Center p="xl">{t("common.loading")}</Center>}
      <Group justify="space-between" p="sm">
        <Text size="sm" c="dimmed">
          {t("crud.total", { total: props.count })}
        </Text>
        {pages > 1 && <Pagination size="sm" total={pages} value={props.page} onChange={props.onPageChange} />}
      </Group>
    </Paper>
  );
}

interface HeaderCellProps<T> {
  column: Column<T>;
  ordering: string | undefined;
  onOrderingChange: (ordering: string | undefined) => void;
}

function HeaderCell<T>({ column, ordering, onOrderingChange }: HeaderCellProps<T>) {
  const { sortBy, header } = column;
  if (!sortBy) return <Table.Th>{header}</Table.Th>;

  const ascending = ordering === sortBy;
  const descending = ordering === `-${sortBy}`;
  const SortIcon = ascending ? IconSortAscending : descending ? IconSortDescending : IconArrowsSort;
  return (
    <Table.Th aria-sort={ascending ? "ascending" : descending ? "descending" : "none"}>
      <UnstyledButton fz="sm" fw={700} onClick={() => onOrderingChange(nextOrdering(ordering, sortBy))}>
        <Group gap={4} wrap="nowrap">
          {header}
          <SortIcon size={14} opacity={ascending || descending ? 1 : 0.35} />
        </Group>
      </UnstyledButton>
    </Table.Th>
  );
}
