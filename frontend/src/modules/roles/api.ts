import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type Role = Schemas["Role"];

export const rolesResource = makeResource<"Role">("/api/v1/roles/", "roles");

export const fetchPermissionCatalogue = () => unwrap(api.GET("/api/v1/roles/permissions/"));
