/* InvoiceIQ web interface. Plain JavaScript, no build step. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms) => new Promise((r) => setTimeout(r, reduceMotion ? 0 : ms));
const money = (v) =>
  v === null || v === undefined || v === ""
    ? ""
    : Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signed = (v) => (v > 0 ? "+" : v < 0 ? "-" : "") + money(Math.abs(v));

const STATUS = { verified: "Verified", needs_review: "Needs review", failed: "Failed" };
const SUPPORTED = /\.(pdf|png|jpe?g|webp|tiff?|bmp)$/i;
const BROWSER_IMAGE = /\.(png|jpe?g|webp|bmp)$/i;
const MAX_BYTES = 20 * 1024 * 1024;
const FIELDS = [
  ["vendor_name", "Vendor"], ["invoice_number", "Invoice number"], ["invoice_date", "Invoice date"],
  ["due_date", "Due date"], ["currency", "Currency"], ["bill_to", "Bill to"],
  ["subtotal", "Subtotal"], ["tax", "Tax"], ["shipping", "Shipping"], ["discount", "Discount"], ["total", "Total"],
];
const MONEY_FIELDS = new Set(["subtotal", "tax", "shipping", "discount", "total"]);
const ENGINE_LABELS = { rules: "Rules (offline)", openai: "OpenAI", anthropic: "Claude" };

const state = { files: [], results: [], engine: "rules", running: false, previews: new Map(), lastFocus: null };

/* Small element builder: h("td", {class: "num"}, "12.00") */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function showError(message) {
  const el = $("#error");
  el.textContent = message || "";
  el.hidden = !message;
}

/* ---------------- engine picker ---------------- */
async function initEngines() {
  let available = { rules: true };
  try {
    available = (await (await fetch("/health")).json()).available || available;
  } catch { /* server unreachable: keep offline engine only */ }
  const group = $("#engine");
  group.replaceChildren(
    ...Object.keys(ENGINE_LABELS).map((name) =>
      h("button", {
        type: "button", role: "radio", "data-engine": name,
        "aria-checked": String(name === state.engine),
        tabindex: name === state.engine ? "0" : "-1",
        disabled: !available[name],
        title: available[name] ? null : `Set the ${name === "openai" ? "OPENAI" : "ANTHROPIC"}_API_KEY environment variable on the server to enable`,
        onclick: () => selectEngine(name),
      }, ENGINE_LABELS[name]),
    ),
  );
  group.addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const buttons = [...group.querySelectorAll("button:not(:disabled)")];
    const i = buttons.findIndex((b) => b.dataset.engine === state.engine);
    const next = buttons[(i + (e.key === "ArrowRight" ? 1 : buttons.length - 1)) % buttons.length];
    selectEngine(next.dataset.engine);
    next.focus();
  });
}

function selectEngine(name) {
  state.engine = name;
  for (const b of $("#engine").querySelectorAll("button")) {
    const on = b.dataset.engine === name;
    b.setAttribute("aria-checked", String(on));
    b.tabIndex = on ? 0 : -1;
  }
}

/* ---------------- files and queue ---------------- */
function addFiles(list, { replace = false } = {}) {
  if (state.running) return;
  const incoming = [...list];
  const skipped = incoming.filter((f) => !SUPPORTED.test(f.name) || f.size > MAX_BYTES);
  const ok = incoming.filter((f) => !skipped.includes(f));
  const current = replace ? [] : state.files;
  const seen = new Set(current.map((f) => f.name + f.size));
  state.files = [...current, ...ok.filter((f) => !seen.has(f.name + f.size))];
  showError(skipped.length ? `Skipped ${skipped.map((f) => f.name).join(", ")}: only PDF and image files up to 20 MB can be read.` : "");
  renderQueue();
}

function renderQueue() {
  $("#queue").replaceChildren(
    ...state.files.map((f, i) =>
      h("li", { id: `q-${i}`, style: `--i:${Math.min(i, 12)}` },
        h("span", { class: "name", title: f.name }, f.name),
        h("span", { class: "chip" }, "Waiting")),
    ),
  );
  $("#run").disabled = !state.files.length || state.running;
  $("#clear").hidden = !state.files.length || state.running;
}

