"use strict";
/* Sorel Capital — console. Toutes les données viennent de data/dashboard.json, produit par le moteur. */

const SVGNS = "http://www.w3.org/2000/svg";
const ICONS = {
  home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v10h14V10"/>',
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',
  wallet: '<rect x="3" y="6" width="18" height="13" rx="3"/><path d="M16 12.5h2M3 9h15a3 3 0 0 0-3-3"/>',
  swap: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M8 7h7"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  pulse: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  prev: '<path d="M18 6 9 12l9 6zM6 6v12"/>',
  next: '<path d="m6 6 9 6-9 6zM18 6v12"/>',
  open: '<path d="M7 17 17 7M8 7h9v9"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  euro: '<path d="M17.5 6.5a7 7 0 1 0 0 11"/><path d="M4 10h9M4 14h9"/>',
};
const NAV = [
  ["vue", "home", "Vue d'ensemble"], ["classement", "trophy", "Classement Saison 1"], ["offensive", "bolt", "Division offensive"],
  ["italie", "euro", "Version Italie"], ["positions", "wallet", "Positions"], ["ordres", "swap", "Ordres"], ["journal", "book", "Journal"],
  ["marche", "globe", "Marché"], ["sante", "pulse", "Santé du système"],
];
const TABS = [["vue", "home", "Vue"], ["classement", "trophy", "Saison 1"], ["offensive", "bolt", "Offensive"], ["italie", "euro", "Italie"], ["journal", "book", "Journal"]];
const MONO = { tendance: "TE", momentum: "MO", bitcoin: "₿", ia: "IA", sp500: "SP", turbo: "×2", rotation: "RO", btc_off: "₿+", ia_off: "IA+" };
const KIND = { decision: "décision", execution: "exécution", dividende: "dividende", alerte: "alerte", info: "info" };

let DATA = null;
let charts = [];
let leaderIndex = 0;
const ui = { tradeFilter: "all", journalFilter: "all", query: "" };

/* ---------------------------------------------------------------- outils */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  append(el, kids);
  return el;
}
function s(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, v);
  append(el, kids);
  return el;
}
function append(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}
function icon(name) {
  const el = s("svg", { viewBox: "0 0 24 24", width: "20", height: "20", fill: "none", stroke: "currentColor", "stroke-width": "2",
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "ico" });
  el.innerHTML = ICONS[name] || "";   // chaînes constantes ci-dessus, jamais des données
  return el;
}
const nf = (d) => new Intl.NumberFormat("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
function money(x, d = 0) { return x === null || x === undefined ? "—" : `${nf(d).format(x)} $`; }
function eur(x, d = 0) { return x === null || x === undefined ? "—" : `${nf(d).format(x)} €`; }
function seur(x, d = 2) { return x === null || x === undefined ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${nf(d).format(Math.abs(x))} €`; }
function smoney(x, d = 2) { return x === null || x === undefined ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${nf(d).format(Math.abs(x))} $`; }
function pct(x, d = 2) { return x === null || x === undefined ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${nf(d).format(Math.abs(x))} %`; }
function plain(x, d = 1) { return x === null || x === undefined ? "—" : `${nf(d).format(x)} %`; }
function tone(x) { return x === null || x === undefined || Math.abs(x) < 1e-9 ? "flat" : x > 0 ? "up" : "down"; }
function arrow(x) { return x > 0 ? "▲" : x < 0 ? "▼" : "•"; }
function chipPct(x) { return h("span", { class: `chip ${tone(x)}` }, arrow(x), " ", pct(x)); }
const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
function dShort(iso) { if (!iso) return "—"; const [y, m, d] = iso.slice(0, 10).split("-"); return `${+d} ${MOIS[+m - 1]}`; }
function dFr(iso) { if (!iso) return "—"; const [y, m, d] = iso.slice(0, 10).split("-"); return `${d}/${m}`; }
function timeFr(iso) { const t = new Date(iso); return isNaN(t) ? "—" : t.toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); }
function strat(id) { return DATA.strategies.find((x) => x.id === id); }
function divs() { return DATA.divisions || []; }
function division(id) { return divs().find((d) => d.id === id); }
function divComps(id) { return DATA.strategies.filter((x) => !x.benchmark && (x.division || "saison1") === id).sort((a, b) => a.rank - b.rank); }
function benchFor(divId) {
  // référence S&P 500 ramenée au départ de la division (Saison 1 : la ligne telle quelle)
  const b = DATA.strategies.find((x) => x.benchmark);
  const d = division(divId);
  if (!d || divId === "saison1" || !d.benchmark || !d.benchmark.base) return { ...b, data: b.series, cap: b.capital };
  return { ...b, pnl_pct: d.benchmark.pnl_pct, data: d.benchmark.series, cap: d.benchmark.base, name: "S&P 500 (même période)" };
}
function itOf(id) { const it = DATA.italia; return it && it.strategies ? it.strategies.find((x) => x.id === id) : null; }
function ordinal(n) { return `${n}${n === 1 ? "er" : "e"}`; }
function color(id) { const x = strat(id); return x ? x.color : "#9c9c9c"; }
function mono(id, size) {
  return h("div", { class: "mono", style: { background: `linear-gradient(140deg, ${color(id)}, ${shade(color(id))})`, width: size, height: size } }, MONO[id] || "?");
}
function shade(hex) {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.max(0, Math.round(v * 0.55));
  return `rgb(${f(n >> 16)}, ${f((n >> 8) & 255)}, ${f(n & 255)})`;
}
function matches(...fields) {
  const q = ui.query.trim().toLowerCase();
  return !q || fields.some((f) => String(f ?? "").toLowerCase().includes(q));
}

/* ---------------------------------------------------------------- dessins SVG */
function gauge(p, size = 240) {
  const w = size, cx = w / 2, cy = w * 0.55, r = w * 0.4;
  const pt = (t) => [cx + r * Math.cos(Math.PI - t * Math.PI), cy - r * Math.sin(Math.PI - t * Math.PI)];
  const q = Math.max(0.001, Math.min(0.9999, p));
  const [x0, y0] = pt(0), [x1, y1] = pt(1), [xp, yp] = pt(q);
  const id = "g" + Math.random().toString(36).slice(2, 7);
  return s("svg", { viewBox: `0 0 ${w} ${w * 0.62}`, width: "100%", style: `max-width:${w + 40}px`, role: "img", "aria-label": `Saison avancée à ${Math.round(p * 100)} %` },
    s("defs", {}, s("linearGradient", { id, x1: "0", y1: "0", x2: "1", y2: "0" },
      s("stop", { offset: "0", "stop-color": "#3d7bff" }), s("stop", { offset: ".55", "stop-color": "#3dd6c6" }), s("stop", { offset: "1", "stop-color": "#ffd166" }))),
    s("path", { d: `M${x0} ${y0} A${r} ${r} 0 0 1 ${x1} ${y1}`, fill: "none", stroke: "rgba(255,255,255,.1)", "stroke-width": 12, "stroke-linecap": "round" }),
    s("path", { d: `M${x0} ${y0} A${r} ${r} 0 0 1 ${xp} ${yp}`, fill: "none", stroke: `url(#${id})`, "stroke-width": 12, "stroke-linecap": "round" }),
    s("circle", { cx: xp, cy: yp, r: 10, fill: "#fff" }), s("circle", { cx: xp, cy: yp, r: 5, fill: "#3d7bff" }));
}
function ring(p, col, size = 108, label = "") {
  const r = size / 2 - 8, c = 2 * Math.PI * r, q = Math.max(0, Math.min(1, p));
  return h("div", { class: "ring-wrap" },
    s("svg", { width: size, height: size, viewBox: `0 0 ${size} ${size}`, role: "img", "aria-label": label },
      s("circle", { cx: size / 2, cy: size / 2, r, fill: "none", stroke: "rgba(255,255,255,.08)", "stroke-width": 8 }),
      s("circle", { cx: size / 2, cy: size / 2, r, fill: "none", stroke: col, "stroke-width": 8, "stroke-linecap": "round",
        "stroke-dasharray": c, "stroke-dashoffset": c * (1 - q), transform: `rotate(-90 ${size / 2} ${size / 2})`,
        style: `filter: drop-shadow(0 0 6px ${col}66)` })),
    h("div", { class: "in" }, h("b", { class: "num" }, `${Math.round(q * 100)} %`), h("small", {}, label)));
}
function dial(p, size = 74) {
  const cx = size / 2, cy = size / 2, r = size / 2 - 7, a = Math.PI * (1 - Math.max(0, Math.min(1, p)));
  return s("svg", { width: size, height: size, viewBox: `0 0 ${size} ${size}`, "aria-hidden": "true" },
    s("circle", { cx, cy, r, fill: "rgba(255,255,255,.08)", stroke: "rgba(255,255,255,.18)" }),
    s("path", { d: `M${cx - r + 6} ${cy} A${r - 6} ${r - 6} 0 0 1 ${cx + r - 6} ${cy}`, fill: "none", stroke: "rgba(255,255,255,.35)", "stroke-width": 3, "stroke-linecap": "round" }),
    s("line", { x1: cx, y1: cy, x2: cx + (r - 10) * Math.cos(a), y2: cy - (r - 10) * Math.sin(a), stroke: "#fff", "stroke-width": 3, "stroke-linecap": "round" }),
    s("circle", { cx, cy, r: 4, fill: "#fff" }));
}
function spark(values, col, w = 220, h0 = 54, ref = null) {
  const all = [...values, ...(ref || [])].filter((v) => v !== null && v !== undefined);
  if (values.length < 2 || !all.length) return h("div", { class: "faint", style: { fontSize: "12px", height: h0 + "px", display: "grid", placeItems: "center" } }, "Courbe disponible après 2 jours");
  const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const pts = (arr) => arr.map((v, i) => `${(i / (arr.length - 1)) * w},${h0 - 4 - ((v - lo) / span) * (h0 - 8)}`).join(" ");
  const id = "a" + Math.random().toString(36).slice(2, 7);
  return s("svg", { viewBox: `0 0 ${w} ${h0}`, width: "100%", height: h0, preserveAspectRatio: "none", "aria-hidden": "true" },
    s("defs", {}, s("linearGradient", { id, x1: "0", y1: "0", x2: "0", y2: "1" }, s("stop", { offset: "0", "stop-color": col, "stop-opacity": ".35" }), s("stop", { offset: "1", "stop-color": col, "stop-opacity": "0" }))),
    ref && ref.length > 1 ? s("polyline", { points: pts(ref), fill: "none", stroke: "#9c9c9c", "stroke-width": 1.5, "stroke-dasharray": "4 4" }) : null,
    s("polygon", { points: `0,${h0} ${pts(values)} ${w},${h0}`, fill: `url(#${id})` }),
    s("polyline", { points: pts(values), fill: "none", stroke: col, "stroke-width": 2, "stroke-linejoin": "round" }));
}

/* ---------------------------------------------------------------- graphiques Chart.js */
function lineChart(canvas, datasets, opts = {}) {
  if (!window.Chart) { canvas.replaceWith(h("div", { class: "empty" }, "Graphique indisponible hors ligne : voir le tableau.")); return; }
  const c = new Chart(canvas, {
    type: "line",
    data: { labels: opts.labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: { duration: 600 }, interaction: { mode: "index", intersect: false },
      plugins: { legend: { display: false },
        tooltip: { backgroundColor: "rgba(10,14,26,.95)", borderColor: "rgba(255,255,255,.12)", borderWidth: 1, padding: 10,
          titleColor: "#f1f3f8", bodyColor: "#c9cfdc", callbacks: { label: (ctx) => ` ${ctx.dataset.label} : ${pct(ctx.parsed.y)}` } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "rgba(241,243,248,.45)", maxTicksLimit: 7, maxRotation: 0 } },
        y: { grid: { color: "rgba(255,255,255,.06)" }, border: { display: false },
          ticks: { color: "rgba(241,243,248,.45)", callback: (v) => pct(v, 1) } },
      },
      elements: { point: { radius: 0, hoverRadius: 5, hitRadius: 12 }, line: { tension: 0.25, borderWidth: 2 } },
    },
  });
  charts.push(c);
}
function toPct(series, cap) { return series.map((p) => (p.v / cap - 1) * 100); }

