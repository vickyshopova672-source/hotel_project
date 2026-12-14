import { api, type Schemas, unwrap } from "../../api/client";
import type { Resource } from "../../crud/resource";

export type Role = Schemas["Role"];
export type RoleInput = Schemas["RoleRequest"];

const byId = (id: string) => ({ params: { path: { public_id: id } } });

export const rolesResource: Resource<Role> = {
  module: "roles",
  list: (query) => unwrap(api.GET("/api/v1/roles/", { params: { query } })),
  remove: (id) => unwrap(api.DELETE("/api/v1/roles/{public_id}/", byId(id))),
  restore: (id) => unwrap(api.POST("/api/v1/roles/{public_id}/restore/", byId(id))),
  history: (id) => unwrap(api.GET("/api/v1/roles/{public_id}/history/", byId(id))),
};

export const createRole = (body: RoleInput) => unwrap(api.POST("/api/v1/roles/", { body }));

export const updateRole = (id: string, body: RoleInput) =>
  unwrap(api.PATCH("/api/v1/roles/{public_id}/", { ...byId(id), body }));

export const fetchPermissionCatalogue = () => unwrap(api.GET("/api/v1/roles/permissions/"));
