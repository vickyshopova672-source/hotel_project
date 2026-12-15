import { randomId } from "@mantine/hooks";

import { LANGUAGES, MAIN_LANGUAGE } from "../../i18n";
import type { InvoiceLine, LineInput } from "./api";

export const OTHER_LANGUAGES = LANGUAGES.filter((language) => language !== MAIN_LANGUAGE);

type NumberValue = number | string;

/** A line while it is being changed. `link` ties it to a stay or an advance and is only sent back. */
export interface LineValues {
  key: string;
  description: string;
  translations: Record<string, string>;
  unit: string;
  quantity: NumberValue;
  unit_price: NumberValue;
  vat_category: string | null;
  link: Pick<LineInput, "kind" | "reserved_room" | "advance_invoice" | "charge">;
}

const emptyTranslations = () => Object.fromEntries(OTHER_LANGUAGES.map((language) => [language, ""]));

export const newLine = (values: Partial<LineValues> = {}): LineValues => ({
  key: randomId(),
  description: "",
  unit: "piece",
  quantity: 1,
  unit_price: "",
  vat_category: null,
  link: { kind: "other" },
  ...values,
  translations: { ...emptyTranslations(), ...values.translations },
});

export const toValues = (line: InvoiceLine): LineValues =>
  newLine({
    description: line.description,
    translations: line.translations,
    unit: line.unit,
    quantity: Number(line.quantity ?? 1),
    unit_price: Number(line.unit_price),
    vat_category: line.vat_category,
    link: {
      kind: line.kind,
      reserved_room: line.reserved_room,
      advance_invoice: line.advance_invoice,
      charge: line.charge,
    },
  });

export const toInput = (line: LineValues): LineInput => ({
  ...line.link,
  description: line.description.trim(),
  translations: line.translations,
  unit: line.unit as LineInput["unit"],
  quantity: String(line.quantity),
  unit_price: String(line.unit_price),
  vat_category: line.vat_category ?? "",
});

/** To the cent, as the backend rounds it. */
export const amountOf = ({ quantity, unit_price }: LineValues) => {
  const amount = Number(quantity) * Number(unit_price);
  return (Math.sign(amount) * Math.round(Math.abs(amount) * 100 + 1e-6)) / 100;
};
