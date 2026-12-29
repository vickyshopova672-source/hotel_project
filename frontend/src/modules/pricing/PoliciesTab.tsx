import { Alert, Badge, Stack } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { NomenclatureList } from "../nomenclatures/NomenclatureList";
import { policies } from "./api";
import { Conditions } from "./Conditions";
import { PolicyForm } from "./PolicyForm";

/** When a stay is paid and what a cancellation costs: chosen once, used by every new reservation. */
export function PoliciesTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  return (
    <Stack>
      <Alert color="blue">{t("policies.hint")}</Alert>
      <NomenclatureList
        resource={policies}
        filter={{ property: hotelId }}
        title={t("policies.title")}
        createLabel={t("policies.create")}
        columns={[
          {
            key: "conditions",
            header: t("policies.conditions"),
            render: (policy) => <Conditions lines={policy.description} />,
          },
          {
            key: "default",
            header: t("policies.use"),
            sortBy: "is_default",
            render: (policy) => policy.is_default && <Badge miw="max-content">{t("policies.default")}</Badge>,
          },
        ]}
        canDelete={(policy) => !policy.is_default}
        renderForm={(policy, onClose) => <PolicyForm policy={policy} hotelId={hotelId} onClose={onClose} />}
      />
    </Stack>
  );
}
