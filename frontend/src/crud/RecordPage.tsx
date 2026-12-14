import {
  Alert,
  Anchor,
  Center,
  Group,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Tabs,
  Text,
  Title,
} from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router";

import { useErrorMessage } from "../i18n/useErrorMessage";
import type { RecordBase, Resource } from "./resource";

interface RecordPageProps<T extends RecordBase> {
  resource: Pick<Resource<T>, "key" | "get">;
  listPath: string;
  listLabel: string;
  title: (record: T) => string;
  badge?: (record: T) => ReactNode;
  summary: (record: T) => { label: string; value: ReactNode }[];
  /** Buttons for what can be done with the record. */
  actions?: (record: T) => ReactNode;
  tabs?: { key: string; label: string; render: (record: T) => ReactNode }[];
}

/** Page of one record (`:id` in the route): its main data and tabs with what belongs to it. */
export function RecordPage<T extends RecordBase>(props: RecordPageProps<T>) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { id = "" } = useParams();
  const [searchParams] = useSearchParams();
  const { data: record, error } = useQuery({
    queryKey: [props.resource.key, "detail", id],
    queryFn: () => props.resource.get(id),
  });

  const back = (
    <Anchor component={Link} to={props.listPath} size="sm">
      ← {props.listLabel}
    </Anchor>
  );
  if (error) {
    return (
      <Stack>
        {back}
        <Alert color="red" role="alert">
          {errorMessage(error)}
        </Alert>
      </Stack>
    );
  }
  if (!record) {
    return (
      <Center p="xl">
        <Loader />
      </Center>
    );
  }

  // `?tab=...` opens a given tab: for links back from a page inside it.
  const tabs = props.tabs ?? [];
  const wanted = tabs.find(({ key }) => key === searchParams.get("tab"));

  return (
    <Stack>
      {back}
      <Group>
        <Title order={2}>{props.title(record)}</Title>
        {props.badge?.(record)}
        {props.actions && <Group ml="auto">{props.actions(record)}</Group>}
      </Group>
      {record.is_deleted && <Alert color="yellow">{t("crud.recordDeleted")}</Alert>}
      <Paper withBorder p="md">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
          {props.summary(record).map(({ label, value }) => (
            <div key={label}>
              <Text size="xs" c="dimmed">
                {label}
              </Text>
              <Text size="sm" component="div">
                {value || "—"}
              </Text>
            </div>
          ))}
        </SimpleGrid>
      </Paper>
      {!record.is_deleted && tabs.length > 0 && (
        <Tabs defaultValue={(wanted ?? tabs[0])?.key} keepMounted={false}>
          <Tabs.List mb="md">
            {tabs.map((tab) => (
              <Tabs.Tab key={tab.key} value={tab.key}>
                {tab.label}
              </Tabs.Tab>
            ))}
          </Tabs.List>
          {tabs.map((tab) => (
            <Tabs.Panel key={tab.key} value={tab.key}>
              {tab.render(record)}
            </Tabs.Panel>
          ))}
        </Tabs>
      )}
    </Stack>
  );
}
