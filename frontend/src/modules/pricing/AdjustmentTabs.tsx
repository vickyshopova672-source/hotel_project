import { NumberInput, SegmentedControl, Select, SimpleGrid, Stack, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm, type UseFormReturnType } from "@mantine/form";
import { useTranslation } from "react-i18next";

import type { Column } from "../../crud/DataTable";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { useAgeGroupOptions } from "../nomenclatures/options";
import { useRoomTypes } from "../rooms/options";
import {
  type ChildDiscount,
  childDiscounts,
  type ExtraPersonCharge,
  extraPersonCharges,
  type OccupancyDiscount,
  occupancyDiscounts,
} from "./api";

type Adjustment = OccupancyDiscount | ExtraPersonCharge | ChildDiscount;
interface TabProps {
  planId: string;
  hotelId: string;
}

// --------------------------------------------------------------------------
// What discounts and charges have in common
// --------------------------------------------------------------------------
const commonValues = (record: Adjustment | null) => ({
  room_type: record?.room_type ?? null,
  mode: record?.mode ?? ("amount" as const),
  value: (record ? Number(record.value) : "") as number | string,
  valid_from: record?.valid_from ?? "",
  valid_to: record?.valid_to ?? "",
});
type CommonValues = ReturnType<typeof commonValues>;

const commonInput = (values: CommonValues) => ({
  room_type: values.room_type,
  mode: values.mode,
  value: String(values.value),
  valid_from: values.valid_from || null,
  valid_to: values.valid_to || null,
});

function useAdjustmentText(hotelId: string) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const { options: types } = useRoomTypes(hotelId);
  return {
    typeName: (record: Adjustment) =>
      record.room_type
        ? (types.find(({ value }) => value === record.room_type)?.label ?? "")
        : t("prices.allTypes"),
    amount: (record: Adjustment) =>
      record.mode === "percent" ? `${Number(record.value)}%` : formatMoney(record.value),
    period: (record: Adjustment) => {
      if (!record.valid_from) return t("prices.wholeYear");
      const end = record.valid_to ? formatDate(record.valid_to) : t("services.untilChanged");
      return `${formatDate(record.valid_from)} – ${end}`;
    },
  };
}

function useCommonColumns<T extends Adjustment>(hotelId: string): { first: Column<T>; last: Column<T>[] } {
  const { t } = useTranslation();
  const text = useAdjustmentText(hotelId);
  return {
    first: {
      key: "type",
      header: t("fields.room_type"),
      sortBy: "room_type__name",
      render: text.typeName,
    },
    last: [
      { key: "value", header: t("prices.perNight"), sortBy: "value", render: text.amount },
      { key: "period", header: t("prices.period"), sortBy: "valid_from", render: text.period },
    ],
  };
}

function CommonFields<V extends CommonValues>({
  form,
  hotelId,
  percentOfPlace = false,
}: {
  form: UseFormReturnType<V>;
  hotelId: string;
  /** The percent is of the price of one regular place and not of the whole room. */
  percentOfPlace?: boolean;
}) {
  const { t } = useTranslation();
  const modes = useChoices("mode").map((mode) =>
    percentOfPlace && mode.value === "percent" ? { ...mode, label: t("prices.percentMode") } : mode,
  );
  const { options: types } = useRoomTypes(hotelId);
  const isPercent = form.values.mode === "percent";
  return (
    <>
      <Select
        label={t("fields.room_type")}
        placeholder={t("prices.allTypes")}
        clearable
        data={types}
        {...form.getInputProps("room_type")}
      />
      <SegmentedControl aria-label={t("fields.mode")} data={modes} {...form.getInputProps("mode")} />
      <NumberInput
        label={
          isPercent
            ? t(percentOfPlace ? "prices.percentOfPlace" : "prices.percentOfRoom")
            : t("prices.amountPerNight")
        }
        required
        min={0}
        max={isPercent ? 100 : 99999999}
        decimalScale={2}
        allowNegative={false}
        suffix={isPercent ? " %" : " €"}
        {...form.getInputProps("value")}
      />
      <SimpleGrid cols={2}>
        <TextInput type="date" label={t("fields.valid_from")} {...form.getInputProps("valid_from")} />
        <TextInput type="date" label={t("fields.valid_to")} {...form.getInputProps("valid_to")} />
      </SimpleGrid>
      <Text size="sm" c="dimmed">
        {t("prices.preciseHint")}
      </Text>
    </>
  );
}

