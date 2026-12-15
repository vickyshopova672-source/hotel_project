import { useTranslation } from "react-i18next";

import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useCompanyOptions } from "../organizations/options";
import { invoiceRows } from "./api";
import { InvoiceForm } from "./InvoiceForm";
import { useInvoiceColumns } from "./useInvoiceColumns";
import { useInvoiceTitle } from "./useInvoiceTitle";

export function InvoicesPage() {
  const { t } = useTranslation();
  const columns = useInvoiceColumns();
  const titleOf = useInvoiceTitle();
  const kinds = useChoices("invoice_kind");
  const states = useChoices("state");
  const companies = useCompanyOptions();
  return (
    <ResourcePage
      resource={invoiceRows}
      title={t("nav.invoices")}
      createLabel={t("invoices.create")}
      selects={[
        { name: "kind", label: t("fields.document_type"), data: kinds },
        { name: "state", label: t("fields.state"), data: states },
        { name: "company", label: t("fields.company"), data: companies },
      ]}
      columns={columns}
      nameOf={titleOf}
      // A document is changed on its own page, where its lines are.
      canEdit={() => false}
      canDelete={({ state }) => state === "draft"}
      renderForm={(_row, onClose) => <InvoiceForm invoice={null} onClose={onClose} />}
    />
  );
}
