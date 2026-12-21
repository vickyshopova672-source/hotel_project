import { api, type Schemas, unwrap } from "../../api/client";

export type Report = Schemas["Report"];
export type ReportTable = Schemas["ReportTable"];
export type ColumnType = Schemas["ReportColumnTypeEnum"];

/** What is chosen: a hotel or a company, and the days that the report needs. */
export interface ReportQuery {
  property?: string;
  company?: string;
  date_from?: string;
  date_to?: string;
}

export const fetchReports = () => unwrap(api.GET("/api/v1/reports/"));
export const fetchReport = (name: string, query: ReportQuery) =>
  unwrap(api.GET("/api/v1/reports/{name}/", { params: { path: { name }, query } }));
export const excelUrl = (name: string, query: ReportQuery, language: string) =>
  `/api/v1/reports/${name}/excel/?${new URLSearchParams({ ...query, language })}`;
