import { Button, Group, Menu, Stack, Table, Text } from "@mantine/core";
import { IconCheck, IconFileInvoice, IconPencil, IconPrinter, IconTrash, IconX } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { usePermissions } from "../../auth/permissions";
import { ConfirmModal } from "../../crud/ConfirmModal";
import { RecordLink } from "../../crud/RecordLink";
import { RecordPage } from "../../crud/RecordPage";
import { useAction } from "../../crud/useAction";
import { LANGUAGES } from "../../i18n";
import { useLabels } from "../../i18n/useLabels";
import { type Invoice, invoices, makeInvoice, pdfUrl } from "./api";
import { CancelInvoiceForm, IssueForm, NoteForm } from "./dialogs";
import { InvoiceForm } from "./InvoiceForm";
import { StateBadge } from "./StateBadge";
import { useInvoiceTitle } from "./useInvoiceTitle";

export function InvoicePage() {
  const { t } = useTranslation();
  const { formatDate, formatDateTime, formatMoney } = useLabels();
  const can = usePermissions();
  const titleOf = useInvoiceTitle();
  const reservation = ({ reservation: id, reservation_number: number }: Invoice) => {
    if (!id) return null;
    const text = t("reservations.numbered", { number });
    return can("reservations.view") ? <RecordLink to={`/reservations/${id}`}>{text}</RecordLink> : text;
  };
  return (
    <RecordPage
      resource={invoices}
      listPath="/invoices"
      listLabel={t("nav.invoices")}
      title={titleOf}
      badge={(invoice) => <StateBadge state={invoice.state} />}
      actions={(invoice) => !invoice.is_deleted && <Actions invoice={invoice} />}
      summary={(invoice) => [
        { label: t("fields.company"), value: invoice.company_name },
        { label: t("fields.recipient"), value: invoice.recipient_name || t("clients.anonymized") },
        { label: t("fields.reservation"), value: reservation(invoice) },
        { label: t("fields.is_advance"), value: invoice.is_advance ? t("common.yes") : t("common.no") },
        { label: t("fields.issued_on"), value: formatDate(invoice.issued_on) },
        { label: t("fields.tax_event_on"), value: formatDate(invoice.tax_event_on) },
        { label: t("fields.due_on"), value: formatDate(invoice.due_on) },
        { label: t("fields.payment_method"), value: invoice.payment_method_name },
        ...(invoice.corrects
          ? [
              {
                label: t("invoices.toInvoice"),
                value: (
                  <RecordLink to={`/invoices/${invoice.corrects.id}`}>
                    {invoice.corrects.full_number}
                  </RecordLink>
                ),
              },
              { label: t("fields.correction_reason"), value: invoice.correction_reason },
            ]
          : []),
        ...(invoice.remarks ? [{ label: t("fields.remarks"), value: invoice.remarks }] : []),
        ...(invoice.issued_by ? [{ label: t("fields.issued_by"), value: invoice.issued_by }] : []),
        ...(invoice.cancelled_at
          ? [
              { label: t("fields.cancelled_at"), value: formatDateTime(invoice.cancelled_at) },
              { label: t("fields.cancellation_reason"), value: invoice.cancellation_reason },
            ]
          : []),
        ...(invoice.notes.some(({ state }) => state === "issued")
          ? [{ label: t("invoices.corrected"), value: formatMoney(invoice.corrected_total) }]
          : []),
      ]}
      tabs={[
        { key: "lines", label: t("invoices.lines"), render: (invoice) => <Lines invoice={invoice} /> },
        { key: "notes", label: t("invoices.notes"), render: (invoice) => <Notes invoice={invoice} /> },
      ]}
    />
  );
}

