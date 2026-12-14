import { SimpleGrid, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { FormModal } from "../../crud/FormModal";
import { ResourcePage } from "../../crud/ResourcePage";
import { type SupplierContact, supplierContacts } from "./api";

export function SupplierContactsTab({ supplierId }: { supplierId: string }) {
  const { t } = useTranslation();
  return (
    <ResourcePage
      resource={supplierContacts}
      filter={{ supplier: supplierId }}
      title={t("suppliers.contacts")}
      createLabel={t("suppliers.createContact")}
      columns={[
        { key: "name", header: t("fields.name"), sortBy: "name", render: (contact) => contact.name },
        {
          key: "position",
          header: t("fields.position"),
          sortBy: "position",
          render: (contact) => contact.position || "—",
        },
        { key: "phone", header: t("fields.phone"), render: (contact) => contact.phone || "—" },
        { key: "email", header: t("fields.email"), render: (contact) => contact.email || "—" },
      ]}
      nameOf={(contact) => contact.name}
      renderForm={(contact, onClose) => (
        <ContactForm contact={contact} supplierId={supplierId} onClose={onClose} />
      )}
    />
  );
}

interface ContactFormProps {
  contact: SupplierContact | null;
  supplierId: string;
  onClose: () => void;
}

function ContactForm({ contact, supplierId, onClose }: ContactFormProps) {
  const { t } = useTranslation();
  const form = useForm({
    initialValues: {
      name: contact?.name ?? "",
      position: contact?.position ?? "",
      phone: contact?.phone ?? "",
      email: contact?.email ?? "",
    },
    validate: { name: isNotEmpty(t("validation.required")) },
  });
  return (
    <FormModal
      title={contact ? t("crud.editTitle", { name: contact.name }) : t("suppliers.createContact")}
      form={form}
      onClose={onClose}
      onSubmit={(values) =>
        contact
          ? supplierContacts.update(contact.id, values)
          : supplierContacts.create({ ...values, supplier: supplierId })
      }
    >
      <SimpleGrid cols={2}>
        <TextInput
          label={t("fields.name")}
          required
          maxLength={200}
          data-autofocus
          {...form.getInputProps("name")}
        />
        <TextInput label={t("fields.position")} maxLength={100} {...form.getInputProps("position")} />
        <TextInput label={t("fields.phone")} maxLength={50} {...form.getInputProps("phone")} />
        <TextInput label={t("fields.email")} type="email" {...form.getInputProps("email")} />
      </SimpleGrid>
    </FormModal>
  );
}
