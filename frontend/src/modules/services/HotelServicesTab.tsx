import { Alert, Select, Switch } from "@mantine/core";
import { isNotEmpty, useForm } from "@mantine/form";
import { useTranslation } from "react-i18next";

import { ListSelect } from "../../components/ListSelect";
import { ActiveBadge } from "../../crud/ActiveBadge";
import { FormModal } from "../../crud/FormModal";
import { RecordLink } from "../../crud/RecordLink";
import { ResourcePage } from "../../crud/ResourcePage";
import { type HotelService, hotelServices } from "./api";
import { CurrentPrice } from "./CurrentPrice";
import {
  useOutletOptions,
  useServiceCategoryOptions,
  useServiceInfo,
  useServiceOptions,
  useServicesLoaded,
} from "./options";

/** What the hotel offers, where, who sells it and the price today. */
export function HotelServicesTab({ hotelId }: { hotelId: string }) {
  const { t } = useTranslation();
  const serviceInfo = useServiceInfo();
  const categories = useServiceCategoryOptions();
  const outlets = useOutletOptions(hotelId);

  if (outlets.loaded && outlets.options.length === 0) return <Alert>{t("services.noOutlets")}</Alert>;
  return (
    <ResourcePage
      resource={hotelServices}
      filter={{ property: hotelId }}
      title={t("services.services")}
      createLabel={t("services.add")}
      selects={[
        { name: "category", label: t("fields.category"), data: categories },
        { name: "outlet", label: t("fields.outlet"), data: outlets.options },
      ]}
      columns={[
        {
          key: "service",
          header: t("fields.service"),
          sortBy: "service__name",
          render: (record) => (
            <RecordLink to={`/hotels/${hotelId}/services/${record.id}`}>
              {serviceInfo(record.service).name}
            </RecordLink>
          ),
        },
        {
          key: "price",
          header: t("services.currentPrice"),
          render: (record) => <CurrentPrice price={record.current_price} />,
        },
        { key: "unit", header: t("fields.unit"), render: (record) => serviceInfo(record.service).unit },
        {
          key: "outlet",
          header: t("fields.outlet"),
          sortBy: "outlet__name",
          render: (record) => record.outlet_name,
        },
        {
          key: "seller",
          header: t("hotels.seller"),
          sortBy: "outlet__company__name",
          render: (record) => record.company_name,
        },
        {
          key: "status",
          header: t("crud.status"),
          sortBy: "is_active",
          render: (record) => <ActiveBadge active={record.is_active} />,
        },
      ]}
      nameOf={(record) => serviceInfo(record.service).name}
      renderForm={(record, onClose) => (
        <HotelServiceForm record={record} hotelId={hotelId} onClose={onClose} />
      )}
    />
  );
}

interface HotelServiceFormProps {
  record: HotelService | null;
  hotelId: string;
  onClose: () => void;
}

function HotelServiceForm({ record, hotelId, onClose }: HotelServiceFormProps) {
  const { t } = useTranslation();
  const serviceInfo = useServiceInfo();
  const services = useServiceOptions();
  const loaded = useServicesLoaded();
  const outlets = useOutletOptions(hotelId);
  const form = useForm({
    initialValues: {
      service: record?.service ?? "",
      outlet: record?.outlet ?? "",
      is_active: record?.is_active ?? true,
    },
    validate: {
      service: isNotEmpty(t("validation.required")),
      outlet: isNotEmpty(t("validation.required")),
    },
  });
  return (
    <FormModal
      title={record ? t("crud.editTitle", { name: serviceInfo(record.service).name }) : t("services.add")}
      form={form}
      onClose={onClose}
      onSubmit={(values) => (record ? hotelServices.update(record.id, values) : hotelServices.create(values))}
    >
      {loaded && services.length === 0 && <Alert color="yellow">{t("services.noServices")}</Alert>}
      <ListSelect label={t("fields.service")} required data={services} {...form.getInputProps("service")} />
      <Select
        label={t("fields.outlet")}
        description={t("services.outletHint")}
        required
        data={outlets.options}
        {...form.getInputProps("outlet")}
      />
      <Switch label={t("crud.active")} {...form.getInputProps("is_active", { type: "checkbox" })} />
    </FormModal>
  );
}
