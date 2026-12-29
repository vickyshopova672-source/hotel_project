import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type Reservation = Schemas["Reservation"];
export type ReservedRoom = Schemas["ReservedRoom"];
export type Payment = Schemas["Payment"];
export type Folio = Schemas["Folio"];
export type FolioLine = Schemas["FolioLine"];
export type Charge = Schemas["Charge"];
export type Guest = Schemas["Guest"];
export type GuestInput = Schemas["GuestRequest"];
export type RoomOffer = Schemas["RoomOffer"];
export type NewRoom = Schemas["NewReservedRoomRequest"];
export type Status = Schemas["ReservedRoomStatusEnum"];

const MODULE = "reservations";
export const reservations = makeResource<"Reservation">("/api/v1/reservations/", MODULE);
export const reservedRooms = makeResource<"ReservedRoom">("/api/v1/reserved-rooms/", MODULE);
export const payments = makeResource<"Payment">("/api/v1/payments/", MODULE);
export const charges = makeResource<"Charge">("/api/v1/charges/", MODULE);
export const guests = makeResource<"Guest">("/api/v1/guests/", "guests");

const byId = (id: string) => ({ params: { path: { public_id: id } } });

/** What can be reserved, with the price and the number of free rooms. Saves nothing. */
export const ROOM_OFFERS_KEY = "/api/v1/room-offers/";
export const findRooms = (body: Schemas["RoomSearchRequest"]) => unwrap(api.POST(ROOM_OFFERS_KEY, { body }));

/** Which nights and services are paid, and what may be asked for now. */
export const folioKey = (id: string) => [reservations.key, "folio", id];
export const fetchFolio = (id: string) =>
  unwrap(api.GET("/api/v1/reservations/{public_id}/folio/", byId(id)));

/** Payments that are late or due soon, for the dashboard. */
export type AwaitedPayment = Schemas["Awaited"];
export const AWAITED_KEY = [reservations.key, "awaited"];
export const fetchAwaitedPayments = () => unwrap(api.GET("/api/v1/reservations/awaited-payments/"));

/** The rooms were given up because the prepayment was not paid. */
export const takeBack = (id: string) =>
  unwrap(api.POST("/api/v1/reservations/{public_id}/take-back/", byId(id)));
export const confirmReservation = (id: string) =>
  unwrap(api.POST("/api/v1/reservations/{public_id}/confirm/", byId(id)));
/** ``penalties``: only those that differ from the proposed ones, by reserved room. */
interface Dropping {
  reason?: string;
  penalties: Record<string, string>;
  penaltyReason: string;
}

export const cancelReservation = (id: string, { reason = "", penalties, penaltyReason }: Dropping) =>
  unwrap(
    api.POST("/api/v1/reservations/{public_id}/cancel/", {
      ...byId(id),
      body: {
        reason,
        penalties: Object.entries(penalties).map(([reserved_room, amount]) => ({ reserved_room, amount })),
        penalty_reason: penaltyReason,
      },
    }),
  );

/** What is kept and what is returned if the rooms are dropped with these penalties. Saves nothing. */
export const settlementKey = (id: string) => [reservations.key, "settlement", id];
export const fetchSettlement = (id: string, amounts: Record<string, number | string>) =>
  unwrap(
    api.POST("/api/v1/reservations/{public_id}/settlement/", {
      ...byId(id),
      body: {
        rooms: Object.entries(amounts).map(([reserved_room, amount]) => ({
          reserved_room,
          amount: String(amount || 0),
        })),
      },
    }),
  );

const penaltyOf = (id: string, { penalties, penaltyReason }: Dropping) => ({
  ...(id in penalties && { penalty: penalties[id] }),
  penalty_reason: penaltyReason,
});

export const fetchFreeRooms = (id: string) =>
  unwrap(api.GET("/api/v1/reserved-rooms/{public_id}/free-rooms/", byId(id)));
export const cancelRoom = (id: string, values: Dropping) =>
  unwrap(
    api.POST("/api/v1/reserved-rooms/{public_id}/cancel/", {
      ...byId(id),
      body: { reason: values.reason ?? "", ...penaltyOf(id, values) },
    }),
  );
export const markNoShow = (id: string, values: Dropping) =>
  unwrap(
    api.POST("/api/v1/reserved-rooms/{public_id}/no-show/", { ...byId(id), body: penaltyOf(id, values) }),
  );

/** The services that can be added in a hotel, with the price today. */
export const fetchServiceOffers = (property: string) =>
  unwrap(api.GET("/api/v1/charges/services/", { params: { query: { property } } }));
export const cancelCharge = (id: string, reason: string) =>
  unwrap(api.POST("/api/v1/charges/{public_id}/cancel/", { ...byId(id), body: { reason } }));
export const reopenRoom = (id: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/reopen/", byId(id)));

/** What happens if the stay begins today instead of on the agreed day. Saves nothing. */
export type ArrivalToday = Schemas["ArrivalToday"];
export const fetchArrivalToday = (id: string) =>
  unwrap(api.GET("/api/v1/reserved-rooms/{public_id}/arrival-today/", byId(id)));
export const checkIn = (id: string, body: Schemas["CheckInRequest"]) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/check-in/", { ...byId(id), body }));
export const guestArrives = (id: string) => unwrap(api.POST("/api/v1/guests/{public_id}/arrive/", byId(id)));
export const undoGuestArrives = (id: string) =>
  unwrap(api.POST("/api/v1/guests/{public_id}/undo-arrive/", byId(id)));
export const undoCheckIn = (id: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/undo-check-in/", byId(id)));
export const moveGuests = (id: string, room: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/move/", { ...byId(id), body: { room } }));
export const checkOut = (id: string, charge_unused: boolean) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/check-out/", { ...byId(id), body: { charge_unused } }));
export const undoCheckOut = (id: string) =>
  unwrap(api.POST("/api/v1/reserved-rooms/{public_id}/undo-check-out/", byId(id)));

/** People who have stayed before. The text may be a personal number, so it is never in the address. */
export const findGuests = (query: string) => unwrap(api.POST("/api/v1/guests/find/", { body: { query } }));
export const guestLeaves = (id: string) => unwrap(api.POST("/api/v1/guests/{public_id}/leave/", byId(id)));
/** The whole numbers. Written in the log every time. */
export const revealGuest = (id: string) => unwrap(api.POST("/api/v1/guests/{public_id}/reveal/", byId(id)));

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
