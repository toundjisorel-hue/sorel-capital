"use strict";
/* Sorel Capital — console v4. Toutes les données viennent de data/dashboard.json, produit par le moteur. */

const SVGNS = "http://www.w3.org/2000/svg";
const ICONS = {
  home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v10h14V10"/>',
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',
  swap: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M8 7h7"/>',
  pulse: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.4 8-8 9-4.6-1-8-4-8-9V6z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>',
  calc: '<rect x="5" y="3" width="14" height="18" rx="3"/><path d="M9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.3c-.8.4-1.1.9-1.1 1.7M12 17h.01"/>',
};
const NAV = [["vue", "home", "Vue d'ensemble"], ["classement", "trophy", "Classement"], ["actifs", "layers", "Actifs"], ["simulateur", "calc", "Simulateur"],
  ["ordres", "swap", "Ordres"], ["journal", "book", "Journal"], ["methode", "help", "Méthode"], ["attaques", "shield", "Attaques"], ["sante", "pulse", "Santé du système"]];
const TABS = [["vue", "home", "Vue"], ["classement", "trophy", "Classement"], ["actifs", "layers", "Actifs"], ["simulateur", "calc", "Simulateur"], ["methode", "help", "Méthode"]];
const KIND = { decision: "décision", execution: "exécution", dividende: "dividende", alerte: "alerte" };

let DATA = null;
let charts = [];
const ui = { journal: "all", trades: "all", query: "", sim: null, amount: 1000, monthly: 100 };

/* ---------------------------------------------------------------- outils */
// Espaces insécables à la française : jamais « 40 » en fin de ligne et « % » à la suivante.
const typo = (t) => t.replace(/ ([?!:;%€»])/g, "\u00a0$1").replace(/« /g, "«\u00a0").replace(/(\d) (\d{3})(?!\d)/g, "$1\u202f$2");
function append(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    el.append(k instanceof Node ? k : document.createTextNode(typo(String(k))));
  }
}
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
function icon(name) {
  const el = s("svg", { viewBox: "0 0 24 24", width: "20", height: "20", fill: "none", stroke: "currentColor", "stroke-width": "2",
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "ico" });
  el.innerHTML = ICONS[name] || "";   // chaînes constantes ci-dessus, jamais des données
  return el;
}
const nil = (x) => x === null || x === undefined;
const nf = (d) => new Intl.NumberFormat("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const sign = (x) => (x > 0 ? "+" : x < 0 ? "−" : "");
const num = (x, d = 0) => (nil(x) ? "—" : nf(d).format(x));
const eur = (x, d = 0) => (nil(x) ? "—" : `${nf(d).format(x)} €`);
const seur = (x, d = 2) => (nil(x) ? "—" : `${sign(x)}${nf(d).format(Math.abs(x))} €`);
const pct = (x, d = 2) => (nil(x) ? "—" : `${sign(x)}${nf(d).format(Math.abs(x))} %`);
const plain = (x, d = 1) => (nil(x) ? "—" : `${nf(d).format(x)} %`);
const tone = (x) => (nil(x) || Math.abs(x) < 1e-9 ? "flat" : x > 0 ? "up" : "down");
const chipPct = (x) => h("span", { class: `chip ${tone(x)}` }, x > 0 ? "▲" : x < 0 ? "▼" : "•", " ", pct(x));
const chip = (label, t) => h("span", { class: `chip ${t || ""}` }, label);
const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const dShort = (iso) => { if (!iso) return "—"; const [, m, d] = iso.slice(0, 10).split("-"); return `${+d} ${MOIS[+m - 1]}`; };
const dFr = (iso) => { if (!iso) return "—"; const [, m, d] = iso.slice(0, 10).split("-"); return `${d}/${m}`; };
const timeFr = (iso) => { const t = new Date(iso); return isNaN(t) ? "—" : t.toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); };
const strat = (id) => DATA.strategies.find((x) => x.id === id);
const bench = () => DATA.strategies.find((x) => x.benchmark);
const flagship = () => strat(DATA.flagship);
const ranked = () => DATA.strategies.filter((x) => !x.benchmark).sort((a, b) => a.rank - b.rank);
const soon = () => DATA.season.status === "à venir";
const label = (a) => (DATA.labels[a] || { short: a }).short;
const matches = (...f) => { const q = ui.query.trim().toLowerCase(); return !q || f.some((x) => String(x ?? "").toLowerCase().includes(q)); };
function shade(hex) { const n = parseInt(hex.slice(1), 16), f = (v) => Math.max(0, Math.round(v * 0.55)); return `rgb(${f(n >> 16)}, ${f((n >> 8) & 255)}, ${f(n & 255)})`; }
function mono(x, size) { return h("div", { class: "mono", style: { background: `linear-gradient(140deg, ${x.color}, ${shade(x.color)})`, width: size, height: size } }, x.mono); }
function card(cls, title, sub, link, ...body) {
  return h("div", { class: `card ${cls}` }, title ? h("div", { class: `card-head${link && link.classList.contains("legend") ? " wraps" : ""}` }, h("div", { class: "grow" }, h("h2", {}, title), sub ? h("div", { class: "sub" }, sub) : null), link || null) : null, body);
}
const go = (href, text) => h("a", { class: "linkbtn", href }, text);
const kv = (list) => h("div", { class: "kv" }, list.filter(Boolean).map(([k, v, t]) => h("div", {}, h("small", {}, k), h("b", { class: `num ${t || ""}` }, v))));
const note = (...t) => h("p", { class: "note" }, t);

