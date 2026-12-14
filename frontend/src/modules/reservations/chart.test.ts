import { expect, it } from "vitest";

import { coversNight, daysBetween, outagePosition, stayPosition, toLines } from "./chart";

const stay = (arrival: string, departure: string) => ({ arrival, departure });

it("counts days also when the clocks change", () => {
  expect(daysBetween("2027-03-27", "2027-03-29")).toBe(2);
  expect(daysBetween("2027-10-30", "2027-11-01")).toBe(2);
});

it("draws a stay from noon to noon and cuts it at the edges", () => {
  const position = (arrival: string, departure: string) =>
    stayPosition(stay(arrival, departure), "2027-07-10", 7);
  expect(position("2027-07-11", "2027-07-13")).toEqual({ left: 1.5, width: 2 });
  expect(position("2027-07-08", "2027-07-10")).toEqual({ left: 0, width: 0.5 });
  expect(position("2027-07-16", "2027-07-20")).toEqual({ left: 6.5, width: 0.5 });
});

it("draws an outage with both of its days", () => {
  const position = (valid_from: string, valid_to: string | null) =>
    outagePosition({ valid_from, valid_to }, "2027-07-10", 7);
  expect(position("2027-07-11", "2027-07-11")).toEqual({ left: 1, width: 1 });
  expect(position("2027-07-01", null)).toEqual({ left: 0, width: 7 });
});

it("leaves the night after the departure free", () => {
  expect(coversNight(stay("2027-07-10", "2027-07-12"), "2027-07-11")).toBe(true);
  expect(coversNight(stay("2027-07-10", "2027-07-12"), "2027-07-12")).toBe(false);
});

it("needs a new line only for stays that overlap", () => {
  const [a, b, c] = [
    stay("2027-07-10", "2027-07-12"),
    stay("2027-07-11", "2027-07-13"),
    stay("2027-07-12", "2027-07-14"),
  ];
  expect(toLines([a, b, c])).toEqual([[a, c], [b]]);
});