/* ---------------------------------------------------------------- vues */
function banner() {
  const out = [];
  const se = DATA.season;
  if (se.status === "à venir") {
    out.push(h("div", { class: "banner" }, icon("clock"),
      h("span", {}, `La ${se.name} démarre le ${dShort(se.start)} à l'ouverture de Wall Street. Les premiers ordres sont prêts ; aucun n'est exécuté avant.`)));
  }
  if (!DATA.health.ok && DATA.health.errors.length) {
    out.push(h("div", { class: "banner warn" }, icon("shield"), h("span", {}, DATA.health.errors.slice(0, 2).join(" · "))));
  }
  return out;
}

function viewOverview() {
  const H = DATA.holding, se = DATA.season;
  const comps = divComps("saison1");
  const bench = DATA.strategies.find((x) => x.benchmark);
  const everyone = [...comps, ...divComps("offensive")];

  const capital = h("div", { class: "card span-5" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Capital Sorel — Saison 1"), h("div", { class: "sub" }, `4 stratégies · ${money(H.capital)} fictifs au départ`)),
      h("div", { style: { display: "flex", alignItems: "center", gap: "8px" } }, h("span", { class: "faint nowrap", style: { fontSize: "11px" } }, "Marché réel"), h("div", { class: "toggle", title: "Prix réels Yahoo Finance" }))),
    h("div", { class: "gauge-wrap" }, gauge((se.progress_pct || 0) / 100, 300),
      h("div", { class: "gauge-center" },
        h("div", { class: "label" }, se.status === "à venir" ? "Saison à venir" : `Jour ${se.day} sur ${se.days_total}`),
        h("div", { class: "huge num" }, money(H.equity)),
        h("div", { style: { marginTop: "8px" } }, chipPct(H.pnl_pct)))),
    h("div", { class: "gauge-ends" }, h("span", {}, dShort(se.start)), h("span", {}, dShort(se.end))),
    h("div", { class: "tiles" },
      h("div", { class: "tile primary" }, h("b", { class: "num" }, H.orders), h("span", {}, "ordres exécutés")),
      h("div", { class: "tile" }, h("b", { class: "num" }, H.positions), h("span", {}, "positions ouvertes")),
      h("div", { class: "tile" }, h("b", { class: "num" }, money(H.fees, 2)), h("span", {}, "frais payés"))));

  const leader = everyone[((leaderIndex % everyone.length) + everyone.length) % everyone.length];
  const lref = benchFor(leader.division || "saison1");
  const ldiv = division(leader.division || "saison1");
  const player = h("div", { class: "card span-7" },
    h("div", { class: "player" },
      h("div", { class: "cover", style: { background: `linear-gradient(140deg, ${leader.color}, ${shade(leader.color)})` } },
        h("strong", {}, MONO[leader.id]), h("small", {}, `${ordinal(leader.rank)} · ${ldiv ? ldiv.short : "Saison 1"}`)),
      h("div", { style: { minWidth: 0 } },
        h("div", { class: "faint", style: { fontSize: "11px", letterSpacing: "1.2px", textTransform: "uppercase" } }, "Stratégie à la une"),
        h("div", { style: { fontSize: "21px", fontWeight: 700, letterSpacing: "-.4px", margin: "4px 0" } }, leader.name),
        h("div", { class: "pitch" }, leader.pitch),
        h("div", { style: { display: "flex", alignItems: "baseline", gap: "12px", marginTop: "10px", flexWrap: "wrap" } },
          h("span", { class: "big num" }, money(leader.equity)), chipPct(leader.pnl_pct),
          h("span", { class: "faint", style: { fontSize: "12px" } }, `S&P 500 : ${pct(lref.pnl_pct)}`)),
        h("div", { class: "controls" },
          h("button", { class: "ctl", "aria-label": "Stratégie précédente", onclick: () => { leaderIndex--; render(); } }, icon("prev")),
          h("a", { class: "ctl main", href: `#/strategie/${leader.id}`, "aria-label": "Ouvrir le détail" }, icon("open")),
          h("button", { class: "ctl", "aria-label": "Stratégie suivante", onclick: () => { leaderIndex++; render(); } }, icon("next")),
          h("span", { class: "faint", style: { fontSize: "12px" } }, `${leader.positions.length} position(s) · ${leader.orders} ordre(s)`))),
      h("div", { class: "vslider", title: `${plain(leader.exposure_pct, 0)} du capital investi` },
        h("i", { style: { height: `${Math.min(100, leader.exposure_pct || 0)}%` } }),
        h("b", { style: { bottom: `${Math.min(100, leader.exposure_pct || 0)}%` } }), h("span", {}, plain(leader.exposure_pct, 0)))),
    h("div", { class: "player-foot" },
      h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: leader.color } }), leader.name), h("span", {}, h("i", { class: "dash" }), "S&P 500 sur la même période")),
      spark(leader.series.map((p) => p.v), leader.color, 600, 70, lref.data.map((p) => p.v / lref.cap * leader.capital))));

  const board = h("div", { class: "card span-7" },
    h("div", { class: "card-head" }, h("div", {}, h("h2", {}, "Classement"), h("div", { class: "sub" }, "Performance depuis le début de la saison, frais compris")),
      h("a", { class: "linkbtn", href: "#/classement" }, "Tout voir")),
    leaderboard(comps, bench),
    h("div", { class: "board-foot" },
      h("div", {}, h("small", {}, "Leader contre S&P 500"), h("b", { class: `num ${tone(comps[0].vs_benchmark_pct)}` }, `${pct(comps[0].vs_benchmark_pct)}`)),
      h("div", {}, h("small", {}, "Réalisé net (4 stratégies)"), h("b", { class: `num ${tone(H.realized_net)}` }, smoney(H.realized_net, 0))),
      h("div", {}, h("small", {}, "Latent"), h("b", { class: `num ${tone(H.unrealized)}` }, smoney(H.unrealized, 0)))));

  const above = DATA.market.filter((m) => ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"].includes(m.symbol) && m.above_sma200).length;
  const mtone = above >= 5 ? "good" : above >= 3 ? "mid" : "bad";
  const dd = Math.abs(H.max_dd_pct || 0);
  const ai = strat("ia");
  const aiAlert = DATA.journal.find((j) => j.strategy === "ia");
  const minis = h("div", { class: "span-5 minis" },
    h("a", { class: `mini ${mtone}`, href: "#/marche" },
      h("div", { class: "top" }, h("div", {}, h("h3", {}, "Tendance du marché"), h("small", {}, "Actifs au-dessus de leur moyenne 200 jours")), h("div", { class: "toggle" + (above >= 4 ? "" : " off") })),
      h("div", { class: "icon" }, icon("trend")),
      h("div", {}, h("b", { style: { fontSize: "22px" } }, `${above}/8`), h("small", {}, above >= 5 ? "  marché haussier" : above >= 3 ? "  marché mitigé" : "  marché baissier"))),
    h("div", { class: "mini" },
      h("div", { class: "top" }, h("div", {}, h("h3", {}, "Risque"), h("small", { style: { color: "var(--text-3)" } }, "Pire baisse du capital")), h("div", { class: "toggle off" })),
      h("div", { style: { display: "grid", placeItems: "center" } }, dial(dd / 15)),
      h("div", {}, h("b", { class: "num" }, dd > 0.005 ? `−${plain(dd, 2)}` : plain(0, 2)), h("small", { style: { color: "var(--text-3)" } }, "  sur 15 % tolérés"))),
    h("div", { class: "mini blue" },
      h("div", { class: "top" }, h("h3", {}, "Pilote auto"), h("div", { class: "toggle", style: { background: "rgba(255,255,255,.3)" } })),
      h("div", { class: "icon" }, icon("clock")),
      h("small", {}, "Chaque soir vers 22 h 35, après la clôture de Wall Street")),
    h("a", { class: "mini", href: "#/strategie/ia" },
      h("div", { class: "top" }, h("h3", {}, "Gérant IA"), h("span", { class: `chip ${aiAlert && aiAlert.kind === "alerte" ? "warn" : "blue"}` }, aiAlert && aiAlert.kind === "alerte" ? "en attente" : "actif")),
      h("div", { class: "icon", style: { background: "rgba(0,168,136,.25)" } }, icon("cpu")),
      h("small", { style: { color: "var(--text-2)" } }, ai ? `${pct(ai.pnl_pct)} · ${ai.positions.length} ligne(s)` : "—")));

  const evo = h("div", { class: "card span-12 static" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Sorel Capital contre le S&P 500"), h("div", { class: "sub" }, "Variation depuis le début de la saison, en %")),
      h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: "#f1f3f8" } }), "Sorel Capital (4 stratégies)"), h("span", {}, h("i", { class: "dash" }), "S&P 500, référence"))),
    seriesChart([{ label: "Sorel Capital", data: H.series, cap: H.capital, color: "#f1f3f8", fill: true }, { label: "S&P 500", data: bench.series, cap: bench.capital, color: "#9c9c9c", dash: true }]));

  const recent = DATA.journal.filter((j) => j.kind !== "execution").slice(0, 6);
  const dec = h("div", { class: "card span-6" },
    h("div", { class: "card-head" }, h("div", {}, h("h2", {}, "Dernières décisions"), h("div", { class: "sub" }, "Pourquoi chaque stratégie agit")), h("a", { class: "linkbtn", href: "#/journal" }, "Journal")),
    recent.length ? timeline(recent) : h("div", { class: "empty" }, "Aucune décision pour l'instant."));
  const trades = DATA.trades.filter((t) => t.side !== "DIVIDENDE").slice(0, 6);
  const ord = h("div", { class: "card span-6" },
    h("div", { class: "card-head" }, h("div", {}, h("h2", {}, "Derniers ordres"), h("div", { class: "sub" }, "Exécutés aux prix réels du marché")), h("a", { class: "linkbtn", href: "#/ordres" }, "Tous")),
    trades.length ? tradesTable(trades, true) : pendingList());

  return [banner(), h("div", { class: "grid" }, capital, player, board, minis, offensiveCard(), italyCard(), evo, dec, ord)];
}

