/** Calendar days as "2027-07-05", without time zones. */

export function toIso(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

/** The first day of the month that is `months` after the month of `date`. */
export function startOfMonth(date: Date, months = 0): Date {
  return new Date(date.getFullYear(), date.getMonth() + months, 1);
}

export function daysOfMonth(date: Date): Date[] {
  const count = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  return Array.from({ length: count }, (_, index) => addDays(startOfMonth(date), index));
}

/** 1 = Monday ... 7 = Sunday, as on the backend. */
export const isoWeekday = (date: Date): number => date.getDay() || 7;

export const ALL_WEEK = [1, 2, 3, 4, 5, 6, 7];

/** "пн", "вт", ... in the given language. */
export function weekdayName(weekday: number, language: string): string {
  // 1 January 2024 was a Monday.
  return new Intl.DateTimeFormat(language, { weekday: "short" }).format(new Date(2024, 0, weekday));
}
