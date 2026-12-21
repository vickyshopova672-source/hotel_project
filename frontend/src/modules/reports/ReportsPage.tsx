import {
  Alert,
  Button,
  Center,
  Group,
  Loader,
  Select,
  Stack,
  Tabs,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { IconFileSpreadsheet } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router";

import { ApiError } from "../../api/errors";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useCompanyOptions, useHotelOptions } from "../organizations/options";
import { addDays, startOfMonth, toIso } from "../pricing/dates";
import { excelUrl, fetchReport, fetchReports, type Report, type ReportQuery } from "./api";
import { ReportTables } from "./ReportTables";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** The reports that the user may open. The server describes them, so a new one needs no code here. */
export function ReportsPage() {
  const { t, i18n } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const { name } = useParams();
  const [params] = useSearchParams();
  const { data: reports, error } = useQuery({
    queryKey: ["reports", i18n.language],
    queryFn: fetchReports,
  });

  if (error) return <ErrorBox text={errorMessage(error)} />;
  if (!reports) return <Loading />;
  const report = reports.find((item) => item.name === name) ?? reports[0];
  if (!report) return <ErrorBox text={t("errors.permission_denied")} color="yellow" />;
  return (
    <Stack>
      <Title order={2}>{t("nav.reports")}</Title>
      {/* The hotel and the days stay chosen when another report is opened. */}
      <Tabs
        value={report.name}
        onChange={(value) => void navigate(`/reports/${value}?${params}`, { replace: true })}
      >
        <Tabs.List>
          {reports.map((item) => (
            <Tabs.Tab key={item.name} value={item.name}>
              {item.title}
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs>
      <OneReport key={report.name} report={report} />
    </Stack>
  );
}

function OneReport({ report }: { report: Report }) {
  const { t, i18n } = useTranslation();
  const errorMessage = useErrorMessage();
  const hotels = useHotelOptions();
  const companies = useCompanyOptions();
  const [params, setParams] = useSearchParams();
  const change = (values: Record<string, string>) =>
    setParams({ ...Object.fromEntries(params), ...values }, { replace: true });

  const isCompany = report.subject === "company";
  const options = isCompany ? companies : hotels;
  const subject = params.get(isCompany ? "company" : "hotel") ?? options[0]?.value ?? null;

  const now = new Date();
  const chosenDay = (key: string, fallback: Date) => {
    const value = params.get(key) ?? "";
    return ISO_DATE.test(value) ? value : toIso(fallback);
  };
  const day = chosenDay("day", now);
  const from = chosenDay("from", startOfMonth(now));
  const to = chosenDay("to", addDays(startOfMonth(now, 1), -1));
  const query: ReportQuery = {
    ...(subject && (isCompany ? { company: subject } : { property: subject })),
    ...(report.period === "day" && { date_from: day }),
    ...(report.period === "range" && { date_from: from, date_to: to }),
  };
  const { data, error, isFetching } = useQuery({
    queryKey: ["reports", report.name, query, i18n.language],
    queryFn: () => fetchReport(report.name, query),
    enabled: subject !== null,
    placeholderData: keepPreviousData,
  });
  // What is wrong with the period is said by the server.
  const problem = (error instanceof ApiError && error.allMessages.join(" ")) || errorMessage(error);
  const month = (offset: number) => () =>
    change({ from: toIso(startOfMonth(now, offset)), to: toIso(addDays(startOfMonth(now, offset + 1), -1)) });
  const dateInput = (key: string, label: string, value: string) => (
    <TextInput
      type="date"
      label={label}
      value={value}
      onChange={({ currentTarget }) => currentTarget.value && change({ [key]: currentTarget.value })}
    />
  );

  return (
    <Stack>
      <Text c="dimmed">{report.description}</Text>
      <Group align="flex-end">
        <Select
          label={t(isCompany ? "fields.company" : "fields.property")}
          w={240}
          allowDeselect={false}
          data={options}
          value={subject}
          onChange={(value) => value && change({ [isCompany ? "company" : "hotel"]: value })}
        />
        {report.period === "day" && (
          <>
            {dateInput("day", t("fields.date"), day)}
            <Button variant="default" onClick={() => change({ day: toIso(now) })}>
              {t("reports.today")}
            </Button>
            <Button variant="default" onClick={() => change({ day: toIso(addDays(now, 1)) })}>
              {t("reports.tomorrow")}
            </Button>
          </>
        )}
        {report.period === "range" && (
          <>
            {dateInput("from", t("fields.valid_from"), from)}
            {dateInput("to", t("fields.valid_to"), to)}
            <Button variant="default" onClick={month(0)}>
              {t("reports.thisMonth")}
            </Button>
            <Button variant="default" onClick={month(-1)}>
              {t("reports.lastMonth")}
            </Button>
          </>
        )}
        {data && !error && (
          <Button
            component="a"
            href={excelUrl(report.name, query, i18n.language)}
            variant="light"
            leftSection={<IconFileSpreadsheet size={18} />}
            loading={isFetching}
          >
            Excel
          </Button>
        )}
      </Group>
      {error && <ErrorBox text={problem} />}
      {!data && !error && subject && <Loading />}
      {data && !error && <ReportTables tables={data} />}
    </Stack>
  );
}

function ErrorBox({ text, color = "red" }: { text: string; color?: string }) {
  return (
    <Alert color={color} role="alert">
      {text}
    </Alert>
  );
}

function Loading() {
  return (
    <Center p="xl">
      <Loader />
    </Center>
  );
}
