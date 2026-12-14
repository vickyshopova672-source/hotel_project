/** What a module gives to the generic list page: typed calls to its API. */
import type { Schemas } from "../api/client";

export type HistoryEntry = Schemas["HistoryEntry"];

export interface ListParams {
  page: number;
  page_size: number;
  search?: string;
  ordering?: string;
  deleted?: boolean;
}

export interface Page<T> {
  count: number;
  results: T[];
}

export interface RecordBase {
  readonly id: string;
  readonly is_deleted: boolean;
}

export interface Resource<T extends RecordBase> {
  /** Permission module on the backend; also the cache key. */
  module: string;
  list: (params: ListParams) => Promise<Page<T>>;
  remove: (id: string) => Promise<unknown>;
  restore: (id: string) => Promise<unknown>;
  history: (id: string) => Promise<HistoryEntry[]>;
}
