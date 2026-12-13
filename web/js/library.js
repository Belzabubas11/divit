/* The Library: 56 concepts from the original Finance KB (22 Mar 2026) + 23 added for these projects.
   Opens as a page (#/library) and as a side drawer from any [data-lib] link. */
(function () {
  let DATA = [], BY = {}, LOADING = null;
  const GROUPS = [
    ["equity", "Used in the Equity Research Terminal", "Valuation: discounting, DCF, cost of capital, multiples."],
    ["statements", "Used in the Statement Analysis Engine", "Reading the three statements, ratios, scores and warning rules."],
    ["fpa", "Used in the FP&A Forecasting Engine", "Planning, drivers, scenarios, variance and unit economics."],
    ["beyond", "Beyond the three projects", "The rest of the Finance KB: corporate decisions, bonds, portfolios, options."],
    ["etfs", "50 popular ETFs", "The biggest and best-known US-listed funds: what each one holds, its yearly fee and size."],
  ];
  const LABEL = { equity: "Equity", statements: "Statements", fpa: "FP&A", beyond: "Library", etfs: "ETF" };

  const Lib = {
    load() { return LOADING || (LOADING = this._load()); },
    async _load() {
      try { const r = await fetch("/data/library.json?v=83"); const j = await r.json(); DATA = j.entries; }
      catch (e) { console.error("library", e); }
      try { const r = await fetch("/data/etfs.json?v=83"); const j = await r.json(); DATA = DATA.concat(j.entries); }
      catch (e) { console.error("etfs", e); }
      DATA.forEach(e => (BY[e.id] = e));
    },
    get: id => BY[id],

    async open(id) {
      await this.load();
      const e = BY[id] || DATA.find(x => x.id.startsWith(id));
      if (!e) return;
      const d = UI.$("#drawer"), bg = UI.$("#drawerBg");
      const related = DATA.filter(x => x !== e && x.project === e.project && (e.project !== "etfs" || x.pillar === e.pillar)).slice(0, 6);
      d.innerHTML = `
        <button class="btn ghost x" id="dx">✕ Close</button>
        ${e.project === "etfs" ? `<div class="kicker" style="color:var(--vanilla)">ETF · rank ${e.rank} of 50 by fund size</div>` : ""}
        <h2>${e.title}</h2><div class="subt">${e.subtitle}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">
          <span class="pill ${e.project}">${e.project === "beyond" ? "Wider library" : e.project === "etfs" ? "ETF" : "Used in " + LABEL[e.project]}</span>
          ${e.pillar ? `<span class="pill new">${e.pillar.replace(/^Pillar [IVX]+ [—-] /, "")}</span>` : ""}
          ${e.layer && e.project !== "etfs" ? `<span class="pill new">${e.layer.replace(/^Layer \d+ [—-] /, "")}</span>` : ""}
        </div>
        <div class="kb">${e.html}</div>
        ${e.tags && e.tags.length ? `<div style="margin-top:18px;display:flex;gap:6px;flex-wrap:wrap">${e.tags.map(t => `<span class="chip">${t}</span>`).join("")}</div>` : ""}
        ${related.length ? `<h4 class="kicker" style="margin-top:30px;color:var(--dim)">Related</h4><div class="libgrid" style="margin-top:10px">${related.map(card).join("")}</div>` : ""}`;
      d.scrollTop = 0;
      // the KB calculators fill their result boxes when first called
      (e.html.match(/on(?:input|change|click)="(\w+)\(/g) || []).map(s => s.match(/"(\w+)\(/)[1])
        .filter((f, i, a) => a.indexOf(f) === i).forEach(f => { try { window[f] && window[f](); } catch (err) { /* needs user input first */ } });
      bg.classList.add("on"); d.classList.add("on");
      const close = () => { d.classList.remove("on"); bg.classList.remove("on"); };
      UI.$("#dx").onclick = close; bg.onclick = close;
      document.onkeydown = ev => { if (ev.key === "Escape") close(); };
    },

    async render(root) {
      if (!DATA.length) { root.innerHTML = UI.loading("Opening the library"); await this.load(); }
      const count = k => DATA.filter(e => e.project === k).length;
      root.innerHTML = `
        <div class="fade-in" style="margin-top:30px;display:flex;justify-content:flex-end">
          <input class="input" id="lq" placeholder="Search: WACC, beta, VOO, gold, bonds…" style="width:320px">
        </div>
        <div class="lib">
          <aside><div id="lmode" style="margin:4px 0 6px"></div><div id="lnav"></div></aside>
          <div id="lbody"></div>
        </div>${UI.disclaimer}`;
      const body = UI.$("#lbody", root);
      let MODE = "cards";                                 // Cards (the concepts) | ETFs
      const inMode = k => (k === "etfs") === (MODE === "etfs");
      const nav = () => UI.$("#lnav", root).innerHTML = GROUPS.filter(([k]) => inMode(k)).map(([k, t]) =>
        `<details class="fold" data-g="${k}"${MODE === "etfs" ? " open" : ""}><summary><h4>${t.replace("Used in the ", "")} · ${count(k)}</h4></summary>` +
        DATA.filter(e => e.project === k).map(e => `<a data-lib="${e.id}">${e.title}</a>`).join("") + `</details>`).join("");
      const OPEN = new Set();
      const fold = (k, q, head, inner) => `<details class="libgroup fold fade-in" data-g="${k}"${q || OPEN.has(k) || MODE === "etfs" ? " open" : ""}><summary>${head}</summary>${inner}</details>`;
      const draw = q => {
        q = (q || "").toLowerCase().trim();
        const hit = e => !q || (e.title + " " + e.subtitle + " " + (e.tags || []).join(" ") + " " + e.html.replace(/<[^>]+>/g, " ")).toLowerCase().includes(q);
        body.innerHTML = GROUPS.map(([k, t, sub]) => {
          if (!q && !inMode(k)) return "";                 // a search looks through both
          let items = DATA.filter(e => e.project === k && hit(e));
          if (!items.length) return "";
          if (k === "beyond" || k === "etfs") {        // group the wider library by KB pillar, ETFs by kind
            const pillars = [...new Set(items.map(e => e.pillar))];
            return fold(k, q, `<h3>${t}</h3><p>${sub}</p>`, pillars.map(p => `<div class="kicker" style="color:var(--dim);margin:16px 0 10px">${p}</div>
              <div class="libgrid">${items.filter(e => e.pillar === p).map(card).join("")}</div>`).join(""));
          }
          return fold(k, q, `<h3>${t}</h3><p>${sub}</p>`, `<div class="libgrid">${items.map(card).join("")}</div>`);
        }).join("") || `<p class="note">Nothing matches “${q}”.</p>`;
      };
      nav();
      draw();
      UI.seg(UI.$("#lmode", root), [["cards", "Cards"], ["etfs", "ETFs"]], MODE, v => { MODE = v; nav(); draw(UI.$("#lq", root).value); });
      body.addEventListener("toggle", e => {             // keep what the reader opened when the list redraws
        const g = e.target.dataset && e.target.dataset.g;
        if (g && !UI.$("#lq", root).value.trim()) e.target.open ? OPEN.add(g) : OPEN.delete(g);
      }, true);
      UI.$("#lq", root).addEventListener("input", UI.debounce(e => draw(e.target.value), 150));
    },
  };

  function card(e) {
    return `<div class="lcard" data-lib="${e.id}">
      <div style="display:flex;justify-content:space-between;align-items:center"><span class="m">${e.project === "etfs" ? "#" + e.rank : ""}</span>
      <span class="pill ${e.project}">${LABEL[e.project]}</span></div>
      <div class="t">${e.title}</div><div class="s">${e.subtitle}</div></div>`;
  }
  window.Lib = Lib;
})();
