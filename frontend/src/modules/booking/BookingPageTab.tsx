import {
  Alert,
  Anchor,
  Button,
  Checkbox,
  Group,
  Loader,
  NumberInput,
  Stack,
  Switch,
  Text,
  TextInput,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { ActiveBadge } from "../../crud/ActiveBadge";
import { FormModal } from "../../crud/FormModal";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { type BookingPageState, fetchBookingPage, saveBookingPage } from "./api";

const addressOf = (slug: string) => `${globalThis.location.origin}/book/${slug}`;

/** Settings of the public page where guests ask for a room. */
export function BookingPageTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const canManage = usePermissions()("properties.manage");
  const [editing, setEditing] = useState(false);
  const { data, error } = useQuery({
    queryKey: ["booking-page", hotelId],
    queryFn: () => fetchBookingPage(hotelId),
  });
  if (error) {
    return (
      <Alert color="red" role="alert">
        {errorMessage(error)}
      </Alert>
    );
  }
  if (!data) return <Loader />;
  const { page, plans } = data;
  const shown = plans.filter(({ id }) => page?.rate_plans?.includes(id));
  return (
    <Stack align="flex-start">
      <Text size="sm" c="dimmed">
        {t("booking.intro")}
      </Text>
      {page && (
        <Stack gap="xs">
          <Group>
            <Text>{t("booking.page")}</Text>
            <ActiveBadge active={!!page.is_open} />
          </Group>
          <Text>
            {t("booking.address")}:{" "}
            {page.is_open ? (
              <Anchor href={addressOf(page.slug)} target="_blank">
                {addressOf(page.slug)}
              </Anchor>
            ) : (
              addressOf(page.slug)
            )}
          </Text>
          <Text>{`${t("booking.plans")}: ${shown.map(({ name }) => name).join(", ") || "—"}`}</Text>
          <Text>{`${t("booking.holdDays")}: ${page.hold_days}`}</Text>
          <Text>{`${t("booking.notifyEmail")}: ${page.notify_email || "—"}`}</Text>
          <Text>{`${t("booking.privacyUrl")}: ${page.privacy_url || "—"}`}</Text>
        </Stack>
      )}
      {canManage && (
        <Button variant={page ? "default" : "filled"} onClick={() => setEditing(true)}>
          {page ? t("crud.edit") : t("booking.setUp")}
        </Button>
      )}
      {editing && <SettingsForm hotelId={hotelId} state={data} onClose={() => setEditing(false)} />}
    </Stack>
  );
}

interface SettingsFormProps {
  hotelId: string;
  state: BookingPageState;
  onClose: () => void;
}

function SettingsForm({ hotelId, state: { page, plans }, onClose }: SettingsFormProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      is_open: page?.is_open ?? true,
      slug: page?.slug ?? "",
      rate_plans: page?.rate_plans ?? [],
      hold_days: (page?.hold_days ?? 2) as number | string,
      notify_email: page?.notify_email ?? "",
      privacy_url: page?.privacy_url ?? "",
    },
    validate: {
      slug: (value) => (value.trim() ? null : t("validation.required")),
      hold_days: (value) => (value === "" ? t("validation.required") : null),
    },
  });
  return (
    <FormModal
      title={t("booking.tab")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        saveBookingPage(hotelId, {
          ...values,
          slug: values.slug.trim(),
          hold_days: Number(values.hold_days),
        })
      }
    >
      <Switch label={t("booking.isOpen")} {...form.getInputProps("is_open", { type: "checkbox" })} />
      <TextInput
        label={t("booking.address")}
        description={t("booking.addressHint", { address: addressOf(form.values.slug || "…") })}
        required
        maxLength={60}
        {...form.getInputProps("slug")}
      />
      <Checkbox.Group
        label={t("booking.plans")}
        description={t("booking.plansHint")}
        {...form.getInputProps("rate_plans")}
      >
        <Stack gap="xs" mt="xs">
          {plans.map(({ id, name }) => (
            <Checkbox key={id} value={id} label={name} />
          ))}
          {plans.length === 0 && <Text size="sm">{t("booking.noPlans")}</Text>}
        </Stack>
      </Checkbox.Group>
      <NumberInput
        label={t("booking.holdDays")}
        description={t("booking.holdDaysHint")}
        required
        min={1}
        max={14}
        allowDecimal={false}
        {...form.getInputProps("hold_days")}
      />
      <TextInput
        type="email"
        label={t("booking.notifyEmail")}
        description={t("booking.notifyEmailHint")}
        {...form.getInputProps("notify_email")}
      />
      <TextInput
        type="url"
        label={t("booking.privacyUrl")}
        description={t("booking.privacyUrlHint")}
        placeholder="https://"
        {...form.getInputProps("privacy_url")}
      />
    </FormModal>
  );
}
