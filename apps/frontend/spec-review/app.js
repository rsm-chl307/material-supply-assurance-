"use strict";
(() => {
  const $ = (s) => document.querySelector(s);
  const Api = window.SpecApi;
  // The server owns every document state; the page only keeps what is on screen.
  const S = { lang: "zh", config: null, list: [], current: null, filter: "ALL", item: {}, rematerial: false, busy: false };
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
  function stated(d, f) {
    const r = d.reviews[f.ctq_id], e = f.extraction;
    if (r?.action === "CORRECT") return r.value;
    if (r?.action === "JUDGE") return r.meets ? t().yes : t().no;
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
  function range(d, f) {
    const e = f.extraction;
    if (["CORRECT", "JUDGE"].includes(d.reviews[f.ctq_id]?.action)) return null; // shown as text
    if (f.kind !== "NUMERIC" || e?.status !== "STATED" || !e.value) return null;
    const a = span(f.requirement, f.comparator), b = span(e.value, e.value.comparator);
    if (!a || !b) return null;
    const ends = [...a, ...b].filter(Number.isFinite);
    let lo = Math.min(...ends), hi = Math.max(...ends);
    if (lo > 0 && hi / lo > 50) return null; // a linear scale would hide the comparison
    const pad = (hi - lo || Math.abs(hi) * 0.1 || 1) * 0.35;
    lo -= pad; hi += pad;
    const x = (v) => (v === -Infinity ? 0 : v === Infinity ? 200 : ((v - lo) / (hi - lo)) * 200);
    const g = svg("svg", { class: "range", viewBox: "0 0 200 16", preserveAspectRatio: "none", role: "img", "aria-label": `${t().acc}: ${limit(f.requirement, f.comparator, f.unit)}; ${t().sup}: ${stated(d, f)}` },
      svg("rect", { x: 0, y: 7.5, width: 200, height: 1, fill: "#2b333f" }),
      svg("rect", { x: x(a[0]), y: 2, width: Math.max(2, x(a[1]) - x(a[0])), height: 12, rx: 2, fill: "#3b4a63" }));
    if (b[0] === b[1]) g.append(svg("rect", { x: x(b[0]) - 2, y: 0, width: 4, height: 16, rx: 1, fill: "#a5b4fc" }));
    else g.append(svg("rect", { x: x(b[0]), y: 6, width: Math.max(2, x(b[1]) - x(b[0])), height: 4, rx: 1, fill: "#a5b4fc" }));
    const title = svg("title", {});
    title.textContent = `${t().acc} ${limit(f.requirement, f.comparator, f.unit)} · ${t().sup} ${stated(d, f)}`;
    g.append(title);
    return g;
  }

  const famName = (k) => (S.lang === "zh" ? window.FAMILY_ZH[k] || k : S.config.families[k]?.label || k);
  const itemName = (f) => (S.lang === "zh" ? window.CTQ_ZH[f.ctq_id] || f.name : f.name);
  const why = (d, f) => (d.reviews[f.ctq_id]?.action === "JUDGE" ? t().acted.JUDGE : t().why[f.reason.split(":")[0]] || t().whyElse);
  const reviewer = () => $("#reviewer").value.trim();
  const failure = (e) => t().err[e.code] || `${t().errElse}: ${e.message}`;
  const options = (pairs, value) => pairs.map(([k, label]) => h("option", { value: k, selected: k === value }, label));

  /** Run one command; ``msg`` receives the problem. The server's answer replaces the document. */
  async function send(msg, command, after) {
    if (!reviewer()) { msg.textContent = t().needName; $("#reviewer").focus(); return; }
    if (S.busy) return;
    S.busy = true;
    msg.textContent = "";
    try {
      S.current = await command(reviewer());
      after?.();
      S.list = await Api.list();
      S.busy = false;
      render();
    } catch (e) {
      S.busy = false;
      if (!(e instanceof Api.ApiFailure)) throw e;
      if (e.code === "state_changed") { await open(S.current.case_id); alert(failure(e)); return; }
      msg.textContent = failure(e);
      msg.dispatchEvent(new CustomEvent("problem", { detail: e.code }));
      msg.scrollIntoView({ block: "nearest" });
    }
  }
  async function open(id) {
    try {
      S.current = Api.live ? await Api.get(id) : S.list.find((c) => c.case_id === id);
      S.filter = "ALL"; S.rematerial = false;
      render();
      $("#main").focus({ preventScroll: true });
    } catch (e) {
      S.current = null;
      render();
      $("#main").replaceChildren(h("p", { class: "warn", role: "alert" }, failure(e)));
    }
  }

  function uploadForm() {
    const msg = h("p", { class: "warn", role: "status" }), u = t().up;
    const button = h("button", { class: "btn main" }, u.go);
    const form = h("form", { class: "upload", onsubmit: async (e) => {
      e.preventDefault();
      const x = new FormData(form);
      button.disabled = true; button.textContent = u.busy;
      await send(msg, (actor) => Api.upload(x.get("file"), actor, x.get("origin")), () => { S.filter = "ALL"; S.rematerial = false; });
      button.disabled = false; button.textContent = u.go;
    } },
      h("label", { class: "field" }, u.file, h("input", { type: "file", name: "file", required: true, accept: ".pdf,.docx,.xlsx,.csv" })),
      h("label", { class: "field" }, u.origin, h("select", { name: "origin" }, ...options([["SYNTHETIC", u.SYNTHETIC], ["PUBLIC_PROXY", u.PUBLIC_PROXY]], "SYNTHETIC"))),
      h("p", {}, u.note), button, msg);
    return form;
  }

  function queue() {
    $("#queue").replaceChildren(
      ...(Api.live ? [uploadForm()] : [h("div", { class: "upload" }, t().upload)]),
      h("h2", {}, t().docs),
      ...S.list.map((d) =>
        h("button", { class: "doc", type: "button", "aria-current": String(d.case_id === S.current?.case_id), onclick: () => open(d.case_id) },
          h("b", {}, d.file), d.choice ? h("small", {}, t().g[d.choice.genre]) : null,
          h("small", {}, d.sign_off ? status(d.sign_off.outcome, `${t().stt.SIGNED_OFF} · ${t().docOut[d.sign_off.outcome]}`)
            : Api.live ? t().stt[d.status] : status(d.outcome, t().docOut[d.outcome])))));
  }

  function heading(d, extra) {
    const c = d.choice;
    return h("div", { class: "head" },
      h("div", {}, h("h2", {}, d.file),
        h("p", {}, [c && t().g[c.genre], c && `${t().product} ${c.product}`, c?.lot && `Lot ${c.lot}`, d.pages ? t().pages(d.pages) : null].filter(Boolean).join(S.lang === "zh" ? "，" : ", "))),
      extra);
  }

  function tick(name, text) {
    return h("label", { class: "tick", hidden: true }, h("input", { type: "checkbox", name }), h("span", {}, text));
  }

  function confirmView(d) {
    const guess = d.material_guess.proposed, c = d.choice, f = t().f;
    const missing = tick("missing", t().missingOk);
    const msg = h("span", { class: "warn", role: "status", onproblem: (e) => { missing.hidden = e.detail !== "product_not_found"; } });
    const variant = h("select", { name: "variant", required: true });
    const variants = (family) => {
      const all = Object.entries(S.config.families[family]?.variants || {});
      variant.replaceChildren(...(all.length === 1 ? [] : [h("option", { value: "" }, f.pick)]), ...options(all, c?.family === family ? c.variant : null));
    };
    const start = c?.family || guess[0];
    if (start) variants(start);
    const form = h("form", { class: "confirm", onsubmit: (e) => {
      e.preventDefault();
      const x = new FormData(form);
      send(msg, (actor) => Api.material(d, {
        actor, family: x.get("family"), variant: x.get("variant"), genre: x.get("genre"), product: x.get("product"),
        lot: x.get("lot") || null, product_missing_ok: !missing.hidden && x.has("missing"),
      }), () => { S.rematerial = false; S.filter = "ALL"; });
    } },
      d.text_layer ? null : h("p", { class: "warn" }, t().noText),
      h("h3", {}, t().confirmH), h("p", {}, t().confirmP),
      ...d.material_guess.ranked.map((r) =>
        h("label", { class: "cand" },
          h("input", { type: "radio", name: "family", required: true, value: r.family, checked: start === r.family, onchange: () => variants(r.family) }),
          h("b", {}, famName(r.family), guess.includes(r.family) ? h("span", { class: "crit" }, t().proposed) : null),
          h("small", {}, r.ctqs.length ? t().matched(r.ctqs.length) : t().none))),
      h("div", { class: "fields" },
        h("label", { class: "field" }, f.genre, h("select", { name: "genre", required: true }, h("option", { value: "" }, f.pick), ...options(Object.entries(t().g), c?.genre))),
        h("label", { class: "field" }, f.variant, variant),
        h("label", { class: "field" }, f.product, h("input", { name: "product", required: true, maxlength: 80, value: c?.product || "" })),
        h("label", { class: "field" }, f.lot, h("input", { name: "lot", maxlength: 80, value: c?.lot || "" }))),
      missing,
      h("div", { class: "actions" }, h("button", { class: "btn main" }, t().confirmB), msg));
    return [heading(d), form];
  }

  function signBar(d) {
    if (!Api.live) return null;
    if (d.sign_off) return h("div", { class: "sign" }, h("p", {}, t().signed(d.sign_off.actor, new Date(d.sign_off.at).toLocaleString(S.lang === "zh" ? "zh-TW" : "en"))));
    const n = d.open_items.length, msg = h("span", { class: "warn", role: "status" });
    return h("div", { class: "sign" }, h("p", {}, n ? t().left(n) : t().signReady), msg,
      h("button", { class: "btn", type: "button", disabled: n > 0, onclick: () => send(msg, (actor) => Api.signOff(d, actor)) }, t().sign));
  }

  function resultView(d) {
    const order = ["FAIL", "NEEDS_REVIEW", "UNKNOWN", "PASS"];
    const count = (o) => d.findings.filter((f) => f.outcome === o).length;
    const rows = d.findings.filter((f) => S.filter === "ALL" || f.outcome === S.filter)
      .sort((a, b) => order.indexOf(a.outcome) - order.indexOf(b.outcome) || b.critical - a.critical);
    const current = rows.find((f) => f.ctq_id === S.item[d.case_id]) || rows[0];
    const pick = (f) => { S.item[d.case_id] = f.ctq_id; render(`[data-id="${f.ctq_id}"]`); if (matchMedia("(max-width:1100px)").matches) $(".panel").scrollIntoView(); };
    const tab = (o, label, n) =>
      h("button", { type: "button", "aria-pressed": String(S.filter === o), onclick: () => { S.filter = o; render(); } }, label, h("b", {}, String(n)));
    const again = () => { if (!Object.keys(d.reviews).length || confirm(t().rematerial)) { S.rematerial = true; render(); } };
    return [
      heading(d, h("div", { class: "verdict" }, status(d.outcome, t().docOut[d.outcome]))),
      signBar(d),
      h("div", { class: "filters" }, tab("ALL", t().all, d.findings.length),
        ...order.map((o) => tab(o, status(o, t().out[o]), count(o))),
        Api.live && !d.sign_off ? h("button", { class: "quiet", type: "button", title: `${t().by} ${d.confirmed_by}`, onclick: again }, `${famName(d.choice.family)}${S.lang === "zh" ? "：" : ": "}${t().change}`) : null),
      h("div", { class: "split" },
        h("div", {},
          h("table", {},
            h("thead", {}, h("tr", {}, ...[t().item, t().req, t().val, t().res].map((x) => h("th", { scope: "col" }, x)))),
            h("tbody", {}, ...rows.map((f) => {
              const r = d.reviews[f.ctq_id];
              return h("tr", { "aria-selected": String(f === current), onclick: () => pick(f) },
                h("td", {}, h("button", { class: "name", type: "button", "data-id": f.ctq_id }, itemName(f)), f.critical ? h("span", { class: "crit" }, t().crit) : null),
                h("td", { class: "num", "data-h": t().req }, limit(f.requirement, f.comparator, f.unit)),
                h("td", { class: "num", "data-h": t().val }, stated(d, f) || h("small", {}, t().noVal), range(d, f)),
                h("td", {}, status(f.outcome, t().out[f.outcome]), r ? h("small", {}, t().saved(r.actor, t().acted[r.action])) : null));
            }))),
          rows.length ? null : h("p", { class: "done" }, t().noRows)),
        current ? panel(d, current) : null),
    ];
  }

  function source(d, f) {
    const r = d.reviews[f.ctq_id];
    if (r && (r.page || r.cell)) {
      const at = r.page ? t().page(r.page) : `${t().cell} ${r.cell}`;
      return [h("dl", {}, h("dt", {}, t().where), h("dd", {}, at), h("dt", {}, t().kind), h("dd", {}, t().byHand))];
    }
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
      h("div", { class: "page", style: { aspectRatio: `${img.width} / ${img.height}` } }, h("img", { src: img.src, alt: `${d.file} ${t().page(p)}` }), box));
    if (box) requestAnimationFrame(() => { crop.scrollTop = Math.max(0, box.offsetTop - 110); });
    return [...out, crop];
  }

  function panel(d, f) {
    return h("section", { class: "panel", "aria-label": itemName(f) },
      h("h3", {}, itemName(f)),
      h("p", { class: "why" }, status(f.outcome, t().out[f.outcome]), h("br"), why(d, f)),
      h("dl", {}, h("dt", {}, t().req), h("dd", { class: "num" }, limit(f.requirement, f.comparator, f.unit)),
        h("dt", {}, t().val), h("dd", { class: "num" }, stated(d, f) || t().noVal)),
      range(d, f) ? [range(d, f), h("div", { class: "legend" }, h("span", {}, h("i", { class: "a" }), t().acc), h("span", {}, h("i", { class: "b" }), t().sup))] : null,
      ...source(d, f), reviewForm(d, f));
  }

  function reviewForm(d, f) {
    const done = d.reviews[f.ctq_id];
    const past = done ? h("p", {}, [t().saved(done.actor, t().acted[done.action]), done.value, done.reason].filter(Boolean).join(S.lang === "zh" ? "，" : ", ")) : null;
    if (!Api.live) return null;
    if (d.sign_off) return done ? h("div", { class: "review" }, h("h4", {}, t().dec), past) : null;
    const cit = f.extraction?.citation, pdf = d.file.toLowerCase().endsWith(".pdf");
    const unusual = tick("unusual", t().unusual);
    const msg = h("span", { class: "warn", role: "status", onproblem: (e) => { unusual.hidden = e.detail !== "implausible_value"; } });
    const value = h("label", { class: "field" }, t().newVal, h("input", { name: "value", maxlength: 80 }));
    const judge = h("fieldset", { class: "choices", style: { border: "0", padding: "0", margin: "10px 0" } }, h("legend", { class: "field" }, t().judge),
      ...[["yes", t().yes], ["no", t().no]].map(([k, label]) => h("label", {}, h("input", { type: "radio", name: "meets", value: k }), label)));
    const place = h("label", { class: "field" }, pdf ? t().loc : t().locCell,
      h("input", pdf ? { name: "page", type: "number", min: 1, max: d.pages, value: cit?.pages?.[0] || "" } : { name: "cell", maxlength: 60, value: cit?.cells?.[0] || "" }));
    const show = (action) => {
      value.hidden = action !== "CORRECT"; judge.hidden = action !== "JUDGE";
      place.hidden = value.hidden && judge.hidden; unusual.hidden = true;
      value.querySelector("input").required = !value.hidden;
      place.querySelector("input").required = !place.hidden;
      for (const x of judge.querySelectorAll("input")) x.required = !judge.hidden;
    };
    show("");
    const form = h("form", { class: "review", onsubmit: (e) => {
      e.preventDefault();
      const x = new FormData(form), action = x.get("action"), changes = action === "CORRECT" || action === "JUDGE";
      send(msg, (actor) => Api.review(d, {
        actor, ctq_id: f.ctq_id, action, reason: x.get("reason"),
        value: action === "CORRECT" ? x.get("value") : null, meets: action === "JUDGE" ? x.get("meets") === "yes" : null,
        page: changes && pdf ? Number(x.get("page")) : null, cell: changes && !pdf ? x.get("cell") : null,
        implausible_ok: !unusual.hidden && x.has("unusual"),
      }), () => { S.item[d.case_id] = f.ctq_id; S.filter = "ALL"; });
    } },
      h("h4", {}, t().dec), past,
      h("div", { class: "choices" }, ...f.actions.map((a) =>
        h("label", {}, h("input", { type: "radio", name: "action", value: a, required: true, onchange: () => show(a) }), t().act[a]))),
      h("div", { style: { marginTop: "10px" } }, value, judge, place),
      h("textarea", { name: "reason", required: true, placeholder: t().reason, "aria-label": t().reason, maxlength: 500 }),
      unusual,
      h("div", { class: "actions" }, h("button", { class: "btn main" }, t().save), msg));
    return form;
  }

  function render(focus) {
    document.documentElement.lang = S.lang === "zh" ? "zh-Hant" : "en";
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t()[el.dataset.t]; });
    $("#notice").textContent = Api.live ? t().noticeLive : t().notice;
    document.title = t().title;
    $("#lang").textContent = t().lang;
    if (!S.config) return;
    queue();
    const d = S.current;
    $("#main").replaceChildren(...(!d ? [h("p", { class: "done" }, t().empty)]
      : !d.choice || S.rematerial ? confirmView(d) : resultView(d)).filter(Boolean));
    if (focus) $(focus)?.focus({ preventScroll: true });
  }

  $("#lang").addEventListener("click", () => { S.lang = S.lang === "zh" ? "en" : "zh"; render(); });
  (async () => {
    render();
    try {
      if (Api.live) { S.config = await Api.config(); S.list = await Api.list(); }
      else { const d = await Api.demo(); S.config = d.config; S.list = d.cases; }
      render();
      const first = S.list.find((c) => c.status !== "DAMAGED");
      if (first) await open(first.case_id);
    } catch (e) {
      $("#main").replaceChildren(h("p", { class: "warn", role: "alert" }, failure(e)));
    }
  })();
})();
