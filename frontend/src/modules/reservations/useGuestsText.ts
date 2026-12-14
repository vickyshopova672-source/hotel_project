import { useTranslation } from "react-i18next";

/** "2 възрастни, деца: 5, 8 г." */
export function useGuestsText() {
  const { t } = useTranslation();
  return ({ adults, children_ages: ages = [] }: { adults: number; children_ages?: number[] }) =>
    [
      t("reservations.adults", { total: adults }),
      ages.length > 0 && t("reservations.children", { ages: ages.join(", ") }),
    ]
      .filter(Boolean)
      .join(", ");
}
