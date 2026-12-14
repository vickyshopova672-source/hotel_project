import { useTranslation } from "react-i18next";

import type { Messages } from "./locales/bg";

/** Data for <Select> from the translated values of a backend choice field. */
export function useChoices(field: keyof Messages["choices"]) {
  const { t } = useTranslation();
  const labels = t(`choices.${field}` as never, { returnObjects: true }) as Record<string, string>;
  return Object.entries(labels).map(([value, label]) => ({ value, label }));
}
