import { api, type Schemas, unwrap } from "../../api/client";
import { ApiError } from "../../api/errors";
import { makeResource } from "../../crud/resource";

export type Room = Schemas["Room"];
export type RoomType = Schemas["RoomType"];
export type RoomOutage = Schemas["RoomOutage"];
export type NewRoom = Schemas["NewRoomRequest"];
export type RowError = Schemas["RowError"];

/** The same limit as on the backend. */
export const MAX_BULK = 500;

export const rooms = makeResource<"Room">("/api/v1/rooms/", "rooms");
export const roomTypes = makeResource<"RoomType">("/api/v1/room-types/", "rooms");
export const roomOutages = makeResource<"RoomOutage">("/api/v1/room-outages/", "rooms");

export const fetchRoomTypes = (property: string) =>
  unwrap(api.GET("/api/v1/room-types/options/", { params: { query: { property } } }));

const bulkCreate = (property: string, newRooms: NewRoom[], dry_run: boolean) =>
  unwrap(api.POST("/api/v1/rooms/bulk-create/", { body: { property, rooms: newRooms, dry_run } }));

/** What prevents each room from being created. Saves nothing. */
export const checkNewRooms = async (property: string, newRooms: NewRoom[]) =>
  (await bulkCreate(property, newRooms, true)).errors;

/** Creates all rooms or none. `onErrors` gets the reasons. */
export async function createRooms(
  property: string,
  newRooms: NewRoom[],
  onErrors: (errors: RowError[]) => void,
): Promise<void> {
  const { errors } = await bulkCreate(property, newRooms, false);
  if (errors.length > 0) {
    onErrors(errors);
    throw new ApiError(400, "validation_error", "");
  }
}

export const updateRooms = (body: Schemas["RoomBulkUpdateRequest"]) =>
  unwrap(api.POST("/api/v1/rooms/bulk-update/", { body }));
