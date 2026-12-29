import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordPage } from "../../crud/RecordPage";
import { useLabels } from "../../i18n/useLabels";
import { BookingPageTab } from "../booking/BookingPageTab";
import { TouristTaxTab } from "../invoicing/TouristTaxTab";
import { type Hotel, hotels } from "../organizations/api";
import { CalculatorTab } from "../pricing/CalculatorTab";
import { PoliciesTab } from "../pricing/PoliciesTab";
import { RatePlansTab } from "../pricing/RatePlansTab";
import { OutagesTab } from "../rooms/OutagesTab";
import { RoomsTab } from "../rooms/RoomsTab";
import { RoomTypesTab } from "../rooms/RoomTypesTab";
import { HotelServicesTab } from "../services/HotelServicesTab";
import { BuildingsTab } from "./BuildingsTab";
import { OperatorsTab } from "./OperatorsTab";
import { OutletsTab } from "./OutletsTab";

export function HotelPage() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const can = usePermissions();
  const canSeeRooms = can("rooms.view");
  const canSeePrices = can("prices.view");
  const canSeeServices = can("services.view");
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
        ...(canSeeRooms
          ? [
              {
                key: "rooms",
                label: t("rooms.rooms"),
                render: (hotel: Hotel) => <RoomsTab hotelId={hotel.id} />,
              },
              {
                key: "types",
                label: t("rooms.types"),
                render: (hotel: Hotel) => <RoomTypesTab hotelId={hotel.id} />,
              },
              {
                key: "outages",
                label: t("rooms.outages"),
                render: (hotel: Hotel) => <OutagesTab hotelId={hotel.id} />,
              },
            ]
          : []),
        ...(canSeePrices
          ? [
              {
                key: "prices",
                label: t("prices.plans"),
                render: (hotel: Hotel) => <RatePlansTab hotelId={hotel.id} />,
              },
              {
                key: "policies",
                label: t("policies.tab"),
                render: (hotel: Hotel) => <PoliciesTab hotelId={hotel.id} />,
              },
              {
                key: "calculator",
                label: t("prices.calculator"),
                render: (hotel: Hotel) => <CalculatorTab hotelId={hotel.id} />,
              },
            ]
          : []),
        ...(canSeeServices
          ? [
              {
                key: "services",
                label: t("services.services"),
                render: (hotel: Hotel) => <HotelServicesTab hotelId={hotel.id} />,
              },
            ]
          : []),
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
        {
          key: "tourist-tax",
          label: t("invoices.touristTax"),
          render: (hotel) => <TouristTaxTab hotelId={hotel.id} />,
        },
        {
          key: "booking",
          label: t("booking.tab"),
          render: (hotel) => <BookingPageTab hotelId={hotel.id} />,
        },
        { key: "outlets", label: t("hotels.outlets"), render: (hotel) => <OutletsTab hotelId={hotel.id} /> },
      ]}
    />
  );
}
