import { MultiSelect, Select, SimpleGrid, Switch, TextInput } from "@mantine/core";
import { isEmail, isNotEmpty, useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useCurrentUser } from "../../auth/hooks";
import { FormModal } from "../../crud/FormModal";
import { type Language, LANGUAGES } from "../../i18n";
import { createUser, fetchAssignableRoles, type User, usersResource } from "./api";
import { TemporaryPasswordInput } from "./TemporaryPasswordInput";

interface UserFormProps {
  user: User | null;
  onClose: () => void;
}

export function UserForm({ user, onClose }: UserFormProps) {
  const { t } = useTranslation();
  const { data: currentUser } = useCurrentUser();
  // Nobody changes their own rights; the superadmin has all of them anyway.
  const canChangeAccess = !user || (user.id !== currentUser?.id && !user.is_superadmin);

  const { data: assignable = [] } = useQuery({
    queryKey: ["users", "assignable-roles"],
    queryFn: fetchAssignableRoles,
    enabled: canChangeAccess,
  });
  const roles = new Map([...assignable, ...(user?.roles ?? [])].map((role) => [role.id, role.name]));

  const form = useForm({
    initialValues: {
      email: user?.email ?? "",
      first_name: user?.first_name ?? "",
      last_name: user?.last_name ?? "",
      phone: user?.phone ?? "",
      language: (user?.language ?? "bg") as Language,
      is_active: user?.is_active ?? true,
      role_ids: user?.roles.map((role) => role.id) ?? [],
      password: "",
    },
    validate: {
      email: isEmail(t("validation.email")),
      first_name: isNotEmpty(t("validation.required")),
      last_name: isNotEmpty(t("validation.required")),
      password: (value) => (user || value ? null : t("validation.required")),
    },
  });

  return (
    <FormModal
      title={user ? t("users.editTitle", { name: user.full_name }) : t("users.create")}
      form={form}
      onClose={onClose}
      onSubmit={({ password, role_ids, is_active, ...profile }) => {
        if (!user) return createUser({ ...profile, is_active, role_ids, password });
        return usersResource.update(user.id, canChangeAccess ? { ...profile, is_active, role_ids } : profile);
      }}
    >
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TextInput
          label={t("fields.first_name")}
          required
          data-autofocus
          {...form.getInputProps("first_name")}
        />
        <TextInput label={t("fields.last_name")} required {...form.getInputProps("last_name")} />
        <TextInput label={t("fields.email")} type="email" required {...form.getInputProps("email")} />
        <TextInput label={t("fields.phone")} {...form.getInputProps("phone")} />
      </SimpleGrid>
      <Select
        label={t("fields.language")}
        allowDeselect={false}
        data={LANGUAGES.map((language) => ({ value: language, label: t(`languages.${language}`) }))}
        {...form.getInputProps("language")}
      />
      {canChangeAccess && (
        <>
          <MultiSelect
            label={t("fields.roles")}
            description={t("users.rolesHint")}
            searchable
            data={[...roles].map(([value, label]) => ({ value, label }))}
            {...form.getInputProps("role_ids")}
          />
          <Switch
            label={t("fields.is_active")}
            description={t("users.activeHint")}
            {...form.getInputProps("is_active", { type: "checkbox" })}
          />
        </>
      )}
      {!user && <TemporaryPasswordInput {...form.getInputProps("password")} />}
    </FormModal>
  );
}