function pendingList() {
  const p = DATA.strategies.filter((x) => x.pending && Object.keys(x.pending.targets || {}).length);
  if (!p.length) return h("div", { class: "empty" }, "Aucun ordre pour l'instant.");
  return h("div", { class: "timeline" }, p.map((x) => h("div", { class: "ev" },
    h("time", {}, "prochaine ouverture"), h("span", { class: "pt", style: { background: x.color } }),
    h("div", {}, h("b", {}, x.name), h("p", {}, "Ordre prêt : " + Object.entries(x.pending.targets).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(", "))))));
}

function leaderboard(comps, bench) {
  const rows = [...comps, bench];
  const maxAbs = Math.max(1, ...rows.map((r) => Math.abs(r.pnl_pct || 0)));
  return h("div", { class: "board" }, rows.map((r) => {
    const v = r.pnl_pct || 0, w = (Math.abs(v) / maxAbs) * 50;
    return h("a", { class: "row" + (r.benchmark ? " ref" : ""), href: `#/strategie/${r.id}` },
      h("span", { class: "rank" }, r.benchmark ? "—" : r.rank), mono(r.id),
      h("span", { class: "name" }, r.name),
      h("div", { class: "bar", role: "img", "aria-label": `${r.name} ${pct(v)}` }, h("span", { class: "zero" }),
        h("i", { style: { left: v >= 0 ? "50%" : `${50 - w}%`, width: `${Math.max(w, 0.6)}%`, background: r.color, boxShadow: `0 0 12px ${r.color}55` } })),
      h("span", { class: `val num ${tone(v)}` }, pct(v)));
  }));
}

