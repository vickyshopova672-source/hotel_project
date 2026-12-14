import { useCallback } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../api/errors";
import type { Messages } from "./locales/bg";
import { useLabels } from "./useLabels";

type ErrorCode = keyof Messages["errors"];

/** Turn any error into a translated message, by the backend error code. */
export function useErrorMessage(): (error: unknown) => string {
  const { t, i18n } = useTranslation();
  const { label } = useLabels();
  return useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.dependents.length > 0) {
        const list = error.dependents.map(({ model, count }) => `${label("models", model)} (${count})`);
        return t("errors.protected_by", { list: list.join(", ") });
      }
      const code = error instanceof ApiError ? error.code : "unknown_error";
      const key = `errors.${code}`;
      if (i18n.exists(key)) return t(`errors.${code as ErrorCode}`);
      if (error instanceof ApiError && error.message) return error.message;
      return t("errors.unknown_error");
    },
    [t, i18n, label],
  );
}
