import type { Reservation } from "./api";

/** The fields of a reservation besides its rooms. */
export const detailsValues = (reservation: Reservation | null) => ({
  client: reservation?.client ?? (null as string | null),
  payer: reservation?.payer ?? (null as string | null),
  source: reservation?.source ?? ("phone" as const),
  external_reference: reservation?.external_reference ?? "",
  hold_until: reservation?.hold_until ?? "",
  deposit_amount: (Number(reservation?.deposit_amount ?? 0) || "") as number | string,
  deposit_due: reservation?.deposit_due ?? "",
  notes: reservation?.notes ?? "",
});
export type DetailsValues = ReturnType<typeof detailsValues>;

export const detailsInput = (values: DetailsValues) => ({
  client: values.client ?? "",
  payer: values.payer,
  source: values.source,
  external_reference: values.external_reference,
  hold_until: values.hold_until || null,
  deposit_amount: String(values.deposit_amount || 0),
  deposit_due: values.deposit_due || null,
  notes: values.notes,
});
