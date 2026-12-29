import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import type { Messages } from "./locales/bg";

type LabelGroup = keyof Pick<
  Messages,
  "choices" | "fields" | "models" | "eventTypes" | "auditData" | "permissionModules" | "permissionActions"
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

  const formatDate = useCallback(
    (value: string | null | undefined): string =>
      value
        ? new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" }).format(new Date(`${value}T00:00`))
        : "—",
    [i18n.language],
  );

  /** Prices are kept in euro. */
  const formatMoney = useCallback(
    (value: string): string =>
      new Intl.NumberFormat(i18n.language, { style: "currency", currency: "EUR" }).format(Number(value)),
    [i18n.language],
  );

  /** A raw value from the change history or the audit log; `field` translates choices. */
  const formatValue = useCallback(
    (value: unknown, field?: string): string => {
      if (value === null || value === undefined || value === "") return "—";
      if (typeof value === "boolean") return value ? t("common.yes") : t("common.no");
      if (field === "steps" && Array.isArray(value)) {
        const steps = value as { days: number; kind: string; value: number }[];
        const text = ({ days, kind, value: count }: (typeof steps)[number]) =>
          `${days} ${t("policies.days")}: ${label("choices", `share_kind.${kind}`)} ${count || ""}`.trim();
        return steps.map(text).join("; ") || "—";
      }
      if (Array.isArray(value)) return value.map((v) => permissionLabel(String(v))).join(", ") || "—";
      if (typeof value === "object") {
        const entries = Object.entries(value).map(([key, item]) => `${key}: ${String(item)}`);
        return entries.join(", ") || "—";
      }
      if (field && i18n.exists(`choices.${field}.${String(value)}`)) {
        return label("choices", `${field}.${String(value)}`);
      }
      return String(value);
    },
    [t, i18n, label, permissionLabel],
  );

  return { label, permissionLabel, formatDate, formatDateTime, formatMoney, formatValue };
}
