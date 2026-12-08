import { type Icon, IconLayoutDashboard } from "@tabler/icons-react";

import type { Messages } from "../i18n/locales/bg";

export interface NavItem {
  path: string;
  label: `nav.${keyof Messages["nav"]}`;
  icon: Icon;
}

/** Main menu. Each module adds its entry here. */
export const NAV_ITEMS: NavItem[] = [{ path: "/", label: "nav.dashboard", icon: IconLayoutDashboard }];
