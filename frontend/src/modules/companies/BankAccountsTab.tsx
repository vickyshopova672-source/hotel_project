import { Badge, Select, SimpleGrid, Switch, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useCurrencyOptions } from "../nomenclatures/options";
import { type BankAccount, bankAccounts } from "../organizations/api";

/** "BG80BNBG96611020345678" -> "BG80 BNBG 9661 1020 3456 78" */
const formatIban = (iban: string) => iban.replace(/(.{4})(?=.)/g, "$1 ");

export function BankAccountsTab({ companyId }: { companyId: string }) {
  const { t } = useTranslation();
  const columns: Column<BankAccount>[] = [
    { key: "bank", header: t("fields.bank_name"), sortBy: "bank_name", render: (a) => a.bank_name },
    { key: "iban", header: t("fields.iban"), sortBy: "iban", render: (a) => formatIban(a.iban) },
    { key: "bic", header: t("fields.bic"), render: (a) => a.bic || "—" },
    { key: "currency", header: t("fields.currency"), sortBy: "currency", render: (a) => a.currency },
    {
      key: "default",
      header: "",
      render: (a) =>
        a.is_default && (
          <Badge variant="light" tt="none" miw="max-content">
            {t("companies.defaultAccount")}
          </Badge>
        ),
    },
  ];
  return (
    <ResourcePage
      resource={bankAccounts}
      filter={{ company: companyId }}
      title={t("companies.bankAccounts")}
      createLabel={t("companies.createAccount")}
      columns={columns}
      nameOf={(account) => formatIban(account.iban)}
      renderForm={(account, onClose) => (
        <BankAccountForm account={account} companyId={companyId} onClose={onClose} />
      )}
    />
  );
}

interface BankAccountFormProps {
  account: BankAccount | null;
  companyId: string;
  onClose: () => void;
}

function BankAccountForm({ account, companyId, onClose }: BankAccountFormProps) {
  const { t } = useTranslation();
  const currencies = useCurrencyOptions();
  const form = useForm({
    initialValues: {
      bank_name: account?.bank_name ?? "",
      iban: account ? formatIban(account.iban) : "",
      bic: account?.bic ?? "",
      currency: account?.currency ?? "EUR",
      is_default: account?.is_default ?? false,
    },
    validate: {
      bank_name: isNotEmpty(t("validation.required")),
      iban: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={account ? t("crud.editTitle", { name: account.bank_name }) : t("companies.createAccount")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        account
          ? bankAccounts.update(account.id, values)
          : bankAccounts.create({ ...values, company: companyId })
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
      <Switch
        label={t("companies.defaultAccount")}
        description={t("companies.defaultAccountHint")}
        {...form.getInputProps("is_default", { type: "checkbox" })}
      />
    </FormModal>
  );
}
