import { el, p, h, link, wall, show, span, ago, zoneName, icon, chip, itemChips, facts, box, strong, list, empty, head, msg,
  steps, field } from "./parts.js";
import { month, longDay, plus, dayParts, dayWord, dayLine, bar, legend } from "./calendar.js";

// --- talking to the server -------------------------------------------------------------

// early: the server names the seconds to wait. That means "later", and not "no". Too many wrong passwords are a 429 too, but a no.
class Refusal extends Error {
  constructor(answer, response) {
    super(answer.refused ?? answer.detail);
    this.nextFree = answer.next_free;
    this.status = response.status;
    this.early = response.headers.has("Retry-After");
  }
}

// "Not now" and not "no": too fast, or a 503. Only a question gets that one: too many people search, it took too long, or a part is away.
// The page never asks again by itself. If many pages did, they would keep the server as busy as it is.
const later = problem => problem.early || problem.status === 503;

async function call(method, path, body, key) {
  const id = crypto.randomUUID().replaceAll("-", "").slice(0, 16);      // made here, so we know it even if no answer comes
  try { return await once(id, method, path, body, key); }
  catch (problem) { problem.request = id; throw problem; }
}

async function once(id, method, path, body, key) {
  const headers = { "Content-Type": "application/json", "X-Request-ID": id };
  if (key) headers["Idempotency-Key"] = key;
  const response = await fetch(path, {
    method, headers, body: body && JSON.stringify(body), signal: AbortSignal.timeout(10_000) });
  if (response.status >= 500 && method !== "GET") throw new Error("The server did not decide.");
  const answer = response.status === 204 ? null : await response.json();
  if (response.status === 401 && me) { me = null; go("explore", "You are signed out.", "info", answer.refused, withId({ request: id })); }
  if (!response.ok) throw new Refusal(answer, response);
  if (response.headers.get("X-Partial")) lacking.add(answer);
  for (const one of [answer].flat()) if (one?.now) one.came = Date.now();      // so that nowAt can add the time since then
  return answer;
}

const get = path => call("GET", path);

// The answers that lack the items of a part of the product which does not answer at the moment.
const lacking = new WeakSet();

const unanswered = new Map();       // what was asked -> its request key, until an answer arrives

async function change(method, path, body) {
  const asked = JSON.stringify([method, path, body]);
  const key = unanswered.get(asked) ?? crypto.randomUUID();
  unanswered.set(asked, key);
  for (let wait = 500; ; wait *= 2) {
    try {
      const answer = await call(method, path, body, key);
      unanswered.delete(asked);                 // yes: this intention is finished
      return answer;
    } catch (problem) {
      if (problem instanceof Refusal && !problem.early) unanswered.delete(asked);       // no is an answer too, "later" is not
      if (problem instanceof Refusal || wait > 2000) throw problem;
      await new Promise(done => setTimeout(done, wait * (0.5 + Math.random() / 2)));      // no answer: same key again
    }
  }
}

// --- forms, steps and messages ------------------------------------------------------------

const optional = { required: false };
const when = { type: "datetime-local" };

// What stands in bold above a refusal, by the words of the button. The server's sentence follows, unchanged.
const NOT = { "Send request": "Not sent.", "Borrow now": "Not borrowed.", "Sign in": "Not signed in.",
  "Create account": "No account was made.", "Approve": "Not approved.", "Decline": "Not declined.",
  "Hand over": "Not handed over.", "Search": "Not searched.", "Available now": "Not searched.",
  "Withdraw request": "Not withdrawn.", "Cancel reservation": "Not cancelled.", "Add window": "Not added.",
  "Block period": "Not blocked.", "Send to maintenance": "Not sent to maintenance.", "Mark as repaired": "Not saved.",
  "Retire item": "Not retired.", "Beyond repair: retire": "Not retired.", "List item": "Not listed.", "Save changes": "Not saved.",
  "It is back": "Not saved.", "I found it: it is back": "Not saved.", "Acknowledge the return": "Not acknowledged.",
  "Mark as found": "Not saved.", "Confirm the loss": "Not confirmed.", "Pass: release it": "Not saved.",
  "Fail: send to maintenance": "Not saved.", "Send damage report": "Not sent.", "Report it missing": "Not sent.",
  "Send": "Not sent.", "Sign out": "Not signed out." };

// buttons: a text, or several [text, class, value, type]. The value of the pressed one is the third thing that send gets.
// Enter in a field presses the first one, but never one of the type "button". A link such as "Discard" can stand among them.
function form(buttons, send, ...fields) {
  const made = (typeof buttons === "string" ? [[buttons]] : buttons).map(one => {
    if (one instanceof Element) return one;
    const [text, cls = "btn", value, type = "submit"] = one;
    return el("button", { class: cls, value, type, onclick: type === "button" ? event => at.reportValidity() && press(event.currentTarget) : null }, text);
  });
  const press = async pressed => {
    const values = Object.fromEntries(new FormData(at));
    for (const wrong of at.querySelectorAll(".invalid")) mark(wrong);
    for (const button of made) button.disabled = true;
    await attempt(() => send(values, at, pressed.value).catch(problem => {
      if (problem.status === 422) mark(fieldOf(at, problem.message), problem.message);
      throw problem;
    }), NOT[pressed.textContent]);
    for (const button of made) button.disabled = false;
  };
  const at = el("form", { class: "stack", onsubmit: event => {
    event.preventDefault();
    const pressed = event.submitter ?? made[0];
    if (pressed.type === "submit") press(pressed);
  } }, ...fields, el("div", { class: "actions" }, ...made));
  return at;
}

// A 422 begins with the name of the field: "time_zone: There is no such zone." A line of a list has its number there.
function fieldOf(form, sentence) {
  const name = sentence.split(":")[0];
  return form.elements.namedItem(/^\d+$/.test(name) ? "accessories" : name)?.closest("label.f");
}

// Marks a field as wrong, with the words of the server behind its name. Without a sentence it is good again.
function mark(label, sentence) {
  if (!label) return;
  label.classList.toggle("invalid", !!sentence);
  label.querySelector(".fieldmsg")?.remove();
  label.querySelector("input, select, textarea").setAttribute("aria-invalid", !!sentence);
  if (sentence) label.append(el("small", { class: "fieldmsg" }, sentence.replace(/^\w+: /, "")));
}

// A button for one step that needs nothing more than a press.
// question: what ask() asks first. Its red button has the words of this one, if the question gives no others.
// done(answer): what say() says then.
const step = (text, path, { method = "POST", cls = "sec", question, done = stands } = {}) =>
  el("button", { type: "button", class: `btn ${cls}`, onclick: async event => {
    const button = event.currentTarget;
    if (question && !await ask(...question, text)) return;
    button.disabled = true;
    await attempt(async () => {
      const now = await change(method, path);
      await draw();
      say(...done(now));
    }, NOT[text]);
    button.disabled = false;
  } }, text);

const stands = now => [now.id ? `${now.id} is ${now.state}${now.reason ? `: ${now.reason}` : ""}.` : `${now.code} is ${standing(now)}.`];

// Asks before something that cannot be undone. The focus is on the harmless button, and Escape presses it too.
// The browser keeps the keyboard inside, and gives the focus back at the end.
function ask(title, text, keep, go) {
  const answer = (words, value, cls) => el("button", { type: "button", class: `btn ${cls}`, onclick: () => dialog.close(value) }, words);
  const dialog = el("dialog", { role: "alertdialog", "aria-labelledby": "asked", "aria-describedby": "asked-more" },
    el("h2", { id: "asked" }, title), el("p", { id: "asked-more" }, text),
    el("div", { class: "actions" }, answer(keep, "", "sec"), answer(go, "yes", "danger solid")));
  document.body.append(dialog);
  dialog.showModal();                           // the focus goes to the first button
  return new Promise(done => dialog.addEventListener("close", () => {
    dialog.remove();
    done(dialog.returnValue === "yes");
  }));
}

// A checkbox that is sent at once. After an answer the screen is drawn again, so it shows what the server says.
const toggle = (text, hint, on, pathOn, pathOff) => el("div", {}, field("", text, { type: "checkbox", checked: on, onchange: async event => {
  const place = event.currentTarget, wanted = place.checked;
  place.disabled = true;
  await attempt(async () => {
    await change("POST", wanted ? pathOn : pathOff);
    await draw();
    say("Saved.", "ok", `${text}: ${wanted ? "on" : "off"}.`);
  }, "Not saved.");
  place.checked = on;                           // only seen after a failure: else this checkbox is gone
  place.disabled = false;
} }), el("p", { class: "small" }, hint));

// The number of the request, for explain.py. It ends every refusal and every message about a request without an answer.
const withId = problem => problem.request && el("small", { class: "request" }, " Request ", el("code", {}, problem.request));

// The one message of the page. kind is ok, info, warn or bad. Without a title there is none.
function say(title = "", kind = "ok", ...more) {
  const place = document.getElementById("message"), message = title && msg(kind, title, ...more);
  place.replaceChildren(...(title ? [message] : []));
  if (title) place.scrollIntoView({ block: "nearest" });        // on a phone the press was far below it
  return message;
}

// Does one thing that can be refused, and says how it ended. no is the bold line of a refusal.
// A problem with a no of its own comes after a first part that was done, such as a new account. One with a way has a link that helps.
async function attempt(work, no = "Not done.") {
  say();
  let waiting;
  const slow = setTimeout(() => waiting = say("Still waiting for an answer.", "info"), 3000);
  try { await work(); }
  catch (problem) {
    if (problem instanceof Refusal) say(problem.no ?? no, later(problem) ? "warn" : "bad", problem.message, problem.way && [" ", problem.way], withId(problem));
    else if (problem.no) say(problem.no, "warn", "No answer came. Sign in with your email and your password.", withId(problem));
    else say("No answer.", "warn", "Your request may have arrived. Press again: it will not be done twice.", withId(problem));
  } finally { clearTimeout(slow); }
  if (waiting?.isConnected) say();
  const place = document.getElementById("message");
  if (place.hasChildNodes()) place.focus({ preventScroll: true });       // the pressed button may be gone
}

// The moment that is valid for an item now. The page may have been open for a while, except in the demo, whose clock stands still.
const nowAt = item => demo ? Date.parse(item.now ?? demo.now)
  : item.now ? Date.parse(item.now) + Date.now() - item.came : Date.now();

// A moment as the clock beside the item shows it: 2027-01-08T10:00
const clock = (moment, item) => new Date(moment).toLocaleString("sv-SE", { timeZone: item.time_zone }).replace(" ", "T").slice(0, 16);

// --- a list that lacks something ---

const LACKS = "Some items cannot be reached right now, so a list may lack them.";

