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
  deposit_manual: reservation?.deposit_manual ?? false,
  release_unpaid: reservation?.release_unpaid ?? false,
  deposit_reason: reservation?.deposit_reason ?? "",
  notes: reservation?.notes ?? "",
});
export type DetailsValues = ReturnType<typeof detailsValues>;

export const detailsInput = (values: DetailsValues) => ({
  client: values.client ?? "",
  payer: values.payer,
  source: values.source,
  external_reference: values.external_reference,
  hold_until: values.hold_until || null,
  // Without it the server takes the prepayment from the policy.
  deposit_manual: values.deposit_manual,
  ...(values.deposit_manual && {
    deposit_amount: String(values.deposit_amount || 0),
    deposit_due: values.deposit_due || null,
    release_unpaid: values.release_unpaid,
    deposit_reason: values.deposit_reason,
  }),
  notes: values.notes,
});
