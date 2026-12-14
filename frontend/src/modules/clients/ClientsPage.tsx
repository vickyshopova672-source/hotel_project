import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { clients } from "./api";
import { ClientForm } from "./ClientForm";
import { useClientName } from "./useClientName";

export function ClientsPage() {
  const { t } = useTranslation();
  const { label } = useLabels();
  const kinds = useChoices("client_kind");
  const nameOf = useClientName();
  return (
    <ResourcePage
      resource={clients}
      title={t("nav.clients")}
      createLabel={t("clients.create")}
      selects={[{ name: "kind", label: t("fields.kind"), data: kinds }]}
      columns={[
        {
          key: "name",
          header: t("fields.name"),
          sortBy: "display_name",
          render: (client) => <RecordLink to={`/clients/${client.id}`}>{nameOf(client)}</RecordLink>,
        },
        {
          key: "kind",
          header: t("fields.kind"),
          sortBy: "kind",
          render: (client) => label("choices", `client_kind.${client.kind}`),
        },
        { key: "phone", header: t("fields.phone"), render: (client) => client.phone || "—" },
        { key: "email", header: t("fields.email"), render: (client) => client.email || "—" },
        { key: "eik", header: t("fields.eik"), render: (client) => client.eik || "—" },
        {
          key: "status",
          header: t("crud.status"),
          sortBy: "is_active",
          render: (client) => <ActiveBadge active={client.is_active} />,
        },
      ]}
      nameOf={nameOf}
      canEdit={(client) => !client.is_anonymized}
      renderForm={(client, onClose) => <ClientForm client={client} onClose={onClose} />}
    />
  );
}
