import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";
import type { InvoiceKind } from "./api";

/** "Фактура № 0000000012", "Кредитно известие (чернова)". */
export function useInvoiceTitle() {
  const { t } = useTranslation();
  const { label } = useLabels();
  return ({ kind = "invoice", full_number }: { kind?: InvoiceKind; full_number: string }) => {
    const name = label("choices", `invoice_kind.${kind}`);
    return full_number
      ? t("invoices.numbered", { kind: name, number: full_number })
      : t("invoices.draftOf", { kind: name });
  };
}
