import { type CSSProperties, type DragEvent, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useLabels } from "../../i18n/useLabels";
import { isoWeekday, weekdayName } from "../pricing/dates";
import { type ChartRoom, type ChartStay, isOpen, type RoomChartData, STATUS_COLORS } from "./api";
import { coversNight, outagePosition, partsInRoom, type Period, stayPosition, toLines } from "./chart";
import classes from "./RoomChart.module.css";
import { useGuestsText } from "./useGuestsText";

interface RoomChartProps {
  data: RoomChartData;
  /** The shown days, as "2027-07-05". */
  days: string[];
  today: string;
  canManage: boolean;
  /** `room` is null when the stay is left without a room. */
  onMove: (stay: ChartStay, room: ChartRoom | null) => void;
  onNew: (room: ChartRoom, day: string) => void;
}

const isWeekend = (day: string) => isoWeekday(new Date(`${day}T00:00`)) >= 6;

/** Rooms by rows, days by columns. A stay is moved to another room of its type by dragging. */
export function RoomChart({ data, days, today, canManage, onMove, onNew }: RoomChartProps) {
  const { t, i18n } = useTranslation();
  const [dragged, setDragged] = useState<ChartStay | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const from = days[0]!;
  const inDays = ({ left, width }: { left: number; width: number }): CSSProperties => ({
    left: `${(left / days.length) * 100}%`,
    width: `${(width / days.length) * 100}%`,
  });
  const marks = (day: string) => ({
    "data-weekend": isWeekend(day) || undefined,
    "data-today": day === today || undefined,
  });
  const drop = () => {
    setDragged(null);
    setOver(null);
  };

  /** A row that takes stays of one room type. */
  const row = (key: string, label: string, typeId: string, room: ChartRoom | null, track: ReactNode) => {
    const accepts = dragged?.room_type === typeId && dragged.room !== (room?.id ?? null);
    const allow = (event: DragEvent) => {
      if (!accepts) return;
      event.preventDefault();
      setOver(key);
    };
    return (
      <div
        key={key}
        role="group"
        aria-label={label}
        className={classes.row}
        data-disabled={(dragged && dragged.room_type !== typeId) || undefined}
        data-over={(accepts && over === key) || undefined}
        // Both are needed: after a quick move the stay may be dropped before the first "over".
        onDragEnter={allow}
        onDragOver={allow}
        onDrop={(event) => {
          if (!accepts) return;
          event.preventDefault();
          onMove(dragged, room);
          drop();
        }}
      >
        <div className={classes.label}>{label}</div>
        <div className={classes.track}>{track}</div>
      </div>
    );
  };
  const emptyDay = (day: string) => <div key={day} className={classes.day} {...marks(day)} />;
  const bar = (stay: ChartStay, period: Period = stay) => (
    <StayBar
      key={stay.id + period.arrival}
      stay={stay}
      style={inDays(stayPosition(period, from, days.length))}
      draggable={canManage && isOpen(stay.status)}
      onDragStart={() => setDragged(stay)}
      onDragEnd={drop}
    />
  );

  const roomRow = (room: ChartRoom) => {
    const parts = partsInRoom(data.stays, room.id);
    const outages = data.outages.filter((outage) => outage.room === room.id);
    const isFree = (day: string) =>
      day >= today &&
      !parts.some(({ period }) => coversNight(period, day)) &&
      !outages.some(
        ({ valid_from, valid_to }) => valid_from <= day && (valid_to === null || day <= valid_to),
      );
    const track = (
      <>
        {days.map((day) =>
          canManage && isFree(day) ? (
            <button
              key={day}
              type="button"
              // Thousands of days would make the keyboard useless; "New reservation" does the same.
              tabIndex={-1}
              className={classes.day}
              aria-label={t("chart.newStay", { room: room.number, day })}
              onClick={() => onNew(room, day)}
              {...marks(day)}
            >
              +
            </button>
          ) : (
            emptyDay(day)
          ),
        )}
        {outages.map((outage) => (
          <div
            key={outage.id}
            className={classes.outage}
            style={inDays(outagePosition(outage, from, days.length))}
            title={`${t("chart.outage")}: ${outage.reason}`}
          >
            {outage.reason}
          </div>
        ))}
        {parts.map(({ stay, period }) => bar(stay, period))}
      </>
    );
    return row(room.id, t("chart.room", { number: room.number }), room.room_type, room, track);
  };

  const waitingRows = (typeId: string) => {
    const lines = toLines(data.stays.filter((stay) => stay.room_type === typeId && !stay.room));
    // While moving there is always a place to take the room away.
    if (lines.length === 0 && dragged?.room_type === typeId) lines.push([]);
    return lines.map((stays, index) =>
      row(
        `${typeId} ${index}`,
        t("chart.noRoom"),
        typeId,
        null,
        <>
          {days.map(emptyDay)}
          {stays.map((stay) => bar(stay))}
        </>,
      ),
    );
  };

  return (
    <div className={classes.scroll} style={{ "--days": days.length } as CSSProperties}>
      <div className={classes.row}>
        <div className={classes.label} />
        <div className={classes.track}>
          {days.map((day) => (
            <div key={day} className={classes.day} {...marks(day)}>
              <b>
                {day === from || day.endsWith("-01")
                  ? `${day.slice(8)}.${day.slice(5, 7)}`
                  : Number(day.slice(8))}
              </b>
              {weekdayName(isoWeekday(new Date(`${day}T00:00`)), i18n.language)}
            </div>
          ))}
        </div>
      </div>
      {data.types.map((type) => (
        <section key={type.id} aria-label={type.name}>
          <div className={classes.row} data-type>
            <div className={classes.label}>{type.name}</div>
            <div className={classes.track}>
              {type.free.map((free, index) => (
                <div
                  key={days[index]}
                  className={classes.day}
                  title={t("reservations.free", { total: free })}
                  style={free < 1 ? { color: "var(--mantine-color-red-7)" } : undefined}
                >
                  {free}
                </div>
              ))}
            </div>
          </div>
          {data.rooms.filter((room) => room.room_type === type.id).map(roomRow)}
          {waitingRows(type.id)}
        </section>
      ))}
    </div>
  );
}

interface StayBarProps {
  stay: ChartStay;
  style: CSSProperties;
  draggable: boolean;
  onDragStart: () => void;
  onDragEnd: () => void;
}

function StayBar({ stay, style, draggable, onDragStart, onDragEnd }: StayBarProps) {
  const { t } = useTranslation();
  const { formatDate, label } = useLabels();
  const guestsText = useGuestsText();
  const name = stay.client_name || t("clients.anonymized");
  const details = [
    `№ ${stay.number} ${name}`,
    `${formatDate(stay.arrival)} – ${formatDate(stay.departure)}`,
    guestsText(stay),
    label("choices", `status.${stay.status}`),
  ];
  return (
    <Link
      to={`/reservations/${stay.reservation}`}
      className={classes.stay}
      style={{ ...style, background: `var(--mantine-color-${STATUS_COLORS[stay.status]}-3)` }}
      title={details.join("\n")}
      draggable={draggable}
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        onDragStart();
      }}
      onDragEnd={onDragEnd}
    >
      {name}
    </Link>
  );
}
