import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordPage } from "../../crud/RecordPage";
import { suppliers } from "./api";
import { useSupplierCategoryOptions } from "./options";
import { SupplierAccountsTab } from "./SupplierAccountsTab";
import { SupplierContactsTab } from "./SupplierContactsTab";

export function SupplierPage() {
  const { t } = useTranslation();
  const categories = useSupplierCategoryOptions();
  return (
    <RecordPage
      resource={suppliers}
      listPath="/suppliers"
      listLabel={t("nav.suppliers")}
      title={(supplier) => supplier.name}
      badge={(supplier) => <ActiveBadge active={supplier.is_active} />}
      summary={(supplier) => [
        {
          label: t("fields.category"),
          value: categories.find(({ value }) => value === supplier.category)?.label,
        },
        { label: t("fields.eik"), value: supplier.eik },
        { label: t("fields.vat_number"), value: supplier.vat_number },
        {
          label: t("fields.payment_term_days"),
          value: supplier.payment_term_days?.toString(),
        },
        { label: t("fields.phone"), value: supplier.phone },
        { label: t("fields.email"), value: supplier.email },
        {
          label: t("fields.address"),
          value: [supplier.postal_code, supplier.city, supplier.address].filter(Boolean).join(", "),
        },
        { label: t("fields.notes"), value: supplier.notes },
      ]}
      tabs={[
        {
          key: "contacts",
          label: t("suppliers.contacts"),
          render: (supplier) => <SupplierContactsTab supplierId={supplier.id} />,
        },
        {
          key: "accounts",
          label: t("suppliers.accounts"),
          render: (supplier) => <SupplierAccountsTab supplierId={supplier.id} />,
        },
      ]}
    />
  );
}
