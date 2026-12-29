import {
  Alert,
  Button,
  Divider,
  Group,
  Input,
  NumberInput,
  Paper,
  Radio,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
} from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useDebouncedValue } from "@mantine/hooks";
import { IconPlus } from "@tabler/icons-react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { ApiError } from "../../api/errors";
import { useChoices } from "../../i18n/useChoices";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { type CommonValues, NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { type PaymentPolicy, policies, previewPolicy, type ShareKind } from "./api";
import { Conditions } from "./Conditions";

const MAX_STEPS = 3;

interface StepValues {
  days: number | string;
  kind: ShareKind;
  value: number | string;
}

const startValues = (policy: PaymentPolicy | null) => ({
  is_default: policy?.is_default ?? false,
  prepay_kind: policy?.prepay_kind ?? ("none" as ShareKind),
  prepay_value: (policy?.prepay_value || 1) as number | string,
  prepay_days_before: (policy?.prepay_days_before ?? (policy ? "" : 7)) as number | string,
  prepay_days_after: (policy?.prepay_days_after ?? "") as number | string,
  release_unpaid: policy?.release_unpaid ?? false,
  rest_days_before: (policy?.rest_days_before ?? "") as number | string,
  is_refundable: policy?.is_refundable ?? true,
  steps: (policy?.steps?.length
    ? policy.steps.map(({ days, kind, value = 1 }) => ({ days, kind, value: value || 1 }))
    : [{ days: 7, kind: "nights", value: 1 }]) as StepValues[],
  no_show_kind: policy?.no_show_kind ?? ("nights" as ShareKind),
  no_show_value: (policy?.no_show_value || 1) as number | string,
});
type PolicyValues = ReturnType<typeof startValues>;
type Form = UseFormReturnType<CommonValues & PolicyValues>;

const orNull = (value: number | string) => (value === "" ? null : Number(value));

const termsInput = (values: PolicyValues) => ({
  prepay_kind: values.prepay_kind,
  prepay_value: Number(values.prepay_value),
  prepay_days_before: orNull(values.prepay_days_before),
  prepay_days_after: orNull(values.prepay_days_after),
  release_unpaid: values.release_unpaid,
  rest_days_before: orNull(values.rest_days_before),
  is_refundable: values.is_refundable,
  steps: values.steps.map(({ days, kind, value }) => ({ days: Number(days), kind, value: Number(value) })),
  no_show_kind: values.no_show_kind,
  no_show_value: Number(values.no_show_value),
});

/** Questions with ready answers. Beside them stands what the answers mean, with dates and amounts. */
export function PolicyForm(props: { policy: PaymentPolicy | null; hotelId: string; onClose: () => void }) {
  const { policy, hotelId, onClose } = props;
  return (
    <NomenclatureForm
      resource={policies}
      record={policy}
      extra={startValues(policy)}
      toInput={(values) => ({
        ...values,
        ...termsInput(values),
        property: hotelId,
      })}
      size="70rem"
      onClose={onClose}
    >
      {(form) => (
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
          <Questions form={form} wasDefault={policy?.is_default ?? false} />
          <Explanation values={form.values} />
        </SimpleGrid>
      )}
    </NomenclatureForm>
  );
}

function Questions({ form, wasDefault }: { form: Form; wasDefault: boolean }) {
  const { t } = useTranslation();
  const { values } = form;
  const when =
    values.prepay_kind === "none" ? "none" : values.prepay_kind === "whole" ? "whole" : ("part" as const);
  const setWhen = (answer: string) =>
    form.setFieldValue("prepay_kind", (answer === "part" ? "nights" : answer) as ShareKind);
  return (
    <Stack>
      <Radio.Group label={t("policies.whenPaid")} value={when} onChange={setWhen}>
        <Stack gap="xs" mt="xs">
          <Radio value="none" label={t("policies.payHere")} />
          <Radio value="part" label={t("policies.payPart")} />
          <Radio value="whole" label={t("policies.payWhole")} />
        </Stack>
      </Radio.Group>
      {when === "part" && (
        <ShareInput
          form={form}
          label={t("policies.howMuch")}
          kind="prepay_kind"
          value="prepay_value"
          partOnly
        />
      )}
      {when !== "none" && (
        <div>
          <SimpleGrid cols={2}>
            <Days form={form} label={t("fields.prepay_days_before")} name="prepay_days_before" />
            <Days form={form} label={t("fields.prepay_days_after")} name="prepay_days_after" />
          </SimpleGrid>
          <Text size="xs" c="dimmed" mt={4}>
            {t("policies.dueHint")}
          </Text>
        </div>
      )}
      {when !== "none" && (
        <Radio.Group
          label={t("policies.ifUnpaid")}
          value={values.release_unpaid ? "release" : "remind"}
          onChange={(answer) => form.setFieldValue("release_unpaid", answer === "release")}
        >
          <Stack gap="xs" mt="xs">
            <Radio value="remind" label={t("policies.onlyRemind")} />
            <Radio
              value="release"
              label={t("policies.release")}
              description={values.release_unpaid && t("policies.releaseHint")}
            />
          </Stack>
        </Radio.Group>
      )}
      {when === "part" && (
        <Days
          form={form}
          label={t("fields.rest_days_before")}
          description={t("policies.restHint")}
          name="rest_days_before"
        />
      )}
      <Divider />
      <Radio.Group
        label={t("policies.canCancel")}
        value={values.is_refundable ? "yes" : "no"}
        onChange={(answer) => form.setFieldValue("is_refundable", answer === "yes")}
      >
        <Stack gap="xs" mt="xs">
          <Radio value="yes" label={t("policies.cancelFree")} />
          <Radio value="no" label={t("policies.cancelNever")} />
        </Stack>
      </Radio.Group>
      {values.is_refundable && (
        <>
          {values.steps.map((_step, index) => (
            <Paper key={index} withBorder p="sm">
              <Stack gap="xs">
                <Days
                  form={form}
                  label={index === 0 ? t("policies.freeUntil") : t("policies.laterThan")}
                  name={`steps.${index}.days`}
                />
                <ShareInput
                  form={form}
                  label={index === 0 ? t("policies.afterThat") : t("policies.costs")}
                  kind={`steps.${index}.kind`}
                  value={`steps.${index}.value`}
                />
                {index > 0 && (
                  <Group justify="flex-end">
                    <Button
                      size="compact-sm"
                      variant="subtle"
                      color="red"
                      onClick={() => form.removeListItem("steps", index)}
                    >
                      {t("policies.removeStep")}
                    </Button>
                  </Group>
                )}
              </Stack>
            </Paper>
          ))}
          {form.errors.steps && <Input.Error>{form.errors.steps}</Input.Error>}
          {values.steps.length < MAX_STEPS && (
            <Group>
              <Button
                size="compact-sm"
                variant="subtle"
                leftSection={<IconPlus size={14} />}
                onClick={() => form.insertListItem("steps", { days: 1, kind: "whole", value: 1 })}
              >
                {t("policies.addStep")}
              </Button>
            </Group>
          )}
          <ShareInput form={form} label={t("policies.noShow")} kind="no_show_kind" value="no_show_value" />
        </>
      )}
      <Divider />
      <Switch
        label={t("policies.makeDefault")}
        description={wasDefault ? t("policies.isDefaultHint") : t("policies.makeDefaultHint")}
        disabled={wasDefault}
        {...form.getInputProps("is_default", { type: "checkbox" })}
      />
    </Stack>
  );
}

function Days(props: { form: Form; label: string; description?: string; name: string }) {
  const { form, label, description, name } = props;
  const { t } = useTranslation();
  return (
    <NumberInput
      label={label}
      description={description}
      min={0}
      max={365}
      allowDecimal={false}
      allowNegative={false}
      suffix={` ${t("policies.days")}`}
      {...form.getInputProps(name)}
    />
  );
}

interface ShareInputProps {
  form: Form;
  label: string;
  /** Names of the two fields. */
  kind: string;
  value: string;
  /** Only nights or percent. */
  partOnly?: boolean;
}

/** "The first nights" + 1, "Percent of the stay" + 30, "The whole stay". */
function ShareInput({ form, label, kind, value, partOnly }: ShareInputProps) {
  const { t } = useTranslation();
  const kinds = useChoices("share_kind");
  const chosen = form.getInputProps(kind).value as ShareKind;
  const isPercent = chosen === "percent";
  const counted = isPercent || chosen === "nights";
  return (
    <Group align="flex-end" gap="xs">
      <Select
        style={{ flex: 1 }}
        label={label}
        allowDeselect={false}
        data={partOnly ? kinds.filter((item) => ["nights", "percent"].includes(item.value)) : kinds}
        {...form.getInputProps(kind)}
      />
      {counted && (
        <NumberInput
          w={110}
          aria-label={`${label}: ${isPercent ? t("policies.percent") : t("policies.nights")}`}
          min={1}
          max={isPercent ? 100 : 30}
          allowDecimal={false}
          allowNegative={false}
          suffix={isPercent ? " %" : undefined}
          {...form.getInputProps(value)}
        />
      )}
    </Group>
  );
}

function Explanation({ values }: { values: PolicyValues }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { formatDate, formatMoney } = useLabels();
  const [terms] = useDebouncedValue(JSON.stringify(termsInput(values)), 300);
  const { data, error } = useQuery({
    queryKey: [policies.key, "preview", terms],
    queryFn: () => previewPolicy(JSON.parse(terms) as ReturnType<typeof termsInput>),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const problems = error instanceof ApiError ? Object.values(error.fieldErrors).flat() : [];
  return (
    <Paper
      withBorder
      p="md"
      bg="var(--mantine-color-gray-light)"
      component="section"
      aria-live="polite"
      // Stays in sight while the questions are scrolled.
      style={{ position: "sticky", top: 70, alignSelf: "start" }}
    >
      <Stack gap="xs">
        <Text fw={600}>{t("policies.meaning")}</Text>
        {error ? (
          <Alert color="orange">{problems.join(" ") || errorMessage(error)}</Alert>
        ) : (
          data && (
            <>
              <Conditions lines={data.description} />
              <Divider />
              <Text fw={600}>{t("policies.example")}</Text>
              <Text size="sm" c="dimmed">
                {t("policies.exampleStay", {
                  arrival: formatDate(data.example.arrival),
                  departure: formatDate(data.example.departure),
                  price: formatMoney(data.example.night_price),
                  sum: formatMoney(data.example.total),
                })}
              </Text>
              <Conditions lines={data.example.conditions} />
            </>
          )
        )}
      </Stack>
    </Paper>
  );
}
