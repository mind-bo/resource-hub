// The calendar of one item. It draws what the server sent and decides nothing: /free and the desk decide.
import { el, icon, wall, showTime, zoneName } from "./parts.js";

const FROM = 7 * 60, TO = 21 * 60;                      // a bar runs from 7 AM to 9 PM
const RANK = { open: 1, "owner block": 2, taken: 3 };   // the stronger one wins where two overlap
const WORD = { open: "free", "owner block": "owner keeps it", taken: "taken" };

// A day is "2027-01-09", as text. Counting is done in UTC, so no time zone and no summer time takes part.
export const plus = (day, n) => new Date(Date.parse(day) + n * 864e5).toISOString().slice(0, 10);
export const longDay = day => new Date(day).toLocaleDateString("en-US",
  { timeZone: "UTC", weekday: "long", month: "long", day: "numeric" });
const minutes = time => 60 * time.slice(11, 13) + +time.slice(14, 16);

// What one day holds: [{ what, from, to }] in minutes, in order and without overlap. Free time that is over is left out.
export function dayParts(rows, day, now) {
  const next = plus(day, 1), today = [];
  for (const { what, start, end } of rows) {
    const from = what === "open" && wall(start) < now ? now : wall(start), to = wall(end);
    if (from < to && from.slice(0, 10) < next && to > day + "T00:00")
      today.push({ what, from: from < day ? 0 : minutes(from), to: to.slice(0, 10) > day ? 1440 : minutes(to) });
  }
  const cuts = [...new Set(today.flatMap(part => [part.from, part.to]))].sort((a, b) => a - b), parts = [];
  cuts.slice(1).forEach((to, n) => {
    const what = today.filter(part => part.from <= cuts[n] && to <= part.to)
      .map(part => part.what).sort((a, b) => RANK[b] - RANK[a])[0];
    const last = parts.at(-1);
    if (what && last?.what === what && last.to === cuts[n]) last.to = to;
    else if (what) parts.push({ what, from: cuts[n], to });
  });
  return parts;
}

export function dayWord(parts) {
  const free = parts.filter(part => part.what === "open");
  if (free.length) return parts.length > free.length || !free.some(f => f.from < TO && f.to > FROM) ? "Partly free" : "Free";
  return parts.some(part => part.what === "taken") ? "Taken" : parts.length ? "Owner keeps it" : "Not offered";
}

export const dayLine = (day, parts) => `${longDay(day)}: ${parts.map(({ what, from, to }) =>
  from === 0 && to === 1440 ? `${WORD[what]} all day` : `${WORD[what]} ${showTime(from)} to ${showTime(to)}`).join(", ") || "not offered"}.`;

export function bar(parts) {
  const element = el("span", { class: "bar", "aria-hidden": "true" });
  for (const part of parts) {
    const from = Math.max(part.from, FROM), to = Math.min(part.to, TO);
    if (from >= to) continue;
    const piece = el("i", { class: part.what.split(" ")[0] });
    piece.style.left = `${100 * (from - FROM) / (TO - FROM)}%`;      // not setAttribute("style"): the policy blocks that
    piece.style.width = `${100 * (to - from) / (TO - FROM)}%`;
    element.append(piece);
  }
  return element;
}

export const legend = () => el("p", { class: "legend" },
  [["open", "Free"], ["taken", "Taken, with 30 minutes for the inspection"], ["owner block", "Owner keeps it"], [null, "Not offered"]]
    .map(([what, text]) => el("span", {}, bar(what ? [{ what, from: FROM, to: TO }] : []), text)), "Each bar runs 7 AM to 9 PM.");

// A month to choose a day in. onPick(day) is told about every press. show(first, last) marks a day or several.
export function month(item, onPick = () => {}) {
  const now = wall(item.now), today = now.slice(0, 10);
  const parts = day => dayParts(item.calendar, day, now);
  const end = item.calendar.map(row => wall(row.end).slice(0, 10)).sort().at(-1) ?? today;
  let start = today;
  for (let day = today; day <= end; day = plus(day, 1)) if (parts(day).some(part => part.what === "open")) { start = day; break; }
  let first = start, last = start, shown = start.slice(0, 7);
  const title = el("h2", { "aria-live": "polite" }), grid = el("div", { class: "cal" });
  const line = el("p", { class: "daywords", role: "status" });
  const mark = () => {
    for (const button of grid.querySelectorAll("button")) {
      const on = first <= button.value && button.value <= last;
      button.classList.toggle("sel", on);
      button.setAttribute("aria-pressed", on);
    }
    line.textContent = dayLine(first, parts(first)) + (last > first ? ` ${dayLine(last, parts(last))}` : "");
  };
  const show = (from, to = from) => { [first, last] = [from, to]; if (shown !== from.slice(0, 7)) { shown = from.slice(0, 7); draw(); } mark(); };
  const move = (by, name, text) => el("button", { type: "button", class: "btn sec", "aria-label": text, onclick: event => {
    const [year, number] = shown.split("-").map(Number);
    shown = new Date(Date.UTC(year, number - 1 + by)).toISOString().slice(0, 7);
    draw(); mark();
    if (event.currentTarget.disabled) (by < 0 ? next : back).focus();         // a disabled button cannot keep the focus
  } }, icon(name));
  const back = move(-1, "left", "Previous month"), next = move(1, "right", "Next month");
  function draw() {
    const one = `${shown}-01`, before = (new Date(one).getUTCDay() + 6) % 7;          // Monday first
    title.textContent = new Date(one).toLocaleDateString("en-US", { timeZone: "UTC", month: "long", year: "numeric" });
    const cells = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(name => el("div", { class: "dow", "aria-hidden": "true" }, name));
    for (let n = 0; n < before; n++) cells.push(el("div"));
    for (let day = one; day.startsWith(shown); day = plus(day, 1)) {
      const found = parts(day), word = day < today ? "past" : dayWord(found);
      cells.push(el("button", { type: "button", value: day, disabled: day < today, "aria-label": `${longDay(day)}, ${word}`,
        class: `day${{ "Owner keeps it": " k", "Not offered": " none" }[word] ?? ""}`, onclick: () => onPick(day) },
        el("span", { class: "n" }, String(+day.slice(8))), day >= today && [el("span", { class: "w" }, word), bar(found)]));
    }
    grid.replaceChildren(...cells);
    back.disabled = shown <= today.slice(0, 7);
    next.disabled = shown >= [end, today].sort().at(-1).slice(0, 7);
  }
  draw(); mark();
  return { first: start, show, element: el("section", {}, el("div", { class: "cal-head" }, back, title, next),
    el("p", { class: "muted small" }, `Times are in the item's time zone: ${zoneName(item.time_zone)}.`), grid, line, legend()) };
}
