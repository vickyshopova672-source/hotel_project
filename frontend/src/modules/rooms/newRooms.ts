/** Builds the list for adding many rooms at once. Pure functions: no screen, no server. */
import type { NewRoom } from "./api";

export type Numbering = "floor" | "floor3" | "sequence";

export interface FloorPlan {
  room_type: string;
  building: string | null;
  fromFloor: number;
  toFloor: number;
  perFloor: number;
  numbering: Numbering;
  firstNumber: number;
  prefix: string;
}

/** Floors 1-2 with 3 rooms -> 101, 102, 103, 201, 202, 203. */
export function roomsByFloors(plan: FloorPlan): NewRoom[] {
  const rooms: NewRoom[] = [];
  let sequence = plan.firstNumber;
  for (let floor = plan.fromFloor; floor <= plan.toFloor; floor++) {
    for (let i = 0; i < plan.perFloor; i++) {
      const digits = plan.numbering === "floor3" ? 3 : 2;
      const number =
        plan.numbering === "sequence"
          ? String(sequence++)
          : `${floor}${String(plan.firstNumber + i).padStart(digits, "0")}`;
      rooms.push({
        number: plan.prefix.trim() + number,
        floor,
        room_type: plan.room_type,
        building: plan.building,
      });
    }
  }
  return rooms;
}

export interface Named {
  id: string;
  /** Everything people may write for it: code, name, translations. */
  names: string[];
}

export interface PasteError {
  line: number;
  key: "badNumber" | "badFloor" | "unknownType" | "unknownBuilding";
  value?: string;
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const findId = (records: Named[], value: string) =>
  records.find(({ names }) => names.some((name) => same(name, value)))?.id;

/** Cells copied from Excel come as lines with tabs between the columns. */
export function parsePastedRooms(
  text: string,
  types: Named[],
  buildings: Named[],
): { rooms: NewRoom[]; errors: PasteError[] } {
  const rooms: NewRoom[] = [];
  const errors: PasteError[] = [];
  const lines = text.split(/\r?\n/).map((line) => line.split(/\t|;/).map((cell) => cell.trim()));
  const firstFilled = lines.findIndex((cells) => cells.some(Boolean));

  lines.forEach((cells, index) => {
    const [number = "", floor = "", type = "", building = ""] = cells;
    if (!cells.some(Boolean)) return;
    // Column titles: the first line has no digits in the first two columns.
    if (index === firstFilled && !/\d/.test(number + floor)) return;

    const line = index + 1;
    const floorNumber = /^-?\d+$/.test(floor) ? Number(floor) : NaN;
    const typeId = findId(types, type);
    const buildingId = building ? findId(buildings, building) : null;
    if (!number || number.length > 10) errors.push({ line, key: "badNumber" });
    else if (!(floorNumber >= -5 && floorNumber <= 100)) errors.push({ line, key: "badFloor" });
    else if (!typeId) errors.push({ line, key: "unknownType", value: type });
    else if (buildingId === undefined) errors.push({ line, key: "unknownBuilding", value: building });
    else rooms.push({ number, floor: floorNumber, room_type: typeId, building: buildingId });
  });
  return { rooms, errors };
}
