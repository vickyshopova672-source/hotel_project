import type { Schemas } from "../../api/client";
import { fetchOptions, makeResource } from "../../crud/resource";

export type Service = Schemas["Service"];
export type HotelService = Schemas["HotelService"];
export type ServicePrice = Schemas["ServicePrice"];

/** The shared lists: managed with the right for nomenclatures. */
export const services = makeResource<"Service">("/api/v1/services/", "nomenclatures");
export const serviceCategories = makeResource<"ServiceCategory">(
  "/api/v1/service-categories/",
  "nomenclatures",
);

/** What a hotel offers and at what price. */
export const hotelServices = makeResource<"HotelService">("/api/v1/hotel-services/", "services");
export const servicePrices = makeResource<"ServicePrice">("/api/v1/service-prices/", "services");

export const fetchServices = () => fetchOptions<"Service">("/api/v1/services/");
export const fetchServiceCategories = () => fetchOptions<"ServiceCategory">("/api/v1/service-categories/");
