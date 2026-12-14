import type { Schemas } from "../../api/client";
import { fetchOptions, makeResource } from "../../crud/resource";

export type Country = Schemas["Country"];
export type Currency = Schemas["Currency"];
export type VatCategory = Schemas["VatCategory"];
export type VatRate = Schemas["VatRate"];
export type PaymentMethod = Schemas["PaymentMethod"];
export type IdentityDocumentType = Schemas["IdentityDocumentType"];
export type MealPlan = Schemas["MealPlan"];
export type AgeGroup = Schemas["AgeGroup"];
export type AmenityCategory = Schemas["AmenityCategory"];
export type Amenity = Schemas["Amenity"];

/** What all nomenclatures have in common. */
export interface NomenclatureRecord {
  readonly id: string;
  readonly is_deleted: boolean;
  name: string;
  translations?: Record<string, string>;
  is_active?: boolean;
}

const MODULE = "nomenclatures";

export const countries = makeResource<"Country">("/api/v1/countries/", MODULE);
export const currencies = makeResource<"Currency">("/api/v1/currencies/", MODULE);
export const vatCategories = makeResource<"VatCategory">("/api/v1/vat-categories/", MODULE);
export const vatRates = makeResource<"VatRate">("/api/v1/vat-rates/", MODULE);
export const paymentMethods = makeResource<"PaymentMethod">("/api/v1/payment-methods/", MODULE);
export const identityDocumentTypes = makeResource<"IdentityDocumentType">(
  "/api/v1/identity-document-types/",
  MODULE,
);
export const mealPlans = makeResource<"MealPlan">("/api/v1/meal-plans/", MODULE);
export const ageGroups = makeResource<"AgeGroup">("/api/v1/age-groups/", MODULE);
export const amenityCategories = makeResource<"AmenityCategory">("/api/v1/amenity-categories/", MODULE);
export const amenities = makeResource<"Amenity">("/api/v1/amenities/", MODULE);

export const fetchCountries = () => fetchOptions<"Country">("/api/v1/countries/");
export const fetchCurrencies = () => fetchOptions<"Currency">("/api/v1/currencies/");
export const fetchVatCategories = () => fetchOptions<"VatCategory">("/api/v1/vat-categories/");
export const fetchMealPlans = () => fetchOptions<"MealPlan">("/api/v1/meal-plans/");
export const fetchPaymentMethods = () => fetchOptions<"PaymentMethod">("/api/v1/payment-methods/");
export const fetchAgeGroups = () => fetchOptions<"AgeGroup">("/api/v1/age-groups/");
export const fetchAmenities = () => fetchOptions<"Amenity">("/api/v1/amenities/");
export const fetchAmenityCategories = () => fetchOptions<"AmenityCategory">("/api/v1/amenity-categories/");
