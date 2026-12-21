import {
  Alert,
  Anchor,
  Box,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { isEmail, isNotEmpty, useForm } from "@mantine/form";
import { IconSearch } from "@tabler/icons-react";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useParams, useSearchParams } from "react-router";

import { ApiError } from "../../api/errors";
import { LanguageSwitcher } from "../../components/LanguageSwitcher";
import { changeLanguage, type Language, LANGUAGES } from "../../i18n";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { emptyStayFields, newStay, StayFields, stayInput, type StayValues } from "../pricing/StayFields";
import { useCancellationText } from "../pricing/useCancellationText";
import { useGuestsText } from "../reservations/useGuestsText";
import {
  fetchPublicHotel,
  findPublicOffers,
  type PublicOffer,
  requestRoom,
  type RoomRequestResult,
} from "./api";

type Stay = ReturnType<typeof stayInput>;
type Sent = RoomRequestResult & { email: string };

/** What went wrong, with the texts of the server about single fields. */
function useProblem() {
  const errorMessage = useErrorMessage();
  return (error: unknown) =>
    (error instanceof ApiError && error.allMessages.join(" ")) || errorMessage(error);
}

/** The page for guests, without login: /book/<hotel>. A site can link to it with ?lang=en. */
export function PublicBookingPage() {
  const { t, i18n } = useTranslation();
  const problem = useProblem();
  const { slug = "" } = useParams();
  const [params] = useSearchParams();
  const [sent, setSent] = useState<Sent | null>(null);
  const asked = params.get("lang");
  useEffect(() => {
    if (LANGUAGES.includes(asked as Language)) changeLanguage(asked as Language);
  }, [asked]);
  const { data: hotel, error } = useQuery({
    queryKey: ["public-hotel", slug, i18n.language],
    queryFn: () => fetchPublicHotel(slug),
    retry: false,
    placeholderData: keepPreviousData,
  });
  useEffect(() => {
    if (hotel) document.title = hotel.name;
  }, [hotel]);

  if (error) {
    const closed = error instanceof ApiError && error.status === 404;
    return (
      <Center mih="100vh" p="md">
        <Alert color="yellow">{closed ? t("booking.closed") : problem(error)}</Alert>
      </Center>
    );
  }
  if (!hotel) {
    return (
      <Center mih="100vh">
        <Loader />
      </Center>
    );
  }
  const place = [hotel.address, hotel.city].filter(Boolean).join(", ");
  return (
    <Box bg="gray.0" mih="100vh" py="xl">
      <Container size="md">
        <Stack>
          <Group justify="space-between" align="flex-start">
            <div>
              <Title order={1} size="h2">
                {hotel.name} {"★".repeat(hotel.stars ?? 0)}
              </Title>
              <Text size="sm" c="dimmed">
                {place}
              </Text>
              <Group gap="md">
                {hotel.phone && (
                  <Anchor size="sm" href={`tel:${hotel.phone.replace(/[^\d+]/g, "")}`}>
                    {hotel.phone}
                  </Anchor>
                )}
                {hotel.email && (
                  <Anchor size="sm" href={`mailto:${hotel.email}`}>
                    {hotel.email}
                  </Anchor>
                )}
              </Group>
            </div>
            <LanguageSwitcher />
          </Group>
          {sent ? (
            <RequestSent sent={sent} />
          ) : (
            // Another language starts the search again: the names of the rooms come from the server.
            <Booking key={i18n.language} slug={slug} privacyUrl={hotel.privacy_url} onDone={setSent} />
          )}
          <Text size="xs" c="dimmed">
            {t("booking.times", {
              from: hotel.check_in_time?.slice(0, 5),
              until: hotel.check_out_time?.slice(0, 5),
            })}
          </Text>
        </Stack>
      </Container>
    </Box>
  );
}

function RequestSent({ sent }: { sent: Sent }) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  return (
    <Alert color="teal" title={t("booking.sentTitle", { number: sent.number })} role="status">
      <Stack gap="xs">
        <Text size="sm">{t("booking.sentNotConfirmed", { day: formatDate(sent.hold_until) })}</Text>
        <Text size="sm">{t("booking.sentEmail", { email: sent.email })}</Text>
      </Stack>
    </Alert>
  );
}

interface BookingProps {
  slug: string;
  privacyUrl: string;
  onDone: (sent: Sent) => void;
}