function seriesChart(list) {
  const labels = [...new Set(list.flatMap((x) => x.data.map((p) => p.d)))].sort();
  const box = h("div", { class: "chart-box" });
  if (labels.length < 2 || (list[0].data || []).length < 2) {
    box.append(h("div", { class: "empty", style: { paddingTop: "110px" } }, "La courbe apparaîtra après les premiers jours de la saison."));
    return box;
  }
  const canvas = h("canvas", { role: "img", "aria-label": "Évolution en % depuis le début de la saison" });
  box.append(canvas);
  const ds = list.map((x) => {
    const m = Object.fromEntries(x.data.map((p) => [p.d, (p.v / x.cap - 1) * 100]));
    let last = null;
    return { label: x.label, data: labels.map((d) => (d in m ? (last = m[d]) : last)), borderColor: x.color, borderDash: x.dash ? [6, 5] : undefined,
      backgroundColor: x.fill ? "rgba(241,243,248,.06)" : "transparent", fill: !!x.fill };
  });
  requestAnimationFrame(() => lineChart(canvas, ds, { labels: labels.map(dFr) }));
  const tbl = h("details", { style: { marginTop: "10px" } }, h("summary", { class: "faint", style: { cursor: "pointer", fontSize: "12px" } }, "Voir le tableau"),
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Date"), list.map((x) => h("th", { class: "r" }, x.label)))),
      h("tbody", {}, labels.slice().reverse().map((d, i) => h("tr", {}, h("td", {}, dFr(d)), ds.map((x) => h("td", { class: "r num" }, pct(x.data[labels.length - 1 - i])))))))));
  return h("div", {}, box, tbl);
}

function timeline(items) {
  return h("div", { class: "timeline" }, items.map((j) => h("div", { class: `ev ${j.kind}` },
    h("time", {}, timeFr(j.ts)), h("span", { class: "pt", style: { background: color(j.strategy) } }),
    h("div", {}, h("b", {}, j.strategy_name), h("span", { class: "kind" }, KIND[j.kind] || j.kind), h("p", {}, j.text)))));
}

function tradesTable(list, compact = false) {
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "Stratégie"), h("th", {}, "Sens"), h("th", {}, "Actif"),
      compact ? null : h("th", { class: "r" }, "Quantité"), h("th", { class: "r" }, "Prix"), h("th", { class: "r" }, "Montant"),
      compact ? null : h("th", { class: "r" }, "Frais"), h("th", { class: "r" }, "Résultat"), compact ? null : h("th", {}, "Prix utilisé"))),
    h("tbody", {}, list.map((t) => h("tr", {},
      h("td", {}, dFr(t.date)), h("td", {}, h("span", { style: { color: color(t.strategy) } }, "● "), t.strategy_name),
      h("td", {}, h("span", { class: `side ${t.side}` }, t.side.toLowerCase())), h("td", {}, h("b", {}, t.symbol)),
      compact ? null : h("td", { class: "r num" }, nf(4).format(t.qty)), h("td", { class: "r num" }, money(t.price, 2)),
      h("td", { class: "r num" }, money(t.notional, 2)), compact ? null : h("td", { class: "r num faint" }, money(t.fee, 2)),
      h("td", { class: `r num ${tone(t.result)}` }, t.result === null || t.result === undefined ? "—" : smoney(t.result)),
      compact ? null : h("td", { class: "wrap" }, t.source))))));
}

function strategyCards(comps, bench) {
  return [...comps, bench].map((x) => {
    const ref = bench.data.map((p) => p.v / bench.cap * x.capital);
    return h("div", { class: "card strat-card" },
      h("div", { class: "strat-top" }, mono(x.id), h("div", { class: "who" }, h("b", {}, x.name), h("small", {}, x.benchmark ? "Référence" : `${x.positions.length} position(s)`)),
        h("span", { class: `chip ${x.benchmark ? "" : x.rank === 1 ? "up" : "blue"}` }, x.benchmark ? "Référence" : ordinal(x.rank))),
      ring((x.exposure_pct || 0) / 100, x.color, 110, "investi"),
      h("div", { style: { textAlign: "center" } }, h("div", { class: "big num" }, x.benchmark ? pct(x.pnl_pct) : money(x.equity)),
        h("div", { style: { marginTop: "6px" } }, x.benchmark ? h("span", { class: "faint", style: { fontSize: "12px" } }, x.name) : chipPct(x.pnl_pct))),
      h("div", { class: "pills" },
        h("div", { class: "pill" }, h("small", {}, "Résultat"), h("b", { class: `num ${tone(x.pnl)}` }, smoney(x.pnl, 0))),
        h("div", { class: "pill" }, h("small", {}, "Pire baisse"), h("b", { class: "num" }, plain(x.max_dd_pct, 1))),
        h("div", { class: "pill" }, h("small", {}, "Ordres"), h("b", { class: "num" }, x.orders))),
      spark((x.benchmark ? x.data : x.series).map((p) => p.v), x.color, 220, 54, x.benchmark ? null : ref),
      h("div", { class: "pitch" }, x.pitch),
      x.last_decision && !x.benchmark ? h("div", { class: "faint", style: { fontSize: "12px", lineHeight: 1.45 } }, "Dernière décision : " + x.last_decision.text) : null,
      h("a", { class: "cta", href: `#/strategie/${x.id}` }, "Voir le détail"));
  });
}

function viewLeaderboard() {
  const cards = strategyCards(divComps("saison1"), benchFor("saison1"));
  return [h("div", { class: "section-title" }, h("h1", {}, "Classement de la Saison 1"), h("span", { class: "faint" }, "Trait pointillé : le S&P 500 sur la même période")),
    banner(), h("div", { class: "assets", style: { gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: "16px" } }, cards)];
}

