import {
  type Icon,
  IconClipboardList,
  IconLayoutDashboard,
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
  { path: "/users", label: "nav.users", icon: IconUsers, permission: "users.view" },
  { path: "/roles", label: "nav.roles", icon: IconShieldLock, permission: "roles.view" },
  { path: "/audit", label: "nav.audit", icon: IconClipboardList, permission: "audit.view" },
];