// Marks what is on the screen because of an answer that lacks something. The mark stays with it, also on the way back from an item.
const marked = (answer, element) => {
  if (lacking.has(answer)) element.setAttribute("data-lacks", "");
  return element;
};

// The note above the screen, for as long as something on it has that mark.
function note() {
  const place = document.getElementById("partial"), lacks = document.querySelector("#screen [data-lacks]");
  if (!lacks !== !place.firstChild) place.replaceChildren(...(lacks ? [msg("warn", "", LACKS)] : []));
}

// "You have nothing" may be wrong if a part of the answer is missing. So this stands there instead.
const gap = (again = () => draw(true)) => el("div", { class: "empty", "data-lacks": true }, h(2, "Nothing to show right now"),
  p("Some items cannot be reached. What you look for may be among them."),
  el("button", { type: "button", class: "btn sec", onclick: again }, "Try again"));

// What stands in the place of a list that is refused for now. The rest of the screen is there, and again() asks for this list alone.
const refused = (problem, again) => el("div", { class: "stack", role: "alert", "data-refused": true },
  msg("warn", "This list did not load.", problem instanceof Refusal ? problem.message : "No answer.", withId(problem)),
  el("div", { class: "actions" }, el("button", { type: "button", class: "btn", onclick: async event => {
    const button = event.currentTarget;
    button.disabled = true;
    await attempt(again);
    button.disabled = false;
  } }, "Try again")));

// A long list: one page of lines, and a button for the next one. More lines go below, and none moves.
// first is the answer with the first page. nothing is what stands there if that one is empty.
// all has every line with its row, as on the screen, and loaded(all) is called after each page.
async function pages(path, values, line, nothing, { box = el("ul", { class: "list" }), loaded = () => {} } = {}) {
  const more = el("button", { type: "button", class: "btn sec", onclick: next }, "Show more");
  const wrong = el("div", { class: "stack", role: "alert" });          // beside the button, because the top of the page is far away
  const all = [], list = el("div", { class: "stack" });
  let after = null;
  async function load() {
    const answer = await get(`${path}?` + new URLSearchParams({ ...values, ...(after && { after }) }));
    const rows = answer.lines.map(line);
    box.append(...rows);
    all.push(...answer.lines.map((one, n) => [one, rows[n]]));
    marked(answer, list);
    after = answer.next;                        // only now: after a failure the next press asks for the same page
    more.hidden = !after;
    loaded(all);
    return Object.assign(answer, { rows, lacks: lacking.has(answer) });
  }
  async function next() {
    more.disabled = true;                       // two quick presses have the same place, so they would bring the same lines twice
    let goOn = more;
    try {
      const { rows, lacks } = await load();
      goOn = rows[0] ?? box.lastElementChild;                   // the reader goes on at the first new line
      wrong.replaceChildren(...(lacks ? [msg("warn", "", LACKS)] : []));       // not before: a shorter page would jump
      note();
    } catch (problem) {
      wrong.replaceChildren(msg(later(problem) ? "warn" : "bad", "More lines could not be loaded.",
        problem instanceof Refusal ? problem.message : 'Press "Show more" to try again.', withId(problem)));
    }
    more.disabled = false;
    if (![more, document.body].includes(document.activeElement)) return;         // the reader is somewhere else by now
    if (goOn !== more) goOn.tabIndex = -1;                      // a line can take the focus from the program, but not from the Tab key
    goOn.focus({ preventScroll: true });
    if (goOn === more) more.scrollIntoView({ block: "nearest" });                // the message has pushed the button down
  }
  const first = await load();
  list.append(...[first.lines.length ? box : first.lacks ? gap() : nothing, wrong, more].filter(Boolean));
  return { first, all, list };
}

// --- the ten screens -------------------------------------------------------------------------

const CATEGORIES = ["Power tools", "Camping and outdoor gear", "Photography", "Electronic test instruments",
  "Gardening", "Sports", "Hobby or maker equipment"];

function standing(item) {
  if (item.state !== "In service") return item.state;
  return (item.on_loan ? "On loan" : "In service and ready") + (item.paused ? ", paused" : "");
}

// One line of Explore.
// "Borrow now" stands only in the list of "Available now". In any other list nobody asked if the item is free.
// Its seven days begin with the pickup day of the search, else with today. When the shards answer, a line has no calendar, and so no days.
function itemRow(item, { start, available_now }) {
  const now = clock(nowAt(item), item), first = (start || now).slice(0, 10);
  const days = item.calendar && sevenDays(item.open_to_requests ? item.calendar : [], first, now);
  return el("li", { class: days && "result" },
    el("div", { class: "stack" }, el("div", { class: "title" }, h(2, link(`item/${item.code}`, item.name)), ...itemChips(item)),
      el("p", { class: "muted small" }, `${item.category} · ${item.general_area} · `, el("span", { class: "code" }, item.code)),
      days && el("p", { class: "small" }, el("b", {}, daysInWords(item, days))),
      available_now && item.borrow_now && item.ready && item.open_to_requests && !item.mine
        && el("div", { class: "actions" }, forItem(`reserve/${item.code}/now`, "Borrow now", item, "sec"))),
    days && el("div", {}, el("div", { "aria-hidden": "true" }, strip(days, (start || available_now) && first)),
      el("p", { class: "sr" }, `Seven days: ${days.map(([day, parts]) => `${longDay(day).split(",")[0]} ${dayWord(parts).toLowerCase()}`).join(", ")}.`)));
}

// Seven days from this one on, each with what it holds of these rows of a calendar.
const sevenDays = (rows, first, now) => [0, 1, 2, 3, 4, 5, 6].map(n => plus(first, n)).map(day => [day, dayParts(rows, day, now)]);

// One bar for each of these days. The chosen one is marked.
const strip = (days, chosen) => el("ul", { class: "strip" }, days.map(([day, parts]) => el("li", { class: day === chosen && "sel" },
  el("span", { class: "wd" }, longDay(day).slice(0, 3)), el("span", { class: "wd" }, String(+day.slice(8))),
  bar(parts), el("span", { class: "sr" }, dayWord(parts)))));

const shortDay = day => new Date(day).toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric" });

// The first of the days in words, and if it is not all free, the next one with free time.
function daysInWords(item, [[first, parts], ...others]) {
  if (!item.open_to_requests) return item.paused ? "Paused by the owner. It takes no new requests." : closed(item);
  const free = parts => parts.some(part => part.what === "open");
  const next = dayWord(parts) !== "Free" && others.find(([, parts]) => free(parts));
  return dayLine(first, parts) + (next ? ` Next free day: ${shortDay(next[0])}.` : free(parts) ? "" : " No free day in these seven.");
}

// The same words stand in every row, so a screen reader also hears which item is meant.
const forItem = (to, text, item, cls) => link(to, [text, el("span", { class: "sr" }, ` ${item.name}`)], `btn ${cls}`);

async function explore() {
  const results = el("div"), words = el("span", {}), narrow = matchMedia("(max-width: 900px)").matches;
  let asked = null;                             // what the list on the screen was asked for, once there is one
  const time = ({ available_now, start, end }) => available_now ? `ready now and free ${end ? `until ${show(end)}` : "for the next hour"}`
    : start && `free ${span(start, end)}`;

  async function find(values) {
    const { name, category, area } = values, times = time(values);
    const key = el("div", { class: "stack" });      // what the bars mean, or why there are none
    const { first, list } = await pages("/api/items", Object.fromEntries(Object.entries(values).filter(([, v]) => v)),
      item => itemRow(item, values),
      empty("Nothing fits", ["No item", name && `named "${name}"`, category && `in ${category}`,
        area && `in ${area}`, times ? `is ${times}.` : "is listed."].filter(Boolean).join(" "),
        el("div", { class: "actions" }, area && again("Search all areas", "", "area"),
          times && again("Search at any time", area ? "sec" : "", "available_now", "start", "end"),
          !area && !times && again("Show all items", "", "name", "category"))),
      { loaded: all => key.replaceChildren(...[all.some(([item]) => item.calendar) && legend(),
        all.some(([item]) => !item.calendar) && p("Free days are not shown at this moment. Each item has its calendar.")].filter(Boolean)) });
    if (first.lines.length) list.prepend(key);
    asked = values;
    results.replaceChildren(
      head("Explore", times ? `Items that are ${times}. ${CLOCKS}` : `The items near you come first. ${CLOCKS}`,
        ...(values.available_now ? [again("Show all items", "sec", "available_now", "end")] : [])),
      first.lacks && !first.lines.length ? gap(() => attempt(() => search(values), "Not searched.")) : list);    // the same search again
    note();
    summarize(values);
  }

  const summarize = values => words.replaceChildren(el("b", {}, time(values) ? time(values)[0].toUpperCase() + time(values).slice(1) : "Any time"),
    el("span", { class: "small" }, [values.name, values.category, values.area].filter(Boolean).join(", ") || "All items"));

  // There is no list yet, and this one is refused. The form is there all the same: whoever asks for less may get an answer.
  function without(values, problem) {
    summarize(values);
    results.replaceChildren(head("Explore", "The items near you come first."), refused(problem, () => search(values)));
  }

  // A search that somebody asked for. If it is refused for now, or has no answer, the list stays, and the form keeps what was typed.
  async function search(values) {
    try { await find(values); }
    catch (problem) {
      if (problem instanceof Refusal && !later(problem)) throw problem;
      if (!asked) {
        without(values, problem);
        return results.querySelector("button").focus();         // the pressed one is gone
      }
      const [title, ...text] = problem instanceof Refusal ? ["Not searched.", `Below is the list from before. ${problem.message}`]
        : ["The search did not finish.", "Your search is kept. The list below is from before."];
      return say(title, "warn", ...text,
        el("div", { class: "actions" }, el("button", { type: "button", class: "btn sec", onclick: () => attempt(() => search(values), "Not searched.") }, "Try again")),
        withId(problem));
    }
    if (matchMedia("(max-width: 900px)").matches) box.open = false;
    results.querySelector("h1").focus();        // the pressed button may be folded away
  }

  // The same search without some of its fields.
  const again = (text, cls, ...fewer) => el("button", { type: "button", class: `btn ${cls}`, onclick: () => {
    const rest = { ...asked };
    for (const name of fewer) {
      delete rest[name];
      if (fields.elements[name]) fields.elements[name].value = "";
    }
    return attempt(() => search(rest), "Not searched.");
  } }, text);

  const fields = form([["Search"], ["Available now", "btn sec", "true"]], (values, at, now) => {
    if (now) { delete values.start; at.elements.start.value = ""; }     // the pickup is now
    return search({ ...values, available_now: now });
  }, field("name", "Name", optional), field("category", "Category", { options: ["", ...CATEGORIES] }),
  field("area", "Area", optional), field("start", "Pickup", { ...when, ...optional }), field("end", "Return", { ...when, ...optional }));
  const box = el("details", { class: "search", open: !narrow },
    el("summary", {}, words, el("span", { class: "btn sec" }, "Change")), fields);
  await find({}).catch(problem => {
    if (!later(problem)) throw problem;
    without({}, problem);
  });
  return [box, results];
}

