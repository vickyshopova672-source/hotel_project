import { useQuery } from "@tanstack/react-query";

import { useLabels } from "../../i18n/useLabels";
import { byId, useLocalName, useOptions } from "../nomenclatures/options";
import { outlets } from "../organizations/api";
import { fetchServiceCategories, fetchServices, serviceCategories, services } from "./api";

export const useServiceOptions = () => useOptions(services.key, fetchServices, byId);
/** Whether an empty list means that there are no services, and not that they are still coming. */
export const useServicesLoaded = () =>
  useQuery({ queryKey: [services.key, "options"], queryFn: fetchServices }).isSuccess;
export const useServiceCategoryOptions = () =>
  useOptions(serviceCategories.key, fetchServiceCategories, byId);

/** Name and unit of a service by its id. */
export function useServiceInfo() {
  const localName = useLocalName();
  const { formatValue } = useLabels();
  const { data } = useQuery({ queryKey: [services.key, "options"], queryFn: fetchServices });
  return (id: string) => {
    const service = data?.find((record) => record.id === id);
    return service
      ? { name: localName(service), unit: formatValue(service.unit, "unit") }
      : { name: "", unit: "" };
  };
}

/** The outlets of a hotel with their sellers, for <Select>. */
export function useOutletOptions(hotelId: string) {
  const { data, isSuccess } = useQuery({
    queryKey: [outlets.key, "options", hotelId],
    queryFn: () => outlets.list({ property: hotelId, page: 1, page_size: 200 }),
  });
  return {
    loaded: isSuccess,
    options: (data?.results ?? []).map(({ id, name, company_name }) => ({
      value: id,
      label: `${name} (${company_name})`,
    })),
  };
}