function setChip(i, status, label) {
  const li = $(`#q-${i}`);
  if (!li) return;
  const chip = li.querySelector(".chip");
  chip.className = `chip ${status}${status === "reading" ? "" : " settle"}`;
  chip.textContent = label || STATUS[status] || status;
  li.classList.toggle("active", status === "reading");
  if (status === "reading") li.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
}

/* ---------------- previews ---------------- */
async function previewUrl(file) {
  const key = file.name + file.size;
  if (state.previews.has(key)) return state.previews.get(key);
  let url = null;
  if (BROWSER_IMAGE.test(file.name)) {
    url = URL.createObjectURL(file);
  } else {
    const body = new FormData();
    body.append("file", file);
    const res = await fetch("/v1/preview", { method: "POST", body }).catch(() => null);
    if (res && res.ok) url = URL.createObjectURL(await res.blob());
  }
  state.previews.set(key, url);
  return url;
}

async function showOnSheet(file, scanning) {
  const sheet = $("#sheet");
  const img = $("#sheet-img");
  sheet.classList.toggle("scanning", scanning);
  $("#sheet-caption").textContent = file.name;
  const url = await previewUrl(file);
  if (!url || img.dataset.src === url) return;
  img.classList.add("swap");
  await sleep(180);
  img.src = url;
  img.dataset.src = url;
  img.alt = `Page 1 of ${file.name}`;
  img.classList.remove("swap");
}

/* ---------------- the verification tape ---------------- */
function tapeFor(doc) {
  const inv = doc.invoice;
  const lines = [{ cls: "rule" }];
  if (!inv) {
    lines.push({ l: doc.source.toUpperCase(), cls: "head" }, { l: "COULD NOT READ", cls: "bad" }, { stamp: "FAILED", cls: "bad" });
    return lines;
  }
  const check = (label) => (doc.checks || []).find((c) => c.label === label);
  lines.push({ l: (inv.vendor_name || doc.source).toUpperCase(), cls: "head" });
  lines.push({ l: inv.invoice_number || "NO NUMBER", r: inv.invoice_date || "" });
  lines.push({ cls: "gap" });

  const lineMath = check("Line math");
  if (inv.line_items.length) {
    lines.push({ l: `${inv.line_items.length} LINE${inv.line_items.length === 1 ? "" : "S"}`, r: lineMath ? (lineMath.ok ? "QTY x PRICE OK" : "MATH ERROR") : "", cls: lineMath && !lineMath.ok ? "bad" : "" });
  }
  const itemSum = inv.line_items.every((i) => i.amount !== null) ? inv.line_items.reduce((s, i) => s + i.amount, 0) : null;
  const base = inv.subtotal ?? itemSum;
  if (base !== null && base !== undefined) {
    const sub = check("Lines = subtotal");
    lines.push({ l: "SUBTOTAL", r: money(base), cls: sub && !sub.ok ? "bad" : "" });
    let expected = base;
    for (const [field, label, sign] of [["tax", "+ TAX", 1], ["shipping", "+ SHIPPING", 1], ["discount", "- DISCOUNT", -1]]) {
      if (inv[field]) {
        lines.push({ l: label, r: money(inv[field]) });
        expected += sign * inv[field];
      }
    }
    expected = Math.round(expected * 100) / 100;
    lines.push({ l: "= EXPECTED", r: money(expected), cls: "sum" });
    if (inv.total !== null && inv.total !== undefined) {
      lines.push({ l: "PRINTED TOTAL", r: money(inv.total) });
      const totalCheck = check("Total");
      if (totalCheck && !totalCheck.ok) lines.push({ l: "DIFFERENCE", r: signed(inv.total - expected), cls: "bad" });
    } else {
      lines.push({ l: "PRINTED TOTAL", r: "MISSING", cls: "bad" });
    }
  }
  lines.push(doc.status === "verified" ? { stamp: "VERIFIED", cls: "ok" } : { stamp: "NEEDS REVIEW", cls: "bad" });
  return lines;
}

