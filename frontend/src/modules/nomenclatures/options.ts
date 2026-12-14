import { useQuery } from "@tanstack/react-query";
import { useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";

import {
  ageGroups,
  amenities,
  amenityCategories,
  countries,
  currencies,
  fetchAgeGroups,
  fetchAmenities,
  fetchAmenityCategories,
  fetchCountries,
  fetchCurrencies,
  fetchMealPlans,
  fetchPaymentMethods,
  fetchVatCategories,
  mealPlans,
  paymentMethods,
  type NomenclatureRecord,
  vatCategories,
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
export function useOptions<T extends NomenclatureRecord>(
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

/** Amenities for <MultiSelect>, grouped by category. */
export function useAmenityOptions() {
  const localName = useLocalName();
  const categories = useAmenityCategoryOptions();
  const { data } = useQuery({ queryKey: [amenities.key, "options"], queryFn: fetchAmenities });
  const groups = categories
    .map(({ value, label }) => ({
      group: label,
      items: (data ?? [])
        .filter((amenity) => amenity.category === value && amenity.is_active !== false)
        .map((amenity) => ({ value: amenity.id, label: localName(amenity) })),
    }))
    .filter(({ items }) => items.length > 0);
  // Chosen earlier and deactivated since: kept, so that saving the form does not show an id.
  const inactive = (data ?? [])
    .filter((amenity) => amenity.is_active === false)
    .map((amenity) => ({ value: amenity.id, label: localName(amenity) }));
  return { groups, inactive };
}

const byCode = (record: { code: string }) => record.code;
export const byId = (record: { id: string }) => record.id;

export const useCountryOptions = () => useOptions(countries.key, fetchCountries, byCode);
export const useCurrencyOptions = () => useOptions(currencies.key, fetchCurrencies, byCode, true);
export const useAmenityCategoryOptions = () =>
  useOptions(amenityCategories.key, fetchAmenityCategories, byId);
export const useVatCategoryOptions = () => useOptions(vatCategories.key, fetchVatCategories, byId);
export const useMealPlanOptions = () => useOptions(mealPlans.key, fetchMealPlans, byId);
export const usePaymentMethodOptions = () => useOptions(paymentMethods.key, fetchPaymentMethods, byId);
export const useAgeGroupOptions = () => useOptions(ageGroups.key, fetchAgeGroups, byId);
