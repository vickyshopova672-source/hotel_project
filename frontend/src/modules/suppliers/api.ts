import type { Schemas } from "../../api/client";
import { fetchOptions, makeResource } from "../../crud/resource";

export type Supplier = Schemas["Supplier"];
export type SupplierContact = Schemas["SupplierContact"];
export type SupplierBankAccount = Schemas["SupplierBankAccount"];

export const suppliers = makeResource<"Supplier">("/api/v1/suppliers/", "suppliers");
export const supplierContacts = makeResource<"SupplierContact">("/api/v1/supplier-contacts/", "suppliers");
export const supplierAccounts = makeResource<"SupplierBankAccount">(
  "/api/v1/supplier-bank-accounts/",
  "suppliers",
);

/** A shared list: managed with the right for nomenclatures. */
export const supplierCategories = makeResource<"SupplierCategory">(
  "/api/v1/supplier-categories/",
  "nomenclatures",
);
export const fetchSupplierCategories = () => fetchOptions<"SupplierCategory">("/api/v1/supplier-categories/");
