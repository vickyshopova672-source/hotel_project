import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordPage } from "../../crud/RecordPage";
import { companies } from "../organizations/api";
import { BankAccountsTab } from "./BankAccountsTab";
import { InvoiceBooksTab } from "./InvoiceBooksTab";

export function CompanyPage() {
  const { t } = useTranslation();
  return (
    <RecordPage
      resource={companies}
      listPath="/companies"
      listLabel={t("nav.companies")}
      title={(company) => company.name}
      badge={(company) => <ActiveBadge active={company.is_active} />}
      summary={(company) => [
        { label: t("fields.eik"), value: company.eik },
        { label: t("fields.vat_number"), value: company.vat_number },
        { label: t("fields.manager_name"), value: company.manager_name },
        {
          label: t("fields.address"),
          value: [company.postal_code, company.city, company.address].filter(Boolean).join(", "),
        },
      ]}
      tabs={[
        {
          key: "accounts",
          label: t("companies.bankAccounts"),
          render: (company) => <BankAccountsTab companyId={company.id} />,
        },
        {
          key: "books",
          label: t("companies.invoiceBooks"),
          render: (company) => <InvoiceBooksTab companyId={company.id} />,
        },
      ]}
    />
  );
}