// --------------------------------------------------------------------------
// Guests above the regular places
// --------------------------------------------------------------------------
export function ExtraChargesTab({ planId, hotelId }: TabProps) {
  const { t } = useTranslation();
  const ageGroups = useAgeGroupOptions();
  const { first, last } = useCommonColumns<ExtraPersonCharge>(hotelId);
  const ageGroupName = (record: ExtraPersonCharge) =>
    ageGroups.find(({ value }) => value === record.age_group)?.label ?? "";
  return (
    <Stack gap="xs">
      <ResourcePage
        resource={extraPersonCharges}
        filter={{ rate_plan: planId }}
        title={t("prices.extraCharges")}
        createLabel={t("prices.createCharge")}
        columns={[
          first,
          {
            key: "age",
            header: t("fields.age_group"),
            sortBy: "age_group__from_age",
            render: (record) => (
              <>
                {ageGroupName(record)}
                {!!record.free_guests && Number(record.value) > 0 && (
                  <Text size="xs" c="dimmed">
                    {t("prices.firstFree", { count: record.free_guests })}
                  </Text>
                )}
              </>
            ),
          },
          ...last,
        ]}
        nameOf={ageGroupName}
        renderForm={(charge, onClose) => (
          <ChargeForm charge={charge} planId={planId} hotelId={hotelId} onClose={onClose} />
        )}
      />
      <Text size="sm" c="dimmed">
        {t("prices.extraChargesHint")}
      </Text>
    </Stack>
  );
}

