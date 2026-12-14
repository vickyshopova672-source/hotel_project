import { Alert, Center, Loader, Modal, Table, Text, Timeline } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useErrorMessage } from "../i18n/useErrorMessage";
import { useLabels } from "../i18n/useLabels";
import type { HistoryEntry } from "./resource";

interface HistoryModalProps {
  title: string;
  queryKey: readonly unknown[];
  load: () => Promise<HistoryEntry[]>;
  onClose: () => void;
}

export function HistoryModal({ title, queryKey, load, onClose }: HistoryModalProps) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { formatDateTime } = useLabels();
  const { data, error, isPending } = useQuery({ queryKey, queryFn: load });

  return (
    <Modal
      opened
      onClose={onClose}
      size="xl"
      title={t("history.title", { name: title })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      {isPending && (
        <Center p="lg">
          <Loader />
        </Center>
      )}
      {error && <Alert color="red">{errorMessage(error)}</Alert>}
      {data?.length === 0 && <Text c="dimmed">{t("crud.empty")}</Text>}
      <Timeline bulletSize={14} lineWidth={2}>
        {data?.map((entry) => (
          <Timeline.Item key={entry.id} title={t(`history.${entry.type}`)}>
            <Text size="sm" c="dimmed">
              {formatDateTime(entry.at)} · {entry.user ?? t("history.system")}
            </Text>
            {entry.changes.length > 0 && <Changes changes={entry.changes} />}
          </Timeline.Item>
        ))}
      </Timeline>
    </Modal>
  );
}

function Changes({ changes }: { changes: HistoryEntry["changes"] }) {
  const { t } = useTranslation();
  const { label, formatValue } = useLabels();
  return (
    <Table mt="xs" fz="sm">
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t("history.field")}</Table.Th>
          <Table.Th>{t("history.old")}</Table.Th>
          <Table.Th>{t("history.new")}</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {changes.map((change) => (
          <Table.Tr key={change.field}>
            <Table.Td>{label("fields", change.field)}</Table.Td>
            <Table.Td>{formatValue(change.old, change.field)}</Table.Td>
            <Table.Td>{formatValue(change.new, change.field)}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}