function viewStrategy(id) {
  const x = strat(id);
  if (!x) return h("div", { class: "empty" }, "Stratégie inconnue.");
  const bench = benchFor(x.division || "saison1");
  const bt = x.backtest;
  const expect = h("div", { class: "card span-5" }, h("h2", {}, "Ce qu'on peut attendre sur 2 mois"),
    bt ? [
      h("div", { class: "sub" }, `Backtest ${DATA.backtest_period || "2019-2026"} avec exactement les mêmes règles et les mêmes frais`),
      rangeBar(bt.two_months, x.pnl_pct),
      h("p", { class: "note" }, `8 fois sur 10, ce type de stratégie a fini entre ${pct(bt.two_months.p10_pct, 1)} et ${pct(bt.two_months.p90_pct, 1)} sur 2 mois (médiane ${pct(bt.two_months.median_pct, 1)}, positif ${Math.round(bt.two_months.positive_share_pct)} % du temps). Sur l'ensemble : ${pct(bt.cagr_pct, 1)} par an, pire chute ${plain(bt.max_dd_pct, 1)}. Le trait blanc, c'est la saison en cours.`)]
      : h("p", { class: "note" }, x.kind === "ai"
        ? "Pas de backtest pour le gérant IA : un LLM connaît déjà la suite de l'histoire, le rejouer sur le passé serait tricher. Sa saison en direct est le seul vrai test."
        : "Backtest non disponible."));
  const kv = h("div", { class: "card span-7" }, h("h2", { style: { marginBottom: "12px" } }, "Chiffres clés"),
    h("div", { class: "kv" }, [
      ["Capital", money(x.equity, 2)], ["Résultat", smoney(x.pnl)], ["Réalisé net", smoney(x.realized_net)], ["Latent", smoney(x.unrealized)],
      ["Frais payés", money(x.fees, 2)], ["Dividendes", money(x.dividends, 2)], ["Pire baisse", plain(x.max_dd_pct, 2)],
      ["Volatilité annualisée", x.vol_pct === null ? "après 10 jours" : plain(x.vol_pct, 1)], ["Ratio de Sharpe", x.sharpe === null ? "après 20 jours" : nf(2).format(x.sharpe)],
      ["Ventes gagnantes", x.win_rate_pct === null ? "aucune vente" : plain(x.win_rate_pct, 0)], ["Investi", plain(x.exposure_pct, 0)], ["Écart au S&P 500", pct(x.vs_benchmark_pct)],
    ].map(([k, v]) => h("div", {}, h("small", {}, k), h("b", { class: "num" }, v)))));
  const head = h("div", { class: "card span-12 static" },
    h("div", { class: "strat-top" }, mono(x.id, "54px"), h("div", { class: "who" }, h("b", { style: { fontSize: "20px" } }, x.name), h("small", {}, x.pitch)),
      h("div", { style: { textAlign: "right" } }, h("div", { class: "big num" }, money(x.equity)), chipPct(x.pnl_pct))));
  const chart = h("div", { class: "card span-12 static" }, h("div", { class: "card-head" }, h("h2", {}, "Évolution en %"),
    h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: x.color } }), x.name), x.benchmark ? null : h("span", {}, h("i", { class: "dash" }), "S&P 500"))),
    seriesChart(x.benchmark ? [{ label: x.name, data: x.series, cap: x.capital, color: x.color }] :
      [{ label: x.name, data: x.series, cap: x.capital, color: x.color }, { label: "S&P 500", data: bench.data, cap: bench.cap, color: "#9c9c9c", dash: true }]));
  const pos = h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "10px" } }, "Positions"),
    x.positions.length ? positionsTable(x.positions.map((p) => ({ ...p, strategy: x.id, strategy_name: x.name })), false)
      : h("div", { class: "empty" }, x.exposure_pct ? "" : "100 % en liquidités."));
  const pend = x.pending && Object.keys(x.pending.targets || {}).length ? h("div", { class: "banner" }, icon("clock"),
    h("span", {}, "Ordre prêt pour la prochaine ouverture : " + Object.entries(x.pending.targets).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(", "))) : null;
  const decs = DATA.journal.filter((j) => j.strategy === id);
  const jr = h("div", { class: "card span-6" }, h("h2", { style: { marginBottom: "8px" } }, "Décisions"), decs.length ? timeline(decs.slice(0, 12)) : h("div", { class: "empty" }, "Aucune décision."));
  const tr = DATA.trades.filter((t) => t.strategy === id);
  const tt = h("div", { class: "card span-6" }, h("h2", { style: { marginBottom: "8px" } }, "Ordres"), tr.length ? tradesTable(tr.slice(0, 20), true) : h("div", { class: "empty" }, "Aucun ordre exécuté."));
  const back = (x.division || "saison1") === "offensive" ? ["#/offensive", "← Division offensive"] : ["#/classement", "← Classement"];
  return [h("div", { class: "section-title" }, h("a", { class: "linkbtn", href: back[0] }, back[1])), pend, h("div", { class: "grid" }, head, kv, expect, chart, pos, italyStrategyCard(x), jr, tt)];
}

function rangeBar(tm, cur) {
  const lo = Math.min(tm.p10_pct, cur ?? 0, -1) * 1.25, hi = Math.max(tm.p90_pct, cur ?? 0, 1) * 1.25;
  const X = (v) => `${((v - lo) / (hi - lo)) * 100}%`;
  return h("div", { class: "range" }, h("div", { class: "track" }),
    h("div", { class: "band", style: { left: X(tm.p10_pct), width: `calc(${X(tm.p90_pct)} - ${X(tm.p10_pct)})` } }),
    h("div", { class: "mark", style: { left: X(cur ?? 0) }, title: "Saison en cours" }),
    h("span", { class: "lbl", style: { left: X(tm.p10_pct) } }, pct(tm.p10_pct, 1)), h("span", { class: "lbl", style: { left: X(tm.p90_pct) } }, pct(tm.p90_pct, 1)));
}

function positionsTable(list, withStrategy = true) {
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, withStrategy ? h("th", {}, "Stratégie") : null, h("th", {}, "Actif"), h("th", { class: "r" }, "Quantité"),
      h("th", { class: "r" }, "Prix d'achat moyen"), h("th", { class: "r" }, "Prix actuel"), h("th", { class: "r" }, "Valeur"), h("th", { class: "r" }, "Poids"),
      h("th", { class: "r" }, "Latent"), h("th", {}, "Depuis"))),
    h("tbody", {}, list.map((p) => h("tr", {},
      withStrategy ? h("td", {}, h("span", { style: { color: color(p.strategy) } }, "● "), p.strategy_name) : null,
      h("td", {}, h("b", {}, p.symbol), h("span", { class: "faint" }, "  " + p.name)), h("td", { class: "r num" }, nf(4).format(p.qty)),
      h("td", { class: "r num" }, money(p.avg_cost, 2)), h("td", { class: "r num" }, money(p.price, 2)), h("td", { class: "r num" }, money(p.value, 2)),
      h("td", { class: "r num" }, plain(p.weight_pct, 1)), h("td", { class: `r num ${tone(p.pnl)}` }, `${smoney(p.pnl)} (${pct(p.pnl_pct)})`),
      h("td", {}, dShort(p.opened)))))));
}

function viewPositions() {
  const all = DATA.strategies.flatMap((x) => x.positions.map((p) => ({ ...p, strategy: x.id, strategy_name: x.name })))
    .filter((p) => matches(p.symbol, p.name, p.strategy_name));
  return [h("div", { class: "section-title" }, h("h1", {}, "Positions ouvertes"), h("span", { class: "faint" }, "Valorisées au dernier prix du marché")), banner(),
    h("div", { class: "card static" }, all.length ? positionsTable(all) : pendingList())];
}

function filterBar(key, extra) {
  const opts = [["all", "Toutes"], ...DATA.strategies.map((x) => [x.id, x.name]), ...(extra || [])];
  return h("div", { class: "filters" }, opts.map(([v, l]) => h("button", { class: ui[key] === v ? "on" : "", onclick: () => { ui[key] = v; render(); } }, l)));
}

function viewTrades() {
  const list = DATA.trades.filter((t) => (ui.tradeFilter === "all" || t.strategy === ui.tradeFilter) && matches(t.symbol, t.strategy_name, t.side, t.reason));
  const real = DATA.trades.filter((t) => t.side === "VENTE").reduce((a, t) => a + (t.result || 0), 0);
  return [h("div", { class: "section-title" }, h("h1", {}, "Ordres"), h("span", { class: "faint" }, `Résultat réalisé net des ventes : ${smoney(real)}`)), banner(),
    filterBar("tradeFilter"), h("div", { class: "card static" }, list.length ? tradesTable(list) : pendingList())];
}

function viewJournal() {
  const list = DATA.journal.filter((j) => (ui.journalFilter === "all" || j.strategy === ui.journalFilter) && matches(j.text, j.strategy_name, j.kind));
  return [h("div", { class: "section-title" }, h("h1", {}, "Journal des décisions"), h("span", { class: "faint" }, "Chaque décision est expliquée et datée")),
    filterBar("journalFilter"), h("div", { class: "card static" }, list.length ? timeline(list) : h("div", { class: "empty" }, "Rien à afficher."))];
}

function viewMarket() {
  const tiles = DATA.market.filter((m) => matches(m.symbol, m.name)).map((m) => h("div", { class: "card asset" },
    h("div", { class: "card-head" }, h("div", {}, h("h2", {}, m.symbol), h("div", { class: "sub" }, m.name)),
      m.above_sma200 === null ? null : h("span", { class: `chip ${m.above_sma200 ? "up" : "down"}` }, m.above_sma200 ? "▲ tendance haussière" : "▼ sous la MM200")),
    h("div", { class: "px num" }, m.price === null ? "indisponible" : money(m.price, m.price > 1000 ? 0 : 2)),
    h("div", { class: "chg" }, h("span", { class: tone(m.chg_1d_pct) }, `1 j ${pct(m.chg_1d_pct)}`), h("span", { class: tone(m.chg_1m_pct) }, `1 mois ${pct(m.chg_1m_pct, 1)}`),
      h("span", { class: tone(m.chg_12m_pct) }, `12 mois ${pct(m.chg_12m_pct, 1)}`)),
    h("div", { style: { marginTop: "10px" } }, spark(m.spark || [], m.above_sma200 ? "#34d399" : "#f87171", 220, 48)),
    h("div", { class: "faint", style: { fontSize: "11px", marginTop: "6px" } }, `Moyenne 200 jours : ${m.sma200 ? money(m.sma200, 2) : "—"} · données du ${dFr(m.date)}`)));
  return [h("div", { class: "section-title" }, h("h1", {}, "Marché"), h("span", { class: "faint" }, "Prix réels Yahoo Finance · rendements dividendes compris")), h("div", { class: "assets" }, tiles)];
}

