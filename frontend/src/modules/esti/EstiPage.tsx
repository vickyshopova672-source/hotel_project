import {
  Alert,
  Badge,
  Button,
  Center,
  Group,
  List,
  Loader,
  Paper,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { IconDownload, IconFileExport, IconSettings } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { ConfirmModal } from "../../crud/ConfirmModal";
import { DataTable } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { RecordLink } from "../../crud/RecordLink";
import { useAction } from "../../crud/useAction";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { useHotelOptions } from "../organizations/options";
import { toIso } from "../pricing/dates";
import {
  acceptEstiFile,
  createEstiFile,
  type EstiChange,
  type EstiFile,
  estiFileUrl,
  type EstiSettings,
  fetchEstiFiles,
  fetchEstiState,
  rejectEstiFile,
  saveEstiSettings,
} from "./api";

const KIND_COLORS = { NEW: "teal", UPD: "blue", DEL: "red" } as const;
const STATE_COLORS = { waiting: "yellow", accepted: "teal", rejected: "red" } as const;
const FILES_PER_PAGE = 10;

/** Submitting the guests to the state register: a file is made here and uploaded there by hand. */
export function EstiPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const hotels = useHotelOptions();
  const [params, setParams] = useSearchParams();
  const hotel = params.get("hotel") ?? hotels[0]?.value ?? null;
  const [editing, setEditing] = useState(false);
  const { data, error } = useQuery({
    queryKey: ["esti", "state", hotel],
    queryFn: () => fetchEstiState(hotel ?? ""),
    enabled: hotel !== null,
  });

  return (
    <Stack>
      <Title order={2}>{t("nav.esti")}</Title>
      <Group align="flex-end">
        <Select
          label={t("fields.property")}
          w={280}
          allowDeselect={false}
          data={hotels}
          value={hotel}
          onChange={(value) => value && setParams({ hotel: value }, { replace: true })}
        />
        {data?.settings && (
          <Button variant="default" leftSection={<IconSettings size={18} />} onClick={() => setEditing(true)}>
            {t("esti.settings")}
          </Button>
        )}
      </Group>
      {error && (
        <Alert color="red" role="alert">
          {errorMessage(error)}
        </Alert>
      )}
      {hotel && !data && !error && (
        <Center p="xl">
          <Loader />
        </Center>
      )}
      {hotel && data && (
        <>
          {!data.settings && (
            <Alert color="yellow" title={t("esti.notSetUp")}>
              <Stack gap="sm" align="flex-start">
                <Text size="sm">{t("esti.notSetUpHint")}</Text>
                <Button size="xs" onClick={() => setEditing(true)}>
                  {t("esti.setUp")}
                </Button>
              </Stack>
            </Alert>
          )}
          {data.waiting && <WaitingFile key={data.waiting.id} file={data.waiting} />}
          {data.settings && !data.waiting && <Changes hotel={hotel} changes={data.changes} />}
          {data.settings && <Files key={hotel} hotel={hotel} />}
        </>
      )}
      {editing && hotel && (
        <SettingsForm hotel={hotel} settings={data?.settings ?? null} onClose={() => setEditing(false)} />
      )}
    </Stack>
  );
}

/** Until its answer is known, it is not known what has to be submitted next. */
function WaitingFile({ file }: { file: EstiFile }) {
  const { t } = useTranslation();
  const { formatDateTime } = useLabels();
  const [rejecting, setRejecting] = useState(false);
  const accept = useAction(acceptEstiFile, { successMessage: t("esti.accepted") });
  const reject = useAction(rejectEstiFile, {
    successMessage: t("esti.rejected"),
    onSuccess: () => setRejecting(false),
  });
  return (
    <Alert color="blue" title={t("esti.waitingTitle", { date: formatDateTime(file.created_at) })}>
      <Stack gap="sm">
        <List type="ordered" size="sm">
          <List.Item>{t("esti.stepDownload")}</List.Item>
          <List.Item>{t("esti.stepUpload")}</List.Item>
          <List.Item>{t("esti.stepAnswer")}</List.Item>
        </List>
        <Group>
          <Button component="a" href={estiFileUrl(file.id)} leftSection={<IconDownload size={18} />}>
            {t("esti.download")}
          </Button>
          <Button
            variant="light"
            color="teal"
            loading={accept.isPending}
            onClick={() => accept.mutate(file.id)}
          >
            {t("esti.accept")}
          </Button>
          <Button variant="light" color="red" onClick={() => setRejecting(true)}>
            {t("esti.reject")}
          </Button>
        </Group>
      </Stack>
      {rejecting && (
        <ConfirmModal
          title={t("esti.reject")}
          message={t("esti.rejectMessage")}
          confirmLabel={t("esti.reject")}
          loading={reject.isPending}
          onConfirm={() => reject.mutate(file.id)}
          onClose={() => setRejecting(false)}
        />
      )}
    </Alert>
  );
}

