import { NumberInput, Select, SimpleGrid, Switch, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { type InvoiceBook, invoiceBooks } from "../organizations/api";
import { useHotelOptions } from "../organizations/options";

const formatNumber = (number: number) => String(number).padStart(10, "0");

/** The API always returns it; it is optional only when creating. */
const nextOf = (book: InvoiceBook) => book.next_number ?? book.start_number;

export function InvoiceBooksTab({ companyId }: { companyId: string }) {
  const { t } = useTranslation();
  const columns: Column<InvoiceBook>[] = [
    { key: "name", header: t("fields.name"), sortBy: "name", render: (book) => book.name },
    {
      key: "range",
      header: t("companies.range"),
      sortBy: "start_number",
      render: (book) => `${formatNumber(book.start_number)} – ${formatNumber(book.end_number)}`,
    },
    {
      key: "next",
      header: t("fields.next_number"),
      render: (book) => (nextOf(book) > book.end_number ? t("companies.usedUp") : formatNumber(nextOf(book))),
    },
    {
      key: "left",
      header: t("companies.remaining"),
      render: (book) => book.end_number - nextOf(book) + 1,
    },
    {
      key: "hotel",
      header: t("fields.property"),
      render: (book) => book.property_name ?? t("companies.allHotels"),
    },
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (book) => <ActiveBadge active={book.is_active} />,
    },
  ];
  return (
    <ResourcePage
      resource={invoiceBooks}
      filter={{ company: companyId }}
      title={t("companies.invoiceBooks")}
      createLabel={t("companies.createBook")}
      columns={columns}
      nameOf={(book) => book.name}
      renderForm={(book, onClose) => <InvoiceBookForm book={book} companyId={companyId} onClose={onClose} />}
    />
  );
}

interface InvoiceBookFormProps {
  book: InvoiceBook | null;
  companyId: string;
  onClose: () => void;
}

/** An empty NumberInput has the value "". */
type NumberValue = number | string;

function InvoiceBookForm({ book, companyId, onClose }: InvoiceBookFormProps) {
  const { t } = useTranslation();
  const hotelOptions = useHotelOptions();
  const locked = Boolean(book?.last_issued_on);
  const form = useForm({
    initialValues: {
      name: book?.name ?? "",
      property: book?.property ?? null,
      start_number: (book?.start_number ?? "") as NumberValue,
      end_number: (book?.end_number ?? "") as NumberValue,
      next_number: (book?.next_number ?? "") as NumberValue,
      is_active: book?.is_active ?? true,
    },
    validate: {
      name: isNotEmpty(t("validation.required")),
      start_number: isNotEmpty(t("validation.required")),
      end_number: isNotEmpty(t("validation.required")),
      next_number: (value) => (book && value === "" ? t("validation.required") : null),
    },
  });
  const numberProps = { allowDecimal: false, allowNegative: false, hideControls: true, maxLength: 10 };

  return (
    <FormModal
      title={book ? t("crud.editTitle", { name: book.name }) : t("companies.createBook")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = {
          ...values,
          start_number: Number(values.start_number),
          end_number: Number(values.end_number),
          next_number: values.next_number === "" ? undefined : Number(values.next_number),
        };
        return book
          ? invoiceBooks.update(book.id, input)
          : invoiceBooks.create({ ...input, company: companyId });
      }}
    >
      <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <NumberInput
          label={t("fields.start_number")}
          required
          disabled={locked}
          {...numberProps}
          {...form.getInputProps("start_number")}
        />
        <NumberInput
          label={t("fields.end_number")}
          required
          {...numberProps}
          {...form.getInputProps("end_number")}
        />
        <NumberInput
          label={t("fields.next_number")}
          placeholder={t("companies.nextPlaceholder")}
          disabled={locked}
          {...numberProps}
          {...form.getInputProps("next_number")}
        />
      </SimpleGrid>
      {locked && (
        <Text size="sm" c="dimmed">
          {t("invoices.bookLocked")}
        </Text>
      )}
      <Select
        label={t("fields.property")}
        description={t("companies.bookHotelHint")}
        placeholder={t("companies.allHotels")}
        clearable
        searchable
        data={hotelOptions}
        {...form.getInputProps("property")}
      />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
