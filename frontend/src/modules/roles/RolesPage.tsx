import { Text, Textarea, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { createRole, type Role, rolesResource, updateRole } from "./api";
import { PermissionPicker } from "./PermissionPicker";

export function RolesPage() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const columns: Column<Role>[] = [
    { key: "name", header: t("fields.name"), sortBy: "name", render: (role) => role.name },
    { key: "description", header: t("fields.description"), render: (role) => role.description },
    {
      key: "permissions",
      header: t("fields.permissions"),
      render: (role) => <Text size="sm">{formatValue(role.permissions)}</Text>,
    },
    { key: "users", header: t("nav.users"), sortBy: "user_count", render: (role) => role.user_count },
  ];
  return (
    <ResourcePage
      resource={rolesResource}
      title={t("nav.roles")}
      createLabel={t("roles.create")}
      columns={columns}
      nameOf={(role) => role.name}
      renderForm={(role, onClose) => <RoleForm role={role} onClose={onClose} />}
    />
  );
}

function RoleForm({ role, onClose }: { role: Role | null; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      name: role?.name ?? "",
      description: role?.description ?? "",
      permissions: role?.permissions ?? [],
    },
    validate: { name: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={role ? t("roles.editTitle", { name: role.name }) : t("roles.create")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => (role ? updateRole(role.id, values) : createRole(values))}
    >
      <TextInput label={t("fields.name")} required data-autofocus {...form.getInputProps("name")} />
      <Textarea label={t("fields.description")} autosize minRows={2} {...form.getInputProps("description")} />
      <PermissionPicker {...form.getInputProps("permissions")} />
    </FormModal>
  );
}
