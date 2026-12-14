import { Button } from "@mantine/core";
import { IconDownload, IconUserOff } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { ActiveBadge } from "../../crud/ActiveBadge";
import { ConfirmModal } from "../../crud/ConfirmModal";
import { RecordPage } from "../../crud/RecordPage";
import { useAction } from "../../crud/useAction";
import { useLabels } from "../../i18n/useLabels";
import { useCountryOptions } from "../nomenclatures/options";
import { anonymizeClient, type Client, clients, exportClientData } from "./api";
import { useClientName } from "./useClientName";

export function ClientPage() {
  const { t } = useTranslation();
  const { label, formatDate, formatDateTime } = useLabels();
  const nameOf = useClientName();
  const countries = useCountryOptions();
  const canUsePrivacy = usePermissions()("clients.privacy");
  const countryName = (code: string | undefined) => countries.find(({ value }) => value === code)?.label;

  const identity = (client: Client) =>
    client.kind === "person"
      ? [
          { label: t("fields.birth_date"), value: client.birth_date && formatDate(client.birth_date) },
          { label: t("fields.citizenship"), value: countryName(client.citizenship) },
        ]
      : [
          { label: t("fields.eik"), value: client.eik },
          { label: t("fields.vat_number"), value: client.vat_number },
          { label: t("fields.manager_name"), value: client.manager_name },
        ];
  const consent = (client: Client) =>
    client.marketing_consent
      ? `${formatDateTime(client.marketing_consent_at)} – ${client.marketing_consent_source}`
      : t("clients.noConsent");

  return (
    <RecordPage
      resource={clients}
      listPath="/clients"
      listLabel={t("nav.clients")}
      title={nameOf}
      badge={(client) => <ActiveBadge active={client.is_active} />}
      actions={(client) => canUsePrivacy && client.kind === "person" && <PrivacyActions client={client} />}
      summary={(client) => [
        { label: t("fields.kind"), value: label("choices", `client_kind.${client.kind}`) },
        ...identity(client),
        { label: t("fields.phone"), value: client.phone },
        { label: t("fields.email"), value: client.email },
        {
          label: t("fields.address"),
          value: [client.postal_code, client.city, client.address, countryName(client.country)]
            .filter(Boolean)
            .join(", "),
        },
        { label: t("fields.language"), value: label("choices", `language.${client.language}`) },
        { label: t("fields.marketing_consent"), value: consent(client) },
        { label: t("fields.notes"), value: client.notes },
      ]}
    />
  );
}

/** Requests of the person under GDPR: a copy of the data and erasing it. */
function PrivacyActions({ client }: { client: Client }) {
  const { t } = useTranslation();
  const nameOf = useClientName();
  const [confirming, setConfirming] = useState(false);
  const download = useAction(
    async () => saveAsFile(await exportClientData(client.id), `client-${client.id}.json`),
    { successMessage: t("clients.exported") },
  );
  const anonymize = useAction(() => anonymizeClient(client.id), {
    successMessage: t("clients.anonymizeDone"),
    onSuccess: () => setConfirming(false),
  });
  if (client.is_anonymized) return null;
  return (
    <>
      <Button
        variant="default"
        leftSection={<IconDownload size={18} />}
        loading={download.isPending}
        onClick={() => download.mutate(undefined)}
      >
        {t("clients.exportData")}
      </Button>
      <Button
        color="red"
        variant="light"
        leftSection={<IconUserOff size={18} />}
        onClick={() => setConfirming(true)}
      >
        {t("clients.anonymize")}
      </Button>
      {confirming && (
        <ConfirmModal
          title={t("clients.anonymizeTitle")}
          message={t("clients.anonymizeMessage", { name: nameOf(client) })}
          confirmLabel={t("clients.anonymize")}
          loading={anonymize.isPending}
          onConfirm={() => anonymize.mutate(undefined)}
          onClose={() => setConfirming(false)}
        />
      )}
    </>
  );
}

function saveAsFile(data: unknown, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
