"use strict";
/** Backend access. Without a server (file://) the page shows the exported demo data, read-only. */
window.SpecApi = (() => {
  const live = location.protocol !== "file:";
  class ApiFailure extends Error {
    constructor(code, message) { super(message); this.code = code; }
  }
  async function call(path, options) {
    let r;
    try { r = await fetch(`/spec${path}`, options); } catch { throw new ApiFailure("network", ""); }
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new ApiFailure(body.error?.code || "", body.error?.message || String(r.status));
    return body;
  }
  const post = (path, body) => call(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

  async function demo() {
    await new Promise((done, fail) => {
      const s = document.createElement("script");
      s.src = "demo-data/data.js"; s.onload = done; s.onerror = () => fail(new ApiFailure("network", ""));
      document.head.append(s);
    });
    const d = window.SPEC_REVIEW;
    const cases = d.documents.map((x) => ({
      ...x, case_id: x.doc_id, status: "IN_REVIEW", seq: 1, reviews: {}, sign_off: null, open_items: [],
      choice: { family: x.family, variant: x.variant, genre: x.genre, product: x.product },
      images: Object.fromEntries(Object.entries(x.images).map(([k, v]) => [k, { ...v, src: `demo-data/${v.src}` }])),
    }));
    return { config: { families: d.families }, cases };
  }
  return {
    live, demo, ApiFailure,
    config: () => call("/config"),
    list: () => call("/cases"),
    get: (id) => call(`/cases/${id}`),
    upload: (file, actor, origin) => call(`/cases?${new URLSearchParams({ filename: file.name, actor, data_origin: origin })}`,
      { method: "POST", headers: { "content-type": "application/octet-stream" }, body: file }),
    material: (c, body) => post(`/cases/${c.case_id}/material`, { expected_seq: c.seq, ...body }),
    review: (c, body) => post(`/cases/${c.case_id}/reviews`, { expected_seq: c.seq, ...body }),
    signOff: (c, actor) => post(`/cases/${c.case_id}/sign-off`, { expected_seq: c.seq, actor }),
  };
})();
