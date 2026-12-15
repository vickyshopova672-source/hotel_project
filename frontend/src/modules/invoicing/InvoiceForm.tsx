import { Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { FormModal } from "../../crud/FormModal";
import { useChoices } from "../../i18n/useChoices";
import { usePaymentMethodOptions } from "../nomenclatures/options";
import { useCompanyOptions } from "../organizations/options";
import { toIso } from "../pricing/dates";
import { ClientSelect } from "../reservations/ClientSelect";
import { type Invoice, type InvoiceKind, invoices } from "./api";
import { LinesEditor } from "./LinesEditor";
import { type LineValues, toInput, toValues } from "./lines";
import { useInvoiceTitle } from "./useInvoiceTitle";

interface InvoiceFormProps {
  /** Null for a new one, without a reservation. */
  invoice: Invoice | null;
  onClose: () => void;
}

/** A draft: who, when and all lines. */
export function InvoiceForm({ invoice, onClose }: InvoiceFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const titleOf = useInvoiceTitle();
  const companies = useCompanyOptions();
  const paymentMethods = usePaymentMethodOptions();
  const kinds = useChoices("invoice_kind").filter(({ value }) => ["invoice", "proforma"].includes(value));
  // A note is between the same two sides as its invoice.
  const isNote = Boolean(invoice?.corrects);
  const required = t("validation.required");
  const form = useForm({
    initialValues: {
      kind: (invoice?.kind ?? "invoice") as string,
      company: invoice?.company ?? (companies.length === 1 ? (companies[0]?.value ?? null) : null),
      client: invoice?.client ?? (null as string | null),
      tax_event_on: invoice?.tax_event_on ?? toIso(new Date()),
      payment_method: invoice?.payment_method ?? (null as string | null),
      due_on: invoice?.due_on ?? "",
      correction_reason: invoice?.correction_reason ?? "",
      remarks: invoice?.remarks ?? "",
      lines: (invoice?.lines ?? []).map(toValues) as LineValues[],
    },
    validate: {
      company: isNotEmpty(required),
      client: isNotEmpty(required),
      tax_event_on: isNotEmpty(required),
      correction_reason: (value) => (isNote && !value.trim() ? required : null),
      lines: {
        description: (value) => (value.trim() ? null : required),
        quantity: (value) => (Number(value) > 0 ? null : required),
        unit_price: (value) => (value === "" ? required : null),
        vat_category: isNotEmpty(required),
      },
    },
  });

  const save = async ({ kind, company, client, correction_reason, ...values }: typeof form.values) => {
    const input = {
      ...values,
      due_on: values.due_on || null,
      lines: values.lines.map(toInput),
      ...(isNote ? { correction_reason } : { company: company ?? "", client: client ?? "" }),
    };
    if (invoice) return invoices.update(invoice.id, input);
    const created = await invoices.create({
      ...input,
      company: company ?? "",
      client: client ?? "",
      kind: kind as InvoiceKind,
    });
    void navigate(`/invoices/${created.id}`);
    return created;
  };

  return (
    <FormModal
      title={invoice ? t("crud.editTitle", { name: titleOf(invoice) }) : t("invoices.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={save}
    >
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {!invoice && (
          <Select
            label={t("fields.document_type")}
            required
            allowDeselect={false}
            data={kinds}
            {...form.getInputProps("kind")}
          />
        )}
        {!isNote && (
          <>
            <Select
              label={t("fields.company")}
              required
              searchable
              data={companies}
              {...form.getInputProps("company")}
            />
            <ClientSelect
              label={t("fields.recipient")}
              required
              current={invoice && { id: invoice.client, name: invoice.recipient_name }}
              {...form.getInputProps("client")}
            />
          </>
        )}
        <TextInput
          type="date"
          label={t("fields.tax_event_on")}
          required
          {...form.getInputProps("tax_event_on")}
        />
        <TextInput type="date" label={t("fields.due_on")} {...form.getInputProps("due_on")} />
        <Select
          label={t("fields.payment_method")}
          clearable
          data={paymentMethods}
          {...form.getInputProps("payment_method")}
        />
      </SimpleGrid>
      {isNote && (
        <TextInput
          label={t("fields.correction_reason")}
          required
          maxLength={200}
          {...form.getInputProps("correction_reason")}
        />
      )}
      <LinesEditor form={form} company={form.values.company} />
      {typeof form.errors.lines === "string" && (
        <Text size="sm" c="red">
          {form.errors.lines}
        </Text>
      )}
      <TextInput label={t("fields.remarks")} maxLength={500} {...form.getInputProps("remarks")} />
    </FormModal>
  );
}
