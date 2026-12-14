import { MultiSelect, type MultiSelectProps } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useAmenityOptions } from "../nomenclatures/options";

export function AmenitiesSelect(props: MultiSelectProps) {
  const { t } = useTranslation();
  const { groups, inactive } = useAmenityOptions();
  const chosen = inactive.filter(({ value }) => props.value?.includes(value));
  const data = chosen.length > 0 ? [...groups, { group: t("crud.inactive"), items: chosen }] : groups;
  return (
    <MultiSelect searchable clearable hidePickedOptions maxDropdownHeight={260} data={data} {...props} />
  );
}
