import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource, type Resource } from "../../crud/resource";

export type Invoice = Schemas["Invoice"];
export type InvoiceLine = Schemas["InvoiceLine"];
export type LineInput = Schemas["InvoiceLineRequest"];
/** In lists: without the lines. */
export type InvoiceRow = Schemas["InvoiceList"];
export type InvoiceKind = Schemas["InvoiceKindEnum"];
export type InvoiceState = Schemas["StateEnum"];
export type NoteKind = Schemas["NoteKindEnum"];
export type TouristTaxRate = Schemas["TouristTaxRate"];

const PATH = "/api/v1/invoices/";
export const invoices = makeResource<"Invoice">(PATH, "invoices");
export const invoiceRows = invoices as unknown as Resource<InvoiceRow>;
export const touristTaxRates = makeResource<"TouristTaxRate">("/api/v1/tourist-tax-rates/", "properties");

const byId = (id: string) => ({ params: { path: { public_id: id } } });

export const draftFromReservation = (body: Schemas["FromReservationRequest"]) =>
  unwrap(api.POST("/api/v1/invoices/from-reservation/", { body }));
export const fetchBooks = (id: string) => unwrap(api.GET("/api/v1/invoices/{public_id}/books/", byId(id)));
export const issueInvoice = (id: string, body: Schemas["IssueRequest"]) =>
  unwrap(api.POST("/api/v1/invoices/{public_id}/issue/", { ...byId(id), body }));
export const cancelInvoice = (id: string, reason: string) =>
  unwrap(api.POST("/api/v1/invoices/{public_id}/cancel/", { ...byId(id), body: { reason } }));
export const makeNote = (id: string, kind: NoteKind, reason: string) =>
  unwrap(api.POST("/api/v1/invoices/{public_id}/note/", { ...byId(id), body: { kind, reason } }));
export const makeInvoice = (id: string) =>
  unwrap(api.POST("/api/v1/invoices/{public_id}/to-invoice/", byId(id)));
export const pdfUrl = (id: string, language: string) => `${PATH}${id}/pdf/?language=${language}`;

/** Everything invoiced for a reservation: a proforma is only an offer and does not count. */
export async function fetchInvoicedTotal(reservation: string): Promise<number> {
  const { results } = await invoiceRows.list({ reservation, state: "issued", page: 1, page_size: 200 });
  const cents = results
    .filter(({ kind }) => kind !== "proforma")
    .map(({ signed_total }) => Math.round(Number(signed_total) * 100));
  return cents.reduce((sum, amount) => sum + amount, 0) / 100;
}
