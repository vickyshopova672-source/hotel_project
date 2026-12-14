import { Alert, Button, Group, Select, SimpleGrid, Text, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { IconSearch, IconUserHeart } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { FormModal } from "../../crud/FormModal";
import { useChoices } from "../../i18n/useChoices";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { clients } from "../clients/api";
import { useCountryOptions } from "../nomenclatures/options";
import { toIso } from "../pricing/dates";
import { findGuests, type Guest, guests, type GuestInput } from "./api";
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

export function GuestForm({ guest, rooms, client, onClose }: GuestFormProps) {
  const { t } = useTranslation();
  const required = isNotEmpty(t("validation.required"));
  const countries = useCountryOptions();
  const sexes = useChoices("sex");
  const documents = useChoices("document_type");
  const [earlier, setEarlier] = useState<Guest | null>(null);
  const [clientId, setClientId] = useState<string | null>(null);
  const form = useForm({
    initialValues: {
      reserved_room: guest?.reserved_room ?? rooms[0]?.value ?? null,
      first_name: guest?.first_name ?? "",
      middle_name: guest?.middle_name ?? "",
      last_name: guest?.last_name ?? "",
      citizenship: (guest?.citizenship ?? "BG") as string | null,
      personal_number: "",
      birth_date: guest?.birth_date ?? "",
      sex: (guest?.sex ?? null) as string | null,
      document_type: (guest?.document_type || null) as string | null,
      document_number: "",
      document_issued_on: guest?.document_issued_on ?? "",
      document_country: (guest?.document_country || (guest ? null : "BG")) as string | null,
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
    form.setValues({
      first_name: found.first_name,
      middle_name: found.middle_name ?? "",
      last_name: found.last_name,
      citizenship: found.citizenship,
      personal_number: "",
      birth_date: found.birth_date,
      sex: found.sex,
      document_type: found.document_type || null,
      document_number: "",
      document_issued_on: found.document_issued_on ?? "",
      document_country: found.document_country || null,
    });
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
      {!guest && (
        <FindGuest
          client={client}
          onGuest={fillFromGuest}
          onClient={(id, values) => {
            setEarlier(null);
            setClientId(id);
            form.setValues(values);
          }}
        />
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

interface FindGuestProps {
  client?: string;
  onGuest: (guest: Guest) => void;
  onClient: (
    id: string,
    values: { first_name: string; middle_name: string; last_name: string } & Partial<
      Record<"birth_date" | "citizenship", string>
    >,
  ) => void;
}

/** Fills the form with a person who has stayed before, or with the client of the reservation. */
function FindGuest({ client, onGuest, onClient }: FindGuestProps) {
  const { t } = useTranslation();
  const { formatDate } = useLabels();
  const errorMessage = useErrorMessage();
  const canSeeClients = usePermissions()("clients.view");
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: (text: string) => findGuests(text) });
  const { data: booker } = useQuery({
    queryKey: [clients.key, client],
    queryFn: () => clients.get(client ?? ""),
    enabled: Boolean(client) && canSeeClients,
  });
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
        {!search.data && booker?.kind === "person" && booker.first_name && (
          <Button
            size="xs"
            variant="light"
            leftSection={<IconUserHeart size={14} />}
            onClick={() =>
              onClient(booker.id, {
                first_name: booker.first_name ?? "",
                middle_name: booker.middle_name ?? "",
                last_name: booker.last_name ?? "",
                ...(booker.birth_date && { birth_date: booker.birth_date }),
                ...(booker.citizenship && { citizenship: booker.citizenship }),
              })
            }
          >
            {booker.display_name}
          </Button>
        )}
      </Group>
    </>
  );
}
