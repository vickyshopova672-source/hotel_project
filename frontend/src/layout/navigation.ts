import {
  type Icon,
  IconBed,
  IconBuildingBank,
  IconClipboardList,
  IconLayoutDashboard,
  IconListDetails,
  IconShieldLock,
  IconUsers,
} from "@tabler/icons-react";

import type { Messages } from "../i18n/locales/bg";

export interface NavItem {
  path: string;
  label: `nav.${keyof Messages["nav"]}`;
  icon: Icon;
  /** Shown only to users with this permission. */
  permission?: string;
}

/** Main menu. Each module adds its entry here. */
export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "nav.dashboard", icon: IconLayoutDashboard },
  { path: "/hotels", label: "nav.hotels", icon: IconBed, permission: "properties.view" },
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