// --- one item, and booking it ---

// How many of the three places this person uses, or null if nobody can say it now. It is an extra, so no screen fails without it.
const askPlaces = () => get("/api/places").catch(() => null);
const allUsed = places => places && places.used >= places.most;

const under = (item, ...first) => [...first, " · ", item.general_area, " · ", el("span", { class: "code" }, item.code)];

const closed = item => item.paused ? "The owner paused this item. It takes no new requests."
  : item.state === "Maintenance" ? "It is in maintenance. It takes no new requests until it is repaired."
  : item.state === "Missing" ? "It is missing. It takes no new requests until it is found."
  : item.state === "Retired" ? "It is retired, so nobody can borrow it any more."
  : "It has an open damage report. It takes no new requests until that is settled.";

const neverOpen = item => !item.calendar.some(row => row.what === "open")
  && "The owner has not opened any time yet, so nobody can borrow it.";

// The box beside the calendar where nothing can be asked for: for the owner, or for everybody while no requests are taken.
const itemBox = (item, ...more) => item.mine
  ? strong("This is your item", p("You can't borrow your own equipment."), link(`manage/${item.code}`, "Manage", "btn wide"),
      link(`pickup/${item.code}`, "Pickup and return", "btn sec wide"), ...more)
  : strong("Borrow it", p(closed(item)), link("explore", "Find another item", "btn sec wide"), ...more);

async function itemDetails(code) {
  const item = await get(`/api/items/${code}`);
  const reserve = link(`reserve/${code}`, "Reserve", "btn wide"), history = link(`activity/${code}`, "History", "btn sec wide");
  const own = (item.loan || item.reservations.length > 0) && !item.mine && link(`pickup/${code}`, "Pickup and return", "btn sec wide");
  const calendar = month(item, day => { calendar.show(day); reserve.href = `#/reserve/${code}/${day}`; });
  const confirmed = item.reservations.find(r => r.pickup_address);
  return [head(item.name, under(item, item.category), ...itemChips(item)),
    el("div", { class: "cols" }, calendar.element, el("aside", { class: "stack" },
      item.mine || !item.open_to_requests ? itemBox(item, own, history)
        : strong("Borrow it", p(neverOpen(item) || "Pick a day in the calendar, then choose your times."), reserve, own, history),
      facts([["Accessories", item.accessories.join(", ")], ["Condition", item.condition_notes], ["Area", item.general_area],
        ["Owner", item.mine ? "You" : item.owner.name], ["About the owner", !item.mine && item.owner.profile],
        ["Pickup address", item.pickup_address ?? confirmed?.pickup_address
          ?? item.loan?.pickup_address ?? (item.state !== "Retired" && "Shown after your reservation is confirmed")],
        ["Borrow now", item.state !== "Retired" && (item.borrow_now ? "On" : item.mine && "Off")],
        ["Next free hour", item.next_free && span(item.next_free.start, item.next_free.end)]]))),
    el("section", {}, h(2, "About this item"), p(item.description))];
}

// The place in a form that says whether a chosen time is free. period() gives [start, end], or nothing while a time is missing. No start means now.
// It only informs: the desk decides when the request arrives (BR-14).
function freeOrNot(code, period, use) {
  const place = el("div", { class: "stack", role: "status" });
  let timer, asked = 0;
  const next = free => el("button", { type: "button", class: "btn sec wide", onclick: () => use(free) }, `Use ${span(free.start, free.end)}`);
  const tell = free => place.replaceChildren(msg("bad", "That time is not free.", free
    ? `The next free time is ${span(free.start, free.end)}.` : "No later time of that length is free."), ...(free ? [next(free)] : []));
  const ask = async () => {
    const [start, end] = period() ?? [], turn = ++asked;
    if (!end) return;
    let show;
    try {
      const { free, next_free } = await get(`/api/items/${code}/free?` + new URLSearchParams(start ? { start, end } : { end }));
      show = () => free ? place.replaceChildren(msg("ok", "Free for this whole time.")) : tell(next_free);
    } catch (problem) {
      show = () => place.replaceChildren(p(problem instanceof Refusal && !later(problem) ? problem.message
        : "We could not check this time. You can send the request all the same.", withId(problem)));
    }
    if (turn === asked) show();                 // not if a newer time was chosen in the meantime
  };
  const clear = () => { clearTimeout(timer); asked++; place.replaceChildren(); };
  return { place, tell, clear,
    soon() { clear(); timer = setTimeout(ask, 400); } };        // a held arrow key changes the time 30 times a second
}

// which is "now" (Borrow now stands first), a day that was chosen on the item's page, or nothing.
async function reserve(code, which = "") {
  const [item, places] = await Promise.all([get(`/api/items/${code}`), askPlaces()]), today = wall(item.now).slice(0, 10);
  const top = head(`Reserve: ${item.name}`, under(item, `Owner: ${item.owner.name}`), ...itemChips(item));
  if (item.mine || !item.open_to_requests) {
    const calendar = month(item, day => calendar.show(day));
    return [top, el("div", { class: "cols" }, calendar.element, el("aside", {}, itemBox(item)))];
  }
  const calendar = month(item, pick), chosen = /^\d{4}-\d\d-\d\d$/.test(which) && Date.parse(which) >= Date.parse(today);
  let first = chosen ? which : calendar.first, last = first;

  const title = h(2, ""), time = { type: "time" };
  const several = field("several", "Borrow for several days", { type: "checkbox", onchange: () => days(first, first) });
  const returnDay = field("last", "Return day", { type: "date", onchange: event => days(first, event.target.value || first, false) });
  const [tick, back] = [several, returnDay].map(label => label.querySelector("input"));

  // Shows the chosen days everywhere: in the calendar, in the heading and in the field, unless they were typed there.
  function days(from, to, write = true) {
    [first, last] = [from, to];
    returnDay.hidden = back.disabled = !tick.checked;           // a disabled field is neither checked nor sent
    if (write) [back.min, back.value] = [first, last];
    calendar.show(first, last < first ? first : last);
    title.textContent = last > first ? `${longDay(first)} to ${longDay(last)}` : longDay(first);
    laterFree.soon();
  }
  function pick(day) {
    if (tick.checked && first === last && day > first) days(first, day); else days(day, day);
  }
  // Takes over a free time that the server offered.
  function use({ start, end }) {
    [start, end] = [wall(start), wall(end)];
    tick.checked = start.slice(0, 10) < end.slice(0, 10);
    later.elements.start.value = start.slice(11);
    later.elements.end.value = end.slice(11);
    days(start.slice(0, 10), end.slice(0, 10));
    later.elements.start.focus();
  }

  // What the places mean here. Both buttons stay on: a request needs no place yet, and one can come free while the page is open.
  // Only the server knows. used can be over the most, for whoever had more before there was a limit.
  const beforeLater = el("div", { class: "stack" }), beforeNow = el("div", { class: "stack" }), free = el("p", { class: "small" });
  function tellPlaces(places) {
    if (!places) return;
    const { used, most } = places, close = used - most + 1, full = allUsed(places);
    beforeLater.replaceChildren(...(full ? [msg("info", "", `You have ${used} open borrowings. The owner can approve this only after ${close > 1 ? `${close} of them are` : "one of them is"} closed.`)] : []));
    beforeNow.replaceChildren(...(full ? [msg("info", "", "All your places are in use. Return an item or cancel a reservation first. ", link("borrowing", "My borrowing"))] : []));
    free.textContent = `You have ${Math.max(0, most - used)} of ${most} places free. A request uses none until the owner approves it.`;
  }
  tellPlaces(places);

  const send = (kind, period, answer, sent) => async () => {
    const [start, end] = period();
    answer.clear();
    try {
      const r = await change("POST", `/api/items/${code}/reservations`, kind === "Borrow now" ? { kind, end } : { kind, start, end });
      go("borrowing", ...sent(r));
    } catch (refusal) {
      if (refusal.nextFree) answer.tell(refusal.nextFree);
      if (kind === "Borrow now" && refusal.status === 409) {    // is it because of the places? The number knows, and nobody has to read the sentence
        const places = await askPlaces();
        tellPlaces(places);
        if (allUsed(places)) refusal.way = link("borrowing", "Go to My borrowing");
      }
      throw refusal;
    }
  };

  const laterPeriod = () => {
    const { start, end } = later.elements;
    return start.value && end.value && [`${first}T${start.value}`, `${last}T${end.value}`];
  };
  const laterFree = freeOrNot(code, laterPeriod, use);
  const later = form([["Send request", "btn wide"]], send("Book for later", laterPeriod, laterFree, r => ["Request sent.", "ok",
      `${r.id} is ${r.state}. ${item.owner.name} has until ${show(r.approval_deadline)} to answer. The time is not held until then.`]),
    several, returnDay, el("div", { class: "fields pair", onchange: () => laterFree.soon() },
      field("start", "Pickup time", time), field("end", "Return time", time)), laterFree.place, beforeLater);

  const nowPeriod = () => {
    const { day, end } = now.elements;
    return day.value && end.value && [null, `${day.value}T${end.value}`];
  };
  const nowFree = freeOrNot(code, nowPeriod, use);
  const now = form([["Borrow now", "btn wide"]], send("Borrow now", nowPeriod, nowFree, r => ["Confirmed. The item is held for you.", "ok",
      `${r.id} is ${r.state}. Collect it by ${show(r.pickup_deadline)}.`]),
    el("div", { class: "fields pair", onchange: () => nowFree.soon() },
      field("day", "Return day", { type: "date", value: today, min: today }), field("end", "Return time", time)), nowFree.place, beforeNow);

  const nowFirst = which === "now" && item.borrow_now;
  const closedYet = neverOpen(item);
  const boxes = [(nowFirst ? box : strong)(null, title, closedYet && p(closedYet), later,
    el("p", { class: "small" }, "The owner answers within 24 hours, and before the start. The time is not held until then."),
    places && free)];
  if (item.borrow_now) boxes[nowFirst ? "unshift" : "push"]((nowFirst ? strong : box)("Borrow now", ...(item.ready
    ? [facts([["Starts", "Now"], ["Collect it", "Within 30 minutes"]]), p("It is confirmed at once. The owner does not have to answer."), now]
    : [p(`It is not ready now: it is ${item.on_loan ? "on loan" : item.state}. You can still send a request for a later time.`)])));
  days(first, first);
  return [top, el("div", { class: "cols" }, calendar.element, el("aside", { class: "stack" }, ...boxes))];
}

