import { Select, SimpleGrid, TextInput } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { useCountryOptions } from "../nomenclatures/options";

export interface ContactValues {
  country: string;
  city: string;
  postal_code: string;
  address: string;
  phone: string;
  email: string;
  website: string;
}

export function contactValues(record: Partial<ContactValues> | null): ContactValues {
  return {
    country: record?.country ?? "BG",
    city: record?.city ?? "",
    postal_code: record?.postal_code ?? "",
    address: record?.address ?? "",
    phone: record?.phone ?? "",
    email: record?.email ?? "",
    website: record?.website ?? "",
  };
}

/** People type "www.hotel.bg"; the backend wants a full address. */
export function withFullWebsite<T extends ContactValues>(values: T): T {
  const website = values.website.trim();
  const full = website && !/^https?:\/\//i.test(website) ? `https://${website}` : website;
  return { ...values, website: full };
}

/** Address and contacts, shared by companies and hotels. */
export function ContactFields<T extends ContactValues>({ form }: { form: UseFormReturnType<T> }) {
  const { t } = useTranslation();
  const countries = useCountryOptions();
  return (
    <>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Select
          label={t("fields.country")}
          required
          searchable
          allowDeselect={false}
          data={countries}
          {...form.getInputProps("country")}
        />
        <TextInput label={t("fields.city")} {...form.getInputProps("city")} />
        <TextInput label={t("fields.postal_code")} {...form.getInputProps("postal_code")} />
      </SimpleGrid>
      <TextInput label={t("fields.address")} {...form.getInputProps("address")} />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <TextInput label={t("fields.phone")} {...form.getInputProps("phone")} />
        <TextInput label={t("fields.email")} type="email" {...form.getInputProps("email")} />
        <TextInput label={t("fields.website")} {...form.getInputProps("website")} />
      </SimpleGrid>
    </>
  );
}
