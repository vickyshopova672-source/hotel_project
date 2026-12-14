/**
 * UI translations. Texts live in ./locales/<lang>.ts; Bulgarian is the
 * reference (other languages must have exactly the same keys - TypeScript checks it).
 * Adding a language = add a locale file + an entry in LANGUAGES.
 */
import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { setApiLanguage } from "../api/client";
import bg from "./locales/bg";
import en from "./locales/en";

export const LANGUAGES = ["bg", "en"] as const;
/** The language of the main names in the nomenclatures. */
export const MAIN_LANGUAGE = "bg";
export type Language = (typeof LANGUAGES)[number];

const STORAGE_KEY = "language";

function isLanguage(value: unknown): value is Language {
  return LANGUAGES.includes(value as Language);
}

function initialLanguage(): Language {
  const saved = globalThis.localStorage?.getItem(STORAGE_KEY);
  return isLanguage(saved) ? saved : "bg";
}

i18n.on("languageChanged", (language) => {
  setApiLanguage(language);
  if (typeof document !== "undefined") document.documentElement.lang = language;
});

void i18n.use(initReactI18next).init({
  resources: { bg: { translation: bg }, en: { translation: en } },
  lng: initialLanguage(),
  fallbackLng: "bg",
  interpolation: { escapeValue: false }, // React already escapes
  returnNull: false,
});

export function changeLanguage(language: Language): void {
  globalThis.localStorage?.setItem(STORAGE_KEY, language);
  void i18n.changeLanguage(language);
}

/** The language from the user's profile, unless another one was chosen on this device. */
export function applyProfileLanguage(language: Language): void {
  if (!globalThis.localStorage?.getItem(STORAGE_KEY)) void i18n.changeLanguage(language);
}

export default i18n;
