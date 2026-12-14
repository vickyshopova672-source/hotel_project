import { api, type Schemas, unwrap } from "../../api/client";
import type { Resource } from "../../crud/resource";

export type User = Schemas["User"];
export type UserCreate = Schemas["UserCreateRequest"];
export type UserUpdate = Schemas["PatchedUserRequest"];

const byId = (id: string) => ({ params: { path: { public_id: id } } });

export const usersResource: Resource<User> = {
  module: "users",
  list: (query) => unwrap(api.GET("/api/v1/users/", { params: { query } })),
  remove: (id) => unwrap(api.DELETE("/api/v1/users/{public_id}/", byId(id))),
  restore: (id) => unwrap(api.POST("/api/v1/users/{public_id}/restore/", byId(id))),
  history: (id) => unwrap(api.GET("/api/v1/users/{public_id}/history/", byId(id))),
};

export const createUser = (body: UserCreate) => unwrap(api.POST("/api/v1/users/", { body }));

export const updateUser = (id: string, body: UserUpdate) =>
  unwrap(api.PATCH("/api/v1/users/{public_id}/", { ...byId(id), body }));

export const resetPassword = (id: string, password: string) =>
  unwrap(api.POST("/api/v1/users/{public_id}/reset-password/", { ...byId(id), body: { password } }));

export const unlockUser = (id: string) => unwrap(api.POST("/api/v1/users/{public_id}/unlock/", byId(id)));

export const fetchAssignableRoles = () => unwrap(api.GET("/api/v1/users/assignable-roles/"));
