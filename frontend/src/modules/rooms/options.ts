import { useQuery } from "@tanstack/react-query";

import { useLocalName } from "../nomenclatures/options";
import { buildings } from "../organizations/api";
import { fetchRoomTypes, roomTypes } from "./api";

/** The room types of a hotel: the records and data for <Select>. */
export function useRoomTypes(hotelId: string) {
  const localName = useLocalName();
  const { data = [], isSuccess } = useQuery({
    queryKey: [roomTypes.key, "options", hotelId],
    queryFn: () => fetchRoomTypes(hotelId),
  });
  return {
    types: data,
    loaded: isSuccess,
    options: data.map((type) => ({ value: type.id, label: `${type.code} – ${localName(type)}` })),
  };
}

/** The buildings of a hotel as data for <Select>. */
export function useBuildingOptions(hotelId: string) {
  const query = { property: hotelId, page: 1, page_size: 200 };
  const { data } = useQuery({
    queryKey: [buildings.key, "options", hotelId],
    queryFn: () => buildings.list(query),
  });
  return (data?.results ?? []).map(({ id, name }) => ({ value: id, label: name }));
}