function tapeLine(spec, animate) {
  if (spec.stamp) {
    return h("li", { class: `stamp ${spec.cls}${animate ? " print" : ""}` }, h("span", {}, spec.stamp));
  }
  return h("li", { class: `${spec.cls || ""}${animate ? " print" : ""}` },
    spec.l !== undefined ? h("span", { class: "l" }, spec.l) : null,
    spec.r !== undefined ? h("span", { class: "r" }, spec.r) : null);
}

async function printTape(list, specs, { animate = true, delay = 70, keep = 70 } = {}) {
  for (const spec of specs) {
    list.append(tapeLine(spec, animate && !reduceMotion));
    while (list.children.length > keep) list.firstElementChild.remove();
    if (animate) await sleep(spec.cls === "gap" || spec.cls === "rule" ? 20 : delay);
  }
}

const DEMO_DOC = {
  source: "invoice_03.png",
  status: "needs_review",
  invoice: {
    vendor_name: "Atlas Logistics GmbH", invoice_number: "INV-2026-0003", invoice_date: "2026-03-02",
    line_items: Array.from({ length: 6 }, () => ({ amount: null })),
    subtotal: 5110.69, tax: 383.3, shipping: 25, discount: null, total: 5618.99,
  },
  checks: [{ label: "Line math", ok: true }, { label: "Lines = subtotal", ok: true }, { label: "Total", ok: false }],
};

/* ---------------- running a batch ---------------- */
async function runBatch() {
  if (!state.files.length || state.running) return;
  state.running = true;
  state.results = [];
  showError("");
  $("#run").classList.add("busy");
  for (const id of ["#run", "#sample"]) $(id).disabled = true;
  $("#clear").hidden = true;
  $("#file-input").disabled = true;
  renderQueue();

  const tape = $("#tape-lines");
  await printTape(tape, [{ cls: "gap" }, { l: "NEW BATCH", r: `${state.files.length} FILE${state.files.length === 1 ? "" : "S"}`, cls: "head" }]);

  for (const [i, file] of state.files.entries()) {
    setChip(i, "reading", "Reading");
    showOnSheet(file, true);
    const body = new FormData();
    body.append("files", file);
    body.append("extractor", state.engine);
    body.append("include_text", "true");

    let doc;
    try {
      const [res] = await Promise.all([fetch("/v1/extract", { method: "POST", body }), sleep(450)]);
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        const message = typeof payload.detail === "string" ? payload.detail : `The server answered ${res.status}.`;
        if (res.status === 400) {  // configuration problem: stop the batch, it would fail for every file
          setChip(i, "failed", "Stopped");
          showError(message);
          break;
        }
        doc = { source: file.name, status: "failed", issues: [], checks: [], error: message, invoice: null };
      } else {
        doc = payload.documents[0];
      }
    } catch {
      doc = { source: file.name, status: "failed", issues: [], checks: [], error: "Could not reach the server.", invoice: null };
    }
    state.results.push(doc);
    $("#sheet").classList.remove("scanning");
    setChip(i, doc.status);
    await printTape(tape, tapeFor(doc), { delay: state.files.length > 8 ? 40 : 65 });
  }

  state.running = false;
  $("#run").classList.remove("busy");
  $("#sample").disabled = false;
  $("#file-input").disabled = false;
  renderQueue();
  if (state.results.length) {
    renderResults();
    $("#results").scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  }
}

async function runSamples() {
  if (state.running) return;
  showError("");
  const button = $("#sample");
  button.disabled = true;
  try {
    const names = await (await fetch("/v1/samples")).json();
    if (!names.length) throw new Error("No sample invoices are installed on this server.");
    const files = await Promise.all(
      names.map(async (name) => new File([await (await fetch(`/v1/samples/${encodeURIComponent(name)}`)).blob()], name)),
    );
    addFiles(files, { replace: true });
    await runBatch();
  } catch (err) {
    showError(err.message || "Could not load the sample invoices.");
  } finally {
    button.disabled = state.running;
  }
}

