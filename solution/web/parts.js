// Makes the elements that the screens are built from. It talks to nobody and knows no screen.

// Text always goes in as text. Nothing here ever reads a string as HTML.
export function el(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (value !== false && value != null) element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat().filter(child => child != null && typeof child !== "boolean"));
  return element;
}

export const p = (...text) => el("p", {}, ...text);
export const h = (level, text) => el(`h${level}`, {}, text);
export const link = (to, text, cls) => el("a", { href: `#/${to}`, class: cls }, text);

// --- words -----------------------------------------------------------------------------------

// A time comes as 2027-01-09T14:00:00-05:00. Its first 16 characters are the clock beside the item.
export const wall = time => time.slice(0, 16);
export const show = time => new Date(wall(time) + "Z").toLocaleString("en-US", {
  timeZone: "UTC", weekday: "short", month: "short", day: "numeric", year: "numeric",
  hour: "numeric", minute: "2-digit" });
export const span = (start, end) => `${show(start)} to ${
  wall(start).slice(0, 10) === wall(end).slice(0, 10) ? show(end).split(", ").pop() : show(end)}`;

// Minutes since midnight as a clock shows them: 1050 is 5:30 PM.
export const showTime = minutes => `${Math.floor(minutes / 60) % 12 || 12}:${String(minutes % 60).padStart(2, "0")} ${
  Math.floor(minutes / 60) % 24 < 12 ? "AM" : "PM"}`;

// The time between two moments, in its two largest units: "1 day, 9 hours".
export function ago(from, to) {
  const minutes = Math.floor(Math.abs(new Date(to) - new Date(from)) / 60_000);
  const units = [["day", Math.floor(minutes / 1440)], ["hour", Math.floor(minutes / 60) % 24], ["minute", minutes % 60]];
  const first = units.findIndex(([, n]) => n);
  if (first < 0) return "less than a minute";
  return units.slice(first, first + 2).filter(([, n]) => n).map(([unit, n]) => `${n} ${unit}${n === 1 ? "" : "s"}`).join(", ");
}

// America/Detroit is "Eastern Time" for a person.
export const zoneName = zone => new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "longGeneric" })
  .formatToParts().find(part => part.type === "timeZoneName").value;

// --- icons and chips ---------------------------------------------------------------------------

const PATHS = {
  check: "M5 12.5l4.5 4.5L19 7.5", arrow: "M5 12h13M13 6l6 6-6 6", x: "M6 6l12 12M18 6L6 18",
  eye: "M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12M12 9.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5",
  clock: "M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18", pause: "M9 5v14M15 5v14",
  warning: "M12 4l9 16H3zM12 10v4M12 17v.5", info: "M12 11v6M12 7.5v.5M12 3a9 9 0 100 18 9 9 0 000-18",
  lens: "M11 4a7 7 0 100 14 7 7 0 000-14M20 20l-4-4", wrench: "M14 6a4 4 0 004 5l-9 9-3-3 9-9a4 4 0 00-1-2z",
  ban: "M12 3a9 9 0 100 18 9 9 0 000-18M6 6l12 12", menu: "M4 7h16M4 12h16M4 17h16",
  left: "M15 5l-7 7 7 7", right: "M9 5l7 7-7 7",
};

export function icon(name) {
  const [svg, path] = ["svg", "path"].map(tag => document.createElementNS("http://www.w3.org/2000/svg", tag));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "i");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", PATHS[name]);
  svg.append(path);
  return svg;
}

const CHIPS = {
  "In service": "good check", "On loan": "busy arrow", "Paused": "off pause", "Awaiting inspection": "act eye",
  "Maintenance": "act wrench", "Missing": "bad lens", "Retired": "off ban",
  "Pending": "act clock", "Confirmed": "good check", "Fulfilled": "busy arrow", "Declined": "off x",
  "Cancelled": "off x", "Expired": "off clock",
  "Active": "busy arrow", "Overdue": "bad warning", "Return claimed": "act clock", "Disputed": "bad warning",
  "Returned": "good check", "Lost": "bad lens",
  "Unread": "act info", "Yours": "off", "Not taking requests": "off ban",
};

export function chip(word) {
  const [color, picture] = (CHIPS[word] ?? "off").split(" ");
  return el("span", { class: `chip ${color}` }, picture && icon(picture), word);
}

// "Not taking requests" stands only where no other chip says why.
export const itemChips = item => [chip(item.on_loan ? "On loan" : item.state), item.paused && chip("Paused"),
  item.mine && chip("Yours"),
  !item.open_to_requests && !item.paused && item.state === "In service" && chip("Not taking requests")];

// --- boxes, lists and messages -----------------------------------------------------------------

export const box = (title, ...children) => el("section", { class: "box stack" }, title && h(2, title), ...children);
export const strong = (title, ...children) => el("section", { class: "box strong stack" }, title && h(2, title), ...children);

// Two columns of a name and its value. A row without a value is left out.
export const facts = rows => el("dl", { class: "facts" },
  rows.filter(([, value]) => value != null && value !== "" && value !== false)
    .flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, value)]));

export const list = rows => el("ul", { class: "list" }, rows.map(row => row.localName === "li" ? row : el("li", {}, row)));

export const empty = (title, text, ...actions) => el("div", { class: "empty" }, h(2, title), text && p(text), ...actions);

// The top of a screen, with its only h1. The h1 can take the focus, so that a new screen is read from there.
export const head = (title, under, ...right) => el("div", { class: "head" },
  el("div", {}, el("h1", { tabindex: "-1" }, title), under && el("p", { class: "muted" }, under)),
  right.length > 0 && el("div", { class: "title" }, ...right));

const KINDS = { ok: "check", info: "info", warn: "warning", bad: "warning" };

export const msg = (kind, title, ...more) => el("div", { class: `msg ${kind}` }, icon(KINDS[kind]),
  el("div", {}, title && el("b", {}, title), title && " ", ...more));

// Pickup, On loan, Return, Inspection: what is done, what is on, what comes. 5 means that all are done.
export const steps = (now, fail = false) => el("ol", { class: "steps" },
  [["Pickup", "Code and handover"], ["On loan", "Until the due time"], ["Return", "Back to the owner"], ["Inspection", "Owner checks it"]]
    .map(([name, words], n) => el("li", { class: n + 1 < now ? "done" : n + 1 === now ? (fail ? "fail" : "now") : null,
      "aria-current": n + 1 === now && "step" },
    name, el("span", {}, words), el("i", { class: "sr" }, n + 1 < now ? "Done" : n + 1 === now ? "Now" : "Later"))));

// One named input. more: type, options, value, hint, area (several lines), and any attribute of the input.
export function field(name, label, more = {}) {
  const { type = "text", options, value, hint, area, ...rest } = more;
  if (type === "checkbox")
    return el("label", { class: "check" }, el("input", { type, name, value, ...rest }), label);
  const input = options
    ? el("select", { name, ...rest }, options.map(o => el("option", { value: o, selected: o === value }, o || "Any")))
    : area ? el("textarea", { name, required: true, maxlength: 2000, ...rest }, value)
    : el("input", { type, name, value, required: true, maxlength: 200, ...rest });
  return el("label", { class: "f" }, label, hint && el("small", {}, hint), input);
}
