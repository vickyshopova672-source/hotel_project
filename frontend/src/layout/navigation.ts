import {
  type Icon,
  IconBed,
  IconBuildingBank,
  IconCalendarCheck,
  IconChartBar,
  IconLayoutGrid,
  IconClipboardList,
  IconFileExport,
  IconFileInvoice,
  IconId,
  IconLayoutDashboard,
  IconListDetails,
  IconShieldLock,
  IconTruckDelivery,
  IconUserHeart,
  IconUsers,
} from "@tabler/icons-react";

import type { Messages } from "../i18n/locales/bg";

export interface NavItem {
  path: string;
  label: `nav.${keyof Messages["nav"]}`;
  icon: Icon;
  /** Shown only to users with this permission, or with one of these. */
  permission?: string | string[];
}

/** Main menu. Each module adds its entry here. */
export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "nav.dashboard", icon: IconLayoutDashboard },
  {
    path: "/room-chart",
    label: "nav.roomChart",
    icon: IconLayoutGrid,
    permission: "reservations.view",
  },
  {
    path: "/reservations",
    label: "nav.reservations",
    icon: IconCalendarCheck,
    permission: "reservations.view",
  },
  { path: "/guests", label: "nav.guests", icon: IconId, permission: "guests.view" },
  { path: "/esti", label: "nav.esti", icon: IconFileExport, permission: "guests.esti" },
  { path: "/invoices", label: "nav.invoices", icon: IconFileInvoice, permission: "invoices.view" },
  {
    path: "/reports",
    label: "nav.reports",
    icon: IconChartBar,
    permission: ["reports.view", "reports.finance"],
  },
  { path: "/hotels", label: "nav.hotels", icon: IconBed, permission: "properties.view" },
  { path: "/clients", label: "nav.clients", icon: IconUserHeart, permission: "clients.view" },
  { path: "/suppliers", label: "nav.suppliers", icon: IconTruckDelivery, permission: "suppliers.view" },
  { path: "/companies", label: "nav.companies", icon: IconBuildingBank, permission: "companies.view" },
  {
    path: "/nomenclatures",
    label: "nav.nomenclatures",
    icon: IconListDetails,
    permission: "nomenclatures.view",
  },
  { path: "/users", label: "nav.users", icon: IconUsers, permission: "users.view" },
  { path: "/roles", label: "nav.roles", icon: IconShieldLock, permission: "roles.view" },
  { path: "/audit", label: "nav.audit", icon: IconClipboardList, permission: "audit.view" },
];
