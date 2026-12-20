/* Router, intro, landing carousel, page shell, shared UI helpers. */
(function () {
  const PROJECTS = [
    { key: "equity", num: "01", title: "Equity Research", rgb: "234,167,90",
      desc: "Type a ticker. Get a TradingView-style chart, a fair value (DCF, or book value and ROE for banks), its top 5 competitors and a one-page analyst note." },
    { key: "statements", num: "02", title: "Statement Analysis", rgb: "224,127,80",
      desc: "Type a ticker. It reads the SEC filings and prices: 120+ metrics (growth, margins, returns, debt, earnings quality, valuation, risk scores) for six years and the last 12 months, plus plain-English red flags." },
    { key: "fpa", num: "03", title: "FP&A Forecasting", rgb: "185,199,125",
      desc: "Plan next year's profit from a few business levers, test bad and good years, and catch where the budget misses." },
  ];
  const META = {
    equity: { kicker: "", title: "Equity <em>Research</em>",
      lead: "What is this company worth, and is the share price cheap or expensive? One ticker in, a full valuation out." },
    statements: { kicker: "", title: "Statement <em>Analysis</em>",
      lead: "Is this business healthy? It reads the income statement, balance sheet and cash flow and tells you what looks wrong." },
    fpa: { kicker: "", title: "FP&A <em>Forecasting</em>",
      lead: "Next year's profit plan, built from a few levers a manager controls, stress-tested, then checked against what really happened." },
    library: { kicker: "", title: "<em>Library</em>", lead: "" },
  };

  const UI = window.UI;

  // ------------------------------------------------------------ ambient glow layers (cross-fade between project colours)
  const amb = UI.$("#ambient");
  const glows = {};
  ["equity", "statements", "fpa", "library"].forEach(k => {
    const d = document.createElement("div"); d.className = "aglow"; d.dataset.k = k; amb.appendChild(d); glows[k] = d;
  });
  function setTheme(k) {
    document.documentElement.dataset.project = k;
    Object.entries(glows).forEach(([n, d]) => d.classList.toggle("on", n === k));
  }

  // ------------------------------------------------------------ landing carousel
  const landing = UI.$("#landing"), stage = UI.$("#stage"), dots = UI.$("#dots");
  let active = +(new URLSearchParams(location.search).get("card") ?? sessionStorage.getItem("activeCard") ?? 1), bgs = [], busy = false;
  const cards = PROJECTS.map((p, i) => {
    const c = UI.h(`<div class="pcard" style="--c:${p.rgb}" data-i="${i}" tabindex="-1">
      <canvas></canvas>
      <div class="pc-body"><div class="pc-title">${p.title}</div>
      <div class="pc-desc">${p.desc}</div><span class="pc-open">Open project →</span></div></div>`);
    stage.appendChild(c);
    bgs.push(FinBG.make(UI.$("canvas", c), p.key));
    c.addEventListener("click", () => (i === active ? open(p.key, c) : select(i)));
    const d = document.createElement("button"); d.title = p.title; d.onclick = () => select(i); dots.appendChild(d);
    return c;
  });
  const posOf = i => ((i - active + 4) % 3) - 1;
  function layout(first) {
    cards.forEach((c, i) => {
      const np = posOf(i), op = c.dataset.pos == null ? null : +c.dataset.pos;
      if (!first && op != null && Math.abs(np - op) === 2) {           // wrapping card: exit on its side, re-enter on the other
        c.dataset.pos = String(op * 2);
        setTimeout(() => {
          c.style.transition = "none"; c.dataset.pos = String(np * 2); void c.offsetWidth; c.style.transition = ""; c.dataset.pos = String(np);
        }, 380);
      } else c.dataset.pos = String(np);
    });
    UI.$$("button", dots).forEach((d, i) => d.classList.toggle("on", i === active));
    setTheme(PROJECTS[active].key);
    sessionStorage.setItem("activeCard", active);
  }
  function select(i) { if (busy) return; active = (i + 3) % 3; layout(); }
  UI.$("#libbtn").onclick = () => (location.hash = "#/library");

  document.addEventListener("keydown", e => {
    if (landing.classList.contains("hidden") || UI.$("#drawer").classList.contains("on")) return;
    if (e.key === "ArrowRight") select(active + 1);
    else if (e.key === "ArrowLeft") select(active - 1);
    else if (e.key === "Enter") open(PROJECTS[active].key, cards[active]);
  });
  let tx = null;
  stage.addEventListener("touchstart", e => (tx = e.touches[0].clientX), { passive: true });
  stage.addEventListener("touchend", e => { if (tx == null) return; const dx = e.changedTouches[0].clientX - tx; if (Math.abs(dx) > 40) select(active + (dx < 0 ? 1 : -1)); tx = null; });
  let wheelLock = 0;
  stage.addEventListener("wheel", e => { const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : 0; if (Math.abs(d) < 20 || Date.now() < wheelLock) return; wheelLock = Date.now() + 600; select(active + (d > 0 ? 1 : -1)); }, { passive: true });

  function intro(fast) {
    landing.getAnimations().forEach(an => an.cancel());   // clear the fade-out left by open()
    landing.classList.remove("hidden", "intro-1", "intro-2", "intro-3");
    landing.style.opacity = 1;
    cards.forEach(c => delete c.dataset.pos);
    bgs.forEach(b => b.start());
    setTheme(PROJECTS[active].key);
    const t = fast ? [30, 60, 120] : [150, 1500, 2100];
    setTimeout(() => landing.classList.add("intro-1"), t[0]);
    setTimeout(() => landing.classList.add("intro-2"), t[1]);
    setTimeout(() => {
      landing.classList.add("intro-3");
      // cards arrive one by one: centre first, then the sides
      const order = [active, (active + 2) % 3, (active + 1) % 3];
      order.forEach((i, k) => setTimeout(() => { cards[i].dataset.pos = String(posOf(i)); }, k * (fast ? 60 : 160)));
      UI.$$("button", dots).forEach((d, i) => d.classList.toggle("on", i === active));
    }, t[2]);
  }

  // card → full page zoom
  function open(key, card) {
    if (busy) return; busy = true;
    const r = card.getBoundingClientRect();
    const z = UI.h(`<div class="zoomer"><canvas></canvas></div>`); document.body.appendChild(z);
    Object.assign(z.style, { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px" });
    const zb = FinBG.make(UI.$("canvas", z), key); zb.start();
    landing.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 420, fill: "forwards" });
    const anim = z.animate([
      { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px", borderRadius: "26px" },
      { left: "0px", top: "0px", width: innerWidth + "px", height: innerHeight + "px", borderRadius: "0px" },
    ], { duration: 720, easing: "cubic-bezier(.7,0,.2,1)", fill: "forwards" });
    anim.onfinish = () => {
      location.hash = "#/" + key;
      setTimeout(() => {
        z.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 500, fill: "forwards" }).onfinish = () => { zb.destroy(); z.remove(); busy = false; };
      }, 120);
    };
  }

  // ------------------------------------------------------------ project view
  const view = UI.$("#view"); let heroBg = null;
  function showView(key) {
    landing.classList.add("hidden"); landing.style.opacity = 0; bgs.forEach(b => b.stop());
    setTheme(key);
    if (heroBg) heroBg.destroy();
    const m = META[key];
    const nav = `<a href="#/library" class="${key === "library" ? "on" : ""}">Library</a>`;
    view.innerHTML = `
      <div class="topbar">
        <button class="home" id="back" aria-label="Back to the projects">
          <span class="home-ic"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5"/><path d="M11 6l-6 6 6 6"/></svg></span>
          <span class="home-lbl">Projects</span>
        </button>
        <button class="tb-title" id="brandHome" aria-label="Divit, back to projects"><span class="logo"><i></i></span></button><nav>${nav}</nav></div>
      <header class="hero"><div class="hero-in">${m.kicker ? `<div class="kicker">${m.kicker}</div>` : ""}<h1>${m.title}</h1>${m.lead ? `<p class="lead">${m.lead}</p>` : ""}</div></header>
      <main class="wrap" id="main"></main>`;
    heroBg = null; // the full-page 3D world (world.js) is the hero background now
    UI.$("#brandHome").onclick = () => UI.$("#back").click();
    UI.$("#back").onclick = () => {
      const k = PROJECTS.findIndex(p => p.key === key); if (k >= 0) active = k;
      view.classList.remove("on"); setTimeout(() => (location.hash = "#/"), 250);
    };
    window.scrollTo(0, 0);
    requestAnimationFrame(() => view.classList.add("on"));
    const mod = key === "library" ? window.Lib : window.Projects[key];
    mod.render(UI.$("#main", view));
  }

  function route() {
    const key = (location.hash.match(/^#\/(\w+)/) || [])[1];
    if (key && (META[key])) { view.style.display = ""; showView(key); }
    else {
      view.classList.remove("on"); view.style.display = "none"; view.innerHTML = "";
      if (heroBg) { heroBg.destroy(); heroBg = null; }
      intro(sessionStorage.getItem("seenIntro") === "1");
      sessionStorage.setItem("seenIntro", "1");
    }
  }
  window.addEventListener("hashchange", route);

  // library links anywhere on the page open the drawer
  document.addEventListener("click", e => { const a = e.target.closest("[data-lib]"); if (a) { e.preventDefault(); window.Lib.open(a.dataset.lib); } });

  route();
  setTimeout(() => window.Lib.load(), 800);   // the library data comes in after the page is up
})();
