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

  function graph(series) {
    // success rate (left, 0 to 100%) and p95 (right axis not used: drawn as a second line scaled to 0 to 5 s)
    const W = 640, H = 220, L = 44, R = 12, T = 12, B = 28;
    const root = svg("svg", {viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
      "aria-label": "Checkout success rate and p95 response time since the dashboard opened"});
    const t0 = series.length ? series[0][0] : 0, t1 = series.length > 1 ? series[series.length - 1][0] : t0 + 60;
    const x = (t) => L + (t - t0) / Math.max(1, t1 - t0) * (W - L - R);
    const ys = (v) => T + (1 - Math.min(1, Math.max(0, v))) * (H - T - B);
    const yp = (v) => T + (1 - Math.min(5, Math.max(0, v)) / 5) * (H - T - B);
    for (const [v, label] of [[0, "0%"], [0.5, "50%"], [1, "100%"]])
      root.append(svg("line", {x1: L, x2: W - R, y1: ys(v), y2: ys(v), stroke: "#d9d6cf"}), svg("text", {x: 4, y: ys(v) + 4, "font-size": 11, fill: "#555d66"}, label));
    root.append(svg("line", {x1: L, x2: W - R, y1: ys(0.99), y2: ys(0.99), stroke: "#116329", "stroke-dasharray": "5 4"}),
      svg("text", {x: W - R - 4, y: ys(0.99) - 4, "font-size": 11, fill: "#116329", "text-anchor": "end"}, "needs above 99%"),
      svg("line", {x1: L, x2: W - R, y1: yp(2), y2: yp(2), stroke: "#8a5a00", "stroke-dasharray": "2 4"}),
      svg("text", {x: W - R - 4, y: yp(2) - 4, "font-size": 11, fill: "#8a5a00", "text-anchor": "end"}, "p95 limit 2 s (dotted line, scale 0 to 5 s)"));
    const line = (idx, fy, color, dash) => {
      const pts = series.filter((s) => s[idx] != null).map((s) => `${x(s[0]).toFixed(1)},${fy(s[idx]).toFixed(1)}`);
      if (pts.length > 1) root.append(svg("polyline", {points: pts.join(" "), fill: "none", stroke: color, "stroke-width": 2.5, "stroke-dasharray": dash || ""}));
    };
    line(1, ys, "#1a47c8"); line(2, yp, "#a4151e", "6 3");
    root.append(svg("text", {x: L, y: H - 8, "font-size": 11, fill: "#555d66"}, "solid blue: success rate · dashed red: p95 seconds · time runs left to right"));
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
      const sh = s.shop, parts = [];
      const good = sh.success != null && sh.success > 0.99 && sh.p95 != null && sh.p95 < 2;
      parts.push(h("div", {class: "card"}, h("h3", {}, "Shop health"),
        sh.reachable ? [h("span", {class: "stat"}, "Checkout success", h("b", {}, num(sh.success, (v) => (v * 100).toFixed(1) + "%"))),
          h("span", {class: "stat"}, "Response time p95", h("b", {}, num(sh.p95, (v) => v.toFixed(2) + " s"))),
          h("span", {class: "stat"}, "Checkouts per second", h("b", {}, num(sh.traffic, (v) => v.toFixed(1)))),
          h("p", {class: good ? "ok" : "no"}, good ? "✓ Healthy: success above 99% and p95 under 2 s." : "✗ Not healthy by the rules (success above 99% and p95 under 2 s).")]
          : h("p", {class: "no"}, "The shop is not reachable. Start it with: python run.py up")));
      parts.push(h("div", {class: "card"}, h("h3", {}, "Recovery graph"), graph(s.series),
        s.progress && s.progress.seconds != null ? h("p", {}, "Watching since the action ran: " + s.progress.seconds + " s, healthy for " + s.progress.good_for + " s of 60 s. ",
          s.progress.recovered === true ? h("span", {class: "ok"}, "✓ RECOVERED") : s.progress.recovered === false ? h("span", {class: "no"}, "✗ NOT RECOVERED") : "Watching...") : h("p", {class: "muted"}, "The line is the real shop; recovery is decided by these rules, never by AI.")));
      const inc = s.incident;
      if (!inc) {
        parts.push(h("div", {class: "card"}, h("p", {}, "No incident is open. Break the shop on purpose in another terminal: ", h("code", {}, "python run.py break --random"), ", then reload this page.")));
      } else {
        parts.push(h("div", {class: "card"}, h("h3", {}, "Incident " + inc.id), h("p", {}, "Status: ", h("b", {}, inc.phase)), inc.message ? h("p", {class: "warn"}, inc.message) : null,
          inc.can_start ? h("div", {}, h("p", {class: "muted"}, "Starting the investigation uses your Claude plan (about 10 to 25 minutes for the team). Nothing is run on the shop until you approve an action."),
            h("button", {class: "primary", onclick: () => act("/api/live/start", {})}, "Start the investigation")) : null));
        parts.push(h("h3", {}, "What the agents found, as it arrives"));
        parts.push(s.events.length ? h("ol", {class: "timeline", style: "max-height:none"}, s.events.map((e) => h("li", {}, h("div", {style: "padding:.45rem .7rem"}, agentTag(e.agent), e.kind === "check" ? [h("span", {class: "mono"}, e.evidence_id + " " + e.tool + " " + JSON.stringify(e.arguments)), " ", link(e.evidence_id)]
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
          parts.push(h("div", {class: "card", style: "border:2px solid var(--link)"}, h("h3", {}, "Proposed action"), h("p", {}, h("code", {}, p.text)),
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

    async function poll() {
      if (!alive) return;
      try { const r = await fetch("/api/live", {cache: "no-store"}); draw(await r.json()); }
      catch (e) { box.replaceChildren(h("p", {class: "no"}, "The dashboard server is not answering: " + e.message)); }
    }
    poll();
    const timer = setInterval(poll, 2000);
    return () => { alive = false; clearInterval(timer); };
  }
  return {mount};
})();
