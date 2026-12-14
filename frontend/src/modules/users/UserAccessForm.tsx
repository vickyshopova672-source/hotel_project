import { Alert, Center, Loader, Modal, MultiSelect, Select, Switch } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useCompanyOptions, useHotelOptions } from "../organizations/options";
import { fetchUserAccess, saveUserAccess, type User, type UserAccess } from "./api";

interface UserAccessFormProps {
  user: User;
  onClose: () => void;
}

/** Employer, and the companies and hotels the user works with. */
export function UserAccessForm({ user, onClose }: UserAccessFormProps) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { data, error } = useQuery({
    queryKey: ["users", "access", user.id],
    queryFn: () => fetchUserAccess(user.id),
    gcTime: 0, // always start from the current state
  });
  if (data) return <LoadedForm user={user} access={data} onClose={onClose} />;
  return (
    <Modal opened onClose={onClose} title={t("users.accessTitle", { name: user.full_name })}>
      {error ? (
        <Alert color="red">{errorMessage(error)}</Alert>
      ) : (
        <Center p="lg">
          <Loader />
        </Center>
      )}
    </Modal>
  );
}

function LoadedForm({ user, access, onClose }: UserAccessFormProps & { access: UserAccess }) {
  const { t } = useTranslation();
  const companyOptions = useCompanyOptions();
  const hotelOptions = useHotelOptions();
  const form = useForm<UserAccess>({ initialValues: access });
  const { full_access: full, employer } = form.values;
  return (
    <FormModal
      title={t("users.accessTitle", { name: user.full_name })}
      form={form}
      onClose={onClose}
      onSubmit={(values) => saveUserAccess(user.id, values)}
    >
      <Select
        label={t("users.employer")}
        description={t("users.employerHint")}
        clearable
        searchable
        data={companyOptions}
        {...form.getInputProps("employer")}
      />
      <Switch
        label={t("users.fullAccess")}
        description={t("users.fullAccessHint")}
        {...form.getInputProps("full_access", { type: "checkbox" })}
      />
      {!full && (
        <>
          <MultiSelect
            label={t("users.otherCompanies")}
            description={t("users.otherCompaniesHint")}
            searchable
            data={companyOptions.filter((option) => option.value !== employer)}
            {...form.getInputProps("companies")}
            value={form.values.companies.filter((id) => id !== employer)}
          />
          <MultiSelect
            label={t("users.hotels")}
            description={t("users.hotelsHint")}
            searchable
            data={hotelOptions}
            {...form.getInputProps("properties")}
          />
        </>
      )}
    </FormModal>
  );
}
