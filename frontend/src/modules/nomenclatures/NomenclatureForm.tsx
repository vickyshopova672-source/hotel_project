import { Switch, TextInput } from "@mantine/core";
import { type FormErrors, useForm, type UseFormReturnType } from "@mantine/form";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import type { Resource } from "../../crud/resource";
import { LANGUAGES, MAIN_LANGUAGE } from "../../i18n";
import type { NomenclatureRecord } from "./api";
import { useLocalName } from "./options";

export interface CommonValues {
  name: string;
  translations: Record<string, string>;
  is_active: boolean;
}

interface NomenclatureFormProps<T extends NomenclatureRecord, C, U, X extends object> {
  resource: Pick<Resource<T, C, U>, "create" | "update">;
  record: T | null;
  /** Initial values of the fields that only this nomenclature has. */
  extra: X;
  /** Names of required fields among the extra ones. */
  required?: (keyof X)[];
  toInput: (values: CommonValues & X) => C & U;
  children?: (form: UseFormReturnType<CommonValues & X>) => ReactNode;
  onClose: () => void;
  size?: string;
}

const OTHER_LANGUAGES = LANGUAGES.filter((language) => language !== MAIN_LANGUAGE);

/** Name (in every language) + the fields of the concrete nomenclature + active. */
export function NomenclatureForm<T extends NomenclatureRecord, C, U, X extends object>(
  props: NomenclatureFormProps<T, C, U, X>,
) {
  const { t, i18n } = useTranslation();
  const languageNames = new Intl.DisplayNames([i18n.language], { type: "language" });
  const localName = useLocalName();
  const { resource, record } = props;
  const translations = Object.fromEntries(
    OTHER_LANGUAGES.map((language) => [language, record?.translations?.[language] ?? ""]),
  );
  const form = useForm<CommonValues & X>({
    initialValues: {
      name: record?.name ?? "",
      translations,
      is_active: record?.is_active ?? true,
      ...props.extra,
    },
    validate: (values) => {
      const errors: FormErrors = {};
      for (const field of ["name", ...(props.required ?? [])] as (keyof typeof values & string)[]) {
        const value = values[field];
        if (value === "" || value === null) errors[field] = t("validation.required");
      }
      return errors;
    },
  });
  return (
    <FormModal
      title={record ? t("crud.editTitle", { name: localName(record) }) : t("crud.newRecord")}
      form={form}
      size={props.size}
      onClose={props.onClose}
      onSubmit={(values) => {
        const input = props.toInput(values);
        return record ? resource.update(record.id, input) : resource.create(input);
      }}
    >
      <TextInput
        label={t("fields.name")}
        required
        maxLength={100}
        data-autofocus
        {...form.getInputProps("name")}
      />
      {OTHER_LANGUAGES.map((language) => (
        <TextInput
          key={language}
          label={t("nomenclatures.nameIn", { language: languageNames.of(language) })}
          maxLength={100}
          {...form.getInputProps(`translations.${language}`)}
        />
      ))}
      {props.children?.(form)}
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
