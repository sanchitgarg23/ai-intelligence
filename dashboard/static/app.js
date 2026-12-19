"use strict";
/* Replay and Results. No network is used: the data comes from data.js, written when the site was built.
   Everything shown is put in the page with textContent (the h() helper), never as HTML. */
const SITE = window.SITE || {live: false, results: null, recordings: []};
const main = document.getElementById("main");
const nav = document.getElementById("nav");
let stopReplay = () => {};
let stopLive = () => {};

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const pct = (x) => Math.round(x * 100) + "%";
const clock = (s) => (s < 60 ? s + "s" : Math.floor(s / 60) + "m " + String(s % 60).padStart(2, "0") + "s");
const short = (text, n) => (text.length > n ? text.slice(0, n - 1) + "…" : text);
const AGENTS = {commander: "Commander", code: "Code", logs: "Logs", metrics: "Metrics", skeptic: "Skeptic"};
const agentTag = (a) => h("span", {class: "tag " + a}, AGENTS[a] || a);

/* ---------- routing ---------- */
const VIEWS = [["live", "Live incident"], ["replay", "Replay"], ["results", "Results"]];
function route() {
  const [view, arg] = (location.hash.replace(/^#\/?/, "") || (SITE.live ? "live" : "replay")).split("/");
  stopReplay(); stopLive();
  stopReplay = () => {}; stopLive = () => {};
  nav.replaceChildren(...VIEWS.map(([id, label]) =>
    h("a", {href: "#/" + id, "aria-current": id === view ? "page" : false}, label)));
  main.replaceChildren();
  if (view === "replay") replayView(arg);
  else if (view === "results") resultsView(arg);
  else liveView();
  document.title = (VIEWS.find(([id]) => id === view) || VIEWS[0])[1] + " · AI Incident Team";
  main.focus({preventScroll: true});
}
window.addEventListener("hashchange", route);

/* ---------- live (only in the local server; the static site has no live script and no way to act) ---------- */
function liveView() {
  if (!SITE.live) {
    main.append(h("h2", {}, "Live incident"),
      h("div", {class: "banner", role: "note"}, h("b", {}, "Not available on this copy. "),
        "The live view watches a running shop and has the decision buttons, so it only exists in the local server: ",
        h("code", {}, "python run.py dashboard"), ". This copy has the Replay and Results views only."));
    return;
  }
  const script = h("script", {src: SITE.liveScript});
  script.onload = () => { stopLive = window.Live.mount(main); };
  script.onerror = () => main.append(h("p", {class: "no"}, "The live script did not load."));
  document.head.append(script);
}

/* ---------- replay ---------- */
function replayView(id) {
  const list = SITE.recordings || [];
  main.append(h("h2", {}, "Replay"));
  if (!list.length) { main.append(h("p", {}, "No recording is saved yet. Run: python run.py record <incident id>")); return; }
  const rec = list.find((r) => r.id === id) || list.find((r) => r.changed_after_skeptic) || list[0];
  if (list.length > 1) {
    main.append(h("div", {class: "row", role: "group", "aria-label": "Choose a recording"},
      list.map((r) => h("button", {"aria-pressed": r.id === rec.id, onclick: () => { location.hash = "#/replay/" + r.id; }},
        r.incident + " · " + (r.title || r.method)))));
  }
  new Replay(rec).mount();
}

class Replay {
  constructor(rec) {
    this.rec = rec; this.shown = 0; this.sel = -1; this.timer = null; this.speed = 1; this.evidence = null;
    this.t0 = rec.started ? Date.parse(rec.started) : 0;
  }
  mount() {
    const rec = this.rec, ev = rec.events;
    const changed = rec.changed_after_skeptic && rec.first_leader;
    main.append(
      h("div", {class: "banner", role: "note"}, h("b", {}, "This is a recording. "),
        "It plays a real investigation that was saved on disk (", rec.incident, ", ", rec.method,
        ", model ", rec.model, "). Nothing is running now: no AI, no API key, no Docker and no shop. ",
        "Nothing you click here can run an action."),
      h("p", {class: "lead"}, rec.summary || (changed
        ? "The team's first leader was " + rec.first_leader + ". The Skeptic rejected it, the team looked again, and the final answer changed."
        : "The team agreed on a leader and the Skeptic tested it.")));
    this.status = h("p", {class: "muted", role: "status", "aria-live": "polite"});
    this.slider = h("input", {type: "range", min: 0, max: ev.length, value: 0, "aria-label": "Playback position",
      oninput: (e) => this.seek(+e.target.value)});
    this.playBtn = h("button", {class: "primary", onclick: () => this.toggle()}, "Play");
    const speed = h("select", {"aria-label": "Speed", onchange: (e) => { this.speed = +e.target.value; if (this.timer) this.play(); }},
      [["1", "Normal"], ["3", "Fast"], ["0.4", "Slow"]].map(([v, l]) => h("option", {value: v}, l)));
    main.append(h("div", {class: "row"}, this.playBtn,
      h("button", {onclick: () => this.seek(Math.max(0, this.shown - 1))}, "◀ Back"),
      h("button", {onclick: () => this.seek(Math.min(ev.length, this.shown + 1))}, "Next ▶"),
      h("button", {onclick: () => this.seek(ev.length)}, "Skip to end"), speed, this.slider),
      this.status,
      h("p", {class: "muted"}, "Keys: Space plays or pauses, ← and → step, Home and End jump."));
    this.list = h("ol", {class: "timeline", "aria-label": "What the agents did, in order"});
    this.detail = h("div", {class: "card", "aria-live": "off"});
    this.evBox = h("div", {class: "card"});
    this.after = h("div");
    main.append(h("div", {class: "grid"}, this.list, h("div", {}, this.detail, this.evBox)), this.after);
    this.keys = (e) => {
      if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName) && e.target.type !== "range") return;
      if (e.code === "Space" && e.target.tagName !== "BUTTON") { e.preventDefault(); this.toggle(); }
      else if (e.key === "ArrowRight") { this.seek(Math.min(ev.length, this.shown + 1)); e.preventDefault(); }
      else if (e.key === "ArrowLeft") { this.seek(Math.max(0, this.shown - 1)); e.preventDefault(); }
      else if (e.key === "Home") { this.seek(0); e.preventDefault(); }
      else if (e.key === "End") { this.seek(ev.length); e.preventDefault(); }
    };
    document.addEventListener("keydown", this.keys);
    stopReplay = () => { this.pause(); document.removeEventListener("keydown", this.keys); };
    this.draw();
  }
  toggle() { this.timer ? this.pause() : this.play(); }
  play() {
    this.pause();
    if (this.shown >= this.rec.events.length) this.seek(0);
    this.playBtn.textContent = "Pause";
    this.timer = setInterval(() => {
      if (this.shown >= this.rec.events.length) return this.pause();
      this.seek(this.shown + 1);
    }, 1100 / this.speed);
  }
  pause() { clearInterval(this.timer); this.timer = null; if (this.playBtn) this.playBtn.textContent = "Play"; }
  seek(n) { this.shown = n; this.sel = n - 1; this.evidence = null; this.draw(); if (n >= this.rec.events.length) this.pause(); }
  select(i) { this.sel = i; this.evidence = null; this.draw(false); }
  offset(e) { return this.t0 && e.time ? Math.max(0, Math.round((Date.parse(e.time) - this.t0) / 1000)) : 0; }
  title(e) {
    const kinds = {plan: "plan: possible causes and tasks", findings: "findings", rank: "ranks the causes",
      questions: "asks follow-up questions", challenge: "challenge: " + (e.value && e.value.verdict), final: "final answer"};
    if (e.kind === "check") return e.evidence_id + "  " + e.tool;
    return (kinds[e.kind] || e.kind) + (e.round ? " (round " + e.round + ")" : "");
  }
  draw(scroll = true) {
    const ev = this.rec.events;
    this.slider.value = this.shown;
    this.status.textContent = this.shown + " of " + ev.length + " steps" + (this.shown < ev.length ? "" : " · the recording has ended");
    this.list.replaceChildren(...ev.slice(0, this.shown).map((e, i) => h("li", {},
      h("button", {"aria-current": i === this.sel, onclick: () => this.select(i)},
        h("span", {class: "when"}, clock(this.offset(e))), agentTag(e.agent), this.title(e),
        h("span", {class: "line"}, short(e.note || (e.kind === "check" ? JSON.stringify(e.arguments) : ""), 90))))));
    if (scroll) this.list.scrollTop = this.list.scrollHeight;
    const e = ev[this.sel];
    this.detail.replaceChildren(...[e ? this.describe(e) : h("p", {class: "muted"}, "Press Play. Each step the agents take appears on the left; click a step to read it.")].flat(Infinity).filter(Boolean));
    this.evBox.replaceChildren(...(this.evidence ? this.evidenceView(this.evidence) : [h("p", {class: "muted"}, "Click an evidence id such as L1 or M3 to read the raw result the claim rests on.")]));
    this.after.replaceChildren(...(this.shown >= ev.length ? this.scored() : []));
  }
  link(id) {
    return h("button", {class: "evlink", onclick: () => { this.evidence = id; this.draw(false); }, "aria-label": "Show evidence " + id}, id);
  }
  links(ids) { return (ids || []).map((id) => this.link(id)); }
  describe(e) {
    const v = e.value || {};
    const head = h("h3", {}, agentTag(e.agent), this.title(e));
    const note = e.note ? h("p", {}, h("span", {class: "muted"}, "Why it did this: "), e.note) : null;
    const flag = e.accepted === false ? h("p", {class: "no"}, "The checks rejected this: " + e.problem) : null;
    let body;
    if (e.kind === "check") body = [h("p", {}, h("span", {class: "mono"}, e.tool + " " + JSON.stringify(e.arguments))), h("p", {}, "Result: ", this.link(e.evidence_id))];
    else if (e.kind === "plan") body = [h("h3", {}, "Possible causes"), (v.causes || []).map((c) => h("div", {class: "finding"}, h("b", {}, c.category), h("p", {}, c.idea))),
      h("h3", {}, "Tasks"), Object.entries(v.tasks || {}).map(([a, t]) => h("p", {}, agentTag(a), t))];
    else if (e.kind === "findings") body = (v.findings || []).map((f) => h("div", {class: "finding"}, h("p", {}, f.claim),
      h("p", {class: "muted"}, "Confidence " + f.confidence + "%. Evidence: ", this.links(f.evidence_ids)),
      f.disproved_if ? h("p", {class: "muted"}, "Would be wrong if: " + f.disproved_if) : null));
    else if (e.kind === "rank") body = (v.ranking || []).map((r, i) => h("div", {class: "finding"}, h("b", {}, (i + 1) + ". " + r.category + " / " + r.affected_service), h("p", {}, r.why), h("p", {class: "muted"}, "Evidence: ", this.links(r.evidence_ids))));
    else if (e.kind === "questions") body = (v.questions || []).map((q) => h("p", {}, agentTag(q.agent), q.question));
    else if (e.kind === "challenge") body = [h("p", {class: v.verdict === "rejected" ? "no" : "ok"}, "Verdict: " + v.verdict),
      Object.entries(v).filter(([k]) => !["verdict", "evidence_ids"].includes(k)).map(([k, t]) => h("p", {}, h("b", {}, k.replace(/_/g, " ") + ": "), typeof t === "string" ? t : JSON.stringify(t))),
      h("p", {class: "muted"}, "Evidence: ", this.links(v.evidence_ids))];
    else if (e.kind === "final") body = [h("p", {}, h("b", {}, v.root_cause_category + " / " + v.affected_service), " · confidence " + v.confidence + "%"), h("p", {}, v.explanation), h("p", {}, "Proposed action: ", h("code", {}, v.proposed_action || "none")), h("p", {class: "muted"}, "Evidence: ", this.links(v.evidence_ids))];
    else body = [h("pre", {}, JSON.stringify(v, null, 2))];
    return [head, note, flag, body];
  }
  evidenceView(id) {
    const item = this.rec.evidence[id];
    if (!item) return [h("p", {class: "muted"}, "Evidence " + id + " is not part of this recording.")];
    return [h("h3", {}, "Evidence " + id), h("p", {class: "mono"}, item.tool + " " + JSON.stringify(item.arguments)), h("pre", {}, item.result)];
  }
  scored() {
    const s = this.rec.scored || {}, rows = s.rows || [];
    const a = this.rec.answer || {};
    return [h("h2", {}, "Scored afterwards"),
      h("p", {class: "muted"}, "The agents never saw this. The answer key was opened only after every investigation was finished."),
      h("div", {class: "card"}, h("p", {}, "The key says: ", h("b", {}, s.truth || "?")),
        h("p", {}, "This team said: ", h("b", {}, (a.root_cause_category || "?") + " / " + (a.affected_service || "?")), " at " + a.confidence + "% confidence."),
        rows.length ? h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Method", "Said", "Strict", "Second score"].map((t) => h("th", {}, t)))),
          h("tbody", {}, rows.map((r) => h("tr", {}, h("td", {}, r.name), h("td", {}, r.said), h("td", {}, mark(r.strict)), h("td", {}, mark(r.second))))))) : null,
        h("p", {}, h("a", {href: "#/results"}, "See all results"))
      )];
  }
}
const mark = (ok, yes = "right", no = "wrong") => h("span", {class: ok ? "ok" : "no"}, ok ? "✓ " + yes : "✗ " + no);