/* ---------------- results ---------------- */
function countUp(el, to, decimals = 0) {
  const duration = reduceMotion ? 0 : 900;
  const start = performance.now();
  const step = (now) => {
    const t = duration ? Math.min(1, (now - start) / duration) : 1;
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = (to * eased).toFixed(decimals);
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* Plain-language names for flagged fields */
function fieldName(field) {
  const line = /^line_items\[(\d+)\]\.(\w+)$/.exec(field);
  if (line) return `Line ${Number(line[1]) + 1} ${line[2].replace("_", " ")}`;
  const named = Object.fromEntries(FIELDS);
  return named[field] || (field === "file" ? "File" : field);
}

/* One short sentence for the table; the full arithmetic is in the drawer. */
function shortIssue(doc) {
  if (doc.error) return "The file could not be read";
  const issue = (doc.issues || []).find((i) => i.severity === "error");
  if (!issue) return "";
  const total = (doc.checks || []).find((c) => c.label === "Total" && !c.ok);
  if (issue.field === "total" && total) {
    const diff = /difference ([+-][\d,.]+)/.exec(total.detail);
    return diff ? `Total is off by ${diff[1]}` : "Total does not add up";
  }
  if (issue.field === "subtotal") return "Line items do not add up to the subtotal";
  if (issue.field.startsWith("line_items")) return `${fieldName(issue.field)} does not match qty x price`;
  if (issue.message === "Missing value") return `${fieldName(issue.field)} is missing`;
  return issue.message;
}

const flagged = (doc) => new Set((doc.issues || []).filter((i) => i.severity === "error").map((i) => i.field));

function cell(value, { num = false, flag = false, cls = "" } = {}) {
  const empty = value === null || value === undefined || value === "";
  const content = empty ? h("span", { class: "muted" }, "—") : flag ? h("span", { class: "hl" }, value) : value;
  return h("td", { class: [num ? "num" : "", cls].filter(Boolean).join(" ") || null }, content);
}

function rowOpener(index) {
  return {
    class: "clickable", tabindex: "0",
    onclick: () => openDrawer(index),
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDrawer(index); } },
  };
}

