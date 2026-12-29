import { Alert, Button, Group, Modal, Stack } from "@mantine/core";
import type { UseFormReturnType } from "@mantine/form";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../api/errors";
import { useErrorMessage } from "../i18n/useErrorMessage";
import { useAction } from "./useAction";

interface FormModalProps<V extends object> {
  title: string;
  /** Form fields must be named as in the API, so that its errors land on the right field. */
  form: UseFormReturnType<V>;
  onSubmit: (values: V) => Promise<unknown>;
  onClose: () => void;
  successMessage?: string;
  submitLabel?: string;
  /** For the button that closes the dialog, where "cancel" would be ambiguous. */
  closeLabel?: string;
  size?: string;
  children: ReactNode;
}

/** Dialog with a form: saving, validation errors per field, closing on success. */
export function FormModal<V extends object>(props: FormModalProps<V>) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { form } = props;
  const [alert, setAlert] = useState<string | null>(null);
  const save = useAction(props.onSubmit, {
    successMessage: props.successMessage ?? t("crud.saved"),
    onSuccess: props.onClose,
    silentError: true,
  });

  const showError = (error: unknown) => {
    const fieldErrors = error instanceof ApiError ? error.fieldErrors : {};
    const other: string[] = [];
    for (const [field, messages] of Object.entries(fieldErrors)) {
      if (field in form.getValues()) form.setFieldError(field, messages.join(" "));
      else other.push(...messages);
    }
    const isValidation = error instanceof ApiError && error.code === "validation_error";
    setAlert(isValidation && other.length > 0 ? other.join(" ") : errorMessage(error));
  };

  const submit = form.onSubmit((values) => {
    setAlert(null);
    save.mutate(values, { onError: showError });
  });

  return (
    <Modal
      opened
      onClose={props.onClose}
      title={props.title}
      size={props.size ?? "lg"}
      closeOnClickOutside={false}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form
        noValidate
        onSubmit={(event) => {
          // The dialog may be opened from another form, which must not be submitted with it.
          event.stopPropagation();
          submit(event);
        }}
      >
        <Stack>
          {alert && (
            <Alert color="red" role="alert">
              {alert}
            </Alert>
          )}
          {props.children}
          <Group justify="flex-end">
            <Button variant="default" onClick={props.onClose}>
              {props.closeLabel ?? t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {props.submitLabel ?? t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
