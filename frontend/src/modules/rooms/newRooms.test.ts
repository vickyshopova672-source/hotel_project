import { describe, expect, it } from "vitest";

import { type FloorPlan, parsePastedRooms, roomsByFloors } from "./newRooms";

const plan: FloorPlan = {
  room_type: "dbl",
  building: null,
  fromFloor: 1,
  toFloor: 2,
  perFloor: 2,
  numbering: "floor",
  firstNumber: 1,
  prefix: "",
};
const numbers = (changes: Partial<FloorPlan>) =>
  roomsByFloors({ ...plan, ...changes }).map(({ number }) => number);

describe("roomsByFloors", () => {
  it("numbers the rooms by floor", () => {
    expect(numbers({})).toEqual(["101", "102", "201", "202"]);
    expect(numbers({ numbering: "floor3", firstNumber: 5 })).toEqual(["1005", "1006", "2005", "2006"]);
    expect(numbers({ numbering: "sequence", prefix: "A" })).toEqual(["A1", "A2", "A3", "A4"]);
  });

  it("gives nothing when the floors are reversed", () => {
    expect(numbers({ fromFloor: 3 })).toEqual([]);
  });
});

describe("parsePastedRooms", () => {
  const types = [{ id: "dbl", names: ["DBL", "Двойна", "Double"] }];
  const buildings = [{ id: "a", names: ["Корпус А"] }];
  const parse = (text: string) => parsePastedRooms(text, types, buildings);

  it("reads cells copied from Excel, with or without titles", () => {
    const { rooms, errors } = parse(
      "Номер\tЕтаж\tВид\tСграда\r\n101\t1\tdbl\tкорпус а\r\n102\t-1\tДвойна\r\n",
    );
    expect(errors).toEqual([]);
    expect(rooms).toEqual([
      { number: "101", floor: 1, room_type: "dbl", building: "a" },
      { number: "102", floor: -1, room_type: "dbl", building: null },
    ]);
  });

  it("reports the line of every problem", () => {
    const { rooms, errors } = parse("101\t1\tDBL\n\t1\tDBL\n103\tпърви\tDBL\n104\t1\tSTE\n105\t1\tDBL\tБ");
    expect(rooms).toHaveLength(1);
    expect(errors).toEqual([
      { line: 2, key: "badNumber" },
      { line: 3, key: "badFloor" },
      { line: 4, key: "unknownType", value: "STE" },
      { line: 5, key: "unknownBuilding", value: "Б" },
    ]);
  });
});
