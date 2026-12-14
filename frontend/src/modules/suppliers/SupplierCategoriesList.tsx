import { useTranslation } from "react-i18next";

import { NomenclatureForm } from "../nomenclatures/NomenclatureForm";
import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { supplierCategories } from "./api";

export function SupplierCategoriesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={supplierCategories}
      title={t("nomenclatures.supplierCategories")}
      renderForm={(category, onClose) => (
        <NomenclatureForm
          resource={supplierCategories}
          record={category}
          extra={{}}
          toInput={(values) => values}
          onClose={onClose}
        />
      )}
    />
  );
}