function Changes({ hotel, changes }: { hotel: string; changes: EstiChange[] }) {
  const { t } = useTranslation();
  const { label, formatDateTime } = useLabels();
  const create = useAction(() => createEstiFile(hotel), { successMessage: t("esti.created") });
  const incomplete = changes.filter(({ missing }) => missing.length > 0).length;
  const ready = changes.length - incomplete;
  return (
    <Stack gap="sm">
      <Group justify="space-between">
        <Title order={3}>{t("esti.toSubmit")}</Title>
        <Button
          leftSection={<IconFileExport size={18} />}
          disabled={ready === 0}
          loading={create.isPending}
          onClick={() => create.mutate(undefined)}
        >
          {t("esti.create", { total: ready })}
        </Button>
      </Group>
      {incomplete > 0 && <Alert color="yellow">{t("esti.incomplete", { total: incomplete })}</Alert>}
      {changes.length === 0 ? (
        <Text c="dimmed">{t("esti.nothing")}</Text>
      ) : (
        <Paper withBorder>
          <Table.ScrollContainer minWidth={640}>
            <Table verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("fields.name")}</Table.Th>
                  <Table.Th>{t("fields.reservation")}</Table.Th>
                  <Table.Th>{t("fields.arrived_at")}</Table.Th>
                  <Table.Th>{t("esti.kind")}</Table.Th>
                  <Table.Th>{t("guests.register")}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {changes.map((change) => (
                  <Table.Tr key={change.guest}>
                    <Table.Td>{change.name}</Table.Td>
                    <Table.Td>
                      <RecordLink
                        to={`/reservations/${change.reservation}`}
                      >{`№ ${change.reservation_number}`}</RecordLink>
                    </Table.Td>
                    <Table.Td>{formatDateTime(change.arrived_at)}</Table.Td>
                    <Table.Td>
                      <Badge variant="light" tt="none" color={KIND_COLORS[change.kind]}>
                        {t(`esti.kinds.${change.kind}`)}
                      </Badge>
                    </Table.Td>
                    <Table.Td>
                      {change.missing.length > 0 && (
                        <Text size="xs" c="orange.8">
                          {t("guests.missing", {
                            list: change.missing.map((field) => label("fields", field)).join(", "),
                          })}
                        </Text>
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Paper>
      )}
    </Stack>
  );
}

function Files({ hotel }: { hotel: string }) {
  const { t } = useTranslation();
  const { formatDateTime } = useLabels();
  const [page, setPage] = useState(1);
  const files = useQuery({
    queryKey: ["esti", "files", hotel, page],
    queryFn: () => fetchEstiFiles(hotel, page, FILES_PER_PAGE),
    placeholderData: keepPreviousData,
  });
  return (
    <Stack gap="sm">
      <Title order={3}>{t("esti.files")}</Title>
      <DataTable
        columns={[
          { key: "at", header: t("esti.madeAt"), render: (file) => formatDateTime(file.created_at) },
          { key: "by", header: t("esti.madeBy"), render: (file) => file.created_by ?? "—" },
          {
            key: "content",
            header: t("esti.content"),
            render: (file) =>
              t("esti.counts", {
                added: file.new_count,
                changed: file.changed_count,
                cancelled: file.cancelled_count,
              }),
          },
          {
            key: "state",
            header: t("fields.status"),
            render: (file) => (
              <Badge variant="light" tt="none" color={STATE_COLORS[file.state]}>
                {t(`esti.states.${file.state}`)}
              </Badge>
            ),
          },
        ]}
        rows={files.data?.results}
        rowKey={(file) => file.id}
        count={files.data?.count ?? 0}
        page={page}
        pageSize={FILES_PER_PAGE}
        onPageChange={setPage}
        onOrderingChange={() => undefined}
        isFetching={files.isFetching}
        error={files.error}
      />
    </Stack>
  );
}

interface SettingsFormProps {
  hotel: string;
  settings: EstiSettings | null;
  onClose: () => void;
}

function SettingsForm({ hotel, settings, onClose }: SettingsFormProps) {
  const { t } = useTranslation();
  const required = isNotEmpty(t("validation.required"));
  const form = useForm({
    initialValues: settings ?? { unique_number: "", start_on: toIso(new Date()) },
    validate: { unique_number: required, start_on: required },
  });
  return (
    <FormModal
      title={t("esti.settings")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => saveEstiSettings(hotel, values)}
    >
      <TextInput
        label={t("esti.uniqueNumber")}
        description={t("esti.uniqueNumberHint")}
        required
        maxLength={500}
        {...form.getInputProps("unique_number")}
      />
      <TextInput
        type="date"
        label={t("esti.startOn")}
        description={t("esti.startOnHint")}
        required
        {...form.getInputProps("start_on")}
      />
    </FormModal>
  );
}