/* ---------------------------------------------------------------- dessins */
function gauge(p, size = 300) {
  const w = size, cx = w / 2, cy = w * 0.55, r = w * 0.4, pt = (t) => [cx + r * Math.cos(Math.PI - t * Math.PI), cy - r * Math.sin(Math.PI - t * Math.PI)];
  const q = Math.max(0.001, Math.min(0.9999, p)), [x0, y0] = pt(0), [x1, y1] = pt(1), [xp, yp] = pt(q), id = "g" + Math.random().toString(36).slice(2, 7);
  return s("svg", { viewBox: `0 0 ${w} ${w * 0.62}`, width: "100%", style: `max-width:${w + 40}px`, role: "img", "aria-label": `Saison avancée à ${Math.round(p * 100)} %` },
    s("defs", {}, s("linearGradient", { id, x1: "0", y1: "0", x2: "1", y2: "0" },
      s("stop", { offset: "0", "stop-color": "#3d7bff" }), s("stop", { offset: ".55", "stop-color": "#3dd6c6" }), s("stop", { offset: "1", "stop-color": "#ffd166" }))),
    s("path", { d: `M${x0} ${y0} A${r} ${r} 0 0 1 ${x1} ${y1}`, fill: "none", stroke: "rgba(255,255,255,.1)", "stroke-width": 12, "stroke-linecap": "round" }),
    s("path", { d: `M${x0} ${y0} A${r} ${r} 0 0 1 ${xp} ${yp}`, fill: "none", stroke: `url(#${id})`, "stroke-width": 12, "stroke-linecap": "round" }),
    s("circle", { cx: xp, cy: yp, r: 10, fill: "#fff" }), s("circle", { cx: xp, cy: yp, r: 5, fill: "#3d7bff" }));
}
function spark(values, col, w = 220, h0 = 54, ref = null) {
  const all = [...values, ...(ref || [])].filter((v) => !nil(v));
  if (values.length < 3) return h("div", { class: "faint spark-empty", style: { height: h0 + "px" } }, "Courbe visible après 2 séances");
  const lo = Math.min(...all), span = Math.max(...all) - lo || 1, id = "a" + Math.random().toString(36).slice(2, 7);
  const pts = (arr) => arr.map((v, i) => `${(i / (arr.length - 1)) * w},${h0 - 4 - ((v - lo) / span) * (h0 - 8)}`).join(" ");
  return s("svg", { viewBox: `0 0 ${w} ${h0}`, width: "100%", height: h0, preserveAspectRatio: "none", "aria-hidden": "true" },
    s("defs", {}, s("linearGradient", { id, x1: "0", y1: "0", x2: "0", y2: "1" }, s("stop", { offset: "0", "stop-color": col, "stop-opacity": ".35" }), s("stop", { offset: "1", "stop-color": col, "stop-opacity": "0" }))),
    ref && ref.length > 2 ? s("polyline", { points: pts(ref), fill: "none", stroke: "#9c9c9c", "stroke-width": 1.5, "stroke-dasharray": "4 4" }) : null,
    s("polygon", { points: `0,${h0} ${pts(values)} ${w},${h0}`, fill: `url(#${id})` }), s("polyline", { points: pts(values), fill: "none", stroke: col, "stroke-width": 2, "stroke-linejoin": "round" }));
}
function lineChart(canvas, datasets, labels) {
  if (!window.Chart) { canvas.replaceWith(h("div", { class: "empty" }, "Graphique indisponible hors ligne : voir le tableau.")); return; }
  const grey = "rgba(241,243,248,.45)";
  charts.push(new Chart(canvas, { type: "line", data: { labels, datasets }, options: {
    responsive: true, maintainAspectRatio: false, animation: { duration: 500 }, interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false }, tooltip: { backgroundColor: "rgba(10,14,26,.95)", borderColor: "rgba(255,255,255,.12)", borderWidth: 1, padding: 10,
      titleColor: "#f1f3f8", bodyColor: "#c9cfdc", callbacks: { label: (c) => ` ${c.dataset.label} : ${pct(c.parsed.y)}` } } },
    scales: { x: { grid: { display: false }, ticks: { color: grey, maxTicksLimit: 7, maxRotation: 0 } },
      y: { grid: { color: "rgba(255,255,255,.06)" }, border: { display: false }, ticks: { color: grey, callback: (v) => pct(v, 1) } } },
    elements: { point: { radius: 0, hoverRadius: 5, hitRadius: 12 }, line: { tension: 0.25, borderWidth: 2 } } } }));
}
function seriesChart(list) {
  const labels = [...new Set(list.flatMap((x) => x.data.map((p) => p.d)))].sort(), box = h("div", { class: "chart-box" });
  if (labels.length < 3) { box.classList.add("sm"); box.append(h("div", { class: "empty" }, "La courbe apparaîtra après les premières séances.")); return box; }
  const canvas = h("canvas", { role: "img", "aria-label": "Évolution en % depuis le départ" });
  box.append(canvas);
  const ds = list.map((x) => {
    const m = Object.fromEntries(x.data.map((p) => [p.d, (p.v / x.cap - 1) * 100])); let last = null;
    return { label: x.label, data: labels.map((d) => (d in m ? (last = m[d]) : last)), borderColor: x.color, borderDash: x.dash ? [6, 5] : undefined, backgroundColor: x.fill ? "rgba(61,214,198,.08)" : "transparent", fill: !!x.fill };
  });
  requestAnimationFrame(() => lineChart(canvas, ds, labels.map(dFr)));
  const rows = labels.map((d, i) => h("tr", {}, h("td", {}, dFr(d)), ds.map((x) => h("td", { class: "r num" }, pct(x.data[i]))))).reverse();
  return h("div", {}, box, h("details", {}, h("summary", { class: "faint" }, "Voir le tableau"),
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Date"), list.map((x) => h("th", { class: "r" }, x.label)))), h("tbody", {}, rows)))));
}
const legend = (...items) => h("div", { class: "legend" }, items.map(([c, t]) => h("span", {}, h("i", c ? { style: { background: c } } : { class: "dash" }), t)));

/* ---------------------------------------------------------------- morceaux communs */
// Heures depuis le dernier passage du robot, calculées par le navigateur : l'alerte marche même si le robot est arrêté.
const silence = () => DATA.season.status === "terminée" ? 0 : (Date.now() - new Date(DATA.generated_at)) / 36e5;
function banner() {
  const out = [], H = DATA.health, mute = silence();
  if (mute > 36) out.push(h("div", { class: "banner warn" }, icon("shield"), h("span", {}, `Le robot n'a pas donné de nouvelles depuis ${mute < 72 ? `${Math.floor(mute)} heures` : `${Math.floor(mute / 24)} jours`}. Ces chiffres sont anciens : rien à décider avant son prochain passage.`)));
  if (soon()) out.push(h("div", { class: "banner" }, icon("clock"), h("span", {}, `Départ le ${dShort(DATA.season.start)} à 9 h, à l'ouverture de Xetra. Les premiers ordres sont prêts ; aucun n'est exécuté avant.`)));
  if (DATA.season.status === "terminée") out.push(h("div", { class: "banner" }, icon("trophy"), h("span", {}, "Saison terminée : les verdicts sont définitifs.")));
  if (!H.ok && H.errors.length) out.push(h("div", { class: "banner warn" }, icon("shield"), h("span", {}, H.errors.slice(0, 2).join(" · "))));
  return out;
}
function orderLines(x) {
  const list = (x.pending && x.pending.orders) || [];
  return h("div", { class: "orders" }, list.map((o) => {
    const m = DATA.labels[o.asset];
    return h("div", { class: "order" }, h("span", { class: `side ${o.side}` }, o.side.toLowerCase()),
      h("div", {}, h("b", {}, m.short), h("small", {}, m.product), h("small", { class: "isin" }, m.isin || "section Crypto de l'application")), h("b", { class: "num" }, eur(o.amount)));
  }));
}
function watch(keys) {
  return keys.filter((k) => DATA.trends[k]).map((k) => {
    const t = DATA.trends[k], near = Math.max(4, 100 - Math.min(100, Math.abs(t.distance_pct) * 8));
    return h("div", { class: "watch" }, h("div", { class: "watch-top" }, h("b", {}, t.short), chip(t.on ? "Tendance bonne" : "En attente", t.on ? "up" : "warn")),
      h("div", { class: "meter", role: "img", "aria-label": `${Math.abs(t.distance_pct)} % avant le signal` }, h("i", { style: { width: `${near}%`, background: t.on ? "var(--up)" : "var(--warn)" } })),
      h("small", {}, t.on ? `Sortie si ça baisse encore de ${num(Math.abs(t.distance_pct), 1)} %` : `Entrée si ça monte encore de ${num(Math.abs(t.distance_pct), 1)} %`));
  });
}
function leaderboard() {
  const rows = [...ranked(), bench()], max = Math.max(0.5, ...rows.map((r) => Math.abs(r.net_pct || 0)));
  return h("div", { class: "board" }, rows.map((r) => {
    const v = r.net_pct || 0, w = (Math.abs(v) / max) * 50;
    return h("a", { class: "row" + (r.benchmark ? " ref" : ""), href: `#/strategie/${r.id}` }, h("span", { class: "rank" }, r.benchmark ? "—" : r.rank), mono(r), h("span", { class: "name" }, r.name),
      h("div", { class: "bar", role: "img", "aria-label": `${r.name} ${pct(v)}` }, h("span", { class: "zero" }), h("i", { style: { left: v >= 0 ? "50%" : `${50 - w}%`, width: `${Math.max(w, 0.6)}%`, background: r.color } })),
      h("span", { class: `val num ${tone(v)}` }, pct(v)));
  }));
}
function timeline(items) {
  return h("div", { class: "timeline" }, items.map((j) => h("div", { class: `ev ${j.kind}` }, h("time", {}, timeFr(j.ts)), h("span", { class: "pt", style: { background: (strat(j.strategy) || {}).color || "#9c9c9c" } }),
    h("div", {}, h("b", {}, j.strategy_name), h("span", { class: "kind" }, KIND[j.kind] || j.kind), h("p", {}, j.text)))));
}
function tradesTable(list) {
  return h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, ["Date", "Stratégie", "Sens", "Actif", "ISIN"].map((t) => h("th", {}, t)), ["Montant", "Prix", "Résultat", "Impôt"].map((t) => h("th", { class: "r" }, t)), h("th", {}, "Prix utilisé"))),
    h("tbody", {}, list.map((t) => h("tr", {}, h("td", {}, dFr(t.date)), h("td", {}, h("span", { style: { color: (strat(t.strategy) || {}).color } }, "● "), t.strategy_name), h("td", {}, h("span", { class: `side ${t.side}` }, t.side.toLowerCase())),
      h("td", {}, h("b", {}, t.short)), h("td", { class: "faint" }, t.isin || "—"), h("td", { class: "r num" }, eur(t.amount, 2)), h("td", { class: "r num" }, t.price ? eur(t.price, 2) : "—"),
      h("td", { class: `r num ${tone(t.result)}` }, nil(t.result) ? "—" : seur(t.result)), h("td", { class: "r num" }, t.tax ? eur(t.tax, 2) : "—"), h("td", { class: "wrap" }, t.source))))));
}

