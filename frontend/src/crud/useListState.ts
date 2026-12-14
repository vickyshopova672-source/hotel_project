import { useDebouncedValue } from "@mantine/hooks";
import { useState } from "react";

import type { ListParams } from "./resource";

export const PAGE_SIZE = 25;

/** Search, sorting and page of a list. Any change of the filter goes back to page 1. */
export function useListState() {
  const [search, setSearch] = useState("");
  const [debouncedSearch] = useDebouncedValue(search.trim(), 300);
  const [ordering, setOrdering] = useState<string>();
  const [deleted, setDeleted] = useState(false);
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<Record<string, string>>({});

  const fromFirstPage =
    <V>(setter: (value: V) => void) =>
    (value: V) => {
      setter(value);
      setPage(1);
    };

  const params: ListParams = {
    page,
    page_size: PAGE_SIZE,
    ...filters,
    ...(debouncedSearch && { search: debouncedSearch }),
    ...(ordering && { ordering }),
    ...(deleted && { deleted }),
  };

  return {
    params,
    search,
    setSearch: fromFirstPage(setSearch),
    setOrdering: fromFirstPage(setOrdering),
    deleted,
    setDeleted: fromFirstPage(setDeleted),
    setPage,
    filters,
    setFilter: fromFirstPage(({ name, value }: { name: string; value: string | null }) =>
      setFilters((previous) => {
        const next = { ...previous };
        if (value) next[name] = value;
        else delete next[name];
        return next;
      }),
    ),
  };
}
