import { api, type Schemas, unwrap } from "../../api/client";

export type EstiState = Schemas["EstiState"];
export type EstiSettings = Schemas["EstiSettings"];
export type EstiChange = Schemas["EstiChange"];
export type EstiFile = Schemas["EstiFile"];

const byId = (public_id: string) => ({ params: { path: { public_id } } });

export const fetchEstiState = (hotel: string) =>
  unwrap(api.GET("/api/v1/esti/hotels/{public_id}/", byId(hotel)));
export const saveEstiSettings = (hotel: string, body: EstiSettings) =>
  unwrap(api.PATCH("/api/v1/esti/hotels/{public_id}/", { ...byId(hotel), body }));
export const createEstiFile = (hotel: string) =>
  unwrap(api.POST("/api/v1/esti/hotels/{public_id}/create-file/", byId(hotel)));
export const fetchEstiFiles = (property: string, page: number, page_size: number) =>
  unwrap(api.GET("/api/v1/esti/files/", { params: { query: { property, page, page_size } } }));
export const acceptEstiFile = (id: string) =>
  unwrap(api.POST("/api/v1/esti/files/{public_id}/accept/", byId(id)));
export const rejectEstiFile = (id: string) =>
  unwrap(api.POST("/api/v1/esti/files/{public_id}/reject/", byId(id)));
export const estiFileUrl = (id: string) => `/api/v1/esti/files/${id}/download/`;
