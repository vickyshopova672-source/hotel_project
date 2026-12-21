import { ActionIcon, Center, Paper, Stack, Table, Text, Title } from "@mantine/core";
import { IconExternalLink } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useLabels } from "../../i18n/useLabels";
import type { ColumnType, ReportTable } from "./api";

const PAGES = { reservation: "/reservations", invoice: "/invoices", "": "" };
const RIGHT: ColumnType[] = ["number", "money", "percent"];
const align = (type: ColumnType) => (RIGHT.includes(type) ? "right" : "left");

/** The tables of a report. The server decides the columns; here they are only formatted. */
export function ReportTables({ tables }: { tables: ReportTable[] }) {
  return (
    <Stack gap="xl">
      {tables.map((table) => (
        <OneTable key={table.title} table={table} />
      ))}
    </Stack>
  );
}

function OneTable({ table }: { table: ReportTable }) {
  const { t, i18n } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const { columns, rows, total, link_to } = table;

  const format = (value: string | null, type: ColumnType) => {
    if (value === null || value === "") return "";
    if (type === "date") return formatDate(value);
    if (type === "money") return formatMoney(value);
    if (type === "text") return value;
    const text = new Intl.NumberFormat(i18n.language, { useGrouping: false }).format(Number(value));
    return type === "percent" ? `${text} %` : text;
  };
  const cells = (values: (string | null)[]) =>
    columns.map(({ type }, index) => (
      <Table.Td key={index} ta={align(type)} style={{ whiteSpace: type === "text" ? undefined : "nowrap" }}>
        {format(values[index] ?? null, type)}
      </Table.Td>
    ));

  return (
    <Stack gap="xs" component="section" aria-label={table.title}>
      <Title order={4}>{table.title}</Title>
      <Paper withBorder>
        <Table.ScrollContainer minWidth={columns.length * 90}>
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                {columns.map(({ title, type }, index) => (
                  <Table.Th key={index} ta={align(type)}>
                    {title}
                  </Table.Th>
                ))}
                {link_to && <Table.Th w={1} aria-label={t("crud.actions")} />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row, index) => (
                <Table.Tr key={index}>
                  {cells(row.cells)}
                  {link_to && (
                    <Table.Td>
                      <ActionIcon
                        component={Link}
                        to={`${PAGES[link_to]}/${row.link}`}
                        variant="subtle"
                        color="gray"
                        aria-label={t("reports.open")}
                      >
                        <IconExternalLink size={16} />
                      </ActionIcon>
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
            {total && rows.length > 0 && (
              <Table.Tfoot fw={700}>
                <Table.Tr>
                  {cells(total)}
                  {link_to && <Table.Td />}
                </Table.Tr>
              </Table.Tfoot>
            )}
          </Table>
        </Table.ScrollContainer>
        {rows.length === 0 && (
          <Center p="md">
            <Text c="dimmed" size="sm">
              {t("reports.nothing")}
            </Text>
          </Center>
        )}
      </Paper>
      {table.note && (
        <Text size="sm" c="dimmed">
          {table.note}
        </Text>
      )}
    </Stack>
  );
}
