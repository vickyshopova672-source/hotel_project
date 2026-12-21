import { Avatar, Badge, Group, Menu, Text, UnstyledButton } from "@mantine/core";
import { IconDeviceMobile, IconKey, IconLogout } from "@tabler/icons-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { CHANGE_PASSWORD_PATH, TWO_FACTOR_PATH } from "../auth/guards";
import { useCurrentUser, useLogout } from "../auth/hooks";

export function UserMenu() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: user } = useCurrentUser();
  const logout = useLogout();

  if (!user) return null;
  const initials = `${user.first_name.charAt(0)}${user.last_name.charAt(0)}`.toUpperCase();

  return (
    <Menu position="bottom-end" width={220}>
      <Menu.Target>
        <UnstyledButton aria-label={t("user.menu")}>
          <Group gap="xs">
            <Avatar color="teal" radius="xl" size="sm">
              {initials}
            </Avatar>
            <Text size="sm" fw={500} visibleFrom="sm">
              {user.full_name}
            </Text>
          </Group>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>
          {user.email}
          {user.is_superadmin && (
            <Badge size="xs" ml="xs" variant="light">
              {t("user.superadmin")}
            </Badge>
          )}
        </Menu.Label>
        <Menu.Item leftSection={<IconKey size={16} />} onClick={() => navigate(CHANGE_PASSWORD_PATH)}>
          {t("user.changePassword")}
        </Menu.Item>
        <Menu.Item leftSection={<IconDeviceMobile size={16} />} onClick={() => navigate(TWO_FACTOR_PATH)}>
          {t("twoFactor.title")}
        </Menu.Item>
        <Menu.Item
          color="red"
          leftSection={<IconLogout size={16} />}
          onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
        >
          {t("user.logout")}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}