// --- what I borrow, and who asks for my things ---

const CLOCKS = "Times are on the clock of each item.";
const clockOf = time => show(time).split(", ").pop();           // "5:00 PM", where the day is known already
const until = (time, item) => `${show(time)} (in ${ago(nowAt(item), time)})`;

// Either side may cancel a confirmed reservation. Both are told by the desk.
const cancel = r => step("Cancel reservation", `/api/items/${r.item}/reservations/${r.id}/cancel`, { cls: "danger",
  question: r.mine
    ? ["Cancel this reservation?", `${r.item_name}, ${span(r.start, r.end)}. The time opens to others at once. You can't undo this.`, "Keep reservation"]
    : [`Cancel ${r.borrower}'s reservation?`, `${span(r.start, r.end)}. ${r.borrower} is told at once. You can't undo this.`, "Keep reservation"],
  done: () => ["Cancelled.", "ok", `${r.id} is Cancelled. ${r.mine ? "The owner" : r.borrower} is told.`] });

// The first line of a row under My borrowing.
const rowTitle = (record, ...chips) => el("div", { class: "title" }, h(3, link(`item/${record.item}`, record.item_name)),
  el("span", { class: "code" }, `${record.item} · ${record.id}`), ...chips);

const withdraw = r => step("Withdraw request", `/api/items/${r.item}/reservations/${r.id}/withdraw`, { cls: "danger",
  done: () => ["Withdrawn.", "ok", `${r.id} is Cancelled. The owner is told.`] });

// The warning of an item names the reservation that it is about.
const atRisk = (item, r) => item.warning?.startsWith(`${r.id} `)
  && `${item.warning} If it is not ready by ${show(r.pickup_deadline)}, the reservation is cancelled.`;

// The code and the address are in no view. The database of the item gives them, and that one can be away while the rest of the row is here.
const notReached = what => msg("warn", "", `${what} cannot be reached right now.`,
  el("div", { class: "actions" }, el("button", { type: "button", class: "btn sec", onclick: () => draw(true) }, "Try again")));

// One reservation of my own.
function reservationRow(r, item) {
  if (r.state === "Pending") return el("li", {}, rowTitle(r, chip(r.state)),
    facts([["For", span(r.start, r.end)], ["Owner answers by", until(r.approval_deadline, item)],
      ["Held", "No. The time is not held until it is confirmed"]]),
    el("div", { class: "actions" }, withdraw(r)));
  const risk = atRisk(item, r);
  return el("li", {}, rowTitle(r, chip(r.state)),
    risk && msg("warn", "This pickup is at risk.", risk),
    facts([["Pickup", `${show(r.start)}. Collect it by ${clockOf(r.pickup_deadline)}`], ["Return", show(r.end)],
      ["Pickup code", r.pickup_code && el("span", { class: "bigcode" }, r.pickup_code)], ["Address", r.pickup_address]]),
    !r.pickup_code && notReached("The pickup code and the address"),
    el("div", { class: "actions" }, risk && link("explore", "Find another item", "btn"),
      link(`pickup/${r.item}`, "Pickup and return", risk ? "btn sec" : "btn"), cancel(r)));
}

function loanRow(loan, item) {
  return el("li", {}, rowTitle(loan, chip(loan.overdue ? "Overdue" : loan.state), loan.overdue && loan.state !== "Active" && chip(loan.state),
      item.state === "Missing" && loan.state !== "Disputed" && chip("Missing")),
    loan.overdue && loan.state === "Active" && msg("bad", "Return it now.", "It stays your responsibility until the owner confirms the return."),
    facts([loan.overdue ? ["Was due", show(loan.due_at)] : ["Due back", loan.state === "Active" ? until(loan.due_at, item) : show(loan.due_at)],
      ["Late by", loan.overdue && ago(loan.due_at, nowAt(item))],
      ["Owner answers by", loan.state === "Return claimed" && until(loan.answer_by, item)],
      ["Bring it to", loan.state === "Active" && loan.pickup_address],
      ["Next", loan.state === "Disputed" && "An operator settles the return"]]),
    loan.state === "Active" && !loan.pickup_address && notReached("The address to bring it to"),
    el("div", { class: "actions" }, link(`pickup/${loan.item}`, "Pickup and return", "btn")));
}

async function borrowing() {
  const [items, places] = await Promise.all([get("/api/borrowing"), askPlaces()]);
  const booked = state => items.flatMap(item => item.reservations.filter(r => r.state === state).map(r => [r, item]))
    .sort(([a], [b]) => Date.parse(a.start) - Date.parse(b.start)).map(([r, item]) => reservationRow(r, item));
  const next = [...items.filter(item => item.loan).map(item => loanRow(item.loan, item)), ...booked("Confirmed")], waiting = booked("Pending");
  return [marked(items, head("My borrowing", items.length > 0 && CLOCKS, link("explore", "Explore", "btn sec"))),
    places && p(`${places.used} of ${places.most} places used. A confirmed reservation or an open loan uses one. A request uses none.`),
    !items.length && (lacking.has(items) ? gap() : empty("Nothing is open", "Find a drill, tent or camera that is free when you need it.", link("explore", "Explore equipment", "btn"))),
    next.length > 0 && el("section", {}, h(2, "Next up"), list(next)),
    waiting.length > 0 && el("section", {}, h(2, "Waiting for an answer"), list(waiting))];
}

let waiting = [];                               // the requests that the owner read last

// Confirming one request declines every other one that is less than 30 minutes away: the time that the inspection needs.
const HALF_HOUR = 30 * 60_000;
const tooClose = (a, b) => a.id !== b.id && a.item === b.item
  && Date.parse(a.start) < Date.parse(b.end) + HALF_HOUR && Date.parse(b.start) < Date.parse(a.end) + HALF_HOUR;

const names = requests => new Intl.ListFormat("en-US").format(requests.map(r => r.borrower));

function requestRow(r, all) {
  const at = `/api/items/${r.item}/reservations/${r.id}`, near = all.filter(other => tooClose(r, other));
  // The desk answers a request whose time has gone with "Declined". For the owner that is a no.
  const approved = now => {
    if (now.state !== "Confirmed") return ["Not approved.", "bad", `That time is no longer free. ${stands(now)}`];
    const declined = near.filter(other => !waiting.some(left => left.id === other.id && left.item === other.item));
    return ["Approved.", "ok", `${r.id} is Confirmed. ${r.borrower} has it from ${span(r.start, r.end)}.${
      declined.length ? ` Too close to it, so declined: ${names(declined)}.` : ""}`];
  };
  return el("li", {}, el("div", { class: "row" }, el("div", { class: "title" }, h(2, r.borrower), chip(r.state)),
      el("p", { class: "small muted" }, "Answer by ", el("b", {}, until(r.approval_deadline, {})))),
    el("p", {}, link(`item/${r.item}`, r.item_name), " ", el("span", { class: "code" }, `${r.item} · ${r.id}`), el("br"), span(r.start, r.end)),
    near.length > 0 && el("p", { class: "small" }, `Is close to the request of ${names(near)}. Approving one may decline the other.`),
    el("div", { class: "actions" }, step("Approve", `${at}/approve`, { cls: "", done: approved }),
      step("Decline", `${at}/decline`, { done: () => ["Declined.", "info", `${r.id} is Declined. ${r.borrower} is told.`] })));
}

async function requests() {
  waiting = await get("/api/requests");
  return [marked(waiting, head("Incoming requests", `A request holds no time until you approve it. ${CLOCKS}`)),
    waiting.length ? list(waiting.map(r => requestRow(r, waiting))) : lacking.has(waiting) ? gap()
      : empty("Nobody is waiting for an answer", "New requests for your items appear here and in Notifications.",
          link("equipment", "My equipment", "btn sec"))];
}

const warning = item => item.warning && msg("warn", item.warning);

// --- my own things ---

const OUT = ["Maintenance", "Missing", "Retired"];              // in these states nobody can have it, whatever its windows say

function equipmentRow(item) {
  const now = clock(nowAt(item), item);
  const [to, text, cls] = item.state === "Retired" ? ["activity", "History", "sec"] : item.state === "Awaiting inspection" ? ["pickup", "Inspect", ""]
    : item.on_loan || item.state === "Missing" ? ["pickup", "Pickup and return", ""] : ["manage", "Manage", "sec"];
  const note = [item.paused && "Takes no new requests. Confirmed ones are kept.", item.borrow_now && item.open_to_requests && "Borrow now is on.",
    !item.calendar.some(row => row.what === "open") && !OUT.includes(item.state) && "No time is open, so nobody can borrow it."];
  return el("li", { class: "result" },
    el("div", { class: "stack" }, el("div", { class: "title" }, h(2, link(`manage/${item.code}`, item.name)), ...itemChips({ ...item, mine: false }),
        item.on_loan && item.state === "Missing" && chip("Missing"), el("span", { class: "code" }, item.code)),
      note.some(Boolean) && el("p", { class: "small" }, note.filter(Boolean).join(" ")), warning(item),
      el("div", { class: "actions" }, forItem(`${to}/${item.code}`, text, item, cls))),
    strip(sevenDays(OUT.includes(item.state) ? [] : item.calendar, now.slice(0, 10), now)));
}

async function equipment() {
  const { first, list } = await pages("/api/equipment", {}, equipmentRow,
    empty("No items listed", "List one physical unit at a time. Three drills are three items.", link("new", "List an item", "btn")));
  const some = first.lines.length > 0;
  if (some) list.prepend(legend());
  return [head("My equipment", some && "The bars show seven days, from today.", (some || first.lacks) && link("new", "List an item", "btn")), list];
}

const notMine = item => [head(item.name), msg("info", "Only the owner can manage this item."), link(`item/${item.code}`, "Look at the item", "btn sec")];

