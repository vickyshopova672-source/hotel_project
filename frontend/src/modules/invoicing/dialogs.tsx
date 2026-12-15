import { Alert, Select, Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { FormModal } from "../../crud/FormModal";
import { useLabels } from "../../i18n/useLabels";
import { addDays, toIso } from "../pricing/dates";
import {
  cancelInvoice,
  fetchBooks,
  type Invoice,
  invoices,
  issueInvoice,
  makeNote,
  type NoteKind,
} from "./api";

interface DialogProps {
  invoice: Invoice;
  onClose: () => void;
}

/** VAT Act, art. 113 (4): days after the tax event. Ten from 1 July 2028. */
const DAYS_TO_ISSUE = 5;

export function IssueForm({ invoice, onClose }: DialogProps) {
  const { t } = useTranslation();
  const { label } = useLabels();
  const needsBook = invoice.kind !== "proforma";
  const { data: books } = useQuery({
    queryKey: [invoices.key, "books", invoice.id],
    queryFn: () => fetchBooks(invoice.id),
    enabled: needsBook,
  });
  const form = useForm({
    initialValues: { book: null as string | null, issued_on: toIso(new Date()) },
  });
  const book = form.values.book ?? books?.[0]?.id ?? null;
  const isLate =
    needsBook &&
    form.values.issued_on > toIso(addDays(new Date(`${invoice.tax_event_on}T00:00`), DAYS_TO_ISSUE));
  return (
    <FormModal
      title={t("invoices.issueTitle", { kind: label("choices", `invoice_kind.${invoice.kind}`) })}
      form={form}
      submitLabel={t("invoices.issue")}
      successMessage={t("invoices.issued")}
      onClose={onClose}
      onSubmit={({ issued_on }) => issueInvoice(invoice.id, { book: needsBook ? book : null, issued_on })}
    >
      <Text>{t("invoices.issueWarning")}</Text>
      {isLate && <Alert color="yellow">{t("invoices.lateWarning")}</Alert>}
      {needsBook && books?.length === 0 && <Alert color="red">{t("invoices.noBooks")}</Alert>}
      {needsBook && (
        <Select
          label={t("fields.book")}
          required
          allowDeselect={false}
          data={(books ?? []).map(({ id, name, next_number }) => ({
            value: id,
            label: t("invoices.bookNumber", { name, number: String(next_number).padStart(10, "0") }),
          }))}
          {...form.getInputProps("book")}
          value={book}
        />
      )}
      <TextInput
        type="date"
        label={t("fields.issued_on")}
        required
        max={toIso(new Date())}
        {...form.getInputProps("issued_on")}
      />
    </FormModal>
  );
}

export function NoteForm({ invoice, kind, onClose }: DialogProps & { kind: NoteKind }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const isCredit = kind === "credit_note";
  const form = useForm({
    initialValues: { reason: "" },
    validate: { reason: (value) => (value.trim() ? null : t("validation.required")) },
  });
  return (
    <FormModal
      title={isCredit ? t("invoices.creditNote") : t("invoices.debitNote")}
      form={form}
      submitLabel={t("invoices.makeDraft")}
      successMessage={t("invoices.noteMade")}
      onClose={onClose}
      onSubmit={async ({ reason }) => {
        const note = await makeNote(invoice.id, kind, reason.trim());
        void navigate(`/invoices/${note.id}`);
      }}
    >
      <Text>{isCredit ? t("invoices.creditHint") : t("invoices.debitHint")}</Text>
      <TextInput
        label={t("invoices.noteReason")}
        description={t("invoices.noteReasonHint")}
        required
        maxLength={200}
        data-autofocus
        {...form.getInputProps("reason")}
      />
    </FormModal>
  );
}

export function CancelInvoiceForm({ invoice, onClose }: DialogProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { reason: "" },
    validate: { reason: (value) => (value.trim() ? null : t("validation.required")) },
  });
  return (
    <FormModal
      title={t("invoices.cancelTitle")}
      form={form}
      submitLabel={t("invoices.cancel")}
      successMessage={t("invoices.cancelled")}
      onClose={onClose}
      onSubmit={({ reason }) => cancelInvoice(invoice.id, reason.trim())}
    >
      <Text>{t("invoices.cancelWarning")}</Text>
      <TextInput
        label={t("fields.reason")}
        required
        maxLength={200}
        data-autofocus
        {...form.getInputProps("reason")}
      />
    </FormModal>
  );
}
