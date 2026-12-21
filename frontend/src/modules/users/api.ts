import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type User = Schemas["User"];
export type UserAccess = Schemas["UserAccess"];

const byId = (id: string) => ({ params: { path: { public_id: id } } });

export const usersResource = makeResource<"User">("/api/v1/users/", "users");

/** Unlike other records, a new user needs one more field: the temporary password. */
export const createUser = (body: Schemas["UserCreateRequest"]) =>
  unwrap(api.POST("/api/v1/users/", { body }));

export const resetPassword = (id: string, password: string) =>
  unwrap(api.POST("/api/v1/users/{public_id}/reset-password/", { ...byId(id), body: { password } }));

export const unlockUser = (id: string) => unwrap(api.POST("/api/v1/users/{public_id}/unlock/", byId(id)));

export const resetTwoFactor = (id: string) =>
  unwrap(api.POST("/api/v1/users/{public_id}/reset-two-factor/", byId(id)));

export const fetchAssignableRoles = () => unwrap(api.GET("/api/v1/users/assignable-roles/"));

export const fetchUserAccess = (id: string) => unwrap(api.GET("/api/v1/user-access/{public_id}/", byId(id)));

export const saveUserAccess = (id: string, body: UserAccess) =>
  unwrap(api.PUT("/api/v1/user-access/{public_id}/", { ...byId(id), body }));