async function manage(code) {
  const item = await get(`/api/items/${code}`), at = `/api/items/${code}`;
  if (!item.mine) return notMine(item);
  const top = head(`Manage: ${item.name}`, [item.category, " · ", el("span", { class: "code" }, code), ` · Pickup at ${item.pickup_address}`],
    ...itemChips({ ...item, mine: false }), item.on_loan && item.state === "Missing" && chip("Missing"));
  if (item.state === "Retired") return [top, el("div", { class: "narrow" },
    box("Retired", p("Nobody can borrow it any more. Its history is kept."), link(`activity/${code}`, "History", "btn sec")))];

  const calendar = month(item, day => calendar.show(day)), booked = item.reservations.filter(r => r.state === "Confirmed")
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const free = !item.on_loan && ["In service", "Maintenance"].includes(item.state);      // only then can it be retired
  const theirs = r => `${r.borrower}'s reservation of ${show(r.start)}`;

  const retire = (text, keep) => step(text, `${at}/steps/retire`, { cls: "danger wide", question: [`Retire ${item.name}?`,
    ["Retiring is permanent. It can never be lent again.", ...booked.map(r => `${theirs(r)} is cancelled.`),
      "Pending requests are declined. The history is kept."].join(" "), keep, "Retire item"],
    done: () => ["Retired.", "ok", `${code} is Retired. Its history is kept.`] });

  const repair = item.state === "Maintenance" && strong("Repair", p("It takes no new requests now. After the repair you inspect it before it can be lent again."),
    el("div", { class: "actions" }, step("Mark as repaired", `${at}/steps/repaired`, { cls: "",
      done: now => ["Repaired.", "ok", `${stands(now)} `, link(`pickup/${code}`, "Inspect it"), " before it can be lent again."] })));

  // What the state forbids is not offered. The reason stands in its place.
  const why = item.on_loan ? "It is on loan. Get it back before you send it to maintenance or retire it."
    : item.state === "Awaiting inspection" ? "It waits for your inspection. Inspect it before you send it to maintenance or retire it."
    : item.state === "Missing" ? "It is missing. Mark it as found, or confirm the loss." : null;
  const settings = strong("Settings",
    toggle("Borrow now", "Members can take it at once when it is ready.", item.borrow_now, `${at}/steps/borrow-now-on`, `${at}/steps/borrow-now-off`),
    toggle("Paused", "Stops new requests. Confirmed reservations stay.", item.paused, `${at}/steps/pause`, `${at}/steps/resume`),
    link(`edit/${code}`, "Edit details", "btn sec wide"),
    free && item.state === "In service" && step("Send to maintenance", `${at}/steps/maintenance`, { cls: "sec wide",
      question: [`Send ${item.name} to maintenance?`, ["It takes no new requests, and pending requests are declined.",
        ...booked.slice(0, 1).map(r => `${theirs(r)} stays, but is at risk.`)].join(" "), "Keep in service"],
      done: now => ["Sent to maintenance.", "ok", ...stands(now)] }),
    why && p(why),
    link(`pickup/${code}`, why || booked.length ? "Pickup and return" : "Report damage or loss", "btn sec wide"),
    free && (item.state === "Maintenance" ? retire("Beyond repair: retire", "Keep in maintenance") : retire("Retire item", "Keep item")));

  return [top, warning(item), item.paused && msg("info", "This item is paused.", "It takes no new requests. Confirmed reservations stay."), repair,
    el("div", { class: "cols" }, el("div", { class: "parts" }, calendar.element,
      el("section", {}, h(2, "Booked"), booked.length ? list(booked.map(bookedRow)) : p("Nothing is confirmed.")),
      availability(item)), el("aside", {}, settings))];
}

const bookedRow = r => el("li", { class: "row" }, el("div", { class: "title" }, el("b", {}, span(r.start, r.end)), r.borrower, chip(r.state),
  el("span", { class: "code" }, r.id)), cancel(r));

// The windows and blocks that are not over, and the two forms that add one.
function availability(item) {
  const at = `/api/items/${item.code}`;
  const rows = item.calendar.filter(row => row.what !== "taken").map(row => el("li", { class: "row" },
    el("div", {}, el("b", {}, row.what === "open" ? "Open" : "Owner keeps it"), el("br"), span(row.start, row.end)),
    step(`Remove ${row.id}`, `${at}/calendar/${row.id}`, { method: "DELETE", done: () => ["Removed.", "ok", `${row.id} is gone.`] })));
  const send = (path, done) => async values => {
    await change("POST", at + path, values);
    await draw();
    say(...done(values));
  };
  const period = () => el("div", { class: "fields" }, field("start", "From", when), field("end", "To", when));

  const lastDay = field("until", "Repeat until", { type: "date" }), last = lastDay.querySelector("input");
  const weekly = on => lastDay.hidden = last.disabled = !on;            // a disabled field is neither checked nor sent
  const repeat = field("repeat", "Repeat every week", { type: "checkbox", onchange: event => weekly(event.target.checked) });
  weekly(false);
  // The server takes a number of weeks: the first one, and one more for every full week until the last day.
  const add = send("/windows", ({ weeks }) => ["Added.", "ok", weeks > 1 ? `${weeks} windows are open, one each week.` : "The window is open."]);
  const open = form("Add window", ({ start, end, until }) => add({ start, end,
    weeks: until ? 1 + Math.floor((Date.parse(until) - Date.parse(start.slice(0, 10))) / (7 * 864e5)) : 1 }), period(), repeat, lastDay);
  open.elements.start.addEventListener("change", event => last.min = event.target.value.slice(0, 10));

  return el("section", { class: "stack" }, h(2, "Availability"),
    rows.length ? list(rows.slice(0, 5)) : p("No time is open, so nobody can borrow it."),
    rows.length > 5 && el("details", {}, el("summary", {}, `Show ${rows.length - 5} more`), list(rows.slice(5))),
    el("section", { class: "box stack" }, h(3, "Add an availability window"), p("The item can only be borrowed inside a window."), open),
    el("section", { class: "box stack" }, h(3, "Block a period for yourself"),
      form([["Block period", "btn sec"]], send("/blocks", () => ["Blocked.", "ok", "That time is yours."]), period())));
}

const lines = text => text.split("\n").map(line => line.trim()).filter(Boolean);

// A new item, or with a code the details of one that is listed.
async function listing(code) {
  const item = code ? await get(`/api/items/${code}`) : { general_area: me.general_area };
  if (code && !item.mine) return notMine(item);
  const long = { maxlength: 2000 }, zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const save = async values => {
    const { code: saved } = await change(code ? "PATCH" : "POST", code ? `/api/items/${code}` : "/api/items",
      { ...values, accessories: lines(values.accessories) });
    go(`manage/${saved}`, code ? "Saved." : "Listed.", "ok",
      `${saved} is saved.${code ? "" : " Now add a window, so that others can borrow it."}`);
  };
  return [code ? head(`Edit: ${item.name}`, `${code}. The code never changes.`)
      : head("List an item", "Each physical unit is listed on its own and gets its own code."),
    el("div", { class: "form" }, form([[code ? "Save changes" : "List item"], link(code ? `manage/${code}` : "equipment", "Discard", "btn sec")], save,
      field("name", "Name", { value: item.name, hint: "What a neighbor would search for" }),
      el("div", { class: "fields" }, field("category", "Category", { options: CATEGORIES, value: item.category }),
        field("general_area", "General area", { value: item.general_area, hint: "Shown in search" }),
        code ? el("div", {}, facts([["Time zone", zoneName(item.time_zone)]]), el("p", { class: "small muted" }, "It stays, because the calendar was made in it."))
          : field("time_zone", "Time zone", { value: zone, hint: "Where the item is, for example America/Detroit" }),
        field("condition_notes", "Condition", { value: item.condition_notes, ...long })),
      field("description", "Description", { value: item.description, area: true }),
      field("accessories", "Accessories", { value: item.accessories?.join("\n"), area: true, ...optional, hint: "One part per line" }),
      field("pickup_address", "Pickup address", { value: item.pickup_address,
        hint: "Private. Shown only to a borrower, from the confirmation until the loan is closed." })))];
}

// --- pickup and return ---

// An ending in words: "Expired: pickup missed", "Cancelled by owner", "Declined".
const ending = ({ state, reason }) => !reason ? state
  : reason.startsWith(state.toLowerCase()) ? reason[0].toUpperCase() + reason.slice(1) : `${state}: ${reason}`;

// A line of the past list is a closed loan, or a reservation that ended without one.
const wasLoan = x => x.id.startsWith("L-");

// What ended last on this item for this person, as the past list has it. The history of the item knows the order.
// Only the newest page of both is read. If the past list does not have it there, only its number is certain, and never an older one is shown.
async function lastEnded(code) {
  const { lines: log } = await get(`/api/items/${code}/activity`);
  const last = log.find(e => /^[RL]-/.test(e.record) && e.what !== "freed the rest of its slot");      // said after its loan has ended
  const line = last && (await get("/api/past")).lines.find(x => x.item === code && x.id === last.record);
  // The past list has no times of its own for these. A loan is due when its reservation ends, and the history knows the others:
  // when the loan started, and for a pickup that did not happen the deadline itself.
  const at = what => log.find(e => e.record === line.id && e.what.endsWith(what))?.at;
  if (!line) return last && { id: last.record, unclear: true };
  if (wasLoan(line)) return { ...line, due_at: line.end, picked_up_at: at("started") };
  if (!["pickup missed", "item not ready"].includes(line.reason)) return line;
  const pickup_deadline = at(line.reason);        // the history is a moment behind, and may not know this ending yet
  return pickup_deadline ? { ...line, pickup_deadline } : { id: line.id, unclear: true };
}

// What is looked at when the item changes hands. A cleared box is sent as missing.
const look = item => [item.accessories.length > 0 && el("fieldset", {}, el("legend", {}, "Accessories present (clear the box if missing)"),
    item.accessories.map(name => field("present", name, { type: "checkbox", value: name, checked: true }))),
  field("condition", "Condition", { area: true })];
const looked = form => ({ condition: form.elements.condition.value,
  without: [...form.querySelectorAll("[name=present]:not(:checked)")].map(box => box.value) });

// Sends a form to a part of this item, draws the screen again and says what done(answer) says.
const send = (path, make, done) => async (values, form, pressed) => {
  const now = await change("POST", path, make(values, form, pressed));
  await draw();
  say(...done(now));
};

// The owner types the borrower's code. The item tells how often a wrong one was typed.
function handover(item, r) {
  const path = `/api/items/${item.code}/reservations/${r.id}/handover`;
  const make = ({ code }, form) => ({ code: code.trim(), ...looked(form) });
  const start = send(path, make, now => ["Handed over.", "ok", `${r.borrower} has it now. ${stands(now)}`]);
  let tries = r.wrong_tries;
  return form([["Hand over", "btn wide"]], (...pressed) => start(...pressed).catch(async refusal => {
    const now = refusal instanceof Refusal && (await get(`/api/items/${item.code}`).catch(() => item)).reservations.find(one => one.id === r.id);
    if (!now || now.wrong_tries === tries) throw refusal;       // it was refused for another reason
    tries = now.wrong_tries;
    const place = pressed[1].elements.code;
    if (!tries) {
      place.value = "";
      return say("Five wrong tries. A new code was made.", "warn", `Ask ${r.borrower} to open this reservation again and show the new code.`);
    }
    mark(place.closest("label"), `${refusal.message} ${5 - tries} ${tries === 4 ? "try" : "tries"} left before a new code is made.`);
    throw refusal;
  }), field("code", "Pickup code", { class: "codein", inputmode: "numeric", autocomplete: "off", hint: `Ask ${r.borrower} to show it.` }),
  el("p", { class: "small" }, "After five wrong codes the borrower gets a new one."), look(item));
}

