import {
  Alert,
  Button,
  Checkbox,
  Group,
  Modal,
  NumberInput,
  ScrollArea,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Tabs,
  Text,
  Textarea,
  TextInput,
} from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAction } from "../../crud/useAction";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { checkNewRooms, createRooms, MAX_BULK, type NewRoom, type RowError } from "./api";
import { type Numbering, parsePastedRooms, roomsByFloors } from "./newRooms";
import { useBuildingOptions, useRoomTypes } from "./options";

interface Draft {
  room: NewRoom;
  selected: boolean;
  problem?: string;
}

interface BulkAddModalProps {
  hotelId: string;
  onClose: () => void;
}

/** Step 1: describe the rooms. Step 2: see the list, untick what is not needed, create. */
export function BulkAddModal({ hotelId, onClose }: BulkAddModalProps) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [problems, setProblems] = useState<string[]>([]);

  const check = useMutation({
    mutationFn: async (rooms: NewRoom[]) => ({ rooms, errors: await checkNewRooms(hotelId, rooms) }),
    onSuccess: ({ rooms, errors }) => {
      const messages = new Map(errors.map(({ index, message }) => [index, message]));
      setDrafts(
        rooms.map((room, index) => ({
          room,
          problem: messages.get(index),
          selected: !messages.has(index),
        })),
      );
    },
    onError: (error) => setProblems([errorMessage(error)]),
  });

  const preview = (rooms: NewRoom[], errors: string[] = []) => {
    if (errors.length === 0 && rooms.length === 0) errors = [t("rooms.noRows")];
    if (rooms.some(({ number }) => number.length > 10)) errors = [t("rooms.badNumber")];
    if (rooms.length > MAX_BULK) errors = [t("rooms.tooMany", { max: MAX_BULK })];
    setProblems(errors);
    if (errors.length === 0) check.mutate(rooms);
  };

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("rooms.bulkAdd")}
      size="xl"
      closeOnClickOutside={false}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      {/* Hidden, not removed: "back" must bring back what was typed. */}
      <Stack display={drafts ? "none" : undefined}>
        {problems.length > 0 && (
          <Alert color="red" role="alert">
            {problems.slice(0, 10).map((problem) => (
              <div key={problem}>{problem}</div>
            ))}
            {problems.length > 10 && "…"}
          </Alert>
        )}
        <Tabs defaultValue="floors" onChange={() => setProblems([])}>
          <Tabs.List mb="md">
            <Tabs.Tab value="floors">{t("rooms.byFloors")}</Tabs.Tab>
            <Tabs.Tab value="excel">{t("rooms.fromExcel")}</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="floors">
            <FloorsForm hotelId={hotelId} loading={check.isPending} onPreview={preview} />
          </Tabs.Panel>
          <Tabs.Panel value="excel">
            <PasteForm hotelId={hotelId} loading={check.isPending} onPreview={preview} />
          </Tabs.Panel>
        </Tabs>
      </Stack>
      {drafts && (
        <Preview
          hotelId={hotelId}
          drafts={drafts}
          onChange={setDrafts}
          onBack={() => setDrafts(null)}
          onClose={onClose}
        />
      )}
    </Modal>
  );
}

interface StepProps {
  hotelId: string;
  loading: boolean;
  onPreview: (rooms: NewRoom[], problems?: string[]) => void;
}

