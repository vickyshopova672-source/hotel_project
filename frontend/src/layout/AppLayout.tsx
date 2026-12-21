import { AppShell, Burger, Group, NavLink, Text } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useLocation } from "react-router";

import { useCurrentUser } from "../auth/hooks";
import { usePermissions } from "../auth/permissions";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { NAV_ITEMS } from "./navigation";
import { UserMenu } from "./UserMenu";

export function AppLayout() {
  const { t } = useTranslation();
  const [opened, { toggle, close }] = useDisclosure();
  const location = useLocation();
  const { data: user } = useCurrentUser();
  const can = usePermissions();
  // While a password change is required, only that page is usable.
  const locked = user?.must_change_password ?? false;

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: "sm", collapsed: { mobile: !opened, desktop: locked } }}
      padding="lg"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="sm">
            {!locked && <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />}
            <Text fw={700} c="teal.8">
              {t("app.name")}
            </Text>
          </Group>
          <Group gap="md">
            <LanguageSwitcher />
            <UserMenu />
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        {NAV_ITEMS.filter((item) => !item.permission || [item.permission].flat().some(can)).map((item) => (
          <NavLink
            key={item.path}
            component={Link}
            to={item.path}
            label={t(item.label)}
            leftSection={<item.icon size={18} stroke={1.6} />}
            active={item.path === "/" ? location.pathname === "/" : location.pathname.startsWith(item.path)}
            onClick={close}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main bg="gray.0">
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
