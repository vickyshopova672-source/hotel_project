import { Badge, Group } from "@mantine/core";
import { IconBuildingBank, IconDeviceMobileOff, IconKey, IconLockOpen } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useCurrentUser } from "../../auth/hooks";
import { ConfirmModal } from "../../crud/ConfirmModal";
import type { Column } from "../../crud/DataTable";
import { ResourcePage, type RowAction } from "../../crud/ResourcePage";
import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { resetTwoFactor, unlockUser, type User, usersResource } from "./api";
import { UserAccessForm } from "./UserAccessForm";
import { ResetPasswordForm } from "./ResetPasswordForm";
import { UserForm } from "./UserForm";

export function UsersPage() {
  const { t } = useTranslation();
  const { formatDateTime } = useLabels();
  const { data: currentUser } = useCurrentUser();
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [accessFor, setAccessFor] = useState<User | null>(null);
  const [twoFactorOf, setTwoFactorOf] = useState<User | null>(null);
  const removeTwoFactor = useAction((user: User) => resetTwoFactor(user.id), {
    successMessage: t("users.twoFactorRemoved"),
    onSuccess: () => setTwoFactorOf(null),
  });
  const unlock = useAction((user: User) => unlockUser(user.id), { successMessage: t("users.unlocked") });

  const columns: Column<User>[] = [
    { key: "name", header: t("users.name"), sortBy: "last_name", render: (user) => user.full_name },
    { key: "email", header: t("fields.email"), sortBy: "email", render: (user) => user.email },
    { key: "roles", header: t("fields.roles"), render: (user) => <Roles user={user} /> },
    {
      key: "status",
      header: t("users.status"),
      sortBy: "is_active",
      render: (user) => <Status user={user} />,
    },
    {
      key: "last_login",
      header: t("fields.last_login"),
      sortBy: "last_login",
      render: (user) => formatDateTime(user.last_login),
    },
  ];

  const isProtected = (user: User) => user.is_superadmin || user.id === currentUser?.id;

  const extraActions = (user: User): RowAction[] => {
    const actions: RowAction[] = [];
    if (!isProtected(user)) {
      actions.push({
        label: t("users.access"),
        icon: <IconBuildingBank size={16} />,
        onClick: () => setAccessFor(user),
      });
      actions.push({
        label: t("users.resetPassword"),
        icon: <IconKey size={16} />,
        onClick: () => setResetFor(user),
      });
      if (user.has_two_factor) {
        actions.push({
          label: t("users.removeTwoFactor"),
          icon: <IconDeviceMobileOff size={16} />,
          onClick: () => setTwoFactorOf(user),
        });
      }
    }
    if (user.is_locked) {
      actions.push({
        label: t("users.unlock"),
        icon: <IconLockOpen size={16} />,
        onClick: () => unlock.mutate(user),
      });
    }
    return actions;
  };

  return (
    <>
      <ResourcePage
        resource={usersResource}
        title={t("nav.users")}
        createLabel={t("users.create")}
        columns={columns}
        nameOf={(user) => user.full_name}
        renderForm={(user, onClose) => <UserForm user={user} onClose={onClose} />}
        canDelete={(user) => !isProtected(user)}
        extraActions={extraActions}
      />
      {accessFor && <UserAccessForm user={accessFor} onClose={() => setAccessFor(null)} />}
      {twoFactorOf && (
        <ConfirmModal
          title={t("users.removeTwoFactor")}
          message={t("users.removeTwoFactorHint", { name: twoFactorOf.full_name })}
          confirmLabel={t("users.removeTwoFactor")}
          loading={removeTwoFactor.isPending}
          onConfirm={() => removeTwoFactor.mutate(twoFactorOf)}
          onClose={() => setTwoFactorOf(null)}
        />
      )}
      {resetFor && <ResetPasswordForm user={resetFor} onClose={() => setResetFor(null)} />}
    </>
  );
}

function Roles({ user }: { user: User }) {
  const { t } = useTranslation();
  if (user.is_superadmin)
    return (
      <Badge tt="none" miw="max-content">
        {t("user.superadmin")}
      </Badge>
    );
  return (
    <Group gap={4}>
      {user.roles.map((role) => (
        <Badge key={role.id} variant="light" tt="none" miw="max-content">
          {role.name}
        </Badge>
      ))}
    </Group>
  );
}

function Status({ user }: { user: User }) {
  const { t } = useTranslation();
  const [color, text] = user.is_locked
    ? ["red", t("users.statusLocked")]
    : user.is_active
      ? ["teal", t("users.statusActive")]
      : ["gray", t("users.statusInactive")];
  return (
    <Badge variant="dot" color={color} tt="none" miw="max-content">
      {text}
    </Badge>
  );
}