function ChargeForm(props: TabProps & { charge: ExtraPersonCharge | null; onClose: () => void }) {
  const { t } = useTranslation();
  const { charge, planId, hotelId, onClose } = props;
  const ageGroups = useAgeGroupOptions();
  const form = useForm({
    initialValues: {
      age_group: charge?.age_group ?? (null as string | null),
      free_guests: (charge?.free_guests ?? 0) as number | string,
      ...commonValues(charge),
    },
    validate: {
      age_group: isNotEmpty(t("validation.required")),
      value: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={charge ? t("prices.editCharge") : t("prices.createCharge")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = {
          ...commonInput(values),
          age_group: values.age_group ?? "",
          free_guests: Number(values.free_guests),
        };
        return charge
          ? extraPersonCharges.update(charge.id, input)
          : extraPersonCharges.create({ ...input, rate_plan: planId });
      }}
    >
      <Select
        label={t("fields.age_group")}
        description={t("prices.freeHint")}
        required
        data={ageGroups}
        {...form.getInputProps("age_group")}
      />
      <NumberInput
        label={t("fields.free_guests")}
        description={t("prices.freeGuestsHint")}
        min={0}
        max={50}
        allowDecimal={false}
        allowNegative={false}
        {...form.getInputProps("free_guests")}
      />
      <CommonFields form={form} hotelId={hotelId} />
    </FormModal>
  );
}

// --------------------------------------------------------------------------
// Fewer guests than the regular places
// --------------------------------------------------------------------------
export function DiscountsTab({ planId, hotelId }: TabProps) {
  const { t } = useTranslation();
  const { first, last } = useCommonColumns<OccupancyDiscount>(hotelId);
  return (
    <Stack gap="xs">
      <ResourcePage
        resource={occupancyDiscounts}
        filter={{ rate_plan: planId }}
        title={t("prices.discounts")}
        createLabel={t("prices.createDiscount")}
        columns={[
          first,
          {
            key: "guests",
            header: t("fields.guests"),
            sortBy: "guests",
            render: (discount) => discount.guests,
          },
          ...last,
        ]}
        nameOf={(discount) => t("prices.forGuests", { total: discount.guests })}
        renderForm={(discount, onClose) => (
          <DiscountForm discount={discount} planId={planId} hotelId={hotelId} onClose={onClose} />
        )}
      />
      <Text size="sm" c="dimmed">
        {t("prices.discountsHint")}
      </Text>
    </Stack>
  );
}

function DiscountForm(props: TabProps & { discount: OccupancyDiscount | null; onClose: () => void }) {
  const { t } = useTranslation();
  const { discount, planId, hotelId, onClose } = props;
  const form = useForm({
    initialValues: { guests: (discount?.guests ?? 1) as number | string, ...commonValues(discount) },
    validate: {
      guests: isNotEmpty(t("validation.required")),
      value: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={discount ? t("prices.editDiscount") : t("prices.createDiscount")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...commonInput(values), guests: Number(values.guests) };
        return discount
          ? occupancyDiscounts.update(discount.id, input)
          : occupancyDiscounts.create({ ...input, rate_plan: planId });
      }}
    >
      <NumberInput
        label={t("fields.guests")}
        description={t("prices.guestsHint")}
        required
        min={1}
        max={49}
        allowDecimal={false}
        {...form.getInputProps("guests")}
      />
      <CommonFields form={form} hotelId={hotelId} />
    </FormModal>
  );
}

// --------------------------------------------------------------------------
// Children on the regular places
// --------------------------------------------------------------------------
export function ChildDiscountsTab({ planId, hotelId }: TabProps) {
  const { t } = useTranslation();
  const ageGroups = useAgeGroupOptions();
  const { first, last } = useCommonColumns<ChildDiscount>(hotelId);
  const ageGroupName = (record: ChildDiscount) =>
    ageGroups.find(({ value }) => value === record.age_group)?.label ?? "";
  return (
    <Stack gap="xs">
      <ResourcePage
        resource={childDiscounts}
        filter={{ rate_plan: planId }}
        title={t("prices.childDiscounts")}
        createLabel={t("prices.createDiscount")}
        columns={[
          first,
          {
            key: "age",
            header: t("fields.age_group"),
            sortBy: "age_group__from_age",
            render: ageGroupName,
          },
          ...last,
        ]}
        nameOf={ageGroupName}
        renderForm={(discount, onClose) => (
          <ChildDiscountForm discount={discount} planId={planId} hotelId={hotelId} onClose={onClose} />
        )}
      />
      <Text size="sm" c="dimmed">
        {t("prices.childDiscountsHint")}
      </Text>
    </Stack>
  );
}

function ChildDiscountForm(props: TabProps & { discount: ChildDiscount | null; onClose: () => void }) {
  const { t } = useTranslation();
  const { discount, planId, hotelId, onClose } = props;
  const ageGroups = useAgeGroupOptions();
  const form = useForm({
    initialValues: {
      age_group: discount?.age_group ?? (null as string | null),
      ...commonValues(discount),
      mode: discount?.mode ?? ("percent" as const),
    },
    validate: {
      age_group: isNotEmpty(t("validation.required")),
      value: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={discount ? t("prices.editDiscount") : t("prices.createDiscount")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...commonInput(values), age_group: values.age_group ?? "" };
        return discount
          ? childDiscounts.update(discount.id, input)
          : childDiscounts.create({ ...input, rate_plan: planId });
      }}
    >
      <Select label={t("fields.age_group")} required data={ageGroups} {...form.getInputProps("age_group")} />
      <CommonFields form={form} hotelId={hotelId} percentOfPlace />
    </FormModal>
  );
}
