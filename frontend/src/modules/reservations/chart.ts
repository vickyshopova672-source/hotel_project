/** Positions on the room chart. Everything is measured in days from its first day. */

export const daysBetween = (from: string, to: string): number =>
  Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);

export interface Period {
  arrival: string;
  departure: string;
}

/** Guests come and leave around noon, so one room fits a departure and an arrival on the same day. */
export function stayPosition({ arrival, departure }: Period, from: string, days: number) {
  const start = Math.max(0, daysBetween(from, arrival) + 0.5);
  const end = Math.min(days, daysBetween(from, departure) + 0.5);
  return { left: start, width: end - start };
}

/** Both days of an outage are included; without an end it goes on. */
export function outagePosition(
  { valid_from, valid_to }: { valid_from: string; valid_to: string | null },
  from: string,
  days: number,
) {
  const start = Math.max(0, daysBetween(from, valid_from));
  const end = valid_to ? Math.min(days, daysBetween(from, valid_to) + 1) : days;
  return { left: start, width: end - start };
}

export const coversNight = ({ arrival, departure }: Period, day: string) => arrival <= day && day < departure;

interface MovedStay extends Period {
  room?: string | null;
  room_since: string;
  earlier_rooms: { room: string; date_from: string; date_to: string }[];
}

/** Guests who were moved to another room are shown in each one only for the days they were in it. */
export function partsInRoom<T extends MovedStay>(stays: T[], room: string): { stay: T; period: Period }[] {
  return stays.flatMap((stay) => [
    ...stay.earlier_rooms
      .filter((earlier) => earlier.room === room)
      .map(({ date_from, date_to }) => ({ stay, period: { arrival: date_from, departure: date_to } })),
    ...(stay.room === room
      ? [{ stay, period: { arrival: stay.room_since, departure: stay.departure } }]
      : []),
  ]);
}

/** Puts stays that overlap on separate lines, using as few lines as possible. Expects them by arrival. */
export function toLines<T extends Period>(stays: T[]): T[][] {
  const lines: T[][] = [];
  for (const stay of stays) {
    const line = lines.find((items) => items[items.length - 1]!.departure <= stay.arrival);
    if (line) line.push(stay);
    else lines.push([stay]);
  }
  return lines;
}
