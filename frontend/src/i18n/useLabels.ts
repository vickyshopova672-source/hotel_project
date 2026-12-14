import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import type { Messages } from "./locales/bg";

type LabelGroup = keyof Pick<
  Messages,
  "fields" | "eventTypes" | "auditData" | "permissionModules" | "permissionActions"
>;

/** Labels for names that come from the backend (fields, permission codes, event types).
 *  A name without a translation is shown as it is. */
export function useLabels() {
  const { t, i18n } = useTranslation();

  const label = useCallback(
    (group: LabelGroup, name: string): string => {
      const key = `${group}.${name}`;
      return i18n.exists(key) ? String(t(key as never)) : name;
    },
    [t, i18n],
  );

  const permissionLabel = useCallback(
    (code: string): string => {
      const [module = "", action = ""] = code.split(".");
      const actionKey = `permissionActions.${action}`;
      if (!i18n.exists(`permissionModules.${module}`) || !i18n.exists(actionKey)) return code;
      return `${label("permissionModules", module)}: ${String(t(actionKey as never))}`;
    },
    [t, i18n, label],
  );

  const formatDateTime = useCallback(
    (value: string | null): string =>
      value
        ? new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" }).format(
            new Date(value),
          )
        : "—",
    [i18n.language],
  );

  /** A raw value from the change history or the audit log. */
  const formatValue = useCallback(
    (value: unknown): string => {
      if (value === null || value === undefined || value === "") return "—";
      if (typeof value === "boolean") return value ? t("common.yes") : t("common.no");
      if (Array.isArray(value)) return value.map((v) => permissionLabel(String(v))).join(", ") || "—";
      if (typeof value === "object") return JSON.stringify(value);
      return String(value);
    },
    [t, permissionLabel],
  );

  return { label, permissionLabel, formatDateTime, formatValue };
}
