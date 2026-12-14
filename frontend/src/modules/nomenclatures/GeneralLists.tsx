/** Countries, currencies, payment methods and identity documents. */
import { Select, SimpleGrid, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useChoices } from "../../i18n/useChoices";
import { useLabels } from "../../i18n/useLabels";
import { countries, currencies, identityDocumentTypes, paymentMethods } from "./api";
import { NomenclatureForm } from "./NomenclatureForm";
import { NomenclatureList } from "./NomenclatureList";

const upper = (code: string) => code.trim().toUpperCase();
/** Other records store these codes, so they are only deactivated. */
const never = () => false;

export function CountriesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={countries}
      title={t("nomenclatures.countries")}
      canDelete={never}
      columns={[
        { key: "code", header: t("fields.code"), sortBy: "code", render: (country) => country.code },
        { key: "alpha3", header: t("fields.alpha3"), sortBy: "alpha3", render: (country) => country.alpha3 },
      ]}
      renderForm={(country, onClose) => (
        <NomenclatureForm
          resource={countries}
          record={country}
          extra={{ code: country?.code ?? "", alpha3: country?.alpha3 ?? "" }}
          required={["code", "alpha3"]}
          toInput={(values) => ({ ...values, code: upper(values.code), alpha3: upper(values.alpha3) })}
          onClose={onClose}
        >
          {(form) => (
            <SimpleGrid cols={2}>
              <TextInput
                label={t("fields.code")}
                maxLength={2}
                required
                disabled={country !== null}
                {...form.getInputProps("code")}
              />
              <TextInput
                label={t("fields.alpha3")}
                maxLength={3}
                required
                {...form.getInputProps("alpha3")}
              />
            </SimpleGrid>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function CurrenciesList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={currencies}
      title={t("nomenclatures.currencies")}
      canDelete={never}
      columns={[
        { key: "code", header: t("fields.code"), sortBy: "code", render: (currency) => currency.code },
        { key: "symbol", header: t("fields.symbol"), render: (currency) => currency.symbol || "—" },
      ]}
      renderForm={(currency, onClose) => (
        <NomenclatureForm
          resource={currencies}
          record={currency}
          extra={{ code: currency?.code ?? "", symbol: currency?.symbol ?? "" }}
          required={["code"]}
          toInput={(values) => ({ ...values, code: upper(values.code) })}
          onClose={onClose}
        >
          {(form) => (
            <SimpleGrid cols={2}>
              <TextInput
                label={t("fields.code")}
                maxLength={3}
                required
                disabled={currency !== null}
                {...form.getInputProps("code")}
              />
              <TextInput label={t("fields.symbol")} maxLength={5} {...form.getInputProps("symbol")} />
            </SimpleGrid>
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function PaymentMethodsList() {
  const { t } = useTranslation();
  const { formatValue } = useLabels();
  const kinds = useChoices("kind");
  return (
    <NomenclatureList
      resource={paymentMethods}
      title={t("nomenclatures.paymentMethods")}
      columns={[
        {
          key: "kind",
          header: t("fields.kind"),
          sortBy: "kind",
          render: (method) => formatValue(method.kind, "kind"),
        },
      ]}
      renderForm={(method, onClose) => (
        <NomenclatureForm
          resource={paymentMethods}
          record={method}
          extra={{ kind: method?.kind ?? ("cash" as const) }}
          toInput={(values) => values}
          onClose={onClose}
        >
          {(form) => (
            <Select
              label={t("fields.kind")}
              description={t("nomenclatures.kindHint")}
              allowDeselect={false}
              data={kinds}
              {...form.getInputProps("kind")}
            />
          )}
        </NomenclatureForm>
      )}
    />
  );
}

export function IdentityDocumentsList() {
  const { t } = useTranslation();
  return (
    <NomenclatureList
      resource={identityDocumentTypes}
      title={t("nomenclatures.identityDocuments")}
      renderForm={(type, onClose) => (
        <NomenclatureForm
          resource={identityDocumentTypes}
          record={type}
          extra={{}}
          toInput={(values) => values}
          onClose={onClose}
        />
      )}
    />
  );
}