function Lines({ invoice }: { invoice: Invoice }) {
  const { t, i18n } = useTranslation();
  const { label, formatMoney } = useLabels();
  const lines = invoice.lines ?? [];
  if (lines.length === 0) return <Text c="dimmed">{t("invoices.noLines")}</Text>;
  const totals = invoice.vat_totals.flatMap(({ rate, net, vat }) => [
    { text: t("invoices.netAt", { rate: Number(rate) }), amount: net },
    ...(Number(rate) ? [{ text: t("invoices.vatAt", { rate: Number(rate) }), amount: vat }] : []),
  ]);
  return (
    <Table.ScrollContainer minWidth={640}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t("fields.description")}</Table.Th>
            <Table.Th ta="right">{t("fields.quantity")}</Table.Th>
            <Table.Th>{t("fields.unit")}</Table.Th>
            <Table.Th ta="right">{t("fields.unit_price")}</Table.Th>
            <Table.Th ta="right">{t("fields.vat")}</Table.Th>
            <Table.Th ta="right">{t("fields.net")}</Table.Th>
            <Table.Th ta="right">{t("fields.total")}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {lines.map((line, index) => (
            <Table.Tr key={index}>
              <Table.Td>
                {line.translations?.[i18n.language] || line.description}
                {line.vat_ground && (
                  <Text size="xs" c="dimmed">
                    {line.vat_ground}
                  </Text>
                )}
              </Table.Td>
              <Table.Td ta="right">{Number(line.quantity)}</Table.Td>
              <Table.Td>{label("choices", `unit.${line.unit}`)}</Table.Td>
              <Table.Td ta="right">{formatMoney(line.unit_price)}</Table.Td>
              <Table.Td ta="right">{Number(line.vat_rate)}%</Table.Td>
              <Table.Td ta="right">{formatMoney(line.net)}</Table.Td>
              <Table.Td ta="right">{formatMoney(line.gross)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
        <Table.Tfoot>
          {totals.map(({ text, amount }) => (
            <Table.Tr key={text}>
              <Table.Td colSpan={6} ta="right">
                {text}
              </Table.Td>
              <Table.Td ta="right">{formatMoney(amount)}</Table.Td>
            </Table.Tr>
          ))}
          <Table.Tr>
            <Table.Th colSpan={6} ta="right">
              {t("invoices.toPay")}
            </Table.Th>
            <Table.Th ta="right">{formatMoney(invoice.total)}</Table.Th>
          </Table.Tr>
        </Table.Tfoot>
      </Table>
    </Table.ScrollContainer>
  );
}

function Notes({ invoice }: { invoice: Invoice }) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const titleOf = useInvoiceTitle();
  if (invoice.notes.length === 0) return <Text c="dimmed">{t("invoices.noNotes")}</Text>;
  return (
    <Stack gap="xs">
      {invoice.notes.map((note) => (
        <Group key={note.id}>
          <RecordLink to={`/invoices/${note.id}`}>{titleOf(note)}</RecordLink>
          <Text size="sm">{formatMoney(note.total)}</Text>
          <StateBadge state={note.state} />
        </Group>
      ))}
    </Stack>
  );
}

type Dialog = "edit" | "issue" | "credit_note" | "debit_note" | "cancel" | "delete";

function Actions({ invoice }: { invoice: Invoice }) {
  const { t, i18n } = useTranslation();
  const can = usePermissions();
  const navigate = useNavigate();
  const titleOf = useInvoiceTitle();
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const close = () => setDialog(null);
  const isDraft = invoice.state === "draft";
  const isIssued = invoice.state === "issued";
  const canManage = can("invoices.manage");
  const languageNames = new Intl.DisplayNames([i18n.language], { type: "language" });

  const remove = useAction(() => invoices.remove(invoice.id), {
    successMessage: t("invoices.deleted"),
    onSuccess: () => void navigate("/invoices"),
  });
  const convert = useAction(
    async () => {
      const made = await makeInvoice(invoice.id);
      void navigate(`/invoices/${made.id}`);
    },
    { successMessage: t("invoices.invoiceMade") },
  );

  return (
    <>
      {isDraft && can("invoices.issue") && (
        <Button leftSection={<IconCheck size={18} />} onClick={() => setDialog("issue")}>
          {t("invoices.issue")}
        </Button>
      )}
      {isIssued && invoice.kind === "proforma" && canManage && (
        <Button
          leftSection={<IconFileInvoice size={18} />}
          loading={convert.isPending}
          onClick={() => convert.mutate(undefined)}
        >
          {t("invoices.makeInvoice")}
        </Button>
      )}
      <Menu>
        <Menu.Target>
          <Button variant="default" leftSection={<IconPrinter size={18} />}>
            {t("invoices.print")}
          </Button>
        </Menu.Target>
        <Menu.Dropdown>
          {LANGUAGES.map((language) => (
            <Menu.Item
              key={language}
              component="a"
              href={pdfUrl(invoice.id, language)}
              target="_blank"
              rel="noopener"
            >
              {t("invoices.printIn", { language: languageNames.of(language) })}
            </Menu.Item>
          ))}
        </Menu.Dropdown>
      </Menu>
      {isDraft && canManage && (
        <>
          <Button variant="default" leftSection={<IconPencil size={18} />} onClick={() => setDialog("edit")}>
            {t("crud.edit")}
          </Button>
          <Button
            color="red"
            variant="light"
            leftSection={<IconTrash size={18} />}
            onClick={() => setDialog("delete")}
          >
            {t("crud.delete")}
          </Button>
        </>
      )}
      {isIssued && invoice.kind === "invoice" && canManage && (
        <>
          <Button variant="default" onClick={() => setDialog("credit_note")}>
            {t("invoices.creditNote")}
          </Button>
          <Button variant="default" onClick={() => setDialog("debit_note")}>
            {t("invoices.debitNote")}
          </Button>
        </>
      )}
      {isIssued && can("invoices.cancel") && (
        <Button
          color="red"
          variant="light"
          leftSection={<IconX size={18} />}
          onClick={() => setDialog("cancel")}
        >
          {t("invoices.cancel")}
        </Button>
      )}

      {dialog === "edit" && <InvoiceForm invoice={invoice} onClose={close} />}
      {dialog === "issue" && <IssueForm invoice={invoice} onClose={close} />}
      {(dialog === "credit_note" || dialog === "debit_note") && (
        <NoteForm invoice={invoice} kind={dialog} onClose={close} />
      )}
      {dialog === "cancel" && <CancelInvoiceForm invoice={invoice} onClose={close} />}
      {dialog === "delete" && (
        <ConfirmModal
          title={titleOf(invoice)}
          message={t("invoices.deleteMessage")}
          confirmLabel={t("crud.delete")}
          loading={remove.isPending}
          onConfirm={() => remove.mutate(undefined)}
          onClose={close}
        />
      )}
    </>
  );
}