// Only a press on a button decides. Enter would pass an item that nobody looked at.
const inspection = item => form([["Pass: release it", "btn", "yes", "button"], ["Fail: send to maintenance", "btn danger", "", "button"]],
  send(`/api/items/${item.code}/inspection`, (values, form, passed) => ({ ...looked(form), passed: !!passed }),
    now => [now.state === "In service" ? "Passed." : "Sent to maintenance.", "ok", ...stands(now)]),
  look(item), el("p", { class: "small" }, "Passing releases the item. Failing sends it to maintenance."));

// A button that opens a form with one text, for a report or an account.
const telling = (text, path, { hint, button = text, cls = "sec", done }) => el("details", {}, el("summary", { class: `btn ${cls}` }, text),
  form([[button, cls === "danger" ? "btn danger solid" : "btn"]], send(path, values => values, done),
    field("account", "Your account", { area: true, hint })));

const nothingSaid = "Nothing yet.";

// What both sides said about each open report, and how the settled ones ended.
function accounts(item) {
  const owner = item.mine ? "You" : item.owner.name, borrower = item.mine ? item.loan?.borrower ?? "The borrower" : "You";
  const both = i => [[`${owner} said`, i.owner_account ?? nothingSaid],
    [`${borrower} said`, i.borrower_account ?? ((item.loan || !item.mine) && nothingSaid)]];         // without a loan there is no borrower
  return [...item.issues.map(i => box(item.mine && !item.loan && !i.borrower_account ? "Your report" : "Both accounts", facts([["Report", `${i.id}, ${i.type}`], ...both(i)]),
      !(item.mine ? i.owner_account : i.borrower_account) && form("Send",
        send(`/api/items/${item.code}/issues/${i.id}/account`, values => values, () => ["Saved.", "ok", "Your account cannot be changed any more."]),
        field("account", "Your account", { area: true, hint: "Say what you saw and when. The other side can read it." })))),
    item.settled_issues.length > 0 && el("details", { class: "box" }, el("summary", {}, `Settled reports (${item.settled_issues.length})`),
      item.settled_issues.map(i => facts([["Report", `${i.id}, ${i.type}`], ...both(i), ["Outcome", `${i.outcome}, by ${doer(i.settled_by)}`]])))];
}

// The records beside the main box.
const bookingFacts = (r, item) => facts([r.mine ? ["Owner", item.owner.name] : ["Borrower", r.borrower], ["Pickup", show(r.start)],
  ["Collect by", r.pickup_deadline && clockOf(r.pickup_deadline)], ["Return", show(r.end)], ["Address", r.pickup_address]]);
const loanFacts = (loan, item) => facts([loan.mine ? ["Owner", item.owner.name] : ["Borrower", loan.borrower],
  ["Picked up", loan.picked_up_at && show(loan.picked_up_at)], ["Due back", show(loan.due_at)], ["Closed", loan.closed_at && show(loan.closed_at)],
  ["Address", loan.pickup_address]]);
const recorded = (check, item) => box(`Recorded ${check.moment}`, facts([["Condition", check.notes],
  ["Accessories", check.accessories.join(", ") || "None"],
  ["Not recorded", item.accessories.filter(name => !check.accessories.includes(name)).join(", ")]]));

const actions = (...buttons) => el("div", { class: "actions reports" }, ...buttons);
const notInTime = r => ["Expired", "Cancelled"].includes(r?.state);

// Only the borrower reads about places. They are the borrower's own matter.
const USES_ONE = "Until this is settled, it uses one of your three places.";

// The two functions below say what one side of a lending reads and can do now. Each returns
// at: what steps() gets, or nothing. notes: the messages above. main: the box with the one next thing, and what follows it.
// next is the first reservation if nothing is on loan. last is what ended last, if nothing is open at all.

function forBorrower(item, next, last, now) {
  const { loan, code } = item, owner = item.owner.name, lost = item.state === "Missing";
  const claim = text => step(text, `/api/items/${code}/steps/claim`, { cls: "wide",
    done: now => [`${owner} is asked to confirm it.`, "ok", ...stands(now)] });
  const explore = (text, cls) => link("explore", text, cls), mine = cls => link("borrowing", "My borrowing", cls);

  if (loan?.state === "Return claimed") return { at: [3, lost], notes: [msg("info", "Your part is done.")],
    main: [strong("Waiting for the owner", p(`${owner} confirms the return or disagrees.`),
      p("No answer by ", el("b", {}, show(loan.answer_by)), " sends it to an operator."))] };
  if (loan) return { at: [2, loan.overdue || lost], main: [lost
    ? strong("Marked Missing", p("The loan stays open until it is back or the loss is confirmed."), p(USES_ONE), claim("I found it: it is back"))
    : strong(loan.overdue ? "Return it now" : `Due ${show(loan.due_at)}`, p(loan.overdue
      ? "It stays your responsibility until the owner confirms the return."
      : `Take it back to ${owner} in person, then press the button.`), claim("It is back"))] };

  if (next?.state === "Pending") return { at: [1], main: [strong("Waiting for an answer",
    p(`${owner} has until ${show(next.approval_deadline)} to answer. The time is not held until then.`)), actions(withdraw(next))] };
  if (next) {
    const risk = atRisk(item, next), open = now >= Date.parse(next.start);
    return { at: [1], notes: [risk ? msg("warn", "This pickup is at risk.", risk)
        : open && msg("ok", "Pickup is open.", `Collect it before ${clockOf(next.pickup_deadline)}.`)],
      main: [strong("Your pickup code", el("p", { class: "bigcode" }, next.pickup_code), p(risk
          ? "Keep this code. You can use it if the item is ready in time."
          : open ? `Show this code to ${owner}, who types it in. It works once.`
          : `You can collect it from ${show(next.start)}. Show this code to ${owner} then.`)),
        actions(risk && explore("Find another item", "btn"), cancel(next))] };
  }

  if (last.state === "Returned") return { at: [item.checks.some(c => c.loan === last.id && c.moment === "at return") ? 5 : 4],
    main: [strong("Return acknowledged", p(`It is back with ${owner}. The loan is closed. Your place is free.`), actions(mine("btn"), explore("Explore", "btn sec")))] };
  if (last.state === "Lost") return { at: [3, true],
    main: [strong("This loan is closed as lost", p("The loan is closed. Your place is free. The item is retired, and its history is kept."), mine("btn"))] };
  if (last.reason === "item not ready") return { at: [1, true], main: [strong(ending(last),
    p(`It was not ready by ${show(last.pickup_deadline)}. This does not count as a missed pickup.`),
    actions(link(`item/${code}`, "Book again", "btn"), explore("Find another item", "btn sec")))] };
  return { at: [1, true], main: [strong(ending(last),
    last.reason === "pickup missed" && p(`It was not collected by ${show(last.pickup_deadline)}. The time is free again.`),
    actions(item.open_to_requests ? link(`reserve/${code}`, "Reserve again", "btn") : explore("Find another item", "btn"), mine("btn sec")))] };
}

function forOwner(item, next, last, now) {
  const { loan, code, state } = item, at = `/api/items/${code}`, borrower = (loan ?? next)?.borrower, lost = state === "Missing";
  const inspectNext = now => `${stands(now)} Inspect it before it can be lent again.`;
  const back = cls => step("Acknowledge the return", `${at}/steps/acknowledge`, { cls, done: now => ["Return acknowledged.", "ok", inspectNext(now)] });
  const found = () => step("Mark as found", `${at}/steps/found`, { cls: "", done: now => ["Marked as found.", "ok", inspectNext(now)] });
  const loss = () => step("Confirm the loss", `${at}/steps/confirm-loss`, { cls: "danger", question: ["Confirm the loss?",
    [loan ? `${borrower}'s loan closes as lost, and ${item.name} is retired.` : `${item.name} is retired.`,
      ...item.reservations.filter(r => r.state === "Confirmed").map(r => `${r.borrower}'s reservation of ${show(r.start)} is cancelled.`),
      "This is permanent. The history is kept."].join(" "), "Keep it as missing"],
    done: () => ["Loss confirmed.", "ok", `${code} is Retired. Its history is kept.`] });

  if (loan?.state === "Return claimed") return { at: [3, lost], main: [strong("Is it back?", p(`${borrower} says that it is.`),
    actions(lost ? found() : back(""), telling("It is not back", `${at}/reports/dispute`, { cls: "danger", button: "Send",
      hint: `Say what you checked and when. ${borrower} can read it. This marks the item Missing and sends the loan to an operator.`,
      done: () => ["Sent.", "ok", "An operator will settle the return."] })),
    // The desk confirms no loss while the borrower says that it is back.
    p("Answer by ", el("b", {}, show(loan.answer_by)), ". After that an operator settles it."))] };
  if (loan) return { at: [2, loan.overdue || lost], main: [lost
    ? strong("Found, or lost for good?", p("The loan stays open. Finding it closes the loan as returned. Confirming the loss closes it as lost and retires the item."),
        actions(found(), loss()))
    : strong(loan.overdue ? "Not back yet" : `With ${borrower} until ${show(loan.due_at)}`, p(loan.overdue
      ? `${borrower} stays responsible until you acknowledge the return or confirm a loss.`
      : "When you have it in your hands, acknowledge the return."), back("wide"))] };

  const open = next && now >= Date.parse(next.start), afterLoan = state === "Awaiting inspection" && toInspect(item);
  const first = state === "Awaiting inspection" ? strong(open ? "Inspect it first" : "Inspect", inspection(item))
    : state === "Maintenance" ? strong("In maintenance", p("It takes no new requests until it is repaired and has passed your inspection."),
        link(`manage/${code}`, "Manage repair", "btn"))
    : lost ? strong("Found, or lost for good?", p("It takes no requests until it is found."), actions(found(), loss()))
    : state === "Retired" ? strong("Retired", p("Nobody can borrow it any more. Its history is kept."),
        actions(link("equipment", "My equipment", "btn"), link(`activity/${code}`, "History", "btn sec")))
    : next ? strong(`Hand over to ${borrower}`, handover(item, next))
    : strong("Nothing is out", p("It is with you, in service."), link(`manage/${code}`, "Manage", "btn"));
  return { at: afterLoan && !open ? [4] : next ? [1, !item.ready] : state === "In service" && notInTime(last) && [1, true],
    notes: [next && item.ready && !open && msg("info", `Handover opens ${show(next.start)}.`, `The code works from then until ${clockOf(next.pickup_deadline)}.`)],
    main: [first, next && actions(cancel(next)),
      notInTime(last) && box(ending(last), p(`${last.id}: ${last.borrower}, ${span(last.start, last.end)}.`))] };
}

