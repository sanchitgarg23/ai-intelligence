"use strict";
/* The live view. It exists only in the local server (python run.py dashboard), never in the static site.
   It reads /api/live every 2 seconds and shows what the server says; buttons send your decision back. */
window.Live = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const svg = (tag, attrs, ...kids) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
    for (const kid of kids) if (kid != null) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return el;
  };
  const num = (x, f) => (x == null ? "no data" : f(x));

  const GAP = 30;  // seconds without a sample that break a line (the laptop slept, or the app was away)
  const clockText = (t) => new Date(t * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"});

  const show = (format, v) => format === "percent" ? (v * 100).toFixed(1) + "%" : format === "seconds" ? v.toFixed(2) + " s" : v.toFixed(1);
  const STYLES = [{color: "#1a47c8", dash: "", limit: "#116329", limitDash: "5 4", word: "solid blue"},
                  {color: "#a4151e", dash: "6 3", limit: "#8a5a00", limitDash: "2 4", word: "dashed red"}];

  function graph(series, lines) {
    // each health number with a recovery limit is one line; percentages use 0 to 100%, the rest their own scale
    const W = 640, H = 240, L = 44, R = 14, T = 14, B = 44;
    const root = svg("svg", {viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
      "aria-label": "The app's health numbers over the last samples"});
    const have = series.filter((s) => s.slice(1).some((v) => v != null));
    if (have.length < 2 || !lines.length) {
      root.append(svg("text", {x: W / 2, y: H / 2, "font-size": 14, fill: "#555d66", "text-anchor": "middle"},
        "Waiting for numbers from the app (it reports them only while it is serving requests)."));
      return root;
    }
    const t0 = series[0][0], t1 = series[series.length - 1][0];
    const x = (t) => L + (t - t0) / Math.max(1, t1 - t0) * (W - L - R);
    const top = (line) => line.format === "percent" ? 1 : line.limit * 2.5;
    const y = (line) => (v) => T + (1 - Math.min(top(line), Math.max(0, v)) / top(line)) * (H - T - B);
    for (const [v, label] of [[0, "0%"], [0.5, "50%"], [1, "100%"]]) {
      const at = T + (1 - v) * (H - T - B);
      root.append(svg("line", {x1: L, x2: W - R, y1: at, y2: at, stroke: "#d9d6cf"}), svg("text", {x: 4, y: at + 4, "font-size": 11, fill: "#555d66"}, label));
    }
    lines.slice(0, STYLES.length).forEach((line, i) => {
      const st = STYLES[i], at = y(line)(line.limit);
      root.append(svg("line", {x1: L, x2: W - R, y1: at, y2: at, stroke: st.limit, "stroke-dasharray": st.limitDash}),
        svg("text", {x: W - R - 4, y: at - 4, "font-size": 11, fill: st.limit, "text-anchor": "end"},
          line.label + " must be " + line.needs + (line.format === "percent" ? "" : " (scale 0 to " + top(line) + " s)")));
    });
    for (const t of [t0, (t0 + t1) / 2, t1])
      root.append(svg("text", {x: x(t), y: H - 24, "font-size": 11, fill: "#555d66", "text-anchor": t === t0 ? "start" : t === t1 ? "end" : "middle"}, clockText(t)));
    // one line per run of samples without a gap, so a sleep or a missing number never draws a false ramp
    const line = (idx, fy, color, dash) => {
      let run = [], previous = null;
      const flush = () => { if (run.length > 1) root.append(svg("polyline", {points: run.join(" "), fill: "none", stroke: color, "stroke-width": 2.5, "stroke-dasharray": dash || "", "stroke-linejoin": "round"})); run = []; };
      for (const s of series) {
        if (s[idx] == null || (previous != null && s[0] - previous > GAP)) flush();
        if (s[idx] != null) run.push(`${x(s[0]).toFixed(1)},${fy(s[idx]).toFixed(1)}`);
        previous = s[0];
      }
      flush();
      const last = [...series].reverse().find((s) => s[idx] != null);
      if (last) root.append(svg("circle", {cx: x(last[0]), cy: fy(last[idx]), r: 5, fill: color, stroke: "#fff", "stroke-width": 2}));
    };
    lines.slice(0, STYLES.length).forEach((l, i) => line(i + 1, y(l), STYLES[i].color, STYLES[i].dash));
    root.append(svg("text", {x: L, y: H - 6, "font-size": 11, fill: "#555d66"},
      lines.slice(0, STYLES.length).map((l, i) => STYLES[i].word + ": " + l.label).join(" · ") + " · a gap means no numbers"));
    return root;
  }

  function mount(root) {
    let alive = true, evidence = null, last = null, busy = false, reason = "";
    const box = h("div");
    root.append(h("h2", {}, "Live incident"), box);

    async function call(path, body) {
      const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token: SITE.token, ...body})});
      const out = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(out.error || "refused (" + r.status + ")");
      return out;
    }
    const act = (path, body) => { busy = true; call(path, body).catch((e) => { window.alert(e.message); }).finally(() => { busy = false; poll(); }); };

    function link(id) { return h("button", {class: "evlink", onclick: () => { evidence = id; draw(last); }}, id); }

    function draw(s) {
      if (!s) return;
      last = s;
      const sh = s.health, parts = [], app = s.app, cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
      parts.push(h("div", {class: "card"}, h("h3", {}, cap(app.name) + " health"),
        sh.reachable ? [(sh.items || []).map((n) => h("span", {class: "stat"}, n.label, h("b", {}, num(n.value, (v) => show(n.format, v))))),
          h("p", {class: sh.good ? "ok" : "no"}, sh.good ? "✓ Healthy: " + sh.rules + "." : "✗ Not healthy by the rules (" + sh.rules + ").")]
          : h("p", {class: "no"}, cap(app.title) + " is not reachable. Start it with: " + app.start)));
      parts.push(h("div", {class: "card"}, h("h3", {}, "Recovery graph"), graph(s.series, sh.lines || []),
        s.progress && s.progress.seconds != null ? h("p", {}, "Watching since the action ran: " + s.progress.seconds + " s, healthy for " + s.progress.good_for + " s of " + sh.hold_seconds + " s. ",
          s.progress.recovered === true ? h("span", {class: "ok"}, "✓ RECOVERED") : s.progress.recovered === false ? h("span", {class: "no"}, "✗ NOT RECOVERED") : "Watching...") : h("p", {class: "muted"}, "The line is the real app; recovery is decided by these rules, never by AI.")));
      const inc = s.incident;
      if (!inc) {
        parts.push(h("div", {class: "card"}, h("p", {}, "No incident is open. Break " + app.title + " on purpose in another terminal: ", h("code", {}, app.break), ", then reload this page.")));
      } else {
        parts.push(h("div", {class: "card"}, h("h3", {}, "Incident " + inc.id), h("p", {}, "Status: ", h("b", {}, inc.phase)), inc.message ? h("p", {class: "warn"}, inc.message) : null,
          inc.can_start ? h("div", {}, h("p", {class: "muted"}, "Starting the investigation uses your Claude plan (about 10 to 25 minutes for the team). Nothing is run on "+ app.title +" until you approve an action."),
            h("button", {class: "primary", onclick: () => act("/api/live/start", {})}, "Start the investigation")) : null));
        parts.push(h("h3", {}, "What the agents found, as it arrives"));
        parts.push(s.events.length ? h("ol", {class: "timeline", style: {maxHeight: "none"}}, s.events.map((e) => h("li", {}, h("div", {style: {padding: ".45rem .7rem"}}, agentTag(e.agent), e.kind === "check" ? [h("span", {class: "mono"}, e.evidence_id + " " + e.tool + " " + JSON.stringify(e.arguments)), " ", link(e.evidence_id)]
          : e.kind === "findings" ? (e.value.findings || []).map((f) => h("div", {class: "finding"}, f.claim, h("div", {}, (f.evidence_ids || []).map(link))))
          : e.kind === "challenge" ? h("div", {class: "finding"}, h("b", {class: e.value.verdict === "rejected" ? "no" : "ok"}, "Skeptic: " + e.value.verdict), " " + (e.value.better_explanation || e.value.started_after_cause || ""))
          : e.kind === "rank" ? h("div", {class: "finding"}, "Ranks: " + (e.value.ranking || []).map((r) => r.category + "/" + r.affected_service).join(", "))
          : e.kind === "final" ? h("div", {class: "finding"}, h("b", {}, "Final answer: " + e.value.root_cause_category + " / " + e.value.affected_service), " " + e.value.confidence + "%")
          : h("span", {}, " " + e.kind)))))
          : h("p", {class: "muted"}, inc.phase === "investigating" ? "The agents are starting..." : "Nothing yet."));
        const sk = s.events.filter((e) => e.kind === "challenge");
        parts.push(h("div", {class: "card"}, h("h3", {}, "The Skeptic's challenge"), sk.length ? sk.map((e) => h("div", {}, h("p", {class: e.value.verdict === "rejected" ? "no" : "ok"}, "Round " + e.round + ": " + e.value.verdict),
          Object.entries(e.value).filter(([k]) => !["verdict", "evidence_ids"].includes(k)).map(([k, t]) => h("p", {}, h("b", {}, k.replace(/_/g, " ") + ": "), String(t))))) : h("p", {class: "muted"}, "The Skeptic has not spoken yet.")));
        if (s.answer) {
          parts.push(h("div", {class: "card"}, h("h3", {}, "Cause"), h("p", {}, h("b", {}, s.answer.root_cause_category + " / " + s.answer.affected_service), " · confidence " + s.answer.confidence + "%"), h("p", {}, s.answer.explanation),
            h("p", {class: "muted"}, "Evidence: ", (s.answer.evidence_ids || []).map(link))));
        }
        if (s.proposal) {
          const p = s.proposal;
          parts.push(h("div", {class: "card", style: {border: "2px solid var(--link)"}}, h("h3", {}, "Proposed action"), h("p", {}, h("code", {}, p.text)),
            p.problem ? h("p", {class: "no"}, "It cannot run: " + p.problem) : h("p", {}, "Risk: " + p.risk, h("br"), "To reverse: " + p.undo),
            inc.phase === "waiting for you" ? h("div", {class: "row"},
              !p.problem ? h("button", {class: "primary", disabled: busy, onclick: () => act("/api/live/approve", {proposal: p.id})}, "Approve and run exactly this") : null,
              h("input", {type: "text", id: "why", value: reason, oninput: (e) => { reason = e.target.value; }, placeholder: "Why not? (required to reject)", "aria-label": "Reason for rejecting", maxlength: 300}),
              h("button", {class: "danger", disabled: busy, onclick: () => act("/api/live/reject", {proposal: p.id, reason})}, "Reject")) : null,
            s.reverse ? h("div", {}, h("p", {class: "warn"}, "The action did not help."), h("button", {onclick: () => act("/api/live/approve", {proposal: s.reverse.id})}, s.reverse.text)) : null));
        }
        const item = evidence && s.evidence[evidence];
        parts.push(h("div", {class: "card"}, item ? [h("h3", {}, "Evidence " + evidence), h("p", {class: "mono"}, item.tool + " " + JSON.stringify(item.arguments)), h("pre", {}, item.result)]
          : h("p", {class: "muted"}, "Click an evidence id to read the raw result behind a claim.")));
      }
      const focused = document.activeElement && document.activeElement.id === "why";
      box.replaceChildren(...parts);
      if (focused) { const w = document.getElementById("why"); if (w) { w.focus(); w.setSelectionRange(w.value.length, w.value.length); } }
    }

    const stamp = h("p", {class: "muted", role: "status"}, "Waiting for the first update...");
    root.insertBefore(stamp, box);
    let updated = 0;
    async function poll() {
      if (!alive) return;
      const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 8000);
      try { const r = await fetch("/api/live", {cache: "no-store", signal: stop.signal}); draw(await r.json()); updated = Date.now(); }
      catch (e) { stamp.className = "no"; stamp.textContent = "No update since " + new Date(updated || Date.now()).toLocaleTimeString() + ": the dashboard server is not answering (" + e.message + ")."; return; }
      finally { clearTimeout(timer); }
      stamp.className = "muted"; stamp.textContent = "Updated " + new Date(updated).toLocaleTimeString() + " · refreshes every 2 seconds";
    }
    poll();
    const timer = setInterval(poll, 2000);
    return () => { alive = false; clearInterval(timer); };
  }
  return {mount};
})();