function viewHealth() {
  const Hh = DATA.health, st = DATA.settings;
  const runs = Hh.recent_runs || [];
  return [h("div", { class: "section-title" }, h("h1", {}, "Santé du système"), h("span", { class: `chip ${Hh.ok ? "up" : "warn"}` }, Hh.ok ? "● tout fonctionne" : "● à surveiller")), banner(),
    h("div", { class: "grid" },
      h("div", { class: "card span-6" }, h("h2", { style: { marginBottom: "12px" } }, "Exécution"), h("div", { class: "kv" }, [
        ["Dernière exécution", timeFr(Hh.last_run)], ["Exécutions", Hh.runs_total], ["Programme", Hh.schedule], ["Source des prix", Hh.data_source],
        ["Rapport Telegram", Hh.telegram ? `${Hh.telegram.status} (${timeFr(Hh.telegram.ts)})` : "—"],
        ["Cotations européennes", euFreshness(Hh.eu_dates)],
      ].map(([k, v]) => h("div", {}, h("small", {}, k), h("b", { style: { fontSize: "14px" } }, v))))),
      h("div", { class: "card span-6" }, h("h2", { style: { marginBottom: "12px" } }, "Fraîcheur des données"),
        h("div", { class: "kv" }, Object.entries(Hh.data_dates).map(([k, v]) => h("div", {}, h("small", {}, k), h("b", { class: v ? "" : "down", style: { fontSize: "14px" } }, v ? dFr(v) : "absente"))))),
      h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "10px" } }, "Comment les chiffres sont produits"),
        h("p", { class: "note" }, `Chaque stratégie part de ${money(st.capital)} fictifs. Les décisions sont prises sur des séances terminées, puis exécutées à l'ouverture suivante de Wall Street (bitcoin : au prix en direct). Chaque ordre paie ${nf(2).format(st.fee_pct)} % de frais et ${nf(2).format(st.slippage_pct)} % de glissement de prix. Les dividendes réellement versés sont encaissés. Si un prix manque, rien n'est exécuté : aucun chiffre n'est inventé. Tout l'historique (ordres, décisions, capital) est enregistré à chaque exécution et versionné dans GitHub.`),
        st.repo_url ? h("p", { class: "note" }, h("a", { href: st.repo_url, target: "_blank", rel: "noopener", style: { color: "#9ec0ff" } }, "Voir le code et l'historique complet sur GitHub")) : null),
      runsCard(runs))];
}

function euFreshness(dates) {
  const v = Object.values(dates || {});
  if (!v.length) return "—";
  const ok = v.filter(Boolean), last = ok.sort().slice(-1)[0];
  return `${ok.length}/${v.length} reçues${last ? ` · ${dFr(last)}` : ""}`;
}

function runsCard(runs) {
  if (!runs.length) return h("div", { class: "card span-12" }, h("h2", {}, "Dernières exécutions"), h("div", { class: "empty" }, "Aucune exécution."));
  const head = h("thead", {}, h("tr", {}, h("th", {}, "Quand"), h("th", {}, "État"), h("th", { class: "r" }, "Ordres"), h("th", { class: "r" }, "Durée"), h("th", {}, "Remarques")));
  const body = h("tbody", {}, runs.map((r) => h("tr", {},
    h("td", {}, timeFr(r.ts)),
    h("td", {}, h("span", { class: `chip ${r.ok ? "up" : "warn"}` }, r.ok ? "ok" : "à voir")),
    h("td", { class: "r num" }, r.orders ?? "—"),
    h("td", { class: "r num" }, `${r.duration_s ?? "—"} s`),
    h("td", { class: "wrap" }, (r.errors || []).join(" · ") || r.error || ""))));
  return h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "10px" } }, "Dernières exécutions"),
    h("div", { class: "table-wrap" }, h("table", {}, head, body)));
}

/* ---------------------------------------------------------------- division offensive */
function offensiveCard() {
  const d = division("offensive");
  if (!d) return null;
  const comps = divComps("offensive"), ref = benchFor("offensive"), H = d.holding, g = d.guard || {};
  const soon = d.status === "à venir";
  return h("div", { class: "card span-6" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Division offensive"),
        h("div", { class: "sub" }, `${soon ? "Départ le" : "Depuis le"} ${dShort(d.start)} · ${money(d.capital)} fictifs`)),
      h("a", { class: "linkbtn", href: "#/offensive" }, "Voir")),
    h("div", { style: { display: "flex", alignItems: "baseline", gap: "10px", flexWrap: "wrap", margin: "2px 0 14px" } },
      h("span", { class: "big num" }, money(H.equity)), chipPct(H.pnl_pct),
      g.enabled === false ? null : h("span", { class: `chip ${g.active ? "warn" : ""}` }, g.active ? "garde-fou actif" : "garde-fou en veille")),
    leaderboard(comps, ref),
    soon ? h("p", { class: "note", style: { marginTop: "12px" } }, "Les premiers ordres partent à l'ouverture de Wall Street le jour du départ.") : null);
}

function viewOffensive() {
  const d = division("offensive");
  if (!d) return h("div", { class: "card static empty" }, "Division offensive indisponible.");
  const comps = divComps("offensive"), ref = benchFor("offensive"), H = d.holding, g = d.guard || {};
  const soon = d.status === "à venir";
  const pend = comps.filter((x) => x.pending && Object.keys(x.pending.targets || {}).length);
  const ready = pend.map((x) => `${x.name} → ${Object.entries(x.pending.targets).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(", ")}`);
  const top = soon ? h("div", { class: "banner" }, icon("clock"), h("span", {},
    `Départ le ${dShort(d.start)} à l'ouverture de Wall Street. ` + (ready.length ? "Ordres prêts : " + ready.join(" · ") + "." : "Les ordres seront décidés à la prochaine exécution."))) : null;
  const intro = h("div", { class: "card span-12 static" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Holding offensif"), h("div", { class: "sub" }, d.pitch)),
      h("div", { style: { textAlign: "right" } }, h("div", { class: "big num" }, money(H.equity)), chipPct(H.pnl_pct))),
    h("div", { class: "kv" }, [
      ["Départ", dShort(d.start)], ["Fin", dShort(d.end)], ["Capital fictif", money(d.capital)],
      ["S&P 500 sur la période", soon ? "—" : pct(ref.pnl_pct)],
      ["Garde-fou", g.enabled === false ? "désactivé" : g.active ? `actif depuis le ${dFr(g.since)}` : "en veille"],
      ["Baisse depuis le plus haut", g.dd_pct ? `−${plain(Math.abs(g.dd_pct), 1)}` : plain(0, 1)],
    ].map(([k, v]) => h("div", {}, h("small", {}, k), h("b", { style: { fontSize: "15px" } }, v)))),
    h("p", { class: "note", style: { marginTop: "12px" } },
      (g.enabled === false && g.note ? g.note + " " : `Garde-fou : si le holding offensif perd plus de ${nf(0).format(Math.abs(g.trigger_pct || 25))} % depuis son plus haut, chaque stratégie divise son exposition par deux ; retour à la normale quand la perte repasse sous ${nf(0).format(Math.abs(g.release_pct || 20))} %. `) +
      "Le levier ne dépasse jamais ×2. Offensif ne veut pas dire tout le temps investi : quand la tendance est baissière, les filtres mettent l'argent à l'abri."));
  const chart = h("div", { class: "card span-12 static" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Holding offensif contre le S&P 500"), h("div", { class: "sub" }, "Variation depuis le départ de la division, en %")),
      h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: "#ff5c8a" } }), "Holding offensif"), h("span", {}, h("i", { class: "dash" }), "S&P 500"))),
    seriesChart([{ label: "Holding offensif", data: H.series, cap: H.capital, color: "#ff5c8a", fill: true },
      { label: "S&P 500", data: ref.data, cap: ref.cap, color: "#9c9c9c", dash: true }]));
  return [h("div", { class: "section-title" }, h("h1", {}, "Division offensive"), h("span", { class: "faint" }, "Classement séparé, trait pointillé : le S&P 500 sur la même période")),
    top, h("div", { class: "grid" }, intro),
    h("div", { class: "assets", style: { gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: "16px", marginTop: "16px" } }, strategyCards(comps, ref)),
    h("div", { class: "grid", style: { marginTop: "16px" } }, chart)];
}

