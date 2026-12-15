import {
  ActionIcon,
  Button,
  Group,
  NumberInput,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { IconPlus, IconTrash } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { useLocalName, useVatCategoryOptions } from "../nomenclatures/options";
import { fetchServices, hotelServices, services } from "../services/api";
import { amountOf, type LineValues, newLine, OTHER_LANGUAGES } from "./lines";

interface LinesEditorProps<V extends { lines: LineValues[] }> {
  form: UseFormReturnType<V>;
  /** Whose prices to offer for the services. */
  company: string | null;
}

export function LinesEditor<V extends { lines: LineValues[] }>({ form, company }: LinesEditorProps<V>) {
  const { t, i18n } = useTranslation();
  const { formatMoney } = useLabels();
  const units = useChoices("unit");
  const vatCategories = useVatCategoryOptions();
  const languageNames = new Intl.DisplayNames([i18n.language], { type: "language" });
  const { lines } = form.values;
  const add = (line: LineValues) => form.insertListItem("lines", line as never);
  const total = lines.reduce((sum, line) => sum + Math.round(amountOf(line) * 100), 0) / 100;

  return (
    <Stack gap="sm">
      <div>
        <Text fw={600}>{t("invoices.lines")}</Text>
        <Text size="xs" c="dimmed">
          {t("invoices.priceHint")}
        </Text>
      </div>
      {lines.map((line, index) => {
        const field = (name: string) => form.getInputProps(`lines.${index}.${name}`);
        const number = index + 1;
        // Its amount comes from the invoice of the advance; here it can be only made smaller.
        const isAdvance = line.link.kind === "advance";
        return (
          <Paper key={line.key} withBorder p="sm" role="group" aria-label={t("invoices.line", { number })}>
            <Stack gap="xs">
              <Group align="flex-start" wrap="nowrap">
                <TextInput
                  label={t("fields.description")}
                  required
                  maxLength={300}
                  flex={1}
                  {...field("description")}
                />
                <ActionIcon
                  mt={26}
                  size={34}
                  variant="subtle"
                  color="red"
                  aria-label={t("invoices.removeLine", { number })}
                  onClick={() => form.removeListItem("lines", index)}
                >
                  <IconTrash size={18} />
                </ActionIcon>
              </Group>
              {OTHER_LANGUAGES.map((language) => (
                <TextInput
                  key={language}
                  label={t("invoices.descriptionIn", { language: languageNames.of(language) })}
                  maxLength={300}
                  {...field(`translations.${language}`)}
                />
              ))}
              <SimpleGrid cols={{ base: 2, sm: 4 }}>
                <NumberInput
                  label={t("fields.quantity")}
                  required
                  decimalScale={2}
                  allowNegative={false}
                  {...field("quantity")}
                />
                <Select label={t("fields.unit")} allowDeselect={false} data={units} {...field("unit")} />
                <NumberInput
                  label={t("fields.unit_price")}
                  required
                  decimalScale={4}
                  suffix=" €"
                  {...field("unit_price")}
                />
                <Select
                  label={t("fields.vat_category")}
                  required
                  allowDeselect={false}
                  disabled={isAdvance}
                  data={vatCategories}
                  {...field("vat_category")}
                />
              </SimpleGrid>
              <Text size="sm" ta="right">
                {formatMoney(String(amountOf(line)))}
              </Text>
            </Stack>
          </Paper>
        );
      })}
      <Group justify="space-between">
        <Group>
          <Button
            variant="default"
            size="xs"
            leftSection={<IconPlus size={16} />}
            onClick={() => add(newLine())}
          >
            {t("invoices.addLine")}
          </Button>
          <ServicePicker company={company} onPick={add} />
        </Group>
        <Text fw={600}>
          {t("fields.total")}: {formatMoney(String(total))}
        </Text>
      </Group>
    </Stack>
  );
}

/** Adds a line for a service, with the present price if this company sells it. */
function ServicePicker({ company, onPick }: { company: string | null; onPick: (line: LineValues) => void }) {
  const { t } = useTranslation();
  const localName = useLocalName();
  const canSeePrices = usePermissions()("services.view");
  const { data: all = [] } = useQuery({ queryKey: [services.key, "options"], queryFn: fetchServices });
  const { data: offered } = useQuery({
    queryKey: [hotelServices.key, "of-company", company],
    queryFn: () => hotelServices.list({ company: company ?? "", page: 1, page_size: 200 }),
    enabled: canSeePrices && company !== null,
  });
  const pick = (id: string | null) => {
    const service = all.find((item) => item.id === id);
    if (!service) return;
    const price = offered?.results.find((item) => item.service === id && item.is_active)?.current_price;
    onPick(
      newLine({
        description: service.name,
        translations: service.translations,
        unit: service.unit,
        unit_price: price ? Number(price) : "",
        vat_category: service.vat_category,
      }),
    );
  };
  return (
    <Select
      size="xs"
      aria-label={t("invoices.addService")}
      placeholder={t("invoices.addService")}
      searchable
      data={all.filter((item) => item.is_active).map((item) => ({ value: item.id, label: localName(item) }))}
      value={null}
      onChange={pick}
    />
  );
}
