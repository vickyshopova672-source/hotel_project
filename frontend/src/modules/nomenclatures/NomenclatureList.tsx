import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { ActiveBadge } from "../../crud/ActiveBadge";
import type { Column } from "../../crud/DataTable";
import { RecordLink } from "../../crud/RecordLink";
import type { Resource } from "../../crud/resource";
import { ResourcePage } from "../../crud/ResourcePage";
import type { NomenclatureRecord } from "./api";
import { useLocalName } from "./options";

interface NomenclatureListProps<T extends NomenclatureRecord> {
  resource: Omit<Resource<T>, "create" | "update">;
  title: string;
  /** Inside the page of another record (room types of a hotel). */
  filter?: Record<string, string>;
  createLabel?: string;
  /** Shown between the name and the status. */
  columns?: Column<T>[];
  /** For nomenclatures whose records have their own page. */
  linkTo?: (record: T) => string;
  canDelete?: (record: T) => boolean;
  renderForm: (record: T | null, onClose: () => void) => ReactNode;
}

/** Name and status columns, common for all nomenclatures. */
export function NomenclatureList<T extends NomenclatureRecord>(props: NomenclatureListProps<T>) {
  const { t } = useTranslation();
  const localName = useLocalName();
  const { linkTo } = props;
  const columns: Column<T>[] = [
    {
      key: "name",
      header: t("fields.name"),
      sortBy: "name",
      render: (record) =>
        linkTo ? <RecordLink to={linkTo(record)}>{localName(record)}</RecordLink> : localName(record),
    },
    ...(props.columns ?? []),
    {
      key: "status",
      header: t("crud.status"),
      sortBy: "is_active",
      render: (record) => <ActiveBadge active={record.is_active} />,
    },
  ];
  return (
    <ResourcePage
      resource={props.resource}
      title={props.title}
      filter={props.filter}
      createLabel={props.createLabel ?? t("crud.add")}
      columns={columns}
      nameOf={localName}
      canDelete={props.canDelete}
      renderForm={props.renderForm}
    />
  );
}
