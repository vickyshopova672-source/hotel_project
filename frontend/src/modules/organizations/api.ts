import { api, type Schemas, unwrap } from "../../api/client";
import { makeResource } from "../../crud/resource";

export type Company = Schemas["Company"];
export type BankAccount = Schemas["BankAccount"];
export type InvoiceBook = Schemas["InvoiceBook"];
export type Hotel = Schemas["Property"];
export type Operator = Schemas["PropertyOperator"];
export type Building = Schemas["Building"];
export type Outlet = Schemas["Outlet"];

export const companies = makeResource<"Company">("/api/v1/companies/", "companies");
export const bankAccounts = makeResource<"BankAccount">("/api/v1/bank-accounts/", "companies");
export const invoiceBooks = makeResource<"InvoiceBook">("/api/v1/invoice-books/", "companies");

export const hotels = makeResource<"Property">("/api/v1/properties/", "properties");
export const operators = makeResource<"PropertyOperator">("/api/v1/property-operators/", "properties");
export const buildings = makeResource<"Building">("/api/v1/buildings/", "properties");
export const outlets = makeResource<"Outlet">("/api/v1/outlets/", "properties");

export const fetchCompanyOptions = () => unwrap(api.GET("/api/v1/companies/options/"));
export const fetchHotelOptions = () => unwrap(api.GET("/api/v1/properties/options/"));
