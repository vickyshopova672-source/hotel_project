import { Stack, Tabs } from "@mantine/core";
import { type ComponentType } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, useNavigate, useParams } from "react-router";

import type { Messages } from "../../i18n/locales/bg";
import { ServiceCategoriesList, ServicesList } from "../services/ServiceLists";
import { SupplierCategoriesList } from "../suppliers/SupplierCategoriesList";
import { CountriesList, CurrenciesList, IdentityDocumentsList, PaymentMethodsList } from "./GeneralLists";
import { AgeGroupsList, AmenitiesList, AmenityCategoriesList, MealPlansList } from "./StayLists";
import { VatCategoriesList } from "./VatLists";

/** `path` is the last part of the address: /nomenclatures/<path>. A new list is one more row here. */
const LISTS: { path: string; label: keyof Messages["nomenclatures"]; List: ComponentType }[] = [
  { path: "amenities", label: "amenities", List: AmenitiesList },
  { path: "amenity-categories", label: "amenityCategories", List: AmenityCategoriesList },
  { path: "services", label: "services", List: ServicesList },
  { path: "service-categories", label: "serviceCategories", List: ServiceCategoriesList },
  { path: "supplier-categories", label: "supplierCategories", List: SupplierCategoriesList },
  { path: "meal-plans", label: "mealPlans", List: MealPlansList },
  { path: "age-groups", label: "ageGroups", List: AgeGroupsList },
  { path: "vat", label: "vat", List: VatCategoriesList },
  { path: "payment-methods", label: "paymentMethods", List: PaymentMethodsList },
  { path: "identity-documents", label: "identityDocuments", List: IdentityDocumentsList },
  { path: "currencies", label: "currencies", List: CurrenciesList },
  { path: "countries", label: "countries", List: CountriesList },
];

export function NomenclaturesPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { list } = useParams();
  const current = LISTS.find(({ path }) => path === list);
  if (!current) return <Navigate to={`/nomenclatures/${LISTS[0]?.path}`} replace />;
  return (
    <Stack>
      <Tabs variant="pills" value={current.path} onChange={(path) => void navigate(`/nomenclatures/${path}`)}>
        <Tabs.List>
          {LISTS.map(({ path, label }) => (
            <Tabs.Tab key={path} value={path}>
              {t(`nomenclatures.${label}` as never)}
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs>
      {/* The key starts every list with a clean search, sorting and page. */}
      <current.List key={current.path} />
    </Stack>
  );
}