function Booking({ slug, privacyUrl, onDone }: BookingProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const problem = useProblem();
  const cancellationText = useCancellationText();
  const [chosen, setChosen] = useState<PublicOffer | null>(null);
  const form = useForm({
    initialValues: newStay(),
    validate: (values) => emptyStayFields(values, t("validation.required")),
  });
  const search = useMutation({
    mutationFn: async (values: StayValues) => {
      const stay = stayInput(values);
      return { stay, offers: await findPublicOffers(slug, stay) };
    },
  });
  const find = (values: StayValues) => {
    setChosen(null);
    search.mutate(values);
  };
  if (chosen && search.data) {
    return (
      <RequestForm
        slug={slug}
        offer={chosen}
        stay={search.data.stay}
        privacyUrl={privacyUrl}
        onBack={() => setChosen(null)}
        onSearchAgain={() => find(form.getValues())}
        onDone={onDone}
      />
    );
  }
  return (
    <>
      <Paper withBorder p="md">
        <form noValidate onSubmit={form.onSubmit(find)}>
          <Group align="flex-end">
            <StayFields form={form} />
            <Button type="submit" leftSection={<IconSearch size={18} />} loading={search.isPending}>
              {t("booking.search")}
            </Button>
          </Group>
        </form>
      </Paper>
      {search.error && (
        <Alert color="red" role="alert">
          {problem(search.error)}
        </Alert>
      )}
      {search.data?.offers.length === 0 && <Alert color="yellow">{t("booking.nothingFree")}</Alert>}
      {search.data?.offers.map((offer) => (
        <Paper
          key={`${offer.room_type} ${offer.rate_plan}`}
          withBorder
          p="md"
          component="section"
          aria-label={`${offer.room_type_name}, ${offer.rate_plan_name}`}
        >
          <Group justify="space-between">
            <Box maw={520}>
              <Text fw={600}>{offer.room_type_name}</Text>
              <Text size="sm">{offer.rate_plan_name}</Text>
              <Text size="sm" c="dimmed">
                {cancellationText(offer)}
              </Text>
              {offer.amenities.length > 0 && (
                <Text size="xs" c="dimmed">
                  {offer.amenities.join(" · ")}
                </Text>
              )}
            </Box>
            <Group>
              <div>
                <Text fw={700} size="xl" ta="right">
                  {formatMoney(offer.total)}
                </Text>
                <Text size="xs" c="dimmed" ta="right">
                  {t("booking.wholeStay")}
                </Text>
              </div>
              <Button onClick={() => setChosen(offer)}>{t("reservations.choose")}</Button>
            </Group>
          </Group>
        </Paper>
      ))}
      <Text size="xs" c="dimmed">
        {t("booking.pricesHint")}
      </Text>
    </>
  );
}

interface RequestFormProps {
  slug: string;
  offer: PublicOffer;
  stay: Stay;
  privacyUrl: string;
  onBack: () => void;
  onSearchAgain: () => void;
  onDone: (sent: Sent) => void;
}

function RequestForm(props: RequestFormProps) {
  const { slug, offer, stay, privacyUrl } = props;
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const errorMessage = useErrorMessage();
  const cancellationText = useCancellationText();
  const guestsText = useGuestsText();
  const [alert, setAlert] = useState<string | null>(null);
  const required = isNotEmpty(t("validation.required"));
  const form = useForm({
    initialValues: { first_name: "", last_name: "", email: "", phone: "", notes: "", website: "" },
    validate: {
      first_name: required,
      last_name: required,
      email: isEmail(t("booking.wrongEmail")),
      phone: required,
    },
  });
  const send = useMutation({
    mutationFn: (values: typeof form.values) =>
      requestRoom(slug, {
        ...values,
        ...stay,
        room_type: offer.room_type,
        rate_plan: offer.rate_plan,
        expected_total: offer.total,
      }),
    onSuccess: (result, { email }) => props.onDone({ ...result, email }),
    onError: (error) => {
      const other: string[] = [];
      for (const [field, messages] of Object.entries(error instanceof ApiError ? error.fieldErrors : {})) {
        if (field in form.getValues() && field !== "website") form.setFieldError(field, messages.join(" "));
        else other.push(...messages);
      }
      setAlert(other.join(" ") || errorMessage(error));
    },
  });
  return (
    <Paper withBorder p="md">
      <form
        noValidate
        onSubmit={form.onSubmit((values) => {
          setAlert(null);
          send.mutate(values);
        })}
      >
        <Stack>
          <Title order={2} size="h3">
            {t("booking.yourRequest")}
          </Title>
          <Group justify="space-between">
            <div>
              <Text fw={600}>
                {offer.room_type_name}, {offer.rate_plan_name}
              </Text>
              <Text size="sm">
                {formatDate(stay.arrival)} – {formatDate(stay.departure)} · {guestsText(stay)}
              </Text>
              <Text size="sm" c="dimmed">
                {cancellationText(offer)}
              </Text>
            </div>
            <Text fw={700} size="xl">
              {formatMoney(offer.total)}
            </Text>
          </Group>
          <SimpleGrid cols={{ base: 1, xs: 2 }}>
            <TextInput
              label={t("fields.first_name")}
              autoComplete="given-name"
              required
              maxLength={100}
              {...form.getInputProps("first_name")}
            />
            <TextInput
              label={t("fields.last_name")}
              autoComplete="family-name"
              required
              maxLength={100}
              {...form.getInputProps("last_name")}
            />
            <TextInput
              type="email"
              label={t("fields.email")}
              autoComplete="email"
              required
              {...form.getInputProps("email")}
            />
            <TextInput
              type="tel"
              label={t("fields.phone")}
              autoComplete="tel"
              required
              {...form.getInputProps("phone")}
            />
          </SimpleGrid>
          <Textarea
            label={t("booking.notes")}
            autosize
            minRows={2}
            maxLength={1000}
            {...form.getInputProps("notes")}
          />
          {/* People do not see it; programs that fill in every field give themselves away. */}
          <input
            type="text"
            hidden
            tabIndex={-1}
            autoComplete="off"
            aria-hidden
            {...form.getInputProps("website")}
          />
          <Text size="sm" c="dimmed">
            {t("booking.notConfirmedYet")} {t("booking.privacy")}{" "}
            {privacyUrl && (
              <Anchor href={privacyUrl} target="_blank" rel="noopener noreferrer" size="sm">
                {t("booking.privacyUrl")}
              </Anchor>
            )}
          </Text>
          {alert && (
            <Alert color="red" role="alert">
              <Stack gap="xs" align="flex-start">
                {alert}
                <Button size="xs" variant="light" color="red" onClick={props.onSearchAgain}>
                  {t("booking.searchAgain")}
                </Button>
              </Stack>
            </Alert>
          )}
          <Group justify="space-between">
            <Button variant="default" onClick={props.onBack}>
              {t("booking.back")}
            </Button>
            <Button type="submit" loading={send.isPending}>
              {t("booking.send")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}
