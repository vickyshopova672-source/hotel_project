/** Typed access to the standard CRUD endpoints of one kind of record. */
import { api, type Schemas, unwrap } from "../api/client";
import type { paths } from "../api/schema";

export type HistoryEntry = Schemas["HistoryEntry"];

export interface ListParams {
  page: number;
  page_size: number;
  search?: string;
  ordering?: string;
  deleted?: boolean;
  [filter: string]: string | number | boolean | undefined;
}

export interface Page<T> {
  count: number;
  results: T[];
}

export interface RecordBase {
  readonly id: string;
  readonly is_deleted: boolean;
}

export interface Resource<T extends RecordBase, Create = never, Update = never> {
  /** Identifies the resource in the cache. */
  key: string;
  /** Permission module on the backend. */
  module: string;
  list: (params: ListParams) => Promise<Page<T>>;
  get: (id: string) => Promise<T>;
  create: (input: Create) => Promise<T>;
  update: (id: string, input: Update) => Promise<T>;
  remove: (id: string) => Promise<unknown>;
  restore: (id: string) => Promise<unknown>;
  history: (id: string) => Promise<HistoryEntry[]>;
}

/** Names of schemas that can be changed through the API. */
type WritableName = {
  [K in keyof Schemas]: `Patched${K}Request` extends keyof Schemas ? K : never;
}[keyof Schemas];

type CreateInput<Name extends string> = `${Name}Request` extends keyof Schemas
  ? Schemas[`${Name}Request`]
  : never;
type UpdateInput<Name extends string> = `Patched${Name}Request` extends keyof Schemas
  ? Schemas[`Patched${Name}Request`]
  : never;

/** The subset of the client used below. All modules follow the same URL scheme
 *  (BaseModelViewSet on the backend), so one untyped place serves all of them. */
type Call = (path: string, options?: object) => Promise<{ data?: unknown; response: Response }>;
const client = api as unknown as Record<"GET" | "POST" | "PATCH" | "DELETE", Call>;
const send = <R>(call: ReturnType<Call>) => unwrap(call) as Promise<R>;

/** `makeResource<"Company">("/api/v1/companies/", "companies")` */
export function makeResource<Name extends WritableName>(
  path: keyof paths,
  module: string,
): Resource<Schemas[Name] & RecordBase, CreateInput<Name>, UpdateInput<Name>> {
  const one = `${path}{public_id}/`;
  const byId = (id: string) => ({ params: { path: { public_id: id } } });
  return {
    key: path,
    module,
    list: (query) => send(client.GET(path, { params: { query } })),
    get: (id) => send(client.GET(one, byId(id))),
    create: (body) => send(client.POST(path, { body })),
    update: (id, body) => send(client.PATCH(one, { ...byId(id), body })),
    remove: (id) => send(client.DELETE(one, byId(id))),
    restore: (id) => send(client.POST(`${one}restore/`, byId(id))),
    history: (id) => send(client.GET(`${one}history/`, byId(id))),
  };
}

/** All records at once for a drop-down list: `<path>options/`, available to every user. */
export function fetchOptions<Name extends WritableName>(path: keyof paths): Promise<Schemas[Name][]> {
  return send(client.GET(`${path}options/`));
}
