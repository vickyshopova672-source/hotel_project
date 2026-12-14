import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordPage } from "../../crud/RecordPage";
import { useLabels } from "../../i18n/useLabels";
import { hotels } from "../organizations/api";
import { BuildingsTab } from "./BuildingsTab";
import { OperatorsTab } from "./OperatorsTab";
import { OutletsTab } from "./OutletsTab";

export function HotelPage() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  return (
    <RecordPage
      resource={hotels}
      listPath="/hotels"
      listLabel={t("nav.hotels")}
      title={(hotel) => hotel.name}
      badge={(hotel) => <ActiveBadge active={hotel.is_active} />}
      summary={(hotel) => [
        { label: t("fields.property_type"), value: formatValue(hotel.property_type, "property_type") },
        { label: t("fields.registration_number"), value: hotel.registration_number },
        {
          label: t("hotels.checkInOut"),
          value: `${hotel.check_in_time?.slice(0, 5)} / ${hotel.check_out_time?.slice(0, 5)}`,
        },
        {
          label: t("fields.address"),
          value: [hotel.postal_code, hotel.city, hotel.address].filter(Boolean).join(", "),
        },
      ]}
      tabs={[
        {
          key: "operators",
          label: t("hotels.operators"),
          render: (hotel) => <OperatorsTab hotelId={hotel.id} />,
        },
        {
          key: "buildings",
          label: t("hotels.buildings"),
          render: (hotel) => <BuildingsTab hotelId={hotel.id} />,
        },
        { key: "outlets", label: t("hotels.outlets"), render: (hotel) => <OutletsTab hotelId={hotel.id} /> },
      ]}
    />
  );
}