function FloorsForm({ hotelId, loading, onPreview }: StepProps) {
  const { t } = useTranslation();
  const { options: types } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const required = isNotEmpty(t("validation.required"));
  const form = useForm({
    initialValues: {
      room_type: "",
      building: null as string | null,
      fromFloor: 1 as number | string,
      toFloor: 1 as number | string,
      perFloor: 10 as number | string,
      numbering: "floor" as Numbering,
      firstNumber: 1 as number | string,
      prefix: "",
    },
    validate: {
      room_type: required,
      fromFloor: required,
      toFloor: required,
      perFloor: required,
      firstNumber: required,
    },
  });
  const floorProps = { min: -5, max: 100, allowDecimal: false, required: true };
  return (
    <form
      noValidate
      onSubmit={form.onSubmit((values) =>
        onPreview(
          roomsByFloors({
            ...values,
            fromFloor: Number(values.fromFloor),
            toFloor: Number(values.toFloor),
            perFloor: Number(values.perFloor),
            firstNumber: Number(values.firstNumber),
          }),
        ),
      )}
    >
      <Stack>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Select
            label={t("fields.room_type")}
            required
            searchable
            data={types}
            {...form.getInputProps("room_type")}
          />
          {buildings.length > 0 && (
            <Select
              label={t("fields.building")}
              clearable
              data={buildings}
              {...form.getInputProps("building")}
            />
          )}
        </SimpleGrid>
        <SimpleGrid cols={3}>
          <NumberInput label={t("rooms.fromFloor")} {...floorProps} {...form.getInputProps("fromFloor")} />
          <NumberInput label={t("rooms.toFloor")} {...floorProps} {...form.getInputProps("toFloor")} />
          <NumberInput
            label={t("rooms.perFloor")}
            required
            min={1}
            max={MAX_BULK}
            allowDecimal={false}
            {...form.getInputProps("perFloor")}
          />
        </SimpleGrid>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <Select
            label={t("rooms.numbering")}
            allowDeselect={false}
            data={[
              { value: "floor", label: t("rooms.numberingFloor") },
              { value: "floor3", label: t("rooms.numberingFloor3") },
              { value: "sequence", label: t("rooms.numberingSequence") },
            ]}
            {...form.getInputProps("numbering")}
          />
          <NumberInput
            label={t("rooms.firstNumber")}
            required
            min={0}
            max={99999}
            allowDecimal={false}
            {...form.getInputProps("firstNumber")}
          />
          <TextInput label={t("rooms.prefix")} maxLength={4} {...form.getInputProps("prefix")} />
        </SimpleGrid>
        <Group justify="flex-end">
          <Button type="submit" loading={loading}>
            {t("rooms.preview")}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function PasteForm({ hotelId, loading, onPreview }: StepProps) {
  const { t } = useTranslation();
  const { types } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const [text, setText] = useState("");

  const parse = () => {
    const { rooms, errors } = parsePastedRooms(
      text,
      types.map((type) => ({
        id: type.id,
        names: [type.code, type.name, ...Object.values(type.translations ?? {})],
      })),
      buildings.map(({ value, label }) => ({ id: value, names: [label] })),
    );
    onPreview(
      rooms,
      errors.map(({ line, key, value }) =>
        t("rooms.line", { line, message: t(`rooms.${key}`, { value: value ?? "" }) }),
      ),
    );
  };
  return (
    <Stack>
      <Textarea
        label={t("rooms.pasteLabel")}
        description={t("rooms.pasteHint")}
        placeholder={"101\t1\tDBL\n102\t1\tDBL"}
        rows={10}
        ff="monospace"
        value={text}
        onChange={(event) => setText(event.currentTarget.value)}
      />
      <Group justify="flex-end">
        <Button onClick={parse} loading={loading}>
          {t("rooms.preview")}
        </Button>
      </Group>
    </Stack>
  );
}

interface PreviewProps {
  hotelId: string;
  drafts: Draft[];
  onChange: (drafts: Draft[]) => void;
  onBack: () => void;
  onClose: () => void;
}

function Preview({ hotelId, drafts, onChange, onBack, onClose }: PreviewProps) {
  const { t } = useTranslation();
  const { options: types } = useRoomTypes(hotelId);
  const buildings = useBuildingOptions(hotelId);
  const labelOf = (options: { value: string; label: string }[], id: string | null | undefined) =>
    options.find(({ value }) => value === id)?.label ?? "—";
  const chosen = drafts.filter(({ selected }) => selected);

  // Someone else may have added a room with the same number since the preview.
  const showErrors = (errors: RowError[]) => {
    const messages = new Map(errors.map(({ index, message }) => [chosen[index], message]));
    onChange(
      drafts.map((draft) =>
        messages.has(draft) ? { ...draft, selected: false, problem: messages.get(draft) } : draft,
      ),
    );
  };
  const create = useAction(
    () =>
      createRooms(
        hotelId,
        chosen.map(({ room }) => room),
        showErrors,
      ),
    { successMessage: t("rooms.created"), onSuccess: onClose },
  );

  return (
    <Stack>
      <Text size="sm">{t("rooms.previewHint")}</Text>
      <ScrollArea.Autosize mah={420}>
        <Table stickyHeader verticalSpacing={4}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th w={1} />
              <Table.Th>{t("fields.number")}</Table.Th>
              <Table.Th>{t("fields.floor")}</Table.Th>
              <Table.Th>{t("fields.room_type")}</Table.Th>
              <Table.Th>{t("fields.building")}</Table.Th>
              <Table.Th>{t("rooms.problem")}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {drafts.map((draft, index) => (
              <Table.Tr key={index}>
                <Table.Td>
                  <Checkbox
                    size="xs"
                    aria-label={t("crud.selectNamed", { name: draft.room.number })}
                    disabled={!!draft.problem}
                    checked={draft.selected}
                    onChange={(event) => {
                      const selected = event.currentTarget.checked;
                      onChange(drafts.map((other) => (other === draft ? { ...draft, selected } : other)));
                    }}
                  />
                </Table.Td>
                <Table.Td>{draft.room.number}</Table.Td>
                <Table.Td>{draft.room.floor}</Table.Td>
                <Table.Td>{labelOf(types, draft.room.room_type)}</Table.Td>
                <Table.Td>{labelOf(buildings, draft.room.building)}</Table.Td>
                <Table.Td c={draft.problem ? "red" : "dimmed"}>{draft.problem ?? t("rooms.ready")}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </ScrollArea.Autosize>
      <Group justify="space-between">
        <Button variant="default" onClick={onBack}>
          {t("common.back")}
        </Button>
        <Button
          disabled={chosen.length === 0}
          loading={create.isPending}
          onClick={() => create.mutate(undefined)}
        >
          {t("rooms.createMany", { total: chosen.length })}
        </Button>
      </Group>
    </Stack>
  );
}