function tradeCards(list, withName = true) {   // version téléphone du registre des ordres
  return h("div", { class: "orders" }, list.map((t) => h("div", { class: "order" }, h("span", { class: `side ${t.side}` }, t.side.toLowerCase()),
    h("div", {}, h("b", {}, t.short), h("small", {}, `${withName ? t.strategy_name + " · " : ""}${dFr(t.date)}${t.price ? ` · à ${eur(t.price, 2)}` : ""}`)),
    h("div", { class: "r" }, h("b", { class: "num" }, eur(t.amount)), nil(t.result) ? null : h("small", { class: `num ${tone(t.result)}` }, `${seur(t.result)}${t.tax ? `, impôt ${eur(t.tax, 2)}` : ""}`)))));
}

/* ---------------------------------------------------------------- vues */
function viewOverview() {
  const f = flagship(), b = bench(), S = DATA.season;
  const hero = h("div", { class: "card span-5" },
    h("div", { class: "card-head" }, h("div", {}, h("h2", {}, f.name), h("div", { class: "sub" }, `Portefeuille principal · ${eur(f.capital)} fictifs, marché réel`)), go(`#/strategie/${f.id}`, "Détail")),
    h("div", { class: "gauge-wrap" }, gauge((S.progress_pct || 0) / 100), h("div", { class: "gauge-center" }, h("div", { class: "label" }, soon() ? `Départ le ${dShort(S.start)}` : `Jour ${S.day} sur ${S.days_total}`),
      h("div", { class: "huge num" }, eur(f.equity)), h("div", { style: { marginTop: "8px" } }, chipPct(f.pnl_pct)))),
    h("div", { class: "gauge-ends" }, h("span", {}, dShort(S.start)), h("span", {}, dShort(S.end))),
    h("div", { class: "tiles" }, h("div", { class: "tile primary" }, h("b", { class: "num" }, pct(f.net_pct)), h("span", {}, "net d'impôts si vendu")),
      h("div", { class: "tile" }, h("b", { class: "num" }, pct(b.pnl_pct)), h("span", {}, "S&P 500 gardé")), h("div", { class: "tile" }, h("b", { class: "num" }, f.orders), h("span", {}, "ordres passés"))));
  const ready = f.pending && f.pending.orders.length;
  const todo = card("span-7", ready ? `Ordres prêts pour le ${dShort(f.pending.eligible)}` : "Ce soir : rien à faire", ready ? `Ce que ${f.name} va acheter ou vendre à 9 h, à l'ouverture` : `${f.name} garde ses lignes. Un message Telegram part dès que ça change.`, null,
    ready ? orderLines(f) : null, h("div", { class: "watch-title" }, "Les signaux surveillés chaque soir"), h("div", { class: "watches" }, watch(["sp500", "bitcoin"])));
  const board = card("span-7", "Classement", "Gain net : frais payés et impôt italien déduit, comme si tout était vendu", go("#/classement", "Tout voir"), leaderboard());
  const A = DATA.assets.filter((a) => !a.id.endsWith("x2")), pick = [...A.slice(0, 4), ...A.slice(-3)];
  const assets = card("span-5", "Actifs du moment", "Les plus forts, puis les plus faibles", go("#/actifs", "Tous"), h("div", { class: "mini-assets" }, pick.map((a) => h("a", { href: "#/actifs", class: "ma" }, h("b", {}, a.short), lights(a), chip(a.label, a.tone)))));
  const evo = card("span-12 static", `${f.name} contre le S&P 500 gardé`, "Variation depuis le départ, en %", legend(["#3dd6c6", f.name], [null, "S&P 500 gardé"]),
    seriesChart([{ label: f.name, data: f.series, cap: f.capital, color: "#3dd6c6", fill: true }, { label: "S&P 500 gardé", data: b.series, cap: b.capital, color: "#9c9c9c", dash: true }]));
  const dec = card("span-6", "Dernières décisions", "Pourquoi chaque stratégie agit", go("#/journal", "Journal"), DATA.journal.length ? timeline(DATA.journal.filter((j) => j.kind !== "execution").slice(0, 4)) : h("div", { class: "empty" }, "Aucune décision pour l'instant."));
  const tr = DATA.trades.filter((t) => t.side !== "TIMBRE").slice(0, 6);
  const ord = card("span-6", "Derniers ordres", "Exécutés aux prix réels de Xetra", go("#/ordres", "Tous"), tr.length ? tradeCards(tr) : h("div", { class: "empty" }, `Premiers ordres le ${dShort(S.start)} à 9 h.`));
  const last = (DATA.attacks || [])[0];
  const hit = last ? card("span-12", "Dernière attaque contre le projet", `${dFr(last.date)} · on cherche exprès ce qui peut le faire échouer`, go("#/attaques", `Les ${DATA.attacks.length}`), h("div", { class: "attack-head" }, h("b", {}, last.title), attackChip(last)), note(last.result)) : null;
  return [banner(), h("div", { class: "grid" }, hero, todo, board, assets, evo, dec, ord, hit)];
}

