import { Group, NumberInput, Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useDebouncedValue } from "@mantine/hooks";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { FormModal } from "../../crud/FormModal";
import { useLabels } from "../../i18n/useLabels";
import { PolicySelect } from "../pricing/PolicySelect";
import { emptyStayFields, StayFields, stayInput } from "../pricing/StayFields";
import { findRooms, type Reservation, type ReservedRoom, reservedRooms, ROOM_OFFERS_KEY } from "./api";

interface ReservedRoomFormProps {
  reservation: Reservation;
  /** Null when adding a room. */
  room: ReservedRoom | null;
  onClose: () => void;
}

const unique = (options: { value: string; label: string }[]) => [
  ...new Map(options.map((option) => [option.value, option])).values(),
];

/** Dates, guests, room type, plan and agreed price. Shows what the price list says while changing. */
export function ReservedRoomForm({ reservation, room, onClose }: ReservedRoomFormProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const canSetPrice = usePermissions()("reservations.price");
  const required = t("validation.required");
  const chosenPolicy = room?.policy_reason ? (room.policy ?? "") : "";
  const form = useForm({
    initialValues: {
      arrival: room?.arrival ?? reservation.arrival,
      departure: room?.departure ?? reservation.departure,
      adults: (room?.adults ?? 2) as number | string,
      children_ages: (room?.children_ages ?? []) as (number | string)[],
      room_type: room?.room_type ?? (null as string | null),
      rate_plan: room?.rate_plan ?? (null as string | null),
      // Only an exception is shown as chosen; "" is the policy of the plan.
      policy: chosenPolicy,
      policy_reason: room?.policy_reason ?? "",
      manual_price: (room?.manual_price ?? "") as number | string,
      manual_price_reason: room?.manual_price_reason ?? "",
    },
    validate: (values) => ({
      ...emptyStayFields(values, required),
      ...(!values.room_type && { room_type: required }),
      ...(!values.rate_plan && { rate_plan: required }),
      ...(values.manual_price !== "" &&
        !values.manual_price_reason.trim() && { manual_price_reason: required }),
      ...(values.policy && !values.policy_reason.trim() && { policy_reason: required }),
    }),
  });
  const { values } = form;
  const arrived = room?.status === "checked_in";
  const hasManualPrice = values.manual_price !== "";

  const complete = Object.keys(emptyStayFields(values, required)).length === 0;
  const [stay] = useDebouncedValue(JSON.stringify(stayInput(values)), 300);
  const { data: offers = [] } = useQuery({
    queryKey: [ROOM_OFFERS_KEY, reservation.property, room?.id, stay],
    queryFn: () =>
      findRooms({
        ...(JSON.parse(stay) as ReturnType<typeof stayInput>),
        property: reservation.property,
        reserved_room: room?.id ?? null,
      }),
    enabled: complete,
    placeholderData: keepPreviousData,
  });
  const types = offers.map((offer) => ({ value: offer.room_type, label: offer.room_type_name }));
  const plans = offers.map((offer) => ({ value: offer.rate_plan, label: offer.rate_plan_name }));
  // The current ones may have been deactivated since.
  if (room) {
    types.unshift({ value: room.room_type, label: room.room_type_name });
    plans.unshift({ value: room.rate_plan, label: room.rate_plan_name });
  }
  const offer = offers.find(
    ({ room_type, rate_plan }) => room_type === values.room_type && rate_plan === values.rate_plan,
  );

  return (
    <FormModal
      title={room ? t("reservations.editRoom") : t("reservations.addRoom")}
      form={form}
      onClose={onClose}
      onSubmit={({
        manual_price,
        manual_price_reason,
        policy,
        policy_reason,
        room_type,
        rate_plan,
        ...rest
      }) => {
        const input = {
          ...stayInput(rest),
          reservation: reservation.id,
          room_type: room_type ?? "",
          rate_plan: rate_plan ?? "",
          ...(canSetPrice && {
            manual_price: manual_price === "" ? null : String(manual_price),
            manual_price_reason: manual_price === "" ? "" : manual_price_reason,
          }),
          // Untouched, it is not sent: the terms agreed with the client stay as they are.
          ...(policy !== chosenPolicy && { policy: policy || null }),
          ...(policy && { policy_reason }),
        };
        return room ? reservedRooms.update(room.id, input) : reservedRooms.create(input);
      }}
    >
      <Group align="flex-end">
        <StayFields form={form} arrived={arrived} />
      </Group>
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <Select
          label={t("fields.room_type")}
          required
          disabled={arrived}
          data={unique(types)}
          {...form.getInputProps("room_type")}
        />
        <Select
          label={t("fields.rate_plan")}
          required
          disabled={arrived}
          data={unique(plans)}
          {...form.getInputProps("rate_plan")}
        />
      </SimpleGrid>
      {offer && (
        <div aria-live="polite">
          <Text size="sm">
            {offer.total === null
              ? offer.problems.join(" ")
              : t("reservations.listPrice", { price: formatMoney(offer.total) })}
            {" · "}
            {offer.free > 0 ? t("reservations.free", { total: offer.free }) : t("reservations.noneFree")}
          </Text>
          {offer.amenities.length > 0 && <Text size="sm">{offer.amenities.join(" · ")}</Text>}
          {offer.full_price_for && (
            <Text size="sm" c="orange.8">
              {t("prices.fullPriceFor", { total: offer.full_price_for })}
            </Text>
          )}
          {room && (
            <Text size="xs" c="dimmed">
              {t("reservations.agreedNightsHint")}
            </Text>
          )}
        </div>
      )}
      {canSetPrice && !arrived && (
        <>
          <PolicySelect
            hotelId={reservation.property}
            label={t("policies.policy")}
            description={t("reservations.policyHint")}
            usual={t("policies.usualOfPlan")}
            usualConditions={room && !chosenPolicy ? room.conditions : offer?.conditions}
            {...form.getInputProps("policy")}
          />
          {values.policy && (
            <TextInput
              label={t("fields.policy_reason")}
              required
              maxLength={200}
              {...form.getInputProps("policy_reason")}
            />
          )}
        </>
      )}
      {canSetPrice && (
        <SimpleGrid cols={{ base: 1, xs: 2 }}>
          <NumberInput
            label={t("fields.manual_price")}
            description={t("reservations.manualPriceHint")}
            min={0}
            max={99999999}
            decimalScale={2}
            allowNegative={false}
            suffix=" €"
            {...form.getInputProps("manual_price")}
          />
          <TextInput
            label={t("fields.manual_price_reason")}
            description={t("reservations.manualReasonHint")}
            required={hasManualPrice}
            disabled={!hasManualPrice}
            maxLength={200}
            {...form.getInputProps("manual_price_reason")}
          />
        </SimpleGrid>
      )}
    </FormModal>
  );
}
