import { byId, useOptions } from "../nomenclatures/options";
import { fetchSupplierCategories, supplierCategories } from "./api";

export const useSupplierCategoryOptions = () =>
  useOptions(supplierCategories.key, fetchSupplierCategories, byId);