function verdictChip(x) { const v = x.verdict || {}; return chip(v.label, v.tone); }
function viewLeaderboard() {
  const b = bench(), ref = b.series.map((p) => p.v);
  const cards = [...ranked(), b].map((x) => h("div", { class: "card strat-card" },
    h("div", { class: "strat-top" }, mono(x), h("div", { class: "who" }, h("b", {}, x.name), h("small", {}, `Risque ${x.risk}`)), x.benchmark ? null : chip(`${x.rank}${x.rank === 1 ? "er" : "e"}`, x.rank === 1 ? "up" : "blue")),
    h("div", { class: "strat-num" }, h("div", {}, h("div", { class: "big num" }, eur(x.equity)), h("div", { style: { marginTop: "6px" } }, chipPct(x.pnl_pct))), verdictChip(x)),
    h("div", { class: "pills" }, h("div", { class: "pill" }, h("small", {}, "Net d'impôts"), h("b", { class: `num ${tone(x.net_pct)}` }, pct(x.net_pct))), h("div", { class: "pill" }, h("small", {}, "Pire baisse"), h("b", { class: "num" }, pct(x.max_dd_pct, 1))), h("div", { class: "pill" }, h("small", {}, "Ordres"), h("b", { class: "num" }, x.orders))),
    spark(x.series.map((p) => p.v), x.color, 220, 54, x.benchmark ? null : ref), h("div", { class: "pitch" }, x.pitch), h("a", { class: "cta", href: `#/strategie/${x.id}` }, "Voir le détail")));
  return [h("div", { class: "section-title" }, h("h1", {}, "Classement"), h("span", { class: "faint" }, "Trié par gain net. Pointillés : le S&P 500 gardé")), banner(), h("div", { class: "assets wide" }, cards)];
}

