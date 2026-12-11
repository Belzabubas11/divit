/* Shared UI helpers — loaded before every module. */
(function () {
  // ------------------------------------------------------------ shared helpers
  const UI = {
    $: (s, r = document) => r.querySelector(s),
    $$: (s, r = document) => [...r.querySelectorAll(s)],
    h(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; },
    async api(path, opts = {}) {
      const r = await fetch(path, opts);
      const j = await r.json().catch(() => ({ error: `Server error ${r.status}` }));
      if (!r.ok || j.error) throw new Error(j.error || `Server error ${r.status}`);
      return j;
    },
    async download(path, opts, fallback) {
      const r = await fetch(path, opts); if (!r.ok) throw new Error("Download failed");
      const b = await r.blob(), cd = r.headers.get("Content-Disposition") || "", m = cd.match(/filename="([^"]+)"/);
      const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = m ? m[1] : fallback; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    },
    lib: (id, text) => `<a class="lib-link" data-lib="${id}">${text}</a>`,
    tile: (lab, val, sub = "", cls = "") => `<div class="tile ${cls}"><div class="lab">${lab}</div><div class="val">${val}</div><div class="sub">${sub}</div></div>`,
    explain: (title, text, steps) => `<div class="panel explain fade-in"><div><div class="kicker">What is this?</div><h3>${title}</h3><p>${text}</p></div>
      <div class="steps">${steps.map((s, i) => `<div class="step"><b>STEP ${i + 1}</b><span>${s}</span></div>`).join("")}</div></div>`,
    seg(el, options, value, onchange) {
      el.classList.add("seg");
      el.innerHTML = options.map(([v, l]) => `<button data-v="${v}" class="${v === value ? "on" : ""}">${l}</button>`).join("");
      el.onclick = e => { const b = e.target.closest("button"); if (!b) return; UI.$$("button", el).forEach(x => x.classList.toggle("on", x === b)); onchange(b.dataset.v); };
    },
    loading: (t = "Working") => `<div class="loading">${t}…</div>`,
    err: e => `<div class="err">⚠ ${e.message || e}</div>`,
    disclaimer: `<p class="note" style="margin-top:28px">Educational project, not investment advice. Synthetic data is labelled as such; never quote it as real results.</p>`,
    debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; },
  };
  window.UI = UI;
  window.Projects = window.Projects || {};
})();
