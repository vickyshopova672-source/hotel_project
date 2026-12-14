import { NumberInput, Select, SimpleGrid, TextInput } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router";

import { ActiveBadge } from "../../crud/ActiveBadge";
import { FormModal } from "../../crud/FormModal";
import { RecordPage } from "../../crud/RecordPage";
import { ResourcePage } from "../../crud/ResourcePage";
import { useLabels } from "../../i18n/useLabels";
import { useAgeGroupOptions } from "../nomenclatures/options";
import { hotelServices, type ServicePrice, servicePrices } from "./api";
import { CurrentPrice } from "./CurrentPrice";
import { useServiceInfo } from "./options";

/** One service of a hotel with its prices. */
export function HotelServicePage() {
  const { t } = useTranslation();
  const { hotelId } = useParams();
  const serviceInfo = useServiceInfo();
  return (
    <RecordPage
      resource={hotelServices}
      listPath={`/hotels/${hotelId}?tab=services`}
      listLabel={t("services.services")}
      title={(record) => serviceInfo(record.service).name}
      badge={(record) => <ActiveBadge active={record.is_active} />}
      summary={(record) => [
        { label: t("services.currentPrice"), value: <CurrentPrice price={record.current_price} /> },
        { label: t("fields.unit"), value: serviceInfo(record.service).unit },
        { label: t("fields.outlet"), value: record.outlet_name },
        { label: t("hotels.seller"), value: record.company_name },
      ]}
      tabs={[
        {
          key: "prices",
          label: t("services.prices"),
          render: (record) => <Prices hotelServiceId={record.id} />,
        },
      ]}
    />
  );
}

function Prices({ hotelServiceId }: { hotelServiceId: string }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const ageGroups = useAgeGroupOptions();
  const ageGroupName = (id: string | null | undefined) =>
    id ? (ageGroups.find(({ value }) => value === id)?.label ?? "") : t("services.everyone");
  return (
    <ResourcePage
      resource={servicePrices}
      filter={{ hotel_service: hotelServiceId }}
      title={t("services.prices")}
      createLabel={t("services.createPrice")}
      columns={[
        {
          key: "price",
          header: t("fields.price"),
          sortBy: "price",
          render: (record) => formatMoney(record.price),
        },
        {
          key: "age",
          header: t("fields.age_group"),
          sortBy: "age_group__from_age",
          render: (record) => ageGroupName(record.age_group),
        },
        {
          key: "from",
          header: t("fields.valid_from"),
          sortBy: "valid_from",
          render: (record) => formatDate(record.valid_from),
        },
        {
          key: "to",
          header: t("fields.valid_to"),
          sortBy: "valid_to",
          render: (record) => (record.valid_to ? formatDate(record.valid_to) : t("services.untilChanged")),
        },
      ]}
      nameOf={(record) => `${formatMoney(record.price)} (${ageGroupName(record.age_group)})`}
      renderForm={(price, onClose) => (
        <PriceForm price={price} hotelServiceId={hotelServiceId} onClose={onClose} />
      )}
    />
  );
}

interface PriceFormProps {
  price: ServicePrice | null;
  hotelServiceId: string;
  onClose: () => void;
}

function PriceForm({ price, hotelServiceId, onClose }: PriceFormProps) {
  const { t } = useTranslation();
  const { formatMoney } = useLabels();
  const ageGroups = useAgeGroupOptions();
  const form = useForm({
    initialValues: {
      price: (price ? Number(price.price) : "") as number | string,
      age_group: price?.age_group ?? null,
      valid_from: price?.valid_from ?? "",
      valid_to: price?.valid_to ?? "",
    },
    validate: {
      price: isNotEmpty(t("validation.required")),
      valid_from: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={price ? t("crud.editTitle", { name: formatMoney(price.price) }) : t("services.createPrice")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => {
        const input = { ...values, price: String(values.price), valid_to: values.valid_to || null };
        return price
          ? servicePrices.update(price.id, input)
          : servicePrices.create({ ...input, hotel_service: hotelServiceId });
      }}
    >
      <NumberInput
        label={t("fields.price")}
        description={t("services.priceHint")}
        required
        min={0}
        max={99999999}
        decimalScale={2}
        fixedDecimalScale
        allowNegative={false}
        suffix=" €"
        data-autofocus
        {...form.getInputProps("price")}
      />
      <Select
        label={t("fields.age_group")}
        description={t("services.ageGroupHint")}
        placeholder={t("services.everyone")}
        clearable
        data={ageGroups}
        {...form.getInputProps("age_group")}
      />
      <SimpleGrid cols={2}>
        <TextInput
          type="date"
          label={t("fields.valid_from")}
          required
          {...form.getInputProps("valid_from")}
        />
        <TextInput
          type="date"
          label={t("fields.valid_to")}
          description={t("services.untilChangedHint")}
          inputWrapperOrder={["label", "input", "description", "error"]}
          {...form.getInputProps("valid_to")}
        />
      </SimpleGrid>
    </FormModal>
  );
}