function rangeBar(z, cur) {
  const lo = Math.min(z[0], cur, -1) * 1.25, hi = Math.max(z[1], cur, 1) * 1.25, X = (v) => `${((v - lo) / (hi - lo)) * 100}%`;
  return h("div", { class: "range" }, h("div", { class: "track" }), h("div", { class: "band", style: { left: X(z[0]), width: `calc(${X(z[1])} - ${X(z[0])})` } }), h("div", { class: "mark", style: { left: X(cur) } }),
    h("span", { class: "lbl", style: { left: X(z[0]) } }, pct(z[0], 1)), h("span", { class: "lbl", style: { left: X(z[1]) } }, pct(z[1], 1)));
}
function yearsTable(x) {
  const H = x.history, B = bench().history;
  if (!H || !H.yearly || !B) return null;
  const rows = Object.entries(H.yearly).reverse().map(([y, v]) => h("tr", {}, h("td", {}, y), h("td", { class: `r num ${tone(v)}` }, pct(v, 1)), x.benchmark ? null : h("td", { class: `r num ${tone(B.yearly[y])}` }, pct(B.yearly[y], 1))));
  return h("details", {}, h("summary", { class: "faint" }, "Année par année, frais et impôts des ventes déduits"), h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Année"), h("th", { class: "r" }, x.name), x.benchmark ? null : h("th", { class: "r" }, "S&P 500 gardé"))), h("tbody", {}, rows))));
}
function viewStrategy(id) {
  const x = strat(id);
  if (!x) return h("div", { class: "empty" }, "Stratégie inconnue.");
  const b = bench(), v = x.verdict || { checks: [] }, H = x.history;
  const head = h("div", { class: "card span-12 static" }, h("div", { class: "strat-top" }, mono(x, "54px"), h("div", { class: "who" }, h("b", { style: { fontSize: "20px" } }, x.name), h("small", {}, `Risque ${x.risk}`)),
    h("div", { style: { textAlign: "right" } }, h("div", { class: "big num" }, eur(x.equity)), chipPct(x.pnl_pct))), h("p", { class: "note", style: { fontSize: "13px" } }, x.pitch));
  const ver = v.checks.length ? card("span-7", v.final ? "Verdict final" : "Verdict en construction", v.final ? "Règles fixées avant le départ" : `Verdict définitif le ${dShort(DATA.season.end)}, avec des règles fixées avant le départ`, verdictChip(x),
    h("div", { class: "checks" }, v.checks.map((c) => h("div", { class: "check" }, h("span", { class: `tick ${c.ok === null ? "" : c.ok ? "ok" : c.mid ? "mid" : "ko"}`, "aria-label": c.ok === null ? "sans avis" : c.ok ? "réussi" : c.mid ? "partiel" : "raté" }, c.info ? "i" : c.ok === null ? "?" : c.ok ? "✓" : c.mid ? "~" : "✕"), h("div", {}, h("b", {}, c.title), h("p", {}, c.text)))))) : null;
  const nums = card(v.checks.length ? "span-5" : "span-12", "Chiffres clés", "En euros, à la dernière clôture", null, kv([["Net si tout est vendu", `${eur(x.net, 2)} (${pct(x.net_pct)})`, tone(x.net_pct)], ["Face au S&P 500 gardé", x.benchmark ? "—" : pct(x.vs_bench), tone(x.vs_bench)], ["Investi", plain(x.invested_pct, 0)],
    ["Sur le compte rémunéré", eur(x.waiting)], ["Frais payés", eur(x.fees, 2)], ["Impôts retenus", eur(x.taxes, 2)], ["Impôt si tout est vendu", eur(x.latent_tax, 2)], ["Pire baisse", pct(x.max_dd_pct, 1)]]));
  const pend = x.pending && x.pending.orders.length ? card("span-12", `Ordres prêts pour le ${dShort(x.pending.eligible)}`, "Montants calculés avec les dernières clôtures", null, orderLines(x)) : null;
  const pos = card("span-7", "Ce qu'elle détient", null, go(`#/simulateur/${x.id}`, "Avec mon montant"), x.positions.length ? h("div", { class: "orders" }, x.positions.map((p) => h("div", { class: "order" }, h("b", { class: "num wt" }, plain(p.weight_pct, 0)),
    h("div", {}, h("b", {}, p.short), h("small", {}, p.product), h("small", { class: "isin" }, p.isin || "section Crypto de l'application")), h("div", { class: "r" }, h("b", { class: "num" }, eur(p.value)), h("small", { class: `num ${tone(p.pnl)}` }, `${seur(p.pnl)} (${pct(p.pnl_pct)})`))))) : null,
    x.waiting >= 1 ? h("div", { class: "order" }, h("b", { class: "num wt" }, plain(x.equity ? (x.waiting / x.equity) * 100 : 0, 0)), h("div", {}, h("b", {}, "Compte rémunéré"), h("small", {}, "Argent en attente, aucun ordre à passer")), h("b", { class: "num" }, eur(x.waiting))) : null);
  const sig = x.watch.length ? card("span-5", "Ce qui la fera bouger", "Moyenne des 200 dernières séances, avec une marge", null, h("div", { class: "watches one" }, watch(x.watch)))
    : x.ai ? card("span-5", "Le raisonnement de l'IA", `${x.ai.model || ""} · ${x.ai.news_count || 0} titres de presse lus`, null, note(x.ai.summary), x.ai.main_risk ? note(h("b", {}, "Risque principal : "), x.ai.main_risk) : null) : null;
  const h2 = H && H.horizon ? H.horizon["252"] : null;
  const past = H ? card("span-12", "Son passé, rejoué avec les mêmes règles", `Du ${dFr(H.from)}/${H.from.slice(0, 4)} au ${dFr(H.to)}/${H.to.slice(0, 4)}, en euros, frais et impôts italiens déduits`, null,
    kv([["Gain net par an", pct(H.net_cagr, 1), tone(H.net_cagr)], ["Pire baisse", pct(H.max_dd, 1), "down"], ["Pire année", `${pct(H.worst_year.pct, 1)} (${H.worst_year.year})`], ["Meilleure année", `${pct(H.best_year.pct, 1)} (${H.best_year.year})`], ["12 mois gagnants", `${num(H.months12_positive)} % du temps`], ["Ordres par an", num(H.orders_per_year, 1)], H.since_2018 ? ["Depuis 2018 seulement", `${pct(H.since_2018.net_cagr, 1)} par an`] : null,
      H.five && !nil(H.five.ahead) ? ["Devant le S&P 500 sur 5 ans", `${H.five.ahead} fois sur 100`] : null, H.five ? ["Pire période de 5 ans", `${pct(H.five.worst, 1)} par an`, tone(H.five.worst)] : null, H.bubble ? ["Bulle de 2000", pct(H.bubble.max_dd, 1), "down"] : null,
      H.one_day ? ["Krach d'un seul jour (1987)", pct(H.one_day, 1), "down"] : null, H.weekend ? ["Ordres le lundi seulement", `${pct(H.weekend.net_cagr, 1)} par an, chute ${pct(H.weekend.max_dd, 0)}`] : null]),
    h2 && !x.benchmark ? [h("h3", { class: "h3" }, "À quoi s'attendre sur un an"), rangeBar([h2.p10, h2.p90], x.pnl_pct || 0), note(`8 fois sur 10, elle a fini entre ${pct(h2.p10, 1)} et ${pct(h2.p90, 1)} ; gagnante ${h2.positive} % du temps ; pire cas ${pct(h2.worst, 1)}. Trait blanc : la saison en cours. Le passé ne garantit pas la suite.`)] : null, yearsTable(x)) : null;
  const chart = card("span-12 static", "Évolution en %", null, x.benchmark ? null : legend([x.color, x.name], [null, "S&P 500 gardé"]), seriesChart(x.benchmark ? [{ label: x.name, data: x.series, cap: x.capital, color: x.color }] : [{ label: x.name, data: x.series, cap: x.capital, color: x.color }, { label: "S&P 500 gardé", data: b.series, cap: b.capital, color: "#9c9c9c", dash: true }]));
  const js = DATA.journal.filter((j) => j.strategy === id).slice(0, 10), ts = DATA.trades.filter((t) => t.strategy === id).slice(0, 20);
  return [h("div", { class: "section-title" }, go("#/classement", "← Classement")), h("div", { class: "grid" }, head, ver, nums, pend, pos, sig, chart, past, x.flagship ? goldCard() : null,
    card("span-12", "Décisions", null, null, js.length ? timeline(js) : h("div", { class: "empty" }, "Aucune décision.")), ts.length ? card("span-12", "Ordres", null, null, tradeCards(ts, false)) : null)];
}
function goldCard() {
  return card("span-12", "Pourquoi garder de l'or, même quand il baisse ?", null, null, note("Parce qu'il ne bouge pas comme les actions. Sur vingt ans, garder l'or en permanence a amorti les krachs, alors que l'acheter et le vendre au fil des tendances a fait perdre du gain et payé plus d'impôts. Il ne protège pas à coup sûr : si l'or ne rapportait plus rien, le gain passé du portefeuille serait tombé d'environ 10,5 % à 7 % par an."));
}

function lights(a) { return h("span", { class: "lights" }, a.lights.map((l) => h("i", { class: l.ok === null ? "" : l.ok ? "ok" : "ko", title: `${l.title} : ${pct(l.value, 1)}` }))); }
function viewAssets() {
  const list = DATA.assets.filter((a) => matches(a.short, a.long, a.product, a.isin));
  const cards = list.map((a) => h("div", { class: "card asset" }, h("div", { class: "card-head" }, h("div", {}, h("h2", {}, a.short), h("div", { class: "sub" }, a.long)), chip(a.label, a.tone)),
    h("div", { class: "lamps" }, a.lights.map((l) => h("div", { class: "lamp" }, h("i", { class: l.ok === null ? "" : l.ok ? "ok" : "ko" }), h("small", {}, l.title), h("b", { class: `num ${tone(l.value)}` }, pct(l.value, 1))))),
    a.spark && a.spark.length > 2 ? spark(a.spark, a.tone === "down" ? "#f87171" : a.tone === "warn" ? "#fbbf24" : "#34d399", 220, 44) : null,
    nil(a.season_1000) ? null : h("div", { class: "season" }, h("small", {}, `1 000 € placés le ${dShort(DATA.season.start)}`), h("b", { class: `num ${tone(a.season_1000 - 1000)}` }, `${eur(a.season_1000, 2)} net`)),
    h("dl", { class: "buy" }, h("dt", {}, "Produit"), h("dd", {}, a.product), h("dt", {}, "ISIN"), h("dd", { class: "isin" }, a.isin || "acheté en direct, sans ISIN"), h("dt", {}, "Prix"), h("dd", {}, a.price ? `${eur(a.price, a.price > 1000 ? 0 : 2)} · 12 mois en euros ${pct(a.year_eur_pct, 1)}` : "—"),
      a.history ? [h("dt", {}, `Depuis ${a.history.from.slice(0, 4)}`), h("dd", {}, `${pct(a.history.net_cagr, 1)} par an net, pire baisse ${pct(a.history.max_dd, 0)}`)] : null, h("dt", {}, "Impôt"), h("dd", {}, a.tax_label))));
  return [h("div", { class: "section-title" }, h("h1", {}, "Actifs"), h("span", { class: "faint" }, "Tout est au catalogue italien de Trade Republic")),
    h("div", { class: "card static", style: { marginBottom: "16px" } }, note(h("b", {}, "Trois feux par actif. "), "Tendance : au-dessus de sa moyenne des 200 dernières séances. 12 mois : fait mieux que le compte rémunéré. 3 mois : en hausse. Les feux sont lus sur l'indice en dollars, sans levier, pour ne pas confondre la force de l'actif avec celle du dollar."),
      note("Un actif fort aujourd'hui peut faiblir demain : ces feux décrivent le présent, ils ne prédisent pas la suite.")),
    h("div", { class: "assets wide" }, cards)];
}

function viewSimulator(id) {
  if (id && strat(id)) ui.sim = id;
  const x = strat(ui.sim || DATA.flagship), out = h("div", {});
  const draw = () => {
    const amount = Math.max(0, Number(ui.amount) || 0), model = x.model || [], fees = model.filter((m) => m.asset !== "cash").length * DATA.settings.fee;
    const rows = model.map((m) => {
      const L = DATA.labels[m.asset], value = amount * m.w, cash = m.asset === "cash";
      return h("div", { class: "order" }, h("b", { class: "num wt" }, plain(m.w * 100, 0)), h("div", {}, h("b", {}, L.short), h("small", {}, cash ? "Reste sur le compte, aucun ordre" : L.product), cash ? null : h("small", { class: "isin" }, L.isin || "section Crypto de l'application")),
        h("div", { class: "r" }, h("b", { class: "num" }, eur(value, value < 100 ? 2 : 0)), !cash && value > 0 && value < 25 ? h("small", { class: "down" }, "trop petit") : null));
    });
    out.replaceChildren(...[model.length ? h("div", { class: "orders" }, rows) : h("div", { class: "empty" }, "Cette stratégie n'a pas encore pris sa première décision."),
      model.length ? h("div", { class: "sim-foot" }, kv([["Frais d'entrée", eur(fees, 2)], ["Soit", amount ? plain((fees / amount) * 100, 2) : "—"], ["Ordres par an (passé)", x.history ? num(x.history.orders_per_year, 1) : "inconnu"]]),
        amount && fees / amount > 0.01 ? note("Avec ce montant, les frais d'entrée dépassent 1 % : ils pèsent lourd au départ.") : null) : null].filter(Boolean));
  };
  const input = h("input", { type: "number", inputmode: "decimal", min: "0", step: "50", value: ui.amount, "aria-label": "Montant en euros", oninput: (e) => { ui.amount = e.target.value; draw(); } });
  draw();
  return [h("div", { class: "section-title" }, h("h1", {}, "Simulateur"), h("span", { class: "faint" }, "Ce que donne une stratégie avec un autre montant")),
    h("div", { class: "filters" }, DATA.strategies.map((y) => h("button", { class: y.id === x.id ? "on" : "", onclick: () => { ui.sim = y.id; if (location.hash.split("/")[2]) location.hash = "#/simulateur"; else render(); } }, y.name))),
    h("div", { class: "grid" }, card("span-7 static", x.name, "Répartition visée aujourd'hui", null, h("label", { class: "amount" }, h("span", {}, "Montant"), input, h("span", {}, "€")), out),
      card("span-5", "À lire avant", null, null, note("C'est la photo de la stratégie simulée, pas un conseil personnalisé : la décision d'investir, et le montant, restent les tiens."),
        note(`Conditions simulées : ${eur(DATA.settings.fee)} par ordre, ${num(DATA.settings.slip_etf, 2)} % d'écart de prix (${num(DATA.settings.slip_btc, 1)} % sur le bitcoin). Dans l'application, on cherche le produit par son ISIN.`), x.history ? note(`Dans le passé, sa pire baisse a été de ${pct(x.history.max_dd, 0)} : 1 000 € seraient descendus vers ${eur(1000 * (1 + x.history.max_dd / 100))} avant de remonter.`) : note("Pas d'historique pour cette stratégie : prudence.")), planCard(x))];
}

// Plan d'épargne : le même montant chaque mois pendant 5 ans, rejoué à toutes les dates de départ possibles.
function planCard(x) {
  const P = x.history && x.history.plan, R = bench().history && bench().history.plan;
  if (!P || !R) return card("span-12 static", "Et si tu ajoutes chaque mois ?", null, null, note("Pas assez de passé pour répondre honnêtement avec cette stratégie."));
  const box = h("div", {});
  const draw = () => {
    const m = Math.max(0, Number(ui.monthly) || 0), paid = m * P.deposits;
    const row = (n, q, c) => h("tr", { class: c || "" }, h("td", {}, n), [q.worst, q.median, q.best].map((k) => h("td", { class: `r num ${tone(k - 1)}` }, eur(paid * k))));
    box.replaceChildren(...[kv([["Versé en 5 ans", eur(paid)], ["Récupéré le plus souvent", eur(paid * P.median), tone(P.median - 1)], ["Récupéré dans le pire cas", eur(paid * P.worst), tone(P.worst - 1)], ["Départs perdants", `${P.lost} sur 100`]]),
      x.benchmark ? null : h("div", { class: "table-wrap" }, h("table", { class: "tight" }, h("thead", {}, h("tr", {}, h("th", {}, "Après 5 ans"), h("th", { class: "r" }, "Pire"), h("th", { class: "r" }, "Souvent"), h("th", { class: "r" }, "Mieux"))), h("tbody", {}, row(x.name, P), row("S&P 500 gardé", R, "faint")))),
      m > 0 && m < 25 ? note("Sous 25 € par mois, le moindre ordre à 1 € pèse lourd : ces montants sont un peu trop beaux.") : null].filter(Boolean));
  };
  draw();
  return card("span-12 static", "Et si tu ajoutes chaque mois ?", `${P.n} départs différents rejoués depuis fin 2005, tout vendu et impôts payés à la fin`, null,
    h("label", { class: "amount" }, h("span", {}, "Par mois"), h("input", { type: "number", inputmode: "decimal", min: "0", step: "10", value: ui.monthly, "aria-label": "Versement mensuel en euros", oninput: (e) => { ui.monthly = e.target.value; draw(); } }), h("span", {}, "€")), box,
    note("Compté comme un plan d'épargne Trade Republic : achats sans frais d'ordre, 1 € quand la règle change. C'est du passé, pas une promesse."));
}

const filterBar = (key) => h("div", { class: "filters" }, [["all", "Toutes"], ...DATA.strategies.map((x) => [x.id, x.name])].map(([v, l]) => h("button", { class: ui[key] === v ? "on" : "", onclick: () => { ui[key] = v; render(); } }, l)));
function viewTrades() {
  const list = DATA.trades.filter((t) => (ui.trades === "all" || t.strategy === ui.trades) && matches(t.short, t.strategy_name, t.side, t.isin));
  return [h("div", { class: "section-title" }, h("h1", {}, "Ordres"), h("span", { class: "faint" }, "Prix réels d'ouverture de Xetra")), banner(), filterBar("trades"), h("div", { class: "card static" }, list.length ? [h("div", { class: "only-wide" }, tradesTable(list)), h("div", { class: "only-phone" }, tradeCards(list))] : h("div", { class: "empty" }, soon() ? `Premiers ordres le ${dShort(DATA.season.start)} à 9 h.` : "Aucun ordre."))];
}
function viewJournal() {
  const list = DATA.journal.filter((j) => (ui.journal === "all" || j.strategy === ui.journal) && matches(j.text, j.strategy_name, j.kind));
  return [h("div", { class: "section-title" }, h("h1", {}, "Journal"), h("span", { class: "faint" }, "Chaque décision, expliquée et datée")), filterBar("journal"), h("div", { class: "card static" }, list.length ? timeline(list) : h("div", { class: "empty" }, "Rien à afficher."))];
}

function viewMethod() {
  const S = DATA.settings, P = DATA.past, tested = DATA.strategies.filter((x) => x.history).sort((a, b) => b.history.net_cagr / -b.history.max_dd - a.history.net_cagr / -a.history.max_dd);
  const worst = (y) => Math.min(y.max_dd, y.bubble ? y.bubble.max_dd : 0);
  const row = (n, y, o, c) => h("tr", { class: c || "" }, h("td", {}, n), h("td", { class: `r num ${tone(y.net_cagr)}` }, pct(y.net_cagr, 1)), h("td", { class: "r num" }, pct(worst(y), 0)), h("td", { class: "r num" }, y.five && !nil(y.five.ahead) ? `${y.five.ahead} %` : "—"));
  return [h("div", { class: "section-title" }, h("h1", {}, "Méthode"), h("span", { class: "faint" }, "Comment les chiffres sont produits")), h("div", { class: "grid" },
    card("span-6", "Comment ça marche", null, null, h("ol", { class: "steps" },
      h("li", {}, h("b", {}, "Argent fictif, marché réel. "), `Chaque stratégie reçoit ${eur(S.capital)} fictifs. Les prix sont ceux de Xetra, jour après jour.`),
      h("li", {}, h("b", {}, "Le soir, elle décide. "), "Après la clôture de Wall Street, elle regarde le marché et choisit de garder, d'acheter ou de vendre."),
      h("li", {}, h("b", {}, "Le lendemain à 9 h, elle exécute. "), "Au vrai prix d'ouverture, avec les frais. Si un prix manque, rien n'est exécuté : aucun chiffre n'est inventé."),
      h("li", {}, h("b", {}, "À la fin, on tranche. "), `Le ${dShort(DATA.season.end)}, chaque stratégie reçoit son verdict. Son passé répond à deux questions : rapporte-t-elle plus que le S&P 500 gardé, et protège-t-elle dans les krachs ? Le direct vérifie seulement qu'elle se comporte normalement : même sur un an, la meilleure stratégie de vingt ans n'arrive en tête que 17 fois sur 100.`),
      h("li", {}, h("b", {}, "Les gérants IA passent un examen. "), "Ils n'ont pas de passé. Pour être retenus, ils doivent battre le S&P 500 gardé et 95 portefeuilles sur 100 tirés au sort."))),
    card("span-6", "Les conditions simulées", "Celles d'un compte Trade Republic en Italie", null, kv([["Frais", `${eur(S.fee)} par ordre`], ["Écart de prix", `${num(S.slip_etf, 2)} %`], ["Écart sur le bitcoin", `${num(S.slip_btc, 1)} %`], ["Impôt sur les gains d'ETF", `${num(S.tax_etf)} %`], ["Impôt sur le bitcoin", `${num(S.tax_btc)} %`], ["Timbre", "0,2 % par an"]]),
      note("L'argent en attente suit le rendement réel d'un ETF monétaire en euros (XEON), proche du taux que verse le compte. L'or est un ETC : ses gains peuvent effacer d'anciennes pertes, contrairement aux ETF.")),
    card("span-12 static", "Ce que montre le passé", P.from ? `De fin ${P.from.slice(0, 4)} à fin ${P.to.slice(0, 4)}, en euros, frais et impôts italiens déduits (bitcoin compté depuis 2018 seulement). Pire chute : bulle Internet de 2000 comprise` : null, null,
      h("div", { class: "table-wrap" }, h("table", { class: "tight" }, h("thead", {}, h("tr", {}, h("th", {}, "Stratégie"), h("th", { class: "r" }, "Net par an"), h("th", { class: "r" }, "Pire chute"), h("th", { class: "r" }, "Devant le S&P sur 5 ans"))),
        h("tbody", {}, tested.map((x) => row(h("a", { href: `#/strategie/${x.id}` }, h("span", { style: { color: x.color } }, "● "), x.name), x.history, x.history.orders_per_year)), P.retired.filter((r) => !nil(r.net_cagr)).map((r) => row([r.name, h("span", { class: "faint" }, " (retirée)")], r, r.orders_per_year, "faint"))))),
      note("La leçon : en Italie, acheter et vendre souvent coûte cher, car chaque gain d'ETF vendu paie 26 % et une perte ne l'efface jamais. Les stratégies gardées bougent peu. ", h("b", {}, "Tendance 8 actifs"), " et ", h("b", {}, "Double momentum"), ", de la première saison, ont été retirées pour cette raison."),
      note("Ces résultats supposent des ordres passés le lendemain du signal et un passé favorable aux actions américaines et à l'or. Un krach en un seul jour, comme en 1987, ne laisserait à aucune règle le temps de sortir. Rien n'est garanti pour 2027.")),
    card("span-12", "Pour aller plus loin", null, null, h("div", { class: "filters" }, go("#/attaques", "Carnet des attaques"), go("#/ordres", "Tous les ordres"), go("#/journal", "Journal des décisions"), go("#/sante", "Santé du système")), note("Simulation pédagogique, pas un conseil d'investissement. Sorel Capital n'est pas un conseiller financier agréé.")))];
}

const attackChip = (a) => chip(a.status, { "réparée": "up", "a résisté": "blue", "ouverte": "warn" }[a.status] || "");
function viewAttacks() {
  const A = DATA.attacks || [], n = (st) => A.filter((a) => a.status === st).length;
  return [h("div", { class: "section-title" }, h("h1", {}, "Attaques"), h("span", { class: "faint" }, "On cherche exprès ce qui peut faire échouer le projet")), h("div", { class: "grid" },
    card("span-12", "Bilan des attaques", "Le projet est attaqué régulièrement, sous un angle nouveau à chaque fois, sur de vraies données", null, kv([["Attaques menées", A.length], ["Failles réparées", n("réparée"), "up"], ["Attaques repoussées", n("a résisté")], ["Encore ouvertes", n("ouverte"), n("ouverte") ? "down" : ""], ["Limites connues", n("limite connue")]]),
      note("Pendant la saison, les stratégies et les règles ne bougent plus, sinon le test ne prouverait rien. Une nouvelle stratégie peut entrer le 1er avril, le 1er juillet ou le 1er octobre, avec son propre départ.")),
    A.map((a) => card("span-6", a.title, `${dFr(a.date)} · gravité ${a.level}`, attackChip(a), h("div", { class: "attack" }, h("p", {}, h("b", {}, "L'attaque. "), a.attack), h("p", {}, h("b", {}, "Le résultat. "), a.result), h("p", {}, h("b", {}, "La suite. "), a.action)))))];
}

function viewHealth() {
  const H = DATA.health, S = DATA.settings, got = Object.values(H.products).filter(Boolean), last = got.slice().sort().pop();
  const runs = H.runs.map((r) => h("tr", {}, h("td", {}, timeFr(r.ts)), h("td", {}, chip(r.ok ? "ok" : "à voir", r.ok ? "up" : "warn")), h("td", { class: "r num" }, r.orders ?? "—"), h("td", { class: "r num" }, `${num(r.duration_s, 0)} s`), h("td", { class: "wrap" }, (r.errors || []).join(" · ") || r.error || "")));
  return [h("div", { class: "section-title" }, h("h1", {}, "Santé du système"), chip(H.ok ? "● tout fonctionne" : "● à surveiller", H.ok ? "up" : "warn")), banner(), h("div", { class: "grid" },
    card("span-12", "Exécution", null, null, kv([["Dernière exécution", timeFr(H.last_run)], ["Exécutions", H.runs_total], ["Programme", H.schedule], ["Produits cotés reçus", `${got.length}/${Object.keys(H.products).length} · ${dFr(last)}`], ["Dernier message Telegram", H.telegram ? `${H.telegram.status} (${timeFr(H.telegram.ts)})` : "—"], ["Journées recoupées heure par heure", H.repaired.length ? H.repaired.map(dFr).join(", ") : "aucune"]]),
      note("Chaque cotation européenne est comparée à ses échanges heure par heure. Quand la source laisse un trou ou affiche une journée fausse, la journée est reconstituée à partir des vrais échanges."), S.repo_url ? h("div", { class: "filters" }, h("a", { href: `${S.repo_url}/actions/workflows/sorel.yml`, target: "_blank", rel: "noopener", class: "linkbtn" }, "Lancer une exécution (GitHub)"), h("a", { href: S.repo_url, target: "_blank", rel: "noopener", class: "linkbtn" }, "Code et historique complet")) : null),
    card("span-12 static", "Dernières exécutions", null, null, runs.length ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Quand"), h("th", {}, "État"), h("th", { class: "r" }, "Ordres"), h("th", { class: "r" }, "Durée"), h("th", {}, "Remarques"))), h("tbody", {}, runs))) : h("div", { class: "empty" }, "Aucune exécution.")))];
}

/* ---------------------------------------------------------------- navigation et rendu */
const VIEWS = { vue: viewOverview, classement: viewLeaderboard, strategie: viewStrategy, actifs: viewAssets, simulateur: viewSimulator, ordres: viewTrades, journal: viewJournal, methode: viewMethod, attaques: viewAttacks, sante: viewHealth };
function route() { const p = location.hash.replace(/^#\/?/, "").split("/"); return { name: VIEWS[p[0]] ? p[0] : "vue", arg: p[1] }; }
function render(keep) {
  if (!DATA) return;
  charts.forEach((c) => c.destroy()); charts = [];
  const r = route();
  document.getElementById("view").replaceChildren(...[VIEWS[r.name](r.arg)].flat(Infinity).filter(Boolean));
  const active = r.name === "strategie" ? "classement" : ["ordres", "journal", "sante"].includes(r.name) && !document.querySelector(`.rail [data-route="${r.name}"]`) ? "methode" : r.name;
  document.querySelectorAll("[data-route]").forEach((a) => a.classList.toggle("active", a.dataset.route === active));
  if (keep !== true) window.scrollTo(0, 0);
}
function chrome() {
  document.getElementById("rail").replaceChildren(...NAV.map(([r, i, l]) => h("a", { href: `#/${r}`, "data-route": r, "aria-label": l }, icon(i), h("span", { class: "tip" }, l))));
  document.getElementById("tabbar").replaceChildren(...TABS.map(([r, i, l]) => h("a", { href: `#/${r}`, "data-route": r }, h("span", { class: "tb-icon" }, icon(i)), l)));
}
function embedded() {
  const el = document.getElementById("sorel-data");   // données intégrées dans la page à chaque exécution
  if (!el) return null;
  try { return JSON.parse(el.textContent); } catch (e) { return null; }
}
const valid = (d) => d && d.season && d.version && d.version >= "4";
function show(keep) {
  chrome();
  document.getElementById("seasonLabel").textContent = `${DATA.season.name} · argent fictif, marché réel`;
  document.getElementById("updated").textContent = `Mis à jour ${timeFr(DATA.generated_at)}`;
  document.getElementById("statusDot").classList.toggle("bad", !DATA.health.ok || silence() > 36);
  render(keep);
}
async function load() {
  // Cherche une version plus récente ; en cas d'échec, la page garde ce qu'elle affiche déjà.
  let fresh = null;
  try { const r = await fetch(`data/dashboard.json?t=${Date.now()}`, { cache: "no-store" }); if (r.ok) fresh = await r.json(); } catch (e) { fresh = null; }
  if (valid(fresh) && (!DATA || fresh.generated_at > DATA.generated_at)) { DATA = fresh; show(true); return; }
  if (!DATA) document.getElementById("view").replaceChildren(h("div", { class: "card static empty" }, h("p", {}, "Connexion impossible pour le moment : les données n'ont pas pu être chargées."), h("button", { class: "linkbtn", type: "button", onclick: () => load() }, "Réessayer")));
}
function start() { const d = embedded(); if (valid(d)) { DATA = d; show(); } load(); }
document.getElementById("search").addEventListener("input", (e) => {
  ui.query = e.target.value;
  if (!DATA) return;
  if (!["actifs", "ordres", "journal"].includes(route().name) && ui.query.length > 1) location.hash = "#/actifs"; else render(true);
});
window.addEventListener("hashchange", () => render());
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
// Démarrage après le chargement de la bibliothèque de graphiques (script « defer »).
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