/* ---------- results ---------- */
function resultsView(arg) {
  const data = SITE.results;
  main.append(h("h2", {}, "Results"));
  if (!data) { main.append(h("p", {}, "No results are saved.")); return; }
  main.append(h("p", {class: "lead"}, data.headline),
    h("p", {class: "muted"}, "The strict score is the main number: the right category and the single right service. The second score also accepts the answers explained under “Limit of the answer key”. Every figure is a button: it lists the incidents behind it."));
  const keys = Object.keys(data.rounds);
  const key = keys.includes(arg) ? arg : keys[keys.length - 1];
  main.append(h("div", {class: "row", role: "group", "aria-label": "Round"}, keys.map((k) => h("button", {"aria-pressed": k === key, onclick: () => { location.hash = "#/results/" + k; }}, data.rounds[k].label))));
  const r = data.rounds[key];
  const drill = h("div", {class: "card", "aria-live": "polite"}, h("p", {class: "muted"}, "Click a number to see the incidents behind it."));
  const open = (title, rows) => {
    drill.replaceChildren(h("h3", {}, title), rows.length ? h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Incident", "Fault", "Version", "Method", "Said", "Truth", "Conf.", "Strict", "Second", "Why"].map((t) => h("th", {}, t)))),
      h("tbody", {}, rows.map((x) => { const note = r.notes[x.method + "/" + x.incident];
        return h("tr", {}, h("td", {class: "mono"}, x.incident), h("td", {}, x.fault || "healthy"), h("td", {}, x.version || "-"), h("td", {}, data.methods[x.method]), h("td", {}, x.said), h("td", {}, x.truth), h("td", {class: "num"}, x.confidence),
          h("td", {}, mark(x.cause_right)), h("td", {}, mark(x.cause_right_second)), h("td", {}, note ? short(note, 140) : "")); })))) : h("p", {}, "No incidents."));
    drill.scrollIntoView({block: "nearest"});
  };
  const incidents = (m, f) => r.incidents.filter((x) => x.method === m && f(x));
  const cell = (m, label, f, title) => h("button", {class: "cellbtn", onclick: () => open(title, incidents(m, f))}, label);

  main.append(h("h2", {}, r.label + ": the four methods"), h("div", {class: "scroll"}, h("table", {}, h("caption", {class: "muted"}, "30 test incidents per round, same model and budget. Interval: 95% (Wilson)."),
    h("thead", {}, h("tr", {}, ["Method", "Strict score", "95% interval", "Second score", "Wrong accusations", "Tokens per incident", "AI seconds (mean / median)"].map((t) => h("th", {}, t)))),
    h("tbody", {}, r.methods.map((m) => h("tr", {}, h("td", {}, m.name),
      h("td", {}, cell(m.method, m.strict + " of " + m.n, (x) => !x.healthy && x.cause_right, m.name + ": correct on the strict score")),
      h("td", {}, h("div", {class: "bar", title: pct(m.strict_low) + " to " + pct(m.strict_high)}, h("i", {style: {left: m.strict_low * 100 + "%", width: (m.strict_high - m.strict_low) * 100 + "%"}}), h("b", {style: {left: m.strict / m.n * 100 + "%"}})), h("span", {class: "muted"}, pct(m.strict_low) + " to " + pct(m.strict_high))),
      h("td", {}, cell(m.method, m.second + " of " + m.n, (x) => !x.healthy && x.cause_right_second, m.name + ": correct on the second score")),
      h("td", {}, cell(m.method, String(m.wrong_accusation), (x) => !x.healthy && x.wrong_accusation, m.name + ": confident wrong accusations")),
      h("td", {class: "num"}, m.tokens.toLocaleString()), h("td", {class: "num"}, m.ai_seconds_mean + " / " + m.ai_seconds_median)))))),
    h("p", {class: "muted"}, "Tokens and seconds are averaged over all 35 incidents of the round, the 5 false alarms included. The mean of AI seconds can be pushed up by one run when the laptop slept during a call, which is why the median is shown too."),
    drill);

  const tableBy = (title, rows, label) => h("div", {class: "scroll"}, h("h2", {}, title), h("table", {}, h("thead", {}, h("tr", {}, [label, "Incidents", ...r.methods.map((m) => m.name)].map((t) => h("th", {}, t)))),
    h("tbody", {}, rows.map((g) => h("tr", {}, h("td", {}, g.value + (g.truth ? " · " + g.truth : "")), h("td", {class: "num"}, g.n),
      r.methods.map((m) => h("td", {}, cell(m.method, g.strict[m.method] + " (" + g.second[m.method] + ")", (x) => !x.healthy && (g.truth ? x.fault === g.value : x.version === g.value), m.name + ": " + g.value))))))), h("p", {class: "muted"}, "Strict correct, with the second score in brackets."));
  main.append(tableBy("By fault type", r.by_fault, "Fault"), tableBy("By version (A plain, B false clue, C noise)", r.by_version, "Version"));

  main.append(h("h2", {}, "False alarms: a healthy shop, an alert anyway"), h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Method", "Said no fault", "Said unknown", "Accused a service", "Proposed an action"].map((t) => h("th", {}, t)))),
    h("tbody", {}, r.false_alarms.map((f) => h("tr", {}, h("td", {}, f.name), ...[f.no_fault, f.unknown, f.accused, f.acted].map((n) => h("td", {}, h("button", {class: "cellbtn", onclick: () => open(f.name + ": false alarms", r.incidents.filter((x) => x.method === f.method && x.healthy))}, n + " of " + f.n)))))))));

  const odd = (m) => incidents(m, (x) => !x.healthy && !x.cause_right && x.cause_right_second);
  main.append(h("h2", {}, "Limit of the answer key"), h("p", {}, "For database contention the key names the service that suffers, but the lock sits in the database. The strict score rejects an answer that found the lock, named the session and proposed the right fix because it named the database. These are the answers the strict score rejects and the second score accepts:"),
    h("ul", {}, ["single", "team"].map((m) => h("li", {}, data.methods[m] + ": ", h("button", {class: "cellbtn", onclick: () => open(data.methods[m] + ": strict wrong, second right", odd(m))}, odd(m).length + " of " + r.methods.find((x) => x.method === m).n), odd(m).length ? " (the key says " + odd(m)[0].truth + "; the answer says " + odd(m)[0].said + ")" : ""))),
    h("p", {class: "muted"}, "The second score was added after round 1 was seen, so the strict score stays the main number."));

  const done = r.live.filter((l) => l.recovered).length;
  main.append(h("h2", {}, "Live repairs: " + done + " of " + r.live.length + " returned to normal"), h("p", {class: "muted"}, "The team's proposal was approved through the gate and the shop was watched by rules, not by AI."),
    h("div", {class: "scroll"}, h("table", {}, h("thead", {}, h("tr", {}, ["Fault", "Incident", "Proposed action", "Recovered", "Note"].map((t) => h("th", {}, t)))),
      h("tbody", {}, r.live.map((l) => h("tr", {}, h("td", {}, l.fault), h("td", {class: "mono"}, l.incident), h("td", {class: "mono"}, l.proposed), h("td", {}, mark(l.recovered, "yes", "no")), h("td", {}, l.note)))))));

  const notes = Object.entries(r.notes);
  main.append(h("h2", {}, "Failures, explained from their traces"), notes.length ? notes.map(([k, text]) => { const [m, id] = k.split("/");
    return h("div", {class: "card"}, h("p", {}, h("b", {}, (data.methods[m] || m) + " · " + id)), h("p", {}, text), h("p", {class: "muted"}, "Evidence: ", h("button", {class: "cellbtn", onclick: () => open(k, r.incidents.filter((x) => x.method === m && x.incident === id))}, "the scored row"), " · full report in ", h("code", {}, r.report))); }) : h("p", {}, "No failure notes are saved for this round."));
  const rec = (SITE.recordings || []).find((x) => r.incidents.some((y) => y.incident === x.incident));
  if (rec) main.append(h("p", {}, "Watch one investigation: ", h("a", {href: "#/replay/" + rec.id}, "open the replay")));
}

route();