// The loan that the next inspection belongs to. After a repair, or if it was found in between, there is none.
function toInspect(item) {
  const newest = item.checks.findLast(check => check.loan);
  return newest?.moment === "at pickup" && newest.loan;
}

async function pickup(code) {
  const item = await get(`/api/items/${code}`), at = `/api/items/${code}`, { loan, mine, state } = item, now = nowAt(item);
  PART_OF.pickup = mine ? "equipment" : "borrowing";
  const booked = item.reservations.filter(r => !mine || r.state === "Confirmed").sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const next = loan ? null : booked[0], found = loan || item.reservations.length ? null
    : await lastEnded(code).catch(() => null);          // an extra, and both of its lists are among those that may be refused
  const last = found?.unclear ? null : found;
  if (!mine && !loan && !next && !last) return [head(item.name, el("span", { class: "code" }, code)),
    msg("info", "You have no reservation or loan of this item.", found && `The last one, ${found.id}, has ended. The history says how, sometimes a few seconds later.`),
    el("div", { class: "actions" }, link(`item/${code}`, "Look at the item", "btn sec"), found && link(`activity/${code}`, "History", "btn sec"))];

  const side = loan?.state === "Disputed" ? { at: [3, true], notes: [disputed(item)], main: [strong("An operator will settle this",
      p("The loan stays open until the operator can say whether it came back. Only the operator can settle it."), !mine && p(USES_ONE))] }
    : (mine ? forOwner : forBorrower)(item, next, last, now);

  // A report that the state forbids is not offered. For the borrower it ends with the loan.
  const justBack = mine && state === "Awaiting inspection" && toInspect(item);        // damage belongs to that loan
  const told = () => ["Report sent.", "ok", loan ? `${mine ? loan.borrower : item.owner.name} is told.`
    : justBack ? "The last borrower is told." : "It is written down."];
  const damage = state !== "Retired" && (mine || loan) && telling("Report damage", `${at}/reports/damage`, { button: "Send damage report", done: told,
    hint: loan ? "Say what you saw and when. The other side can read it. The inspection after the return decides what happens next."
      : justBack ? "Say what you found and when. The last borrower can read it and answer."
      : state === "In service" ? "Say what you found and when. This sends it to maintenance." : "Say what you found and when." });
  const missing = !["Missing", "Retired"].includes(state) && (mine || loan?.state === "Active")
    && telling("Report it missing", `${at}/reports/missing`, { cls: "danger", done: told,
      hint: "Say where and when you last saw it. This marks the item Missing. It takes no new requests until it is found." });

  const ended = mine && !notInTime(last) && last?.state !== "Lost" ? null : last;          // for the owner a returned loan is no news
  const record = loan ?? next ?? ended, shown = loan ?? (last?.due_at ? last : null), booking = next ?? (last?.due_at ? null : last);
  return [head(item.name, [el("span", { class: "role" }, mine ? "You are lending" : "You are borrowing"), " ", el("span", { class: "code" }, code),
        ` · Times are ${zoneName(item.time_zone)}`],
      record && chip(record.overdue ? "Overdue" : record.state), (!record || state !== "In service") && (mine || loan) && chip(state)),
    side.at && steps(...side.at),
    loan?.overdue && msg("bad", `Overdue by ${ago(loan.due_at, now)}.`, `It was due ${show(loan.due_at)}.`),
    ...side.notes ?? [], mine && item.reservations.map(r => atRisk(item, r)).filter(Boolean).map(risk => msg("warn", "", risk))[0],
    el("div", { class: "cols" },
      el("div", { class: "stack" }, ...side.main, ...accounts(item), (damage || missing) && box("Something wrong?", actions(damage, missing)),
        ...booked.filter(r => r !== next).map(r => box(`${r.state === "Pending" ? "Also asked for" : "Also reserved"}: ${r.id}`, bookingFacts(r, item),
          actions(r.state === "Pending" ? withdraw(r) : cancel(r))))),
      el("aside", { class: "stack" }, shown && box(`${loan ? "Loan" : "Last loan"} ${shown.id}`, loanFacts(shown, item)),
        booking && box(`Reservation ${booking.id}`, bookingFacts(booking, item)),
        ...item.checks.filter(check => shown && check.loan === shown.id).map(check => recorded(check, item))))];
}

// An unanswered return is disputed too. So the page never says that the owner disagrees: the accounts below tell.
const disputed = item => msg("bad", "The return is disputed.", !item.issues.find(i => i.type === "dispute")?.owner_account
  && `${item.mine ? "You" : "The owner"} did not answer within 48 hours.`);

// --- what happened ---

// Where a notification leads: to the place where something can be done about it.
const leads = n => n.type === "Reservation requested" ? "requests" : /^(Reminder|Loan|Return|Issue|Pickup)/.test(n.type) ? `pickup/${n.item}` : `item/${n.item}`;

const noticeRow = (n, mark) => el("li", { "data-unread": !n.read, class: "row notice" }, el("div", {},
    el("div", { class: "title" }, h(2, link(leads(n), n.type)), !n.read && chip("Unread")), p(n.text), el("p", { class: "small muted" }, show(n.sent_at))),
  !n.read && mark);

async function notifications() {
  // Marks these lines as read, each in its place: all pages and the position of the reader stay.
  const markRead = some => attempt(async () => {
    const now = some.slice(0, 1000);            // the server takes no more at once
    // N-1 alone names nothing: every item counts its own.
    await call("POST", "/api/notifications/read", { shown: now.map(([n]) => ({ item: n.item, id: n.id })) });
    for (const pair of now) {
      const [n, old] = pair;
      n.read = true;
      old.replaceWith(pair[1] = row(n));
    }
    unread = Math.max(0, unread - now.length);
    ring();
    buttons(all);
    now[0][1].tabIndex = -1;
    now[0][1].focus({ preventScroll: true });   // the pressed button is gone
  }, "Not marked as read.");
  const reader = (some, attributes, text) => el("button", { type: "button", class: "btn sec", ...attributes, onclick: async event => {
    const button = event.currentTarget;
    button.disabled = true;                     // two quick presses would count twice
    await markRead(some());
    button.disabled = false;
  } }, text);
  const row = n => noticeRow(n, reader(() => all.filter(([one]) => one === n), { "aria-label": `Mark as read: ${n.type}, ${n.item}` }, "Mark as read"));
  const these = reader(() => all.filter(([n]) => !n.read), {}, "Mark these as read"), more = el("div", { role: "status" });
  const buttons = all => { these.hidden = !all.some(([n]) => !n.read); };

  const { first, all, list } = await pages("/api/notifications", {}, row,
    empty("No notifications yet", "Requests, reminders and changes to your loans appear here.", link("explore", "Explore equipment", "btn sec")),
    { loaded: buttons });
  count(first);                                 // the menu shows it as soon as this screen is drawn
  // The list never changes by itself under the reader. In a list over several items a number alone is not enough.
  const newest = Math.max(...first.lines.map(n => Date.parse(n.sent_at)));
  news = answer => {
    const fresh = n => !n.read && !all.some(([one]) => one.item === n.item && one.id === n.id)
      && (!lacking.has(answer) || Date.parse(n.sent_at) > newest);        // where others are missing, older ones move up
    if (more.firstChild || !answer.lines.some(fresh)) return;
    more.append(msg("info", "More notifications have arrived.", el("button", { type: "button", class: "btn sec", onclick: () => draw(true) }, "Show them")));
  };
  return [head("Notifications", `${CLOCKS} Reminders and important updates also go to ${me.email}.`, these), more, list];
}

// One closed loan, or one reservation that ended without a loan.
const pastRow = x => el("li", {}, el("div", { class: "row" }, el("div", { class: "title" }, h(3, link(`item/${x.item}`, x.item_name)), chip(x.state),
    el("span", { class: "code" }, `${x.item} · ${x.id}`)), x.closed_at && el("p", { class: "small muted" }, `Closed ${show(x.closed_at)}`)),
  p(wasLoan(x) ? (x.mine ? "You borrowed it" : `You lent it to ${x.borrower}`)
    : `${x.mine ? "You asked for it" : `${x.borrower} asked for it`}, ${span(x.start, x.end)}. ${ending(x)}`, "."));

// Whoever acted. Deadlines pass by themselves, and the operator has no name here.
const doer = who => who === "product" ? "ResourceHub" : who === "operator" ? "The operator" : who;

const logRow = e => el("li", {}, el("time", {}, show(e.at)), el("p", {}, `${doer(e.who)} ${e.what} `,
  el("span", { class: "code" }, e.record === e.item ? e.item : `${e.item} · ${e.record}`)));

async function activity(code) {
  const log = () => el("ul", { class: "list log" });
  if (code) {
    const [item, { first, list }] = await Promise.all([get(`/api/items/${code}`), pages(`/api/items/${code}/activity`, {}, logRow, null, { box: log() })]);
    return [head(`History: ${item.name}`, `${code}. ${item.mine ? "Who did what, and when." : "Only the entries that you are part of."}`,
        item.mine ? link(`manage/${code}`, "Manage", "btn sec") : link(`item/${code}`, "Item details", "btn sec")),
      first.lines.length || first.lacks ? list : empty(item.mine ? "Nothing has happened yet" : "You have no part in the history of this item.")];
  }
  // Two questions, and each can be refused alone. Then the other half is shown, and "Try again" asks for this one only.
  const half = async (title, load) => {
    const heading = h(2, title), place = el("section", {}, heading), at = { place };
    const fill = async () => {
      const { first, list } = await load();
      place.replaceChildren(heading, list);
      note();
      return first;
    };
    const wait = problem => place.replaceChildren(heading, refused(problem, async () => {
      try { await fill(); }
      catch (problem) {
        if (problem instanceof Refusal && !later(problem)) throw problem;
        wait(problem);
        return place.querySelector("button").focus();
      }
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });   // the pressed button is gone
    }));
    try { at.first = await fill(); }
    catch (problem) {
      if (!later(problem)) throw problem;
      wait(at.problem = problem);
    }
    return at;
  };
  const [past, all] = await Promise.all([half("Past lending and borrowing", () => pages("/api/past", {}, pastRow, p("Nothing has ended yet."))),
    half("Log", () => pages("/api/activity", {}, logRow, null, { box: log() }))]);
  if (past.problem && all.problem) throw all.problem;
  if (all.first && !all.first.lines.length) return [head("Activity"), all.first.lacks ? all.place
    : empty("Nothing has happened yet", "Your lending and borrowing appears here.")];
  return [head("Activity", `Entries are never edited or removed. ${CLOCKS}`),
    (past.problem || past.first.lines.length > 0 || past.first.lacks) && past.place, all.place];
}

