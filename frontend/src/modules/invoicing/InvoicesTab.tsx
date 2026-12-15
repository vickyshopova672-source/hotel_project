import { Button, NumberInput, Radio, Select, Stack, Text } from "@mantine/core";
import { useForm } from "@mantine/form";
import { IconFileInvoice } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { useCompanyOptions } from "../organizations/options";
import type { Reservation } from "../reservations/api";
import { draftFromReservation, fetchInvoicedTotal, invoiceRows } from "./api";
import { useInvoiceColumns } from "./useInvoiceColumns";
import { useInvoiceTitle } from "./useInvoiceTitle";

/** The documents for a reservation and how much of it is invoiced. */
export function InvoicesTab({ reservation }: { reservation: Reservation }) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const columns = useInvoiceColumns();
  const titleOf = useInvoiceTitle();
  const [creating, setCreating] = useState(false);
  const { data: invoiced } = useQuery({
    queryKey: [invoiceRows.key, "invoiced", reservation.id],
    queryFn: () => fetchInvoicedTotal(reservation.id),
  });
  return (
    <Stack>
      {invoiced !== undefined && (
        <Text size="sm">
          {t("invoices.invoiced", {
            invoiced: formatMoney(String(invoiced)),
            total: formatMoney(reservation.total),
          })}
        </Text>
      )}
      <ResourcePage
        resource={invoiceRows}
        filter={{ reservation: reservation.id }}
        title={t("nav.invoices")}
        headerActions={
          <Button leftSection={<IconFileInvoice size={18} />} onClick={() => setCreating(true)}>
            {t("invoices.fromReservation")}
          </Button>
        }
        columns={columns}
        nameOf={titleOf}
        canEdit={() => false}
        canDelete={({ state }) => state === "draft"}
        renderForm={() => null}
      />
      {creating && <FromReservationForm reservation={reservation} onClose={() => setCreating(false)} />}
    </Stack>
  );
}

function FromReservationForm({ reservation, onClose }: { reservation: Reservation; onClose: () => void }) {
  const { t } = useTranslation();
  const { label } = useLabels();
  const navigate = useNavigate();
  const companies = useCompanyOptions();
  const advance = Number(reservation.deposit_amount ?? 0) || Number(reservation.paid);
  const form = useForm({
    initialValues: {
      kind: "invoice" as "invoice" | "proforma",
      what: "stays" as "stays" | "advance",
      advance_amount: (advance > 0 ? advance : "") as number | string,
      company: null as string | null,
    },
    validate: {
      advance_amount: (value, { what }) =>
        what === "advance" && !Number(value) ? t("validation.required") : null,
    },
  });
  return (
    <FormModal
      title={t("invoices.fromReservation")}
      form={form}
      submitLabel={t("invoices.makeDraft")}
      successMessage={t("invoices.draftMade")}
      onClose={onClose}
      onSubmit={async ({ kind, what, advance_amount, company }) => {
        const draft = await draftFromReservation({
          reservation: reservation.id,
          kind,
          ...(company && { company }),
          ...(what === "advance" && { advance_amount: String(advance_amount) }),
        });
        void navigate(`/invoices/${draft.id}`);
      }}
    >
      <Radio.Group label={t("fields.document_type")} {...form.getInputProps("kind")}>
        <Stack gap="xs" mt="xs">
          <Radio value="invoice" label={label("choices", "invoice_kind.invoice")} />
          <Radio value="proforma" label={label("choices", "invoice_kind.proforma")} />
        </Stack>
      </Radio.Group>
      <Radio.Group label={t("invoices.what")} {...form.getInputProps("what")}>
        <Stack gap="xs" mt="xs">
          <Radio value="stays" label={t("invoices.forStays")} />
          <Radio value="advance" label={t("invoices.forAdvance")} />
        </Stack>
      </Radio.Group>
      {form.values.what === "advance" && (
        <NumberInput
          label={t("invoices.advanceAmount")}
          required
          min={0.01}
          decimalScale={2}
          allowNegative={false}
          suffix=" €"
          {...form.getInputProps("advance_amount")}
        />
      )}
      <Select
        label={t("fields.company")}
        placeholder={t("invoices.defaultCompany")}
        clearable
        searchable
        data={companies}
        {...form.getInputProps("company")}
      />
    </FormModal>
  );
}
