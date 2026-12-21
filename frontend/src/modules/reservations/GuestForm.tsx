import { Alert, Button, Group, Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { IconSearch } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { FormModal } from "../../crud/FormModal";
import { useChoices } from "../../i18n/useChoices";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { type Client, clients } from "../clients/api";
import { useCountryOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { findGuests, type Guest, guests, type GuestInput, reservedRooms } from "./api";
import { readEgn } from "./personalNumber";

interface GuestFormProps {
  /** Null when adding. */
  guest: Guest | null;
  /** The rooms in which a guest can be added. */
  rooms: { value: string; label: string }[];
  /** Who made the reservation: usually also the first guest. */
  client?: string;
  onClose: () => void;
}

const nullIfEmpty = (value: string) => value || null;

/** What is known about the client who made the reservation, unless already entered as a guest. */
interface Prefill {
  /** From an earlier stay: also the document, whose numbers stay hidden. */
  earlier?: Guest;
  client?: Client;
}

async function fetchPrefill(client: string, canSeeClients: boolean, room: string): Promise<Prefill> {
  const [stays, target] = await Promise.all([
    guests.list({ page: 1, page_size: 100, client, ordering: "-arrived_at" }),
    reservedRooms.get(room),
  ]);
  if (stays.results.some(({ reservation }) => reservation === target.reservation)) return {};
  // Anonymized guests have no name any more.
  const earlier = stays.results.find(({ first_name }) => first_name);
  if (earlier) return { earlier };
  if (!canSeeClients) return {};
  const booker = await clients.get(client);
  return booker.kind === "person" && booker.first_name ? { client: booker } : {};
}

/** The first guest is usually the client of the reservation, so the form opens with this data. */
export function GuestForm(props: GuestFormProps) {
  const { guest, rooms, client } = props;
  const canSeeClients = usePermissions()("clients.view");
  const room = rooms[0]?.value;
  const wanted = !guest && Boolean(client) && Boolean(room);
  const { data, isPending } = useQuery({
    queryKey: ["guest-prefill", client, room],
    queryFn: () => fetchPrefill(client ?? "", canSeeClients, room ?? ""),
    enabled: wanted,
    // Asked again at every opening, but never while the form is being filled in.
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
  if (wanted && isPending) return null;
  return <Form {...props} prefill={data ?? {}} />;
}

const guestValues = (found: Guest) => ({
  first_name: found.first_name,
  middle_name: found.middle_name ?? "",
  last_name: found.last_name,
  citizenship: found.citizenship as string | null,
  personal_number: "",
  birth_date: found.birth_date ?? "",
  sex: found.sex as string | null,
  document_type: (found.document_type || null) as string | null,
  document_number: "",
  document_issued_on: found.document_issued_on ?? "",
  document_country: (found.document_country || null) as string | null,
});

const emptyValues: ReturnType<typeof guestValues> = {
  first_name: "",
  middle_name: "",
  last_name: "",
  citizenship: "BG",
  personal_number: "",
  birth_date: "",
  sex: null,
  document_type: null,
  document_number: "",
  document_issued_on: "",
  document_country: "BG",
};

const clientValues = (client: Client): typeof emptyValues => ({
  ...emptyValues,
  first_name: client.first_name ?? "",
  middle_name: client.middle_name ?? "",
  last_name: client.last_name ?? "",
  birth_date: client.birth_date ?? "",
  citizenship: client.citizenship || "BG",
  document_country: client.citizenship || "BG",
});

function Form({ guest, rooms, prefill, onClose }: GuestFormProps & { prefill: Prefill }) {
  const { t } = useTranslation();
  const required = isNotEmpty(t("validation.required"));
  const countries = useCountryOptions();
  const sexes = useChoices("sex");
  const documents = useChoices("document_type");
  const [earlier, setEarlier] = useState<Guest | null>(prefill.earlier ?? null);
  const [clientId, setClientId] = useState<string | null>(
    prefill.earlier?.client ?? prefill.client?.id ?? null,
  );
  const [fromClient, setFromClient] = useState(Boolean(prefill.earlier || prefill.client));
  const source = guest ?? prefill.earlier;
  const start = source ? guestValues(source) : prefill.client ? clientValues(prefill.client) : emptyValues;
  const form = useForm({
    initialValues: {
      reserved_room: guest?.reserved_room ?? rooms[0]?.value ?? null,
      ...start,
    },
    validate: {
      reserved_room: required,
      first_name: required,
      last_name: required,
      citizenship: required,
      birth_date: required,
      sex: required,
    },
  });
  const known = guest ?? earlier;

  const fillFromGuest = (found: Guest) => {
    setEarlier(found);
    setClientId(found.client ?? null);
    setFromClient(false);
    form.setValues(guestValues(found));
  };
  const changeCitizenship = (value: string | null) => {
    // Most people carry a document of their own country.
    if (form.values.document_country === form.values.citizenship) {
      form.setFieldValue("document_country", value);
    }
    form.setFieldValue("citizenship", value);
  };
  const changeNumber = (value: string) => {
    form.setFieldValue("personal_number", value);
    const read = form.values.citizenship === "BG" && readEgn(value);
    if (read) form.setValues(read);
  };

  const hiddenNumber = (masked: string | undefined) =>
    masked ? { placeholder: masked, description: t("guests.keepNumber") } : {};

  return (
    <FormModal
      title={guest ? t("guests.editTitle", { name: guest.full_name }) : t("guests.create")}
      form={form}
      size="xl"
      onClose={onClose}
      onSubmit={({ reserved_room, personal_number, document_number, ...values }) => {
        const input = {
          ...values,
          citizenship: values.citizenship ?? "",
          sex: values.sex as GuestInput["sex"],
          document_type: (values.document_type ?? "") as GuestInput["document_type"],
          document_issued_on: nullIfEmpty(values.document_issued_on),
          document_country: values.document_country ?? "",
          // An empty field means "as it was", because the saved number is not shown.
          ...((personal_number.trim() || !known) && { personal_number }),
          ...((document_number.trim() || !known) && { document_number }),
        };
        if (guest) return guests.update(guest.id, input);
        return guests.create({
          ...input,
          reserved_room: reserved_room ?? "",
          client: clientId,
          ...(earlier && { copy_from: earlier.id }),
        });
      }}
    >
      {!guest && <FindGuest onGuest={fillFromGuest} />}
      {fromClient && (
        <Alert color="teal" p="xs">
          <Group justify="space-between">
            <Text size="sm">{t("guests.fromClient")}</Text>
            <Button
              size="xs"
              variant="default"
              onClick={() => {
                setEarlier(null);
                setClientId(null);
                setFromClient(false);
                form.setValues(emptyValues);
              }}
            >
              {t("guests.otherPerson")}
            </Button>
          </Group>
        </Alert>
      )}
      {!guest && rooms.length > 1 && (
        <Select
          label={t("fields.room")}
          required
          allowDeselect={false}
          data={rooms}
          {...form.getInputProps("reserved_room")}
        />
      )}
      <SimpleGrid cols={{ base: 1, xs: 3 }}>
        <TextInput
          label={t("fields.first_name")}
          required
          maxLength={100}
          data-autofocus
          {...form.getInputProps("first_name")}
        />
        <TextInput label={t("fields.middle_name")} maxLength={100} {...form.getInputProps("middle_name")} />
        <TextInput
          label={t("fields.last_name")}
          required
          maxLength={100}
          {...form.getInputProps("last_name")}
        />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <Select
          label={t("fields.citizenship")}
          required
          searchable
          data={countries}
          {...form.getInputProps("citizenship")}
          onChange={changeCitizenship}
        />
        <TextInput
          label={t("fields.personal_number")}
          maxLength={20}
          autoComplete="off"
          {...hiddenNumber(known?.personal_number_masked)}
          {...form.getInputProps("personal_number")}
          onChange={({ currentTarget }) => changeNumber(currentTarget.value)}
        />
        <TextInput
          type="date"
          label={t("fields.birth_date")}
          required
          max={toIso(new Date())}
          {...form.getInputProps("birth_date")}
        />
        <Select label={t("fields.sex")} required data={sexes} {...form.getInputProps("sex")} />
        <Select
          label={t("fields.document_type")}
          clearable
          data={documents}
          {...form.getInputProps("document_type")}
        />
        <TextInput
          label={t("fields.document_number")}
          maxLength={20}
          autoComplete="off"
          {...hiddenNumber(known?.document_number_masked)}
          {...form.getInputProps("document_number")}
        />
        <TextInput
          type="date"
          label={t("fields.document_issued_on")}
          max={toIso(new Date())}
          {...form.getInputProps("document_issued_on")}
        />
        <Select
          label={t("fields.document_country")}
          searchable
          clearable
          data={countries}
          {...form.getInputProps("document_country")}
        />
      </SimpleGrid>
      <Text size="xs" c="dimmed">
        {t("guests.missingHint")}
      </Text>
    </FormModal>
  );
}

/** Fills the form with a person who has stayed before. */
function FindGuest({ onGuest }: { onGuest: (guest: Guest) => void }) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  const errorMessage = useErrorMessage();
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: (text: string) => findGuests(text) });
  const find = () => {
    if (query.trim().length >= 3) search.mutate(query.trim());
  };
  return (
    <>
      <Group align="flex-end" wrap="nowrap">
        <TextInput
          flex={1}
          label={t("guests.find")}
          description={t("guests.findHint")}
          value={query}
          autoComplete="off"
          maxLength={100}
          onChange={(event) => setQuery(event.currentTarget.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            find();
          }}
        />
        <Button
          variant="default"
          leftSection={<IconSearch size={16} />}
          loading={search.isPending}
          disabled={query.trim().length < 3}
          onClick={find}
        >
          {t("guests.findButton")}
        </Button>
      </Group>
      {search.error && <Alert color="red">{errorMessage(search.error)}</Alert>}
      {search.data?.length === 0 && (
        <Text size="sm" c="dimmed">
          {t("guests.notFound")}
        </Text>
      )}
      <Group gap="xs">
        {search.data?.map((found) => (
          <Button key={found.id} size="xs" variant="light" onClick={() => onGuest(found)}>
            {`${found.full_name}, ${formatDate(found.birth_date)}`}
          </Button>
        ))}
      </Group>
    </>
  );
}
