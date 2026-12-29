"use strict";
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const hour = (h) => (h === 12 ? "noon" : ((h + 11) % 12) + 1 + (h < 12 ? " AM" : " PM"));

  // Month calendar: pick a day (or a first and last day) and answer "is it free".
  const cal = $("[data-cal]");
  if (cal) {
    const days = $$(".day[data-d]", cal);
    const byDay = new Map(days.map((b) => [Number(b.dataset.d), b]));
    const several = $("[data-several]");
    const from = $("[data-from]"), to = $("[data-to]");
    let first = Number(cal.dataset.sel), last = first;

    const check = (b, start, end) => {
      const t = b.dataset.t;
      if (t === "k") return "The owner keeps it";
      if (t === "none") return "Not offered";
      const ok = t.split(",").some((r) => { const [a, z] = r.split("-").map(Number); return r && start >= a && end <= z; });
      return ok ? "" : "Taken";
    };
    const nextFree = (after, start, end) => days.find((b) => Number(b.dataset.d) > after && !b.disabled && !check(b, start, end));

    const render = () => {
      days.forEach((b) => {
        const d = Number(b.dataset.d), on = d >= first && d <= last;
        b.classList.toggle("sel", on);
        b.setAttribute("aria-pressed", String(on));
      });
      const a = byDay.get(first), z = byDay.get(last);
      const words = $("[data-daywords]");
      if (words) words.textContent = first === last ? a.dataset.long + ": " + a.dataset.words : a.dataset.long + " to " + z.dataset.long;
      const title = $("[data-title]");
      if (title) title.textContent = first === last ? a.dataset.long : a.dataset.long + " to " + z.dataset.long;
      if (!from || !to || !$("[data-result]")) return;
      const s = Number(from.value), e = Number(to.value);
      let problem = "", bad = first;
      if (first === last && e <= s) problem = "The return time must be after the pickup time";
      for (let d = first; !problem && d <= last; d++) {
        const why = check(byDay.get(d), d === first ? s : 7, d === last ? e : 21);
        if (why) { problem = why; bad = d; }
      }
      const res = $("[data-result]"), send = $("[data-send]");
      res.className = "msg " + (problem ? "bad" : "ok");
      let text;
      if (!problem) text = "Free for this whole time.";
      else if (problem.startsWith("The return")) text = problem + ".";
      else {
        const nf = nextFree(bad, s, e);
        text = problem + " on " + byDay.get(bad).dataset.long + " for these hours." + (nf ? " Next free day: " + nf.dataset.long + "." : "");
      }
      $("b", res).textContent = text;
      if (send) {
        send.setAttribute("aria-disabled", String(Boolean(problem)));
        if (send.getAttribute("href").startsWith("reserve-sent-")) {
          send.hash = encodeURIComponent("Pickup " + a.dataset.long + ", " + hour(s) + ". Return " + z.dataset.long + ", " + hour(e) + ".");
        }
      }
    };

    days.forEach((b) => b.addEventListener("click", () => {
      const d = Number(b.dataset.d);
      if (several && several.checked && first === last && d > first) last = d;
      else first = last = d;
      render();
    }));
    [from, to].forEach((s) => s && s.addEventListener("change", render));
    if (several) several.addEventListener("change", () => { last = first; render(); });
    render();
  }

  const sent = $("[data-sent]");
  if (sent && location.hash) sent.textContent = decodeURIComponent(location.hash.slice(1));

  if (window.parent === window) { const f = $(".scrim .btn"); if (f) f.focus(); }

  $$('[aria-disabled="true"], a.btn').forEach((a) => a.addEventListener("click", (e) => {
    if (a.getAttribute("aria-disabled") === "true") e.preventDefault();
  }));

  // Demo clock. It moves the shown time only; sample data does not change.
  const clock = $("[data-clock]");
  if (clock) {
    let t = new Date(clock.dataset.clock);
    const show = () => { clock.textContent = t.toLocaleString("en-US", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }); };
    $$("[data-step]").forEach((b) => b.addEventListener("click", () => { t = new Date(t.getTime() + Number(b.dataset.step) * 36e5); show(); }));
    show();
  }

  // Tell the catalog how tall this screen is (works from file://).
  if (window.parent !== window) {
    const send = () => window.parent.postMessage({ rhHeight: Math.ceil(document.body.getBoundingClientRect().height), name: window.name }, "*");
    window.addEventListener("load", send);
    new ResizeObserver(send).observe(document.body);
  }
})();

// Notifications: mark as read updates the row and the unread counts.
(function () {
  const counts = () => {
    const n = document.querySelectorAll("[data-unread]").length;
    document.querySelectorAll(".count").forEach((c) => { c.textContent = n; c.hidden = !n; });
  };
  document.querySelectorAll("[data-read]").forEach((b) => b.addEventListener("click", () => {
    const li = b.closest("[data-unread]");
    li.removeAttribute("data-unread");
    li.querySelector(".chip").remove();
    b.remove();
    counts();
  }));
})();