/* ---------------------------------------------------------------- version Italie */
function italyCard() {
  const it = DATA.italia;
  if (!it || !it.enabled) return null;
  const hs = it.holdings || {};
  const rows = ["saison1", "offensive"].filter((k) => hs[k]).map((k) => {
    const x = hs[k];
    return h("div", { class: "it-row" },
      h("div", {}, h("b", {}, x.name), h("small", { class: "faint" }, `depuis le ${dShort(x.start)}`)),
      h("div", { class: "r" }, h("b", { class: "num" }, eur(x.equity)), h("small", { class: tone(x.pnl_pct) }, `brut ${pct(x.pnl_pct)}`)),
      h("div", { class: "r" }, h("b", { class: `num ${tone(x.net_pct)}` }, pct(x.net_pct)), h("small", { class: "faint" }, "net d'impôts")));
  });
  const A = it.assumptions;
  return h("div", { class: "card span-6" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Version Italie"), h("div", { class: "sub" }, "Mêmes décisions, équivalents achetables depuis l'Italie, en euros")),
      h("a", { class: "linkbtn", href: "#/italie" }, "Voir")),
    rows.length ? h("div", { class: "it-rows" }, rows) : h("div", { class: "empty" }, "Premières valeurs après la prochaine exécution."),
    h("p", { class: "note", style: { marginTop: "12px" } },
      `Net : ce qu'il resterait si tout était vendu aujourd'hui, après l'impôt italien (${nf(0).format(A.tax_pct)} %, ${nf(1).format(A.gov_pct)} % sur les obligations d'État) et le timbre de ${nf(1).format(A.bollo_pct)} % par an.`));
}

function itPositionsTable(list) {
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Instrument"), h("th", {}, "Place"), h("th", { class: "r" }, "Quantité"), h("th", { class: "r" }, "Prix d'achat"),
      h("th", { class: "r" }, "Prix actuel"), h("th", { class: "r" }, "Valeur"), h("th", { class: "r" }, "Latent"))),
    h("tbody", {}, list.map((p) => h("tr", {},
      h("td", { class: "wrap" }, h("b", {}, p.symbol), h("span", { class: "faint" }, "  " + p.name)), h("td", {}, p.venue || "—"),
      h("td", { class: "r num" }, nf(4).format(p.qty)), h("td", { class: "r num" }, eur(p.avg_cost, 2)), h("td", { class: "r num" }, eur(p.price, 2)),
      h("td", { class: "r num" }, eur(p.value, 2)), h("td", { class: `r num ${tone(p.pnl)}` }, `${seur(p.pnl)} (${pct(p.pnl_pct)})`))))));
}

function italyStrategyCard(x) {
  const t = itOf(x.id);
  if (!t) return null;
  return h("div", { class: "card span-12" },
    h("div", { class: "card-head" },
      h("div", {}, h("h2", {}, "Version Italie"), h("div", { class: "sub" }, "Mêmes décisions sur les équivalents européens, en euros, impôts italiens compris")),
      h("a", { class: "linkbtn", href: "#/italie" }, "Tout voir")),
    h("div", { class: "kv", style: { marginBottom: "12px" } }, [
      ["Valeur", eur(t.equity, 2)], ["Brut", pct(t.pnl_pct)], ["Net d'impôts si vendu", pct(t.net_pct)], ["Version US", pct(t.us_pnl_pct)],
      ["Impôts retenus", eur(t.taxes, 2)], ["Pertes reportables", eur(t.carry, 2)],
    ].map(([k, v]) => h("div", {}, h("small", {}, k), h("b", { class: "num" }, v)))),
    t.positions.length ? itPositionsTable(t.positions)
      : h("div", { class: "empty" }, t.pending && Object.keys(t.pending.targets || {}).length ? "Ordre prêt pour la prochaine ouverture européenne." : "100 % en liquidités."));
}