async function profile() {
  const leave = el("button", { type: "button", class: "btn sec", onclick: () => attempt(async () => {
    await call("DELETE", "/api/session");
    me = null;
    await draw(true);
  }, NOT["Sign out"]) }, "Sign out");
  return [head("Profile", "Others see your name, your area and your text, never your email."), el("div", { class: "form stack" },
    facts([["Email", me.email]]), form([["Save changes"], leave], async values => {
      me = await call("PATCH", "/api/me", values);
      say("Changes saved.");
    }, field("name", "Name", { value: me.name }), field("general_area", "General area", { value: me.general_area, hint: "Shown to others" }),
    field("profile", "About you", { value: me.profile, area: true, ...optional })))];
}

function signIn() {
  const enter = async values => {
    me = await call("POST", "/api/session", { email: values.email, password: values.password });
    unread = 0;
    await draw(true);
    bell();
  };
  const password = { type: "password", minlength: 8 };
  return [el("div", { class: "narrow" }, head("Borrow equipment from neighbors", "Lend what you own, and find what you need, at no cost."),
    demo && msg("info", "Demo accounts:", `${demo.accounts.join(", ")}. The password is demo-password.`),
    el("div", { class: "two" },
      strong("Sign in", form([["Sign in", "btn wide"]], enter,
        field("email", "Email", { type: "email", autocomplete: "email" }),
        field("password", "Password", { ...password, autocomplete: "current-password" }))),
      box("New here?", form([["Create account", "btn sec wide"]],
        async values => {
          await call("POST", "/api/members", values);
          await enter(values).catch(problem => { throw Object.assign(problem, { no: "Your account is made, but you are not signed in." }); });
        },
        field("name", "Name", { autocomplete: "name" }), field("email", "Email", { type: "email" }),
        field("password", "Password", { ...password, hint: "At least 8 characters", autocomplete: "new-password" }),
        field("general_area", "General area", { hint: "Shown to others, for example Ann Arbor, MI" })))))];
}

// --- which screen is on -----------------------------------------------------------------------

const OF_ONE_ITEM = new Set(["item", "reserve", "manage", "edit", "pickup"]);       // they need a code after their name
const SCREENS = { explore, item: itemDetails, reserve, borrowing, equipment, manage, new: listing, edit: listing, requests, pickup, notifications, activity, profile };
const MENU = { explore: "Explore", borrowing: "My borrowing", equipment: "My equipment", requests: "Incoming requests",
  notifications: "Notifications", activity: "Activity", profile: "Profile" };
// Screens that the menu does not name. pickup is added when it is known on which side of the loan this person is.
const PART_OF = { item: "explore", reserve: "explore", manage: "equipment", new: "equipment", edit: "equipment" };

let me = null, demo = null, drawing = 0, unread = 0;
let news = null;                                // while Notifications is open: looks whether a newer line has arrived

let unknown = false;                            // did the first question of all, who this is, stay without an answer?
let arriving = [];                              // what to say on the next screen

function go(to, ...saying) {
  arriving = saying;
  if (location.hash === `#/${to}`) arrive(); else location.hash = `/${to}`;
}

function arrive() {
  if (unknown) return start();                  // ask first who it is. Else a press on "ResourceHub" would open the sign-in form
  document.querySelector("dialog[open]")?.close();     // its question belongs to the screen before. A closed one may still be there
  say(...arriving);
  arriving = [];
  draw(true);
}

// A screen that did not come. After a refusal such as "There is no item EQ-9999." trying again does not help, but after "later" it does.
// A 503 may be about this one item, and the page cannot know. So there is also a way out, if this is not Explore itself.
function failed(problem, again, out = false) {
  const no = problem instanceof Refusal && !later(problem);
  return [head("This page did not load."),
    msg(no ? "bad" : "warn", "", p(problem instanceof Refusal ? problem.message : "No answer. Try again.", withId(problem))),
    el("div", { class: "actions" }, !no && el("button", { class: "btn", onclick: again }, "Try again"),
      (no || out && problem.status === 503) && link("explore", "Explore", no ? "btn" : "btn sec"))];
}

// The last list of Explore, for the way back from an item: its elements, how far it was scrolled, and what had the focus.
// The browser keeps a note with each step of its history. mark is the note of the step that this list belongs to.
let kept = null;

// moved: this is another screen, and not a step on the same one. asked: the clock of the demo was read a moment ago.
async function draw(moved = false, asked = false) {
  const [name, ...parts] = location.hash.slice(2).split("/"), turn = ++drawing;
  const here = Object.hasOwn(SCREENS, name) && (parts[0] || !OF_ONE_ITEM.has(name)) ? name : "explore", main = document.getElementById("screen");
  if (moved) openMenu(false);
  let screen;
  news = null;
  if (!me) kept = null;                         // so that nobody reads the list of the person before
  if (moved && kept?.screen[0].isConnected) Object.assign(kept, { y: scrollY, at: document.activeElement });
  // A press on a link makes a new step without a note, so it gets a new list. An old list decides nothing (BR-14).
  const back = moved && here === "explore" && kept?.mark === history.state && !kept.screen[1].querySelector("[data-refused]") && kept;
  if (here === "explore" && !back) kept = null;
  // Two grey lines, but only if it takes a while: a fast page would only flicker. After a step the old screen stays.
  const late = (moved || !main.hasChildNodes()) && setTimeout(() => {
    if (turn !== drawing) return;
    main.setAttribute("aria-busy", "true");
    main.replaceChildren(head("Loading"), el("div", { class: "stack" }, el("div", { class: "skel" }), el("div", { class: "skel" })));
    note();
  }, 300);
  try {
    if (demo && !asked && !back) demo = await get("/api/demo");          // first, because "in 11 hours" needs the time that is valid now
    screen = back ? back.screen : me ? await SCREENS[here](...parts) : signIn();
    if (here === "explore" && me && !back && turn === drawing) kept = { screen, mark: crypto.randomUUID() };
  } catch (problem) { screen = failed(problem, () => draw(true), here !== "explore"); }
  clearTimeout(late);
  if (turn !== drawing) return;                 // a newer screen was asked for in the meantime
  main.removeAttribute("aria-busy");
  main.replaceChildren(...screen.filter(Boolean));
  note();
  if (kept?.screen === screen) history.replaceState(kept.mark, "");
  const nav = document.getElementById("nav");
  nav.hidden = document.getElementById("menu").hidden = !me;
  // The links are made once and stay: somebody may have opened the menu while this screen was on its way.
  if (!nav.hasChildNodes()) nav.append(...Object.entries(MENU).map(([to, text]) => el("a", { href: `#/${to}`, id: `to-${to}` }, text)));
  for (const link of nav.children) {
    const to = link.id.slice(3), current = to === here ? "page" : to === PART_OF[here] && "true";
    if (current) link.setAttribute("aria-current", current); else link.removeAttribute("aria-current");
  }
  ring();
  showDemo();
  if (moved) {
    scrollTo(0, back ? back.y : 0);
    if (document.getElementById("menu").getAttribute("aria-expanded") !== "true")
      (back && main.contains(back.at) ? back.at : document.querySelector("h1"))?.focus({ preventScroll: true });
  }
}

// On a phone the navigation is folded behind this button.
function openMenu(open) {
  document.querySelector("header").classList.toggle("open", open);
  document.getElementById("menu").setAttribute("aria-expanded", open);
}

// Writes the number of unread notifications into the navigation. It asks nobody.
function ring() {
  const place = document.getElementById("to-notifications");
  if (!place) return;                           // the first screen is still on its way, and draw calls this again
  const number = () => unread > 0 && [" ", el("span", { class: "count" }, String(unread)), el("span", { class: "sr" }, " unread")];
  place.replaceChildren(...["Notifications", number()].flat().filter(Boolean));
  document.getElementById("menu").replaceChildren(...[icon("menu"), "Menu", number()].flat().filter(Boolean));
}

// Where some items are missing, their notices are not counted. So the number does not go down then.
const count = answer => { unread = lacking.has(answer) ? Math.max(unread, answer.unread) : answer.unread; };

async function bell() {                         // reads this member's own list and opens no item
  if (!me || document.hidden) return;
  const answer = await get("/api/notifications").catch(() => null);
  if (!answer || !me) return;                   // the next one will come
  count(answer);
  ring();
  news?.(answer);
}

let bellSoon;

function showDemo() {
  const bar = document.getElementById("demo");
  bar.hidden = !demo;
  if (!demo) return;
  const wait = (text, minutes) => el("button", { type: "button", onclick: () => attempt(async () => {
    demo = await call("POST", "/api/demo/wait", { minutes });   // the answer holds the new time, so draw need not ask
    await draw(false, true);
    clearTimeout(bellSoon);
    bellSoon = setTimeout(bell, 2000);
  }) }, text);
  // The buttons stay the same ones, so that the focus stays on them.
  if (!bar.firstChild) bar.append(el("span"), wait("+10 minutes", 10), wait("+1 hour", 60), wait("+1 day", 1440));
  bar.firstChild.replaceChildren(el("b", {}, "Demo."), ` Sample data. It is ${show(demo.now)}`);
}

// Nobody is signed in only if the server says so (401). Any other failure says nothing about that.
async function start() {
  unknown = false;
  const unless = (status, path) => get(path).catch(problem => { if (problem.status === status) return null; throw problem; });
  try { [demo, me] = [await unless(404, "/api/demo"), await unless(401, "/api/me")]; }
  catch (problem) { unknown = true; return document.getElementById("screen").replaceChildren(...failed(problem, start)); }
  bell();
  await draw(false, true);
}

document.getElementById("menu").addEventListener("click", event =>
  openMenu(event.currentTarget.getAttribute("aria-expanded") === "false"));
// A press anywhere else folds it again, also one on the screen that is on already. Else it would cover the answer to that press.
document.addEventListener("click", event => event.target.closest("#menu") || openMenu(false));
document.getElementById("nav").addEventListener("click", event => {
  if (location.hash !== "#/explore" || !event.target.closest("#to-explore")) return;
  kept = null;                                  // the address stays the same, so the browser would do nothing
  draw(true);
});
document.getElementById("skip").addEventListener("click", () => document.querySelector("h1")?.focus());
history.scrollRestoration = "manual";           // draw does it. The browser would scroll before the other screen is there
window.addEventListener("hashchange", arrive);
setInterval(bell, 10_000);
start();
