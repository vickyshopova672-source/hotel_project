import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type RatePlan = Schemas["RatePlan"];
export type PaymentPolicy = Schemas["PaymentPolicy"];
export type ShareKind = Schemas["ShareKindEnum"];
export type OccupancyDiscount = Schemas["OccupancyDiscount"];
export type ExtraPersonCharge = Schemas["ExtraPersonCharge"];
export type ChildDiscount = Schemas["ChildDiscount"];
export type Offer = Schemas["Offer"];

export const ratePlans = makeResource<"RatePlan">("/api/v1/rate-plans/", "prices");
export const occupancyDiscounts = makeResource<"OccupancyDiscount">("/api/v1/occupancy-discounts/", "prices");
export const extraPersonCharges = makeResource<"ExtraPersonCharge">(
  "/api/v1/extra-person-charges/",
  "prices",
);

export const childDiscounts = makeResource<"ChildDiscount">("/api/v1/child-discounts/", "prices");

export const policies = makeResource<"PaymentPolicy">("/api/v1/payment-policies/", "prices");
export const fetchPolicies = (property: string) =>
  unwrap(api.GET("/api/v1/payment-policies/options/", { params: { query: { property } } }));
/** What the conditions mean, in words and with an example. Saves nothing. */
export const previewPolicy = (body: Schemas["PolicyTermsRequest"]) =>
  unwrap(api.POST("/api/v1/payment-policies/preview/", { body }));

const byId = (id: string) => ({ path: { public_id: id } });

export const fetchPrices = (planId: string, date_from: string, date_to: string) =>
  unwrap(
    api.GET("/api/v1/rate-plans/{public_id}/prices/", {
      params: { ...byId(planId), query: { date_from, date_to } },
    }),
  );

export const setPrices = (planId: string, body: Schemas["SetPricesRequest"]) =>
  unwrap(api.POST("/api/v1/rate-plans/{public_id}/set-prices/", { params: byId(planId), body }));

export const RATE_CHANGES_KEY = "/api/v1/rate-changes/";
export const fetchRateChanges = (rate_plan: string, page: number) =>
  unwrap(api.GET(RATE_CHANGES_KEY, { params: { query: { rate_plan, page } } }));

/** Every room type under every plan of the hotel, the cheapest first. Saves nothing. */
export const calculatePrice = (body: Schemas["StayRequest"]) =>
  unwrap(api.POST("/api/v1/price-quotes/", { body }));
