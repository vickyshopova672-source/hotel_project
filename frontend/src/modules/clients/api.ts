import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type Client = Schemas["Client"];

export const clients = makeResource<"Client">("/api/v1/clients/", "clients");

const byId = (id: string) => ({ params: { path: { public_id: id } } });

/** Cannot be undone. */
export const anonymizeClient = (id: string) =>
  unwrap(api.POST("/api/v1/clients/{public_id}/anonymize/", byId(id)));

export const exportClientData = (id: string) =>
  unwrap(api.POST("/api/v1/clients/{public_id}/export-data/", byId(id)));
