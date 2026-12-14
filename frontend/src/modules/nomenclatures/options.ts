import { useQuery } from "@tanstack/react-query";
import { useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";

import {
  amenityCategories,
  countries,
  currencies,
  fetchAmenityCategories,
  fetchCountries,
  fetchCurrencies,
  type NomenclatureRecord,
} from "./api";

/** The name in the language of the interface; without a translation - the main name. */
export function useLocalName() {
  const { i18n } = useTranslation();
  return useCallback(
    (record: Pick<NomenclatureRecord, "name" | "translations">) =>
      record.translations?.[i18n.language] || record.name,
    [i18n.language],
  );
}

/** Data for <Select>, sorted by name. Inactive records are marked; the backend refuses new use of them. */
function useOptions<T extends NomenclatureRecord>(
  key: string,
  queryFn: () => Promise<T[]>,
  valueOf: (record: T) => string,
  prefixWithValue = false,
) {
  const { t, i18n } = useTranslation();
  const localName = useLocalName();
  const { data } = useQuery({ queryKey: [key, "options"], queryFn });
  return useMemo(() => {
    const options = (data ?? []).map((record) => {
      const name = prefixWithValue ? `${valueOf(record)} – ${localName(record)}` : localName(record);
      return {
        value: valueOf(record),
        label: record.is_active === false ? t("crud.inactiveNamed", { name }) : name,
        active: record.is_active !== false,
      };
    });
    return options
      .sort((a, b) => Number(b.active) - Number(a.active) || a.label.localeCompare(b.label, i18n.language))
      .map(({ value, label }) => ({ value, label }));
  }, [data, valueOf, prefixWithValue, localName, t, i18n.language]);
}

const byCode = (record: { code: string }) => record.code;
const byId = (record: { id: string }) => record.id;

export const useCountryOptions = () => useOptions(countries.key, fetchCountries, byCode);
export const useCurrencyOptions = () => useOptions(currencies.key, fetchCurrencies, byCode, true);
export const useAmenityCategoryOptions = () =>
  useOptions(amenityCategories.key, fetchAmenityCategories, byId);
