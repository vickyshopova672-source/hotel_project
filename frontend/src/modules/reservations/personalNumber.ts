const WEIGHTS = [2, 4, 8, 5, 10, 9, 7, 3, 6];

/** Birth date and sex from a Bulgarian personal number (ЕГН); null if it is not a valid one. */
export function readEgn(value: string): { birth_date: string; sex: "M" | "F" } | null {
  const number = value.replace(/\s/g, "");
  if (!/^\d{10}$/.test(number)) return null;
  const digits = [...number].map(Number);
  const sum = WEIGHTS.reduce((total, weight, index) => total + weight * digits[index]!, 0);
  if ((sum % 11) % 10 !== digits[9]) return null;
  // The month also says in which century: 1-12, 21-32 (19th) or 41-52 (21st).
  const coded = Number(number.slice(2, 4));
  const century = { 0: 1900, 1: 1800, 2: 2000 }[Math.floor(coded / 20)];
  if (century === undefined) return null;
  const month = String(coded % 20).padStart(2, "0");
  const birth_date = `${century + Number(number.slice(0, 2))}-${month}-${number.slice(4, 6)}`;
  const parsed = new Date(`${birth_date}T00:00:00Z`);
  // "31 February" becomes a day in March.
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== birth_date) return null;
  return { birth_date, sex: digits[8]! % 2 === 0 ? "M" : "F" };
}