function renderResults() {
  const docs = state.results;
  const verified = docs.filter((d) => d.status === "verified").length;
  const items = docs.reduce((n, d) => n + (d.invoice ? d.invoice.line_items.length : 0), 0);
  const seconds = docs.reduce((n, d) => n + (d.elapsed_s || 0), 0);

  $("#results").hidden = false;
  countUp($("#s-docs"), docs.length);
  countUp($("#s-ok"), verified);
  countUp($("#s-review"), docs.length - verified);
  countUp($("#s-items"), items);
  countUp($("#s-time"), seconds, 1);

  // Summary
  $("#t-summary").replaceChildren(
    h("thead", {}, h("tr", {}, ["File", "Status", "Vendor", "Invoice number", "Date"].map((t) => h("th", {}, t)),
      h("th", { class: "num" }, "Total"), h("th", {}, "What to check"))),
    h("tbody", {}, docs.map((d, i) => {
      const inv = d.invoice || {};
      const f = flagged(d);
      return h("tr", { ...rowOpener(i), style: `--i:${Math.min(i, 15)}`, "aria-label": `Open ${d.source}` },
        h("td", {}, d.source),
        h("td", {}, h("span", { class: `chip ${d.status}` }, STATUS[d.status])),
        cell(inv.vendor_name, { flag: f.has("vendor_name") }),
        cell(inv.invoice_number, { flag: f.has("invoice_number") }),
        cell(inv.invoice_date, { flag: f.has("invoice_date") }),
        h("td", { class: "num" },
          inv.total === null || inv.total === undefined
            ? h("span", { class: f.has("total") ? "hl" : "muted" }, "missing")
            : [f.has("total") ? h("span", { class: "hl" }, money(inv.total)) : money(inv.total),
               inv.currency ? h("span", { class: "cur" }, inv.currency) : null]),
        cell(shortIssue(d), { cls: "wrap" }));
    })),
  );

  // Line items
  const rows = [];
  docs.forEach((d, di) => (d.invoice ? d.invoice.line_items : []).forEach((it, n) => {
    rows.push(h("tr", { ...rowOpener(di), style: `--i:${Math.min(rows.length, 20)}` },
      h("td", {}, d.source), cell(d.invoice.invoice_number), h("td", { class: "num" }, n + 1),
      cell(it.description), cell(it.quantity, { num: true }), cell(money(it.unit_price), { num: true }),
      cell(money(it.amount), { num: true, flag: flagged(d).has(`line_items[${n}].amount`) })));
  }));
  $("#t-items").replaceChildren(
    h("thead", {}, h("tr", {}, h("th", {}, "File"), h("th", {}, "Invoice number"), h("th", { class: "num" }, "Line"),
      h("th", {}, "Description"), h("th", { class: "num" }, "Qty"), h("th", { class: "num" }, "Unit price"), h("th", { class: "num" }, "Amount"))),
    h("tbody", {}, rows),
  );

  // Review queue
  const review = [];
  docs.forEach((d, di) => {
    if (d.error) review.push({ di, d, field: "file", severity: "error", message: d.error });
    for (const issue of d.issues || []) review.push({ di, d, ...issue });
  });
  const errors = review.filter((r) => r.severity === "error");
  review.sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "error" ? -1 : 1));
  $("#review-list").replaceChildren(
    review.length
      ? h("div", {}, review.map((r, i) =>
          h("button", { type: "button", class: `review-item ${r.severity}`, style: `--i:${Math.min(i, 15)}`, onclick: () => openDrawer(r.di) },
            h("span", { class: "file" }, r.d.source),
            h("span", { class: "msg" }, r.message),
            h("span", { class: "field" }, fieldName(r.field)))))
      : h("p", { class: "empty" }, "Every document passed every check. Nothing to review."),
  );
  const count = $("#review-count");
  count.textContent = errors.length;
  count.classList.toggle("zero", !errors.length);

  selectTab("tab-summary");
}

function sweepHighlights(panel) {
  [...panel.querySelectorAll(".hl:not(.on)")].forEach((el, i) => setTimeout(() => el.classList.add("on"), reduceMotion ? 0 : 500 + i * 140));
}

/* ---------------- tabs ---------------- */
function selectTab(id) {
  for (const tab of document.querySelectorAll('[role="tab"]')) {
    const on = tab.id === id;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
    const panel = document.getElementById(tab.getAttribute("aria-controls"));
    panel.hidden = !on;
    if (on) sweepHighlights(panel);
  }
}

function initTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => selectTab(tab.id));
    tab.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      selectTab(next.id);
      next.focus();
    });
  });
}

/* ---------------- document drawer ---------------- */
async function openDrawer(index) {
  const doc = state.results[index];
  const file = state.files.find((f) => f.name === doc.source);
  const drawer = $("#drawer");
  const scrim = $("#scrim");
  state.lastFocus = document.activeElement;

  $("#drawer-title").textContent = doc.source;
  $("#drawer-meta").replaceChildren(
    h("span", { class: `chip ${doc.status}` }, STATUS[doc.status]),
    h("span", {}, `${doc.pages || 0} page${doc.pages === 1 ? "" : "s"}`),
    h("span", {}, `${doc.elapsed_s ?? 0} s`),
    h("span", {}, `engine: ${ENGINE_LABELS[doc.extractor] || doc.extractor || "n/a"}`),
    doc.ocr_confidence !== null && doc.ocr_confidence !== undefined ? h("span", {}, `OCR confidence ${Math.round(doc.ocr_confidence)}%`) : null,
  );

  const notes = {};
  for (const issue of doc.issues || []) (notes[issue.field] ||= []).push(issue.message);
  const inv = doc.invoice || {};
  $("#drawer-fields").replaceChildren(
    ...FIELDS.flatMap(([field, label]) => {
      const raw = inv[field];
      const value = MONEY_FIELDS.has(field) ? money(raw) : raw;
      const isFlag = notes[field] && (doc.issues || []).some((i) => i.field === field && i.severity === "error");
      return [
        h("dt", { class: field === "total" ? "total" : null }, label),
        h("dd", { class: field === "total" ? "total" : null },
          value === null || value === undefined || value === "" ? h("span", { class: "muted" }, "—") : isFlag ? h("span", { class: "hl" }, value) : value,
          notes[field] ? h("span", { class: "note" }, notes[field].join(" ")) : null),
      ];
    }),
  );
  $("#drawer-text").textContent = doc.text || doc.error || "(no text)";
  const tape = $("#drawer-tape");
  tape.replaceChildren();

  const img = $("#drawer-img");
  img.removeAttribute("src");
  img.alt = `First page of ${doc.source}`;
  if (file) previewUrl(file).then((url) => { if (url) img.src = url; });

  drawer.hidden = false;
  scrim.hidden = false;
  document.body.style.overflow = "hidden";
  requestAnimationFrame(() => {
    drawer.classList.add("open");
    scrim.classList.add("open");
    $("#drawer-close").focus();
  });
  await sleep(350);
  printTape(tape, tapeFor(doc).slice(1), { delay: 55 });
  sweepHighlights(drawer);
}

