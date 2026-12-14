import { useTranslation } from "react-i18next";

import type { Client } from "./api";

/** An anonymized client has no name any more. */
export function useClientName() {
  const { t } = useTranslation();
  return (client: Client) => client.display_name || t("clients.anonymized");
}
