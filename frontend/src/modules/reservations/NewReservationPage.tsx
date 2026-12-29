import {
  Alert,
  Anchor,
  Button,
  Group,
  Paper,
  SegmentedControl,
  Select,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import { IconSearch } from "@tabler/icons-react";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../../api/errors";
import { useAction } from "../../crud/useAction";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { useHotelOptions } from "../organizations/options";
import { Conditions } from "../pricing/Conditions";
import { addDays, toIso } from "../pricing/dates";
import { OfferCard } from "../pricing/OfferCard";
import { emptyStayFields, newStay, StayFields, stayInput, type StayValues } from "../pricing/StayFields";
import { findRooms, type RoomOffer, reservations } from "./api";
import { detailsInput, detailsValues } from "./details";
import { DetailsFields } from "./DetailsFields";
import { useGuestsText } from "./useGuestsText";

interface Choice {
  key: number;
  offer: RoomOffer;
  /** A certain room, when started from the room chart. */
  room?: { id: string; number: string };
  stay: ReturnType<typeof stayInput>;
}

/** Search for free rooms, choose one or more of them, then say for whom they are. */
export function NewReservationPage() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const hotelOptions = useHotelOptions();
  // From the room chart: ?hotel=&arrival=&room=&number=&type=
  const [params] = useSearchParams();
  const arrival = params.get("arrival");
  const wantedRoom = { id: params.get("room") ?? "", number: params.get("number") ?? "" };
  const [chosenHotel, setHotel] = useState<string | null>(params.get("hotel"));
  const hotel = chosenHotel ?? (hotelOptions.length === 1 ? hotelOptions[0]!.value : null);
  const [choices, setChoices] = useState<Choice[]>([]);

  const form = useForm({
    initialValues: arrival
      ? { ...newStay(), arrival, departure: toIso(addDays(new Date(`${arrival}T00:00`), 1)) }
      : newStay(),
    validate: (values) => emptyStayFields(values, t("validation.required")),
  });
  const search = useMutation({
    mutationFn: async (values: StayValues) => {
      const stay = stayInput(values);
      return { stay, offers: await findRooms({ ...stay, property: hotel ?? "" }) };
    },
  });
  const searchErrors = search.error instanceof ApiError ? Object.values(search.error.fieldErrors).flat() : [];

  const choose = (offer: RoomOffer, stay: Choice["stay"]) => {
    const isWanted =
      wantedRoom.id !== "" &&
      hotel === params.get("hotel") &&
      offer.room_type === params.get("type") &&
      !choices.some(({ room }) => room);
    const room = isWanted ? { room: wantedRoom } : {};
    setChoices([...choices, { key: (choices.at(-1)?.key ?? 0) + 1, offer, stay, ...room }]);
  };

  /** Free rooms without those already chosen here for the same nights. */
  const leftOf = (offer: RoomOffer, stay: Choice["stay"]) =>
    offer.free -
    choices.filter(
      (choice) =>
        choice.offer.room_type === offer.room_type &&
        choice.stay.arrival < stay.departure &&
        choice.stay.departure > stay.arrival,
    ).length;

  return (
    <Stack maw={900}>
      <Anchor component={Link} to="/reservations" size="sm">
        ← {t("nav.reservations")}
      </Anchor>
      <Title order={2}>{t("reservations.create")}</Title>
      <Paper withBorder p="md">
        <form noValidate onSubmit={form.onSubmit((values) => search.mutate(values))}>
          {wantedRoom.number && hotel === params.get("hotel") && (
            <Text size="sm" mb="sm">
              {t("chart.wantedRoom", { number: wantedRoom.number })}
            </Text>
          )}
          <Group align="flex-end">
            <Select
              label={t("fields.property")}
              required
              w={240}
              data={hotelOptions}
              value={hotel}
              // The rooms in one reservation are of one hotel.
              disabled={choices.length > 0}
              onChange={(value) => {
                setHotel(value);
                search.reset();
              }}
            />
            <StayFields form={form} />
            <Button
              type="submit"
              disabled={!hotel}
              leftSection={<IconSearch size={18} />}
              loading={search.isPending}
            >
              {t("reservations.findRooms")}
            </Button>
          </Group>
        </form>
      </Paper>
      {search.error && (
        <Alert color="red" role="alert">
          {searchErrors.join(" ") || errorMessage(search.error)}
        </Alert>
      )}
      {search.data?.offers.length === 0 && <Alert color="yellow">{t("prices.nothingToSell")}</Alert>}
      {search.data?.offers.map((offer) => {
        const { stay } = search.data;
        const left = leftOf(offer, stay);
        return (
          <OfferCard key={`${offer.room_type} ${offer.rate_plan}`} offer={offer} hotelId={hotel ?? ""}>
            <Text size="sm" c={left > 0 ? undefined : "red"}>
              {left > 0 ? t("reservations.free", { total: left }) : t("reservations.noneFree")}
            </Text>
            <Button size="xs" disabled={left < 1} onClick={() => choose(offer, stay)}>
              {t("reservations.choose")}
            </Button>
          </OfferCard>
        );
      })}
      {choices.length > 0 && hotel && (
        <Details
          hotel={hotel}
          choices={choices}
          onRemove={(key) => setChoices(choices.filter((choice) => choice.key !== key))}
        />
      )}
    </Stack>
  );
}

