import { Alert, Anchor, Badge, NumberInput, Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { IconX } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { usePermissions } from "../../auth/permissions";
import { ListSelect } from "../../components/ListSelect";
import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { useAgeGroupOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { cancelCharge, type Charge, charges, fetchServiceOffers, type Reservation } from "./api";

/** Services and penalties: paid besides the nights. */
export function ChargesTab({ reservation }: { reservation: Reservation }) {
  const { t, i18n } = useTranslation();
  const { label, formatDate, formatMoney } = useLabels();
  const [cancelling, setCancelling] = useState<Charge | null>(null);
  const isOpen = (charge: Charge) => !charge.is_cancelled && !charge.is_invoiced;
  const textOf = (charge: Charge) =>
    (charge.translations as Record<string, string> | undefined)?.[i18n.language] || charge.description;
  return (
    <>
      <ResourcePage
        resource={charges}
        filter={{ reservation: reservation.id }}
        title={t("charges.title")}
        createLabel={t("charges.add")}
        columns={[
          { key: "day", header: t("fields.date"), sortBy: "day", render: (charge) => formatDate(charge.day) },
          {
            key: "description",
            header: t("fields.description"),
            sortBy: "description",
            render: (charge) => (
              <>
                {textOf(charge)}
                <Text size="xs" c="dimmed">
                  {[
                    charge.company_name,
                    charge.price_reason && t("reservations.agreed", { reason: charge.price_reason }),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </Text>
              </>
            ),
          },
          {
            key: "quantity",
            header: t("fields.quantity"),
            render: (charge) => `${Number(charge.quantity)} ${label("choices", `unit.${charge.unit}`)}`,
          },
          {
            key: "unit_price",
            header: t("fields.unit_price"),
            render: (charge) => formatMoney(charge.unit_price ?? "0"),
          },
          {
            key: "amount",
            header: t("fields.amount"),
            sortBy: "amount",
            render: (charge) => formatMoney(charge.amount),
          },
          {
            key: "state",
            header: t("fields.state"),
            render: (charge) =>
              charge.is_cancelled ? (
                <>
                  <Badge color="red" variant="light" tt="none">
                    {t("charges.cancelled")}
                  </Badge>
                  <Text size="xs" c="dimmed">
                    {charge.cancellation_reason}
                  </Text>
                </>
              ) : (
                charge.is_invoiced && (
                  <Badge color="teal" variant="light" tt="none">
                    {t("charges.invoiced")}
                  </Badge>
                )
              ),
          },
        ]}
        nameOf={textOf}
        canEdit={isOpen}
        canDelete={() => false}
        extraActions={(charge) =>
          isOpen(charge)
            ? [
                {
                  label: t("charges.cancel"),
                  icon: <IconX size={16} />,
                  onClick: () => setCancelling(charge),
                },
              ]
            : []
        }
        renderForm={(charge, onClose) => (
          <ChargeForm reservation={reservation} charge={charge} onClose={onClose} />
        )}
      />
      {cancelling && <CancelChargeForm charge={cancelling} onClose={() => setCancelling(null)} />}
    </>
  );
}

interface ChargeFormProps {
  reservation: Reservation;
  charge: Charge | null;
  onClose: () => void;
}

/** The day of a new service: today during the stay, else its first day. */
function defaultDay({ arrival, departure }: Reservation) {
  const today = toIso(new Date());
  if (!arrival || !departure) return today;
  return today < arrival || today > departure ? arrival : today;
}

function ChargeForm({ reservation, charge, onClose }: ChargeFormProps) {
  const { t } = useTranslation();
  const { label, formatMoney } = useLabels();
  const can = usePermissions();
  const mayChangePrice = can("reservations.price");
  const ageGroups = useAgeGroupOptions();
  const isPenalty = charge?.kind === "penalty";
  const { data: offers = [], isSuccess } = useQuery({
    queryKey: [charges.key, "services", reservation.property],
    queryFn: () => fetchServiceOffers(reservation.property),
    enabled: !isPenalty,
  });
  const required = t("validation.required");
  const form = useForm({
    initialValues: {
      hotel_service: charge?.hotel_service ?? (null as string | null),
      day: charge?.day ?? defaultDay(reservation),
      quantity: (charge ? Number(charge.quantity) : 1) as number | string,
      age_group: charge?.age_group ?? (null as string | null),
      reserved_room: charge?.reserved_room ?? (null as string | null),
      // Empty: the price from the price list.
      unit_price: (charge?.price_reason ? Number(charge.unit_price) : "") as number | string,
      price_reason: charge?.price_reason ?? "",
    },
    validate: {
      hotel_service: (value) => (isPenalty || value ? null : required),
      day: isNotEmpty(required),
      quantity: (value) => (Number(value) > 0 ? null : required),
      price_reason: (value, { unit_price }) => (unit_price !== "" && !value.trim() ? required : null),
    },
  });
  const offer = offers.find(({ id }) => id === form.values.hotel_service);
  const listPrice = isPenalty ? charge?.list_price : offer?.current_price;
  const rooms = reservation.rooms.map((room) => ({
    value: room.id,
    label: [room.room_number, room.room_type_name].filter(Boolean).join(" · "),
  }));
  const save = ({ unit_price, price_reason, ...values }: typeof form.values) => {
    const price = { unit_price: unit_price === "" ? null : String(unit_price), price_reason };
    if (isPenalty && charge) return charges.update(charge.id, price);
    const input = { ...values, ...price, quantity: String(values.quantity) };
    return charge
      ? charges.update(charge.id, input)
      : charges.create({ ...input, reservation: reservation.id });
  };
  return (
    <FormModal
      title={charge ? t("crud.editTitle", { name: charge.description }) : t("charges.add")}
      form={form}
      onClose={onClose}
      onSubmit={save}
    >
      {!isPenalty && (
        <>
          {isSuccess && offers.length === 0 && (
            <Alert color="yellow">
              {t("charges.noServices")}{" "}
              {can("services.view") && (
                <Anchor
                  component={Link}
                  // In a new tab: what is entered here stays.
                  target="_blank"
                  to={`/hotels/${reservation.property}?tab=services`}
                  size="sm"
                >
                  {t("charges.openServices")}
                </Anchor>
              )}
            </Alert>
          )}
          <ListSelect
            label={t("fields.service")}
            required
            data={offers.map((item) => ({
              value: item.id,
              label: `${item.name} · ${item.outlet_name}`,
            }))}
            {...form.getInputProps("hotel_service")}
          />
          {offer && (
            <Text size="xs" c="dimmed">
              {[offer.company_name, label("choices", `unit.${offer.unit}`)].join(" · ")}
            </Text>
          )}
          <SimpleGrid cols={{ base: 1, xs: 2 }}>
            <TextInput type="date" label={t("fields.date")} required {...form.getInputProps("day")} />
            <NumberInput
              label={t("fields.quantity")}
              required
              min={0.01}
              decimalScale={2}
              allowNegative={false}
              {...form.getInputProps("quantity")}
            />
            <Select
              label={t("fields.age_group")}
              description={t("charges.ageGroupHint")}
              clearable
              data={ageGroups}
              {...form.getInputProps("age_group")}
            />
            <Select
              label={t("fields.room")}
              clearable
              data={rooms}
              {...form.getInputProps("reserved_room")}
            />
          </SimpleGrid>
        </>
      )}
      <NumberInput
        label={isPenalty ? t("fields.amount") : t("fields.unit_price")}
        description={
          listPrice != null
            ? t(isPenalty ? "charges.proposed" : "reservations.listPrice", { price: formatMoney(listPrice) })
            : undefined
        }
        placeholder={t("charges.byPriceList")}
        min={0}
        decimalScale={2}
        allowNegative={false}
        suffix=" €"
        disabled={!mayChangePrice}
        {...form.getInputProps("unit_price")}
      />
      {form.values.unit_price !== "" && (
        <TextInput
          label={t("fields.price_reason")}
          required
          maxLength={200}
          {...form.getInputProps("price_reason")}
        />
      )}
    </FormModal>
  );
}

function CancelChargeForm({ charge, onClose }: { charge: Charge; onClose: () => void }) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: { reason: "" },
    validate: { reason: (value) => (value.trim() ? null : t("validation.required")) },
  });
  return (
    <FormModal
      title={t("charges.cancel")}
      form={form}
      submitLabel={t("charges.cancel")}
      successMessage={t("charges.cancelledMessage")}
      onClose={onClose}
      onSubmit={({ reason }) => cancelCharge(charge.id, reason.trim())}
    >
      <Text>{charge.description}</Text>
      <TextInput
        label={t("fields.reason")}
        required
        maxLength={200}
        data-autofocus
        {...form.getInputProps("reason")}
      />
    </FormModal>
  );
}