function closeDrawer() {
  const drawer = $("#drawer");
  const scrim = $("#scrim");
  if (drawer.hidden) return;
  drawer.classList.remove("open");
  scrim.classList.remove("open");
  document.body.style.overflow = "";
  setTimeout(() => { drawer.hidden = true; scrim.hidden = true; }, reduceMotion ? 0 : 420);
  if (state.lastFocus) state.lastFocus.focus();
}

function trapFocus(e) {
  if (e.key !== "Tab" || $("#drawer").hidden) return;
  const focusable = [...$("#drawer").querySelectorAll("button, summary, [tabindex]:not([tabindex='-1'])")];
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

/* ---------------- downloads ---------------- */
function saveBlob(blob, name) {
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function downloadExcel() {
  const button = $("#dl-xlsx");
  button.classList.add("busy");
  try {
    const res = await fetch("/v1/export/excel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.results),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status}).`);
    saveBlob(await res.blob(), "invoiceiq_export.xlsx");
  } catch (err) {
    showError(err.message);
  } finally {
    button.classList.remove("busy");
  }
}

function downloadJson() {
  const clean = state.results.map(({ text, ...rest }) => rest);
  saveBlob(new Blob([JSON.stringify(clean, null, 2)], { type: "application/json" }), "invoiceiq_export.json");
}

/* ---------------- wiring ---------------- */
function initDropzone() {
  const zone = $("#dropzone");
  const input = $("#file-input");
  input.addEventListener("change", () => { addFiles(input.files); input.value = ""; });
  for (const type of ["dragenter", "dragover"]) {
    zone.addEventListener(type, (e) => { e.preventDefault(); if (!state.running) zone.classList.add("drag"); });
  }
  for (const type of ["dragleave", "drop"]) {
    zone.addEventListener(type, (e) => { e.preventDefault(); zone.classList.remove("drag"); });
  }
  zone.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));
  // Dropping a file anywhere else should not navigate away from the app.
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());
}

document.addEventListener("DOMContentLoaded", async () => {
  initEngines();
  initDropzone();
  initTabs();
  $("#run").addEventListener("click", runBatch);
  $("#sample").addEventListener("click", runSamples);
  $("#clear").addEventListener("click", () => { state.files = []; showError(""); renderQueue(); });
  $("#dl-xlsx").addEventListener("click", downloadExcel);
  $("#dl-json").addEventListener("click", downloadJson);
  $("#drawer-close").addEventListener("click", closeDrawer);
  $("#scrim").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); trapFocus(e); });
  $("#sheet-img").addEventListener("error", (e) => {
    e.target.style.visibility = "hidden";
    $("#sheet-caption").textContent = "Your first invoice will appear here.";
  });

  // The one page-load moment: the tape prints the check that catches a real mistake.
  await sleep(700);
  await printTape($("#tape-lines"), tapeFor(DEMO_DOC), { delay: 110 });
});
