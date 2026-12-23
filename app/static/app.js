"use strict";
const $ = id => document.getElementById(id);
const PAGE = 100;
let DATA = {facilities: [], vocabulary: []}, shown = [], limit = PAGE, map, layer, labels = {};

// Text from the sources is always inserted as text, never as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
}
async function api(url, body) {
  const options = body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {};
  const response = await fetch(url, options);
  const json = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(json.error || `The server answered ${response.status}.`);
  return json;
}
const words = s => String(s).replaceAll("_", " ").replace(/^./, c => c.toUpperCase());

// ---------- pages
function open(page) {
  document.querySelectorAll(".page").forEach(p => { p.hidden = p.id !== page; });
  document.querySelectorAll("#nav button").forEach(b => b.dataset.page === page ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  history.replaceState(null, "", "#" + page);
  if (page === "directory" && map) map.invalidateSize();
  ({figures: loadFigures, quality: loadQuality, review: loadReview, try: tryRules}[page] || (() => {}))();
}
$("nav").addEventListener("click", e => e.target.dataset.page && open(e.target.dataset.page));

// ---------- directory
function normalize(text) {      // the same letter rules as src/text_features.py
  return text.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u0610-\u061a\u064b-\u065f\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").replace(/ؤ/g, "و").replace(/ئ/g, "ي").replace(/ء/g, "")
    .replace(/[٠-٩]/g, d => "٠١٢٣٤٥٦٧٨٩".indexOf(d)).replace(/['’`´]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}
function startMap() {
  if (map) return;
  map = L.map("map", {preferCanvas: true}).setView([30.045, 31.236], 11);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: "&copy; OpenStreetMap contributors"}).addTo(map);
  layer = L.layerGroup().addTo(map);
}
function filter() {
  const terms = normalize($("q").value).split(" ").filter(Boolean);
  const phone = $("q").value.replace(/[٠-٩]/g, d => "٠١٢٣٤٥٦٧٨٩".indexOf(d)).replace(/\D/g, "").replace(/^(0020|20|0)/, "");
  const [d, s, t, src] = ["f-district", "f-specialty", "f-type", "f-source"].map(id => $(id).value);
  shown = DATA.facilities.filter(f =>
    (terms.every(w => f.search.includes(w)) || (phone.length > 5 && (f.phone + f.other_phones).includes(phone)))
    && (!d || f.district === d) && (!s || f.specialties.includes(s)) && (!t || f.facility_type === t)
    && (!src || f.sources === src) && (!$("f-phone").checked || f.phone || f.hotlines));
  limit = PAGE;
  drawList();
  drawMap();
}
function drawList() {
  $("count").textContent = `${shown.length} of ${DATA.facilities.length} facilities`;
  $("list").replaceChildren(...shown.slice(0, limit).map(f => {
    const second = f.name_en && f.name_en !== f.name ? f.name_en : f.name_ar && f.name_ar !== f.name ? f.name_ar : "";
    const button = el("button", {},
      el("span", {className: "name", textContent: f.name}),
      second ? el("span", {className: "second", textContent: second}) : null,
      el("span", {className: "meta", textContent: [f.district, f.specialties.map(c => labels[c]).join(", "), f.phone || f.hotlines || "No phone"].filter(Boolean).join(" · ")}));
    button.onclick = () => detail(f.facility_id);
    return el("li", {}, button);
  }));
  if (!shown.length) $("list").append(el("li", {className: "empty", textContent: "No facility matches these filters. Try fewer words or clear a filter."}));
  $("more").hidden = shown.length <= limit;
}
function drawMap() {
  layer.clearLayers();
  const points = [];
  for (const f of shown) {
    if (!f.lat) continue;
    const at = [Number(f.lat), Number(f.lon)];
    points.push(at);
    L.circleMarker(at, {radius: 6, weight: 1.5, color: "#fff", fillColor: f.facility_type === "clinic" ? "#f47230" : "#257de0", fillOpacity: .9})
      .bindTooltip(el("span", {textContent: f.name})).on("click", () => detail(f.facility_id)).addTo(layer);
  }
  const none = shown.length - points.length;
  $("unmapped").textContent = none ? `· ${none} in the list have no coordinates` : "";
  if (points.length) map.fitBounds(points, {padding: [30, 30], maxZoom: 15});
}
$("more").onclick = () => { limit += PAGE; drawList(); };
let timer;
$("q").oninput = () => { clearTimeout(timer); timer = setTimeout(filter, 150); };
["f-district", "f-specialty", "f-type", "f-source", "f-phone"].forEach(id => { $(id).onchange = filter; });
$("reset").onclick = () => { $("q").value = ""; ["f-district", "f-specialty", "f-type", "f-source"].forEach(id => { $(id).value = ""; }); $("f-phone").checked = false; filter(); };
$("export").onclick = () => {
  const columns = ["facility_id", "name", "name_ar", "name_en", "facility_type", "district", "governorate", "phone", "other_phones", "hotlines", "website", "address", "lat", "lon", "sources"];
  // a leading = + - @ would be run as a formula by Excel, except in our own +20 phones
  const cell = v => { v = String(v ?? ""); if (/^[=+\-@]/.test(v) && !/^[+\-]?[\d.;+]+$/.test(v)) v = "'" + v; return `"${v.replaceAll('"', '""')}"`; };
  const lines = [columns.concat("specialties").join(","), ...shown.map(f => columns.map(c => cell(f[c])).concat(cell(f.specialties.map(s => labels[s]).join("; "))).join(","))];
  const link = el("a", {href: URL.createObjectURL(new Blob(["\ufeff" + lines.join("\n")], {type: "text/csv"})), download: "facilities_filtered.csv"});
  link.click();
  URL.revokeObjectURL(link.href);
};

// ---------- one facility, traced to its raw records
function pairs(object, skip = []) {
  const dl = el("dl");
  for (const [k, v] of Object.entries(object)) if (v !== "" && !skip.includes(k)) {
    const web = k === "website" && /^https?:\/\//i.test(v);
    dl.append(el("dt", {textContent: words(k)}), el("dd", {}, web ? el("a", {href: v, target: "_blank", rel: "noopener noreferrer", textContent: v}) : String(v)));
  }
  return dl;
}
async function detail(id) {
  const t = await api("/api/trace/" + encodeURIComponent(id));
  const body = $("detail-body");
  body.replaceChildren(el("h2", {textContent: t.final.name}), pairs(t.final, ["name"]));
  if (t.specialties.length) body.append(el("h3", {textContent: "Specialties"}), makeTable(t.specialties, ["label_en", "label_ar", "found_in"]));
  body.append(el("h3", {textContent: "Raw records behind this row"}), ...t.raw.map(r => pairs(r)));
  if (t.merged.length) body.append(el("h3", {textContent: "Records merged into it"}), makeTable(t.merged, ["record_id", "name", "reject_reason", "detail"]));
  body.append(el("h3", {textContent: "Every change made"}), makeTable(t.changes, ["stage", "record_id", "column", "rule", "before", "after"]));
  if (!$("detail").open) $("detail").showModal();
  $("detail").scrollTop = 0;
}
$("close").onclick = () => $("detail").close();
$("detail").onclick = e => { if (e.target === $("detail")) $("detail").close(); };

// ---------- tables, figures, quality
function makeTable(rows, columns) {
  if (!rows.length) return el("p", {className: "hint", textContent: "Nothing to show."});
  columns = columns || Object.keys(rows[0]);
  const body = el("tbody");
  for (const row of rows) body.append(el("tr", {}, ...columns.map(c => {
    const v = String(row[c] ?? "");
    return el("td", {textContent: v === "PASS" ? "Pass" : v === "FAIL" ? "Fail" : v, className: v === "PASS" ? "pass" : v === "FAIL" ? "fail" : /^-?\d+(\.\d+)?$/.test(v) ? "num" : ""});
  })));
  return el("div", {className: "scroll"}, el("table", {}, el("thead", {}, el("tr", {}, ...columns.map(c => el("th", {textContent: words(c)})))), body));
}
const nothing = () => el("p", {className: "empty", textContent: "No published data yet. Open Run pipeline to create it."});
async function loadFigures() {
  const notes = await api("/api/figures");
  $("figure-list").replaceChildren(...(notes.length ? notes.map(n => el("figure", {},
    el("img", {src: `/figures/${n.file}?${Date.now()}`, alt: `${n.title}. ${n.finding}`}), el("figcaption", {textContent: n.finding}))) : [nothing()]));
}
async function loadQuality() {
  const q = await api("/api/quality");
  if (!q.ready) { $("q-checks").replaceChildren(nothing()); return; }
  for (const key of ["checks", "reconcile", "merges", "reasons", "changelog", "rejects"]) $("q-" + key).replaceChildren(makeTable(q[key]));
}

// ---------- review
let reviews = [];
async function loadReview() { reviews = await api("/api/review"); drawReview(); }
function drawReview() {
  const want = $("r-filter").value;
  const rows = reviews.filter(r => !want || (want === "human" ? r.human : want === "pending" ? r.decision === "pending" && !r.human : r.decision === want));
  $("review-list").replaceChildren(el("p", {className: "hint", textContent: `${rows.length} pairs`}), ...rows.slice(0, 200).map(r => {
    const act = (text, decision) => {
      const b = el("button", {textContent: text, className: r.human === decision ? "on" : ""});
      b.onclick = () => decide(r, r.human === decision ? "clear" : decision);
      return b;
    };
    const side = (name, id) => el("div", {}, el("span", {className: "name", textContent: name}), el("span", {className: "meta", textContent: id}));
    return el("div", {className: "pair"}, side(r.name_a, r.record_a), side(r.name_b, r.record_b),
      el("div", {className: "why", textContent: `Similarity ${r.score}${r.distance_m ? `, ${r.distance_m} m apart` : ", distance unknown"}. ${words(r.reason)}.`}),
      el("div", {className: "acts"}, act("Same place", "accept"), act("Different", "reject")));
  }));
  if (rows.length > 200) $("review-list").append(el("p", {className: "hint", textContent: "Showing the first 200."}));
}
async function decide(r, decision) {
  try {
    await api("/api/review", {record_a: r.record_a, record_b: r.record_b, decision, reviewer: $("reviewer").value});
    r.human = decision === "clear" ? "" : decision;
    drawReview();
  } catch (error) { alert(error.message); $("reviewer").focus(); }
}
$("r-filter").onchange = drawReview;
$("apply").onclick = () => { open("run"); start({start: "clean"}); };

// ---------- try the rules
async function tryRules() {
  const r = await api("/api/try", {phone: $("t-phone").value, date: $("t-date").value, text: $("t-text").value, name_a: $("t-a").value, name_b: $("t-b").value});
  $("o-phone").textContent = r.phone ? [`Digits: ${r.phone.digits}`, `Phones: ${r.phone.phones.join(", ") || "none"}`, r.phone.hotlines.length ? `Hotlines: ${r.phone.hotlines.join(", ")}` : "", r.phone.problems.length ? `Dropped: ${r.phone.problems.join(", ")}` : ""].filter(Boolean).join("\n") : "";
  $("o-date").textContent = r.date ? r.date.utc || `Rejected: ${r.date.problem}` : "";
  $("o-text").textContent = r.text ? `Normalized: ${r.text.normalized}\nSpecialties: ${r.text.specialties.map(c => labels[c] || c).join(", ") || "none"}\nDistrict: ${r.text.district || "none"}` : "";
  $("o-names").textContent = r.names ? `Similarity: ${r.names.score} of 100 (${words(r.names.method).toLowerCase()})\n${r.names.conflict ? "Some words say these are different places, so a person must decide." : "No conflicting words."}` : "";
}
["t-phone", "t-date", "t-text", "t-a", "t-b"].forEach(id => { $(id).oninput = () => { clearTimeout(timer); timer = setTimeout(tryRules, 200); }; });

// ---------- run
async function start(options) {
  try { await api("/api/run", options); poll(); } catch (error) { $("run-state").textContent = error.message; }
}
async function poll() {
  const s = await api("/api/run");
  if (!s.started) return;
  const buttons = ["run-download", "run-all", "run-from", "apply"];
  buttons.forEach(id => { $(id).disabled = s.running; });
  $("log").textContent = `$ ${s.command}\n${s.log}`;
  $("log").scrollTop = $("log").scrollHeight;
  if (s.running) { $("run-state").textContent = "Running…"; setTimeout(poll, 700); return; }
  const last = s.log.trim().split("\n").filter(l => l.includes(" ERROR ")).pop();
  $("run-state").textContent = s.code === 0 ? "Finished. The directory is up to date." : `Stopped: ${last ? last.split(" ERROR ")[1] : "see the log"}`;
  if (s.code === 0) await load();
}
$("run-download").onclick = () => start({download: true});
$("run-all").onclick = () => start({});
$("run-from").onclick = () => start({start: $("run-stage").value});

// ---------- start
function options(id, items) { const s = $(id); s.length = 1; items.forEach(([v, t]) => s.append(new Option(t, v))); }
async function load() {
  const d = await api("/api/data");
  $("run-download").hidden = d.demo;
  $("run-lead").textContent = d.demo ? "Sample mode runs on the invented files in sample_data and writes to demo_output."
    : d.ready ? "The pipeline reads the saved raw files, so re-running it needs no internet."
    : d.email_set ? "No data yet. The first run downloads the three sources and saves them." : "Before the first run, open config.yaml and put your team's email in contact_email.";
  if (!d.ready) return false;
  DATA = d;
  labels = Object.fromEntries(d.vocabulary.map(v => [v.specialty_code, v.label_en]));
  const count = key => { const c = {}; d.facilities.forEach(f => [].concat(f[key]).forEach(v => { c[v] = (c[v] || 0) + 1; })); return c; };
  const districts = count("district"), specialties = count("specialties"), sources = count("sources");
  options("f-district", Object.keys(districts).sort().map(k => [k, `${k} (${districts[k]})`]));
  options("f-specialty", d.vocabulary.filter(v => specialties[v.specialty_code]).map(v => [v.specialty_code, `${v.label_en} · ${v.label_ar} (${specialties[v.specialty_code]})`]));
  options("f-source", Object.keys(sources).sort().map(k => [k, `${k.replaceAll("+", " + ")} (${sources[k]})`]));
  $("run-stage").replaceChildren(...d.stages.map(s => new Option(words(s), s)));
  startMap();
  filter();
  return true;
}
load().then(ok => { open(ok ? location.hash.slice(1) && $(location.hash.slice(1)) ? location.hash.slice(1) : "directory" : "run"); poll(); });
