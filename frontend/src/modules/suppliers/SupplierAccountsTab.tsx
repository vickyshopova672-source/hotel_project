import { Select, SimpleGrid, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useCurrencyOptions } from "../nomenclatures/options";
import { formatIban } from "../organizations/formatIban";
import { type SupplierBankAccount, supplierAccounts } from "./api";

export function SupplierAccountsTab({ supplierId }: { supplierId: string }) {
  const { t } = useTranslation();
  return (
    <ResourcePage
      resource={supplierAccounts}
      filter={{ supplier: supplierId }}
      title={t("suppliers.accounts")}
      createLabel={t("suppliers.createAccount")}
      columns={[
        {
          key: "bank",
          header: t("fields.bank_name"),
          sortBy: "bank_name",
          render: (account) => account.bank_name,
        },
        { key: "iban", header: t("fields.iban"), render: (account) => formatIban(account.iban) },
        { key: "bic", header: t("fields.bic"), render: (account) => account.bic || "—" },
        {
          key: "currency",
          header: t("fields.currency"),
          sortBy: "currency",
          render: (account) => account.currency,
        },
      ]}
      nameOf={(account) => formatIban(account.iban)}
      renderForm={(account, onClose) => (
        <AccountForm account={account} supplierId={supplierId} onClose={onClose} />
      )}
    />
  );
}

interface AccountFormProps {
  account: SupplierBankAccount | null;
  supplierId: string;
  onClose: () => void;
}

function AccountForm({ account, supplierId, onClose }: AccountFormProps) {
  const { t } = useTranslation();
  const currencies = useCurrencyOptions();
  const form = useForm({
    initialValues: {
      bank_name: account?.bank_name ?? "",
      iban: account ? formatIban(account.iban) : "",
      bic: account?.bic ?? "",
      currency: account?.currency ?? "EUR",
    },
    validate: {
      bank_name: isNotEmpty(t("validation.required")),
      iban: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={account ? t("crud.editTitle", { name: account.bank_name }) : t("suppliers.createAccount")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        account
          ? supplierAccounts.update(account.id, values)
          : supplierAccounts.create({ ...values, supplier: supplierId })
      }
    >
      <TextInput label={t("fields.bank_name")} required data-autofocus {...form.getInputProps("bank_name")} />
      <TextInput label={t("fields.iban")} required {...form.getInputProps("iban")} />
      <SimpleGrid cols={2}>
        <TextInput label={t("fields.bic")} {...form.getInputProps("bic")} />
        <Select
          label={t("fields.currency")}
          required
          searchable
          allowDeselect={false}
          data={currencies}
          {...form.getInputProps("currency")}
        />
      </SimpleGrid>
    </FormModal>
  );
}
