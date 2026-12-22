"use strict";
(() => {
  const data = window.SPEC_REVIEW;
  const $ = (s) => document.querySelector(s);
  // state: material per document, reviews per document + item. In memory only (design version).
  const S = { lang: "zh", doc: 0, filter: "ALL", item: {}, material: {}, reviews: {} };
  const t = () => window.T[S.lang];

  /** Element builder; text always goes through textContent, never innerHTML. */
  function h(tag, props = {}, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "class") el.className = v;
      else if (k === "style") Object.assign(el.style, v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
    return el;
  }
  function svg(tag, attrs, ...kids) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    el.append(...kids);
    return el;
  }
  const ICON = {
    PASS: "M3 8.5l3.2 3.2L13 5",
    FAIL: "M4 4l8 8M12 4l-8 8",
    NEEDS_REVIEW: "M8 3.5v5.5M8 12v.6",
    UNKNOWN: "M3.5 8h9",
  };
  const status = (o, text) =>
    h("span", { class: `st ${o}` },
      svg("svg", { viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" }, svg("path", { d: ICON[o] })),
      text);

  const UNIT = { "ohm*cm": "Ω·cm", mohm: "mΩ", degC: "°C", "%/degC": "%/°C", um: "µm", mm2: "mm²", deg: "°" };
  const unit = (u) => (u ? ` ${UNIT[u] || u}` : "");
  const num = (x) => {
    const n = Number(x);
    return Math.abs(n) >= 1e6 ? n.toExponential(1).replace(/e\+(\d+)/, (_, e) => ` × 10${[...e].map((c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[c]).join("")}`) : String(x);
  };
  function limit(v, comp, u) {
    if (comp === "MIN") return `${v.lower_inclusive === false ? ">" : "≥"} ${num(v.lower)}${unit(u)}`;
    if (comp === "MAX") return `${v.upper_inclusive === false ? "<" : "≤"} ${num(v.upper)}${unit(u)}`;
    if (comp === "RANGE") return `${num(v.lower)} – ${num(v.upper)}${unit(u)}`;
    if (comp === "NOMINAL_TOL") {
      const p = v.tol_plus ?? v.tol, m = v.tol_minus ?? v.tol;
      return p === m ? `${num(v.nominal)} ± ${p}${unit(u)}` : `${num(v.nominal)} +${p} / −${m}${unit(u)}`;
    }
    if (comp === "POINT") return `${num(v.value)}${unit(u)}`;
    return (v.allowed || (v.text ? [v.text] : [])).join(" / ");
  }
  function stated(f) {
    const e = f.extraction;
    if (e?.conflict_values?.length) return e.conflict_values.map((v) => limit(v, v.comparator, f.unit)).join(" ⇄ ");
    return e?.value ? limit(e.value, e.value.comparator, f.unit) : "";
  }
  function span(v, comp) {
    if (comp === "MIN") return [Number(v.lower), Infinity];
    if (comp === "MAX") return [-Infinity, Number(v.upper)];
    if (comp === "RANGE") return [Number(v.lower), Number(v.upper)];
    if (comp === "NOMINAL_TOL") return [v.nominal - (v.tol_minus ?? v.tol), Number(v.nominal) + Number(v.tol_plus ?? v.tol)];
    if (comp === "POINT") return [Number(v.value), Number(v.value)];
    return null;
  }
  /** Accepted range (thick, neutral) with the document value (thin) on one linear scale. */
  function range(f) {
    const e = f.extraction;
    if (f.kind !== "NUMERIC" || e?.status !== "STATED" || !e.value) return null;
    const a = span(f.requirement, f.comparator), b = span(e.value, e.value.comparator);
    if (!a || !b) return null;
    const ends = [...a, ...b].filter(Number.isFinite);
    let lo = Math.min(...ends), hi = Math.max(...ends);
    if (lo > 0 && hi / lo > 50) return null; // a linear scale would hide the comparison
    const pad = (hi - lo || Math.abs(hi) * 0.1 || 1) * 0.35;
    lo -= pad; hi += pad;
    const x = (v) => (v === -Infinity ? 0 : v === Infinity ? 200 : ((v - lo) / (hi - lo)) * 200);
    const g = svg("svg", { class: "range", viewBox: "0 0 200 16", preserveAspectRatio: "none", role: "img", "aria-label": `${t().acc}: ${limit(f.requirement, f.comparator, f.unit)}; ${t().sup}: ${stated(f)}` },
      svg("rect", { x: 0, y: 7.5, width: 200, height: 1, fill: "#2b333f" }),
      svg("rect", { x: x(a[0]), y: 2, width: Math.max(2, x(a[1]) - x(a[0])), height: 12, rx: 2, fill: "#3b4a63" }));
    if (b[0] === b[1]) g.append(svg("rect", { x: x(b[0]) - 2, y: 0, width: 4, height: 16, rx: 1, fill: "#a5b4fc" }));
    else g.append(svg("rect", { x: x(b[0]), y: 6, width: Math.max(2, x(b[1]) - x(b[0])), height: 4, rx: 1, fill: "#a5b4fc" }));
    const title = svg("title", {});
    title.textContent = `${t().acc} ${limit(f.requirement, f.comparator, f.unit)} · ${t().sup} ${stated(f)}`;
    g.append(title);
    return g;
  }

  const doc = () => data.documents[S.doc];
  const famName = (k) => (S.lang === "zh" ? window.FAMILY_ZH[k] : data.families[k].label);
  const itemName = (f) => (S.lang === "zh" ? window.CTQ_ZH[f.ctq_id] || f.name : f.name);
  const why = (f) => t().why[f.reason.split(":")[0]] || t().whyElse;
  const review = (d, f) => S.reviews[`${d.doc_id}|${f.ctq_id}`];
  const reviewer = () => $("#reviewer").value.trim();

  function queue() {
    $("#queue").replaceChildren(
      h("div", { class: "upload" }, t().upload),
      h("h2", {}, t().docs),
      ...data.documents.map((d, i) =>
        h("button", { class: "doc", type: "button", "aria-current": String(i === S.doc), onclick: () => { S.doc = i; S.filter = "ALL"; render(); $("#main").focus(); } },
          h("b", {}, d.file), h("small", {}, t().g[d.genre]),
          h("small", {}, S.material[d.doc_id] ? status(d.outcome, t().docOut[d.outcome]) : t().waiting))));
  }

  function heading(d, extra) {
    return h("div", { class: "head" },
      h("div", {}, h("h2", {}, d.file),
        h("p", {}, [t().g[d.genre], `${t().product} ${d.product}`, d.pages ? t().pages(d.pages) : null].filter(Boolean).join(S.lang === "zh" ? "，" : ", "))),
      extra);
  }

  function confirmView(d) {
    const guess = d.material_guess.proposed;
    const msg = h("span", { class: "warn", role: "status" });
    const form = h("form", { class: "confirm", onsubmit: (e) => {
      e.preventDefault();
      const chosen = new FormData(form).get("family");
      if (!reviewer()) { msg.textContent = t().needName; $("#reviewer").focus(); return; }
      if (chosen !== d.family) { msg.textContent = t().noData; return; }
      S.material[d.doc_id] = { family: chosen, by: reviewer() };
      render();
    } },
      h("h3", {}, t().confirmH), h("p", {}, t().confirmP),
      ...d.material_guess.ranked.map((r) =>
        h("label", { class: "cand" },
          h("input", { type: "radio", name: "family", value: r.family, checked: guess[0] === r.family, onchange: () => { msg.textContent = ""; } }),
          h("b", {}, famName(r.family), guess.includes(r.family) ? h("span", { class: "crit" }, t().proposed) : null),
          h("small", {}, r.ctqs.length ? t().matched(r.ctqs.length) : t().none))),
      h("div", { class: "actions" }, h("button", { class: "btn main" }, t().confirmB), msg));
    return [heading(d), form];
  }

  function resultView(d) {
    const order = ["FAIL", "NEEDS_REVIEW", "UNKNOWN", "PASS"];
    const count = (o) => d.findings.filter((f) => f.outcome === o).length;
    const rows = d.findings.filter((f) => S.filter === "ALL" || f.outcome === S.filter)
      .sort((a, b) => order.indexOf(a.outcome) - order.indexOf(b.outcome) || b.critical - a.critical);
    const current = rows.find((f) => f.ctq_id === S.item[d.doc_id]) || rows[0];
    const pick = (f) => { S.item[d.doc_id] = f.ctq_id; render(`[data-id="${f.ctq_id}"]`); if (matchMedia("(max-width:1100px)").matches) $(".panel").scrollIntoView(); };
    const tab = (o, label, n) =>
      h("button", { type: "button", "aria-pressed": String(S.filter === o), onclick: () => { S.filter = o; render(); } }, label, h("b", {}, String(n)));
    const m = S.material[d.doc_id];
    return [
      heading(d, h("div", { class: "verdict" }, status(d.outcome, t().docOut[d.outcome]))),
      h("div", { class: "filters" }, tab("ALL", t().all, d.findings.length),
        ...order.map((o) => tab(o, status(o, t().out[o]), count(o))),
        h("button", { class: "quiet", type: "button", title: `${t().by} ${m.by}`, onclick: () => { delete S.material[d.doc_id]; render(); } }, `${famName(m.family)}${S.lang === "zh" ? "：" : ": "}${t().change}`)),
      h("div", { class: "split" },
        h("div", {},
          h("table", {},
            h("thead", {}, h("tr", {}, ...[t().item, t().req, t().val, t().res].map((x) => h("th", { scope: "col" }, x)))),
            h("tbody", {}, ...rows.map((f) =>
              h("tr", { "aria-selected": String(f === current), onclick: () => pick(f) },
                h("td", {}, h("button", { class: "name", type: "button", "data-id": f.ctq_id }, itemName(f)), f.critical ? h("span", { class: "crit" }, t().crit) : null),
                h("td", { class: "num", "data-h": t().req }, limit(f.requirement, f.comparator, f.unit)),
                h("td", { class: "num", "data-h": t().val }, stated(f) || h("small", {}, t().noVal), range(f)),
                h("td", {}, status(f.outcome, t().out[f.outcome]), review(d, f) ? h("small", {}, t().saved(review(d, f).by, t().d[review(d, f).choice])) : null))))),
          rows.length ? null : h("p", { class: "done" }, t().noRows)),
        current ? panel(d, current) : null),
    ];
  }

  function source(d, f) {
    const c = f.extraction?.citation;
    if (!c) return [h("p", { class: "done" }, t().noSrc)];
    const p = c.pages?.[0], img = p && d.images[p];
    const out = [
      h("dl", {},
        h("dt", {}, t().where), h("dd", {}, [p ? t().page(p) : `${t().cell} ${c.cells?.[0]}`, ...c.section].join(" › ")),
        f.extraction.authority ? [h("dt", {}, t().kind), h("dd", {}, t().auth[f.extraction.authority] || f.extraction.authority)] : null,
        f.extraction.context ? [h("dt", {}, t().cond), h("dd", {}, f.extraction.context)] : null),
      h("blockquote", { "aria-label": t().quote }, c.quote),
    ];
    if (!img) return [...out, h("p", { class: "done" }, t().noImg)];
    const pct = (v, all) => `${(v / all) * 100}%`;
    const box = c.box && h("div", { class: "hit", style: {
      left: pct(c.box[0] - 4, img.width), top: pct(c.box[1] - 3, img.height),
      width: pct(c.box[2] - c.box[0] + 8, img.width), height: pct(c.box[3] - c.box[1] + 6, img.height) } });
    const crop = h("div", { class: "crop", tabindex: "0", role: "group", "aria-label": `${t().src} ${t().page(p)}` },
      h("div", { class: "page", style: { aspectRatio: `${img.width} / ${img.height}` } }, h("img", { src: `demo-data/${img.src}`, alt: `${d.file} ${t().page(p)}` }), box));
    if (box) requestAnimationFrame(() => { crop.scrollTop = Math.max(0, box.offsetTop - 110); });
    return [...out, crop];
  }

  function panel(d, f) {
    return h("section", { class: "panel", "aria-label": itemName(f) },
      h("h3", {}, itemName(f)),
      h("p", { class: "why" }, status(f.outcome, t().out[f.outcome]), h("br"), why(f)),
      h("dl", {}, h("dt", {}, t().req), h("dd", { class: "num" }, limit(f.requirement, f.comparator, f.unit)),
        h("dt", {}, t().val), h("dd", { class: "num" }, stated(f) || t().noVal)),
      range(f) ? [range(f), h("div", { class: "legend" }, h("span", {}, h("i", { class: "a" }), t().acc), h("span", {}, h("i", { class: "b" }), t().sup))] : null,
      ...source(d, f), reviewForm(d, f));
  }

  function reviewForm(d, f) {
    const key = `${d.doc_id}|${f.ctq_id}`, done = S.reviews[key];
    if (done) {
      return h("div", { class: "review" }, h("h4", {}, t().dec),
        h("p", {}, [t().saved(done.by, t().d[done.choice]), done.value, done.reason].filter(Boolean).join(S.lang === "zh" ? "，" : ", ")),
        h("p", { class: "done" }, t().after),
        h("div", { class: "actions" }, h("button", { class: "btn", type: "button", onclick: () => { delete S.reviews[key]; render(); } }, t().edit)));
    }
    const msg = h("span", { class: "warn", role: "status" });
    const value = h("input", { name: "value", placeholder: t().newVal, "aria-label": t().newVal, hidden: true, maxlength: 80 });
    const choices = f.extraction?.citation ? ["ok", "fix", "ask"] : ["fix", "ask"];
    const form = h("form", { class: "review", onsubmit: (e) => {
      e.preventDefault();
      const x = Object.fromEntries(new FormData(form));
      if (!reviewer()) { msg.textContent = t().needName; $("#reviewer").focus(); return; }
      S.reviews[key] = { choice: x.choice, value: x.choice === "fix" ? x.value.trim() : "", reason: x.reason.trim(), by: reviewer() };
      render();
    } },
      h("h4", {}, t().dec),
      h("div", { class: "choices" }, ...choices.map((c) =>
        h("label", {}, h("input", { type: "radio", name: "choice", value: c, required: true, onchange: () => { value.hidden = c !== "fix"; value.required = c === "fix"; } }), t().d[c]))),
      value,
      h("textarea", { name: "reason", required: true, placeholder: t().reason, "aria-label": t().reason, maxlength: 500 }),
      h("div", { class: "actions" }, h("button", { class: "btn main" }, t().save), msg));
    return form;
  }

  function render(focus) {
    document.documentElement.lang = S.lang === "zh" ? "zh-Hant" : "en";
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t()[el.dataset.t]; });
    document.title = t().title;
    $("#lang").textContent = t().lang;
    if (!data) { $("#main").textContent = "demo-data/data.js not found. See README.md to generate it."; return; }
    queue();
    const d = doc();
    $("#main").replaceChildren(...(S.material[d.doc_id] ? resultView(d) : confirmView(d)));
    if (focus) $(focus)?.focus({ preventScroll: true });
  }
  $("#lang").addEventListener("click", () => { S.lang = S.lang === "zh" ? "en" : "zh"; render(); });
  render();
})();
