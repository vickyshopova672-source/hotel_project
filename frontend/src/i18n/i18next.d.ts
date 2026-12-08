import "i18next";

import type { Messages } from "./locales/bg";

// Typed keys: t("login.title") is checked at compile time.
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "translation";
    resources: { translation: Messages };
  }
}
