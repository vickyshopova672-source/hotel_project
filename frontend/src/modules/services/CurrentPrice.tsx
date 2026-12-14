import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";

export function CurrentPrice({ price }: { price: string | null }) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  if (price !== null) return formatMoney(price);
  return (
    <Badge color="orange" variant="light" tt="none" miw="max-content">
      {t("services.noPrice")}
    </Badge>
  );
}
