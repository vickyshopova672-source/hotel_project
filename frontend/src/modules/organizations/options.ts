import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Schemas } from "../../api/client";
import { fetchCompanyOptions, fetchHotelOptions } from "./api";

/** Data for <Select>: the companies or hotels the user may work with. */
function useOptions(key: string, queryFn: () => Promise<Schemas["Option"][]>) {
  const { t } = useTranslation();
  const { data = [] } = useQuery({ queryKey: [key, "options"], queryFn });
  return data.map(({ id, name, is_active }) => ({
    value: id,
    label: is_active ? name : t("crud.inactiveNamed", { name }),
  }));
}

export const useCompanyOptions = () => useOptions("companies", fetchCompanyOptions);
export const useHotelOptions = () => useOptions("hotels", fetchHotelOptions);