function viewItaly() {
  const it = DATA.italia;
  const title = h("div", { class: "section-title" }, h("h1", {}, "Version achetable en Italie"),
    h("span", { class: "faint" }, "Mêmes décisions, équivalents européens, en euros, impôts italiens compris"));
  if (!it || !it.enabled) return [title, h("div", { class: "card static empty" }, "La version Italie démarre à la prochaine exécution.")];
  const A = it.assumptions, hs = it.holdings || {};
  const cards = ["saison1", "offensive"].filter((k) => hs[k]).map((k) => {
    const x = hs[k];
    return h("div", { class: "card span-6 static" },
      h("div", { class: "card-head" }, h("div", {}, h("h2", {}, x.name), h("div", { class: "sub" }, `Depuis le ${dShort(x.start)} · ${eur(x.capital)} fictifs`))),
      h("div", { style: { display: "flex", alignItems: "baseline", gap: "10px", flexWrap: "wrap" } }, h("span", { class: "big num" }, eur(x.equity)), chipPct(x.pnl_pct)),
      h("div", { class: "kv", style: { margin: "12px 0" } }, [
        ["Net si tout était vendu", `${eur(x.net)} (${pct(x.net_pct)})`], ["Impôts déjà retenus", eur(x.taxes, 2)],
        ["Pertes reportables", eur(x.carry, 2)], ["Timbre (0,2 % par an)", eur(x.bollo_due, 2)],
      ].map(([kk, v]) => h("div", {}, h("small", {}, kk), h("b", { style: { fontSize: "14px" } }, v)))),
      h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: "#3dd6c6" } }), "Brut"), h("span", {}, h("i", { class: "dash" }), "Net d'impôts")),
      seriesChart([{ label: "Brut", data: x.series, cap: x.capital, color: "#3dd6c6", fill: true },
        { label: "Net d'impôts", data: x.series.map((p) => ({ d: p.d, v: p.n })), cap: x.capital, color: "#ffd166", dash: true }]));
  });
  const list = it.strategies.filter((x) => !x.benchmark).concat(it.strategies.filter((x) => x.benchmark));
  const table = h("div", { class: "card span-12 static" }, h("h2", { style: { marginBottom: "10px" } }, "Stratégie par stratégie"),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Stratégie"), h("th", { class: "r" }, "Version US"), h("th", { class: "r" }, "Italie (brut)"),
        h("th", { class: "r" }, "Italie (net)"), h("th", { class: "r" }, "Valeur"), h("th", { class: "r" }, "Impôts retenus"), h("th", { class: "r" }, "Pertes reportables"))),
      h("tbody", {}, list.map((x) => h("tr", {},
        h("td", {}, h("span", { style: { color: x.color } }, "● "), h("a", { href: `#/strategie/${x.id}` }, x.name)),
        h("td", { class: `r num ${tone(x.us_pnl_pct)}` }, pct(x.us_pnl_pct)), h("td", { class: `r num ${tone(x.pnl_pct)}` }, pct(x.pnl_pct)),
        h("td", { class: `r num ${tone(x.net_pct)}` }, pct(x.net_pct)), h("td", { class: "r num" }, eur(x.equity, 0)),
        h("td", { class: "r num" }, eur(x.taxes, 2)), h("td", { class: "r num" }, eur(x.carry, 2))))))),
    h("p", { class: "note", style: { marginTop: "10px" } }, "Écart avec la version US : le cours euro-dollar, l'heure d'exécution (Milan ouvre avant Wall Street), les frais et l'écart de prix européens."));
  const how = h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "8px" } }, "Comment c'est calculé"),
    [
      it.created && it.created.slice(0, 10) > it.start ? `Version lancée le ${dShort(it.created)} : la période depuis le ${dShort(it.start)} a été reconstituée avec les décisions réellement prises et les vrais prix d'ouverture européens.` : null,
      "Mêmes décisions que les stratégies américaines, exécutées à l'ouverture de Milan (9 h) qui suit la décision, ou de Xetra pour le Trésor US 20 ans et plus et le bitcoin. S'il n'y a eu aucun échange ce jour-là, on attend le suivant.",
      `Frais simulés : ${nf(2).format(A.fee_pct)} % par ordre et ${nf(2).format(A.slippage_pct)} % d'écart de prix. Ils seront remplacés par ceux de ton intermédiaire.`,
      `Impôt retenu à chaque vente : ${nf(0).format(A.tax_pct)} % sur les gains d'ETF, ${nf(1).format(A.gov_pct)} % sur les ETF d'obligations d'État. Une perte d'ETF ne compense jamais un gain d'ETF : elle reste reportable 4 ans contre les gains d'ETC (or), d'ETP (bitcoin) ou d'actions.`,
      `Bitcoin via un ETP : ${nf(0).format(A.tax_pct)} % (${nf(0).format(A.crypto_direct_pct)} % s'il était détenu en direct sur une plateforme crypto). À Milan, ces ETP sont pour l'instant réservés aux professionnels : la simulation passe par Xetra.`,
      "Quasi-cash en euros (XEON) plutôt que des bons du Trésor US : pas de risque de change sur la partie prudente.",
      `Timbre de ${nf(1).format(A.bollo_pct)} % par an sur la valeur du compte-titres, prélevé chaque trimestre. Dividendes des parts distribuantes convertis en euros, impôt retenu.`,
      "Simulation pédagogique, pas un conseil d'investissement.",
    ].filter(Boolean).map((t) => h("p", { class: "note" }, t)));
  const instruments = h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "10px" } }, "Ce qu'on achèterait vraiment"),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Actif simulé"), h("th", {}, "Équivalent achetable"), h("th", {}, "Code"), h("th", {}, "Place"), h("th", {}, "Fiscalité"))),
      h("tbody", {}, it.instruments.map((m) => h("tr", {},
        h("td", {}, h("b", {}, m.us), h("span", { class: "faint" }, "  " + m.us_name)), h("td", { class: "wrap" }, m.name), h("td", {}, h("b", {}, m.ticker)),
        h("td", {}, m.venue), h("td", { class: "wrap" }, m.tax_label)))))));
  const tr = (it.trades || []).filter((t) => t.side !== "BOLLO" || t.notional);
  const trades = h("div", { class: "card span-12" }, h("h2", { style: { marginBottom: "10px" } }, "Ordres de la version Italie"),
    tr.length ? h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "Stratégie"), h("th", {}, "Sens"), h("th", {}, "Instrument"), h("th", { class: "r" }, "Prix"),
        h("th", { class: "r" }, "Montant"), h("th", { class: "r" }, "Impôt"), h("th", {}, "Prix utilisé"))),
      h("tbody", {}, tr.slice(0, 40).map((t) => h("tr", {},
        h("td", {}, dFr(t.date)), h("td", {}, h("span", { style: { color: color(t.strategy) } }, "● "), t.strategy_name),
        h("td", {}, h("span", { class: `side ${t.side}` }, t.side.toLowerCase())), h("td", {}, h("b", {}, t.symbol)),
        h("td", { class: "r num" }, t.side === "BOLLO" ? "—" : eur(t.price, 2)), h("td", { class: "r num" }, eur(t.notional, 2)),
        h("td", { class: "r num" }, t.tax ? eur(t.tax, 2) : "—"), h("td", { class: "wrap" }, t.source)))))) : h("div", { class: "empty" }, "Aucun ordre pour l'instant."));
  return [title, h("div", { class: "grid" }, ...cards, table, how, instruments, trades)];
}

/* ---------------------------------------------------------------- navigation et rendu */
function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  return { name: parts[0] || "vue", arg: parts[1] };
}
function render() {
  if (!DATA) return;
  charts.forEach((c) => c.destroy()); charts = [];
  const r = route();
  const views = { vue: viewOverview, classement: viewLeaderboard, offensive: viewOffensive, italie: viewItaly, strategie: () => viewStrategy(r.arg),
    positions: viewPositions, ordres: viewTrades, journal: viewJournal, marche: viewMarket, sante: viewHealth };
  const view = document.getElementById("view");
  view.replaceChildren(...[(views[r.name] || viewOverview)()].flat(Infinity).filter(Boolean));
  const st = r.name === "strategie" ? strat(r.arg) : null;
  const active = st ? ((st.division || "saison1") === "offensive" ? "offensive" : "classement") : r.name;
  document.querySelectorAll("[data-route]").forEach((a) => a.classList.toggle("active", a.dataset.route === active));
  window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
}
function chrome() {
  document.getElementById("rail").replaceChildren(...NAV.map(([r, i, l]) => h("a", { href: `#/${r}`, "data-route": r, "aria-label": l }, icon(i), h("span", { class: "tip" }, l))));
  const tb = document.getElementById("tabbar");
  tb.replaceChildren(...TABS.map(([r, i, l]) => h("a", { href: `#/${r}`, "data-route": r }, h("span", { class: "tb-icon" }, icon(i)), l)));
  const repo = DATA && DATA.settings.repo_url;
  if (repo) tb.append(h("a", { class: "fab", href: `${repo}/actions/workflows/sorel.yml`, target: "_blank", rel: "noopener", title: "Lancer une exécution maintenant (GitHub)" }, "+"));
}
function embedded() {
  // Les données sont intégrées dans la page à chaque exécution : elle s'affiche même si le réseau est instable.
  const el = document.getElementById("sorel-data");
  if (!el) return null;
  try { return JSON.parse(el.textContent); } catch (e) { return null; }
}
function show() {
  chrome();
  document.getElementById("seasonLabel").textContent = `${DATA.season.name} · simulation sur le marché réel`;
  document.getElementById("updated").textContent = `Mis à jour ${timeFr(DATA.generated_at)}`;
  document.getElementById("statusDot").classList.toggle("bad", !DATA.health.ok);
  render();
}
async function load() {
  // Cherche une version plus récente ; en cas d'échec, la page garde ce qu'elle affiche déjà.
  let fresh = null;
  try {
    const r = await fetch(`data/dashboard.json?t=${Date.now()}`, { cache: "no-store" });
    if (r.ok) fresh = await r.json();
  } catch (e) { fresh = null; }
  if (fresh && fresh.season && (!DATA || fresh.generated_at > DATA.generated_at)) { DATA = fresh; show(); return; }
  if (!DATA) {
    document.getElementById("view").replaceChildren(h("div", { class: "card static empty" },
      h("p", {}, "Connexion impossible pour le moment : les données n'ont pas pu être chargées."),
      h("button", { class: "linkbtn", type: "button", onclick: () => load() }, "Réessayer")));
  }
}
function start() {
  DATA = embedded();
  if (DATA && DATA.season) show(); else DATA = null;
  load();
}
document.getElementById("search").addEventListener("input", (e) => {
  ui.query = e.target.value;
  if (!DATA) return;
  if (["vue", "classement", "offensive", "italie", "strategie", "sante"].includes(route().name) && ui.query.length > 1) location.hash = "#/journal";
  else render();
});
window.addEventListener("hashchange", () => { if (DATA) render(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
// Démarrage après le chargement de la bibliothèque de graphiques (script « defer »).
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