interface DetailsProps {
  hotel: string;
  choices: Choice[];
  onRemove: (key: number) => void;
}

function Details({ hotel, choices, onRemove }: DetailsProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const errorMessage = useErrorMessage();
  const { formatDate, formatMoney } = useLabels();
  const guestsText = useGuestsText();
  const [alert, setAlert] = useState<string | null>(null);
  const form = useForm({
    initialValues: { kind: "confirmed", ...detailsValues(null) },
    validate: {
      client: (value) => (value ? null : t("validation.required")),
      hold_until: (value, { kind }) => (kind === "inquiry" && !value ? t("validation.required") : null),
    },
  });
  const isInquiry = form.values.kind === "inquiry";
  const save = useAction(
    async (values: typeof form.values) => {
      const { id } = await reservations.create({
        ...detailsInput(values),
        hold_until: isInquiry ? values.hold_until : null,
        property: hotel,
        confirmed: !isInquiry,
        rooms: choices.map(({ offer, stay, room }) => ({
          ...stay,
          room_type: offer.room_type,
          rate_plan: offer.rate_plan,
          ...(room && { room: room.id }),
        })),
      });
      await navigate(`/reservations/${id}`);
    },
    { successMessage: t("crud.saved"), silentError: true },
  );
  const showError = (error: unknown) => {
    const fieldErrors = error instanceof ApiError ? error.fieldErrors : {};
    const other: string[] = [];
    for (const [field, messages] of Object.entries(fieldErrors)) {
      if (field in form.getValues()) form.setFieldError(field, messages.join(" "));
      else other.push(...messages);
    }
    setAlert(other.join(" ") || errorMessage(error));
  };
  const total = choices.reduce((sum, { offer }) => sum + Number(offer.total), 0);

  return (
    <Paper withBorder p="md">
      <form
        noValidate
        onSubmit={form.onSubmit((values) => {
          setAlert(null);
          save.mutate(values, { onError: showError });
        })}
      >
        <Stack>
          <Title order={3}>{t("reservations.chosenRooms")}</Title>
          {choices.map(({ key, offer, stay, room }) => (
            <Group key={key} justify="space-between">
              <div>
                <Text fw={600}>
                  {offer.room_type_name}
                  {room && `, ${t("chart.room", { number: room.number })}`}
                </Text>
                <Text size="sm" c="dimmed">
                  {formatDate(stay.arrival)} – {formatDate(stay.departure)} · {guestsText(stay)} ·{" "}
                  {offer.rate_plan_name}
                </Text>
                <Conditions lines={offer.conditions} size="xs" />
              </div>
              <Group>
                <Text>{formatMoney(offer.total ?? "0")}</Text>
                <Button size="xs" variant="subtle" color="red" onClick={() => onRemove(key)}>
                  {t("reservations.remove")}
                </Button>
              </Group>
            </Group>
          ))}
          <Text ta="right" fw={700} size="lg">
            {t("reservations.total")}: {formatMoney(String(total))}
          </Text>
          <SegmentedControl
            aria-label={t("fields.status")}
            data={[
              { value: "confirmed", label: t("choices.status.confirmed") },
              { value: "inquiry", label: t("choices.status.inquiry") },
            ]}
            {...form.getInputProps("kind")}
          />
          <DetailsFields form={form} isInquiry={isInquiry} />
          {alert && (
            <Alert color="red" role="alert">
              {alert}
            </Alert>
          )}
          <Group justify="flex-end">
            <Button type="submit" loading={save.isPending}>
              {t("reservations.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}
