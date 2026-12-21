import { api, type Schemas, unwrap } from "../../api/client";

export type BookingPageState = Schemas["BookingPageState"];
export type BookingPageInput = Schemas["PatchedBookingPageRequest"];
export type PublicOffer = Schemas["PublicOffer"];
export type RoomRequestResult = Schemas["RoomRequestResult"];
export type RoomRequest = Schemas["RoomRequestRequest"];

const byId = (public_id: string) => ({ params: { path: { public_id } } });
const bySlug = (slug: string) => ({ params: { path: { slug } } });

// For the staff
export const fetchBookingPage = (hotel: string) =>
  unwrap(api.GET("/api/v1/booking-pages/{public_id}/", byId(hotel)));
export const saveBookingPage = (hotel: string, body: BookingPageInput) =>
  unwrap(api.PATCH("/api/v1/booking-pages/{public_id}/", { ...byId(hotel), body }));

// For everybody
export const fetchPublicHotel = (slug: string) =>
  unwrap(api.GET("/api/v1/public/hotels/{slug}/", bySlug(slug)));
export const findPublicOffers = (slug: string, body: Schemas["PublicStayRequest"]) =>
  unwrap(api.POST("/api/v1/public/hotels/{slug}/offers/", { ...bySlug(slug), body }));
export const requestRoom = (slug: string, body: RoomRequest) =>
  unwrap(api.POST("/api/v1/public/hotels/{slug}/requests/", { ...bySlug(slug), body }));
