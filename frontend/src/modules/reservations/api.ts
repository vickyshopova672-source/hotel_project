import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type Reservation = Schemas["Reservation"];
export type ReservedRoom = Schemas["ReservedRoom"];
export type Payment = Schemas["Payment"];
export type RoomOffer = Schemas["RoomOffer"];
export type NewRoom = Schemas["NewReservedRoomRequest"];
export type Status = Schemas["StatusEnum"];

const MODULE = "reservations";
export const reservations = makeResource<"Reservation">("/api/v1/reservations/", MODULE);
export const reservedRooms = makeResource<"ReservedRoom">("/api/v1/reserved-rooms/", MODULE);
export const payments = makeResource<"Payment">("/api/v1/payments/", MODULE);

const byId = (id: string) => ({ params: { path: { public_id: id } } });

/** What can be reserved, with the price and the number of free rooms. Saves nothing. */
export const ROOM_OFFERS_KEY = "/api/v1/room-offers/";
export const findRooms = (body: Schemas["RoomSearchRequest"]) => unwrap(api.POST(ROOM_OFFERS_KEY, { body }));

export const confirmReservation = (id: string) =>
  unwrap(api.POST("/api/v1/reservations/{public_id}/confirm/", byId(id)));
export const cancelReservation = (id: string, reason: string) =>
  unwrap(api.POST("/api/v1/reservations/{public_id}/cancel/", { ...byId(id), body: { reason } }));

export const fetchFreeRooms = (id: string) =>
  unwrap(api.GET("/api/v1/reserved-rooms/{public_id}/free-rooms/", byId(id)));
export const cancelRoom = (id: string, reason: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/cancel/", { ...byId(id), body: { reason } }));
export const markNoShow = (id: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/no-show/", byId(id)));
export const reopenRoom = (id: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/reopen/", byId(id)));

/** Rooms that can still be changed. */
export const isOpen = (status: Status) => status === "inquiry" || status === "confirmed";

export type RoomChartData = Schemas["RoomChart"];
export type ChartRoom = Schemas["ChartRoom"];
export type ChartStay = Schemas["ChartStay"];
export const ROOM_CHART_KEY = "/api/v1/room-chart/";
export const fetchRoomChart = (property: string, date_from: string, days: number) =>
  unwrap(api.GET(ROOM_CHART_KEY, { params: { query: { property, date_from, days } } }));

export const STATUS_COLORS: Record<Status, string> = {
  inquiry: "yellow",
  confirmed: "teal",
  checked_in: "blue",
  checked_out: "gray",
  cancelled: "red",
  no_show: "red",
};
