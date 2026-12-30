const state = { entries: [], selected: null };

function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) node.setAttribute(k, v);
  }
  for (const kid of kids) {
    if (kid == null) continue;
    node.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

function safeUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function haystack(e) {
  const s = e.spec || {};
  return [
    e.id, e.name, e.kind, e.domain, e.license, e.build_or_install,
    ...(e.languages || []), ...(e.iface || []), ...(e.tags || []),
    s.op, s.in, s.out, s.cost, ...(s.props || []),
    e.role, e.core_symbol, e.io_contract,
  ].filter(Boolean).join(" ").toLowerCase();
}

function matches(e, q, domain, kind) {
  if (domain && e.domain !== domain) return false;
  if (kind && e.kind !== kind) return false;
  if (!q) return true;
  return haystack(e).includes(q);
}

function fillSelect(sel, values) {
  for (const v of values) sel.append(el("option", { value: v }, v));
}

function renderStats(entries) {
  const box = document.getElementById("stats");
  box.replaceChildren();
  const domains = new Set(entries.map((e) => e.domain));
  box.append(
    el("span", { class: "chip" }, `${entries.length} entries`),
    el("span", { class: "chip" }, `${domains.size} domains`),
  );
}

function renderList(rows) {
  const list = document.getElementById("list");
  list.replaceChildren();
  document.getElementById("count").textContent = rows.length
    ? `${rows.length} match${rows.length === 1 ? "" : "es"}`
    : "No matches";
  for (const e of rows) {
    const btn = el("button", {
      type: "button",
      class: state.selected === e.id ? "active" : "",
      onclick: () => select(e.id),
    },
      el("span", { class: "id" }, e.id),
      el("span", { class: "meta" }, `${e.name} · ${e.domain} · ${(e.languages || []).join(", ")}`),
    );
    list.append(el("li", {}, btn));
  }
}

function kv(label, value) {
  return [el("dt", {}, label), el("dd", {}, value)];
}

function renderDetail(e) {
  const box = document.getElementById("detail");
  box.replaceChildren();
  if (!e) {
    box.append(el("p", { class: "muted" }, "Select an entry to see its spec, ports, and install command."));
    return;
  }
  const s = e.spec || {};
  const repo = safeUrl(e.repo_url);
  const grid = el("dl", { class: "kv" });
  const rows = [
    ["Name", e.name],
    ["Kind", e.kind],
    ["Domain", e.domain],
    ["Languages", (e.languages || []).join(", ")],
    ["Interface", (e.iface || []).join(", ")],
    ["License", e.license],
    ["Status", e.status || "—"],
    ["Source tier", e.source_tier || "—"],
    ["Operation", s.op],
    ["Input", s.in],
    ["Output", s.out],
    ["Cost", s.cost],
    ["Properties", (s.props || []).join(", ")],
    ["Entry", Object.entries(e.entry || {}).map(([k, v]) => `${k}=${v}`).join(" ")],
    ["Install", e.build_or_install],
    ["Tags", (e.tags || []).join(", ")],
    ["Last verified", e.last_verified],
  ];
  if (e.io_contract) rows.push(["I/O contract", e.io_contract]);
  if (e.role) rows.push(["Role", e.role]);
  if (e.core_path) rows.push(["Core path", e.core_path]);
  if (e.core_symbol) rows.push(["Core symbol", e.core_symbol]);
  for (const [k, v] of rows) grid.append(...kv(k, v || "—"));
  if (repo) {
    grid.append(el("dt", {}, "Repository"), el("dd", {}, el("a", { href: repo, rel: "noopener noreferrer", target: "_blank" }, repo)));
  }
  box.append(el("h2", {}, e.id), grid);
}

function filtered() {
  const q = document.getElementById("q").value.trim().toLowerCase();
  const domain = document.getElementById("domain").value;
  const kind = document.getElementById("kind").value;
  return state.entries.filter((e) => matches(e, q, domain, kind));
}

function select(id) {
  state.selected = id;
  const rows = filtered();
  renderList(rows);
  renderDetail(state.entries.find((e) => e.id === id) || null);
}

function refresh() {
  const rows = filtered();
  if (!state.selected || !rows.some((e) => e.id === state.selected)) {
    state.selected = rows[0] ? rows[0].id : null;
  }
  renderList(rows);
  renderDetail(state.entries.find((e) => e.id === state.selected) || null);
}

async function boot() {
  const res = await fetch("data/dictionary.json");
  if (!res.ok) throw new Error("Could not load dictionary.json");
  const data = await res.json();
  state.entries = (data.entries || []).slice().sort((a, b) => a.id.localeCompare(b.id));
  fillSelect(document.getElementById("domain"), [...new Set(state.entries.map((e) => e.domain))].sort());
  fillSelect(document.getElementById("kind"), [...new Set(state.entries.map((e) => e.kind))].sort());
  renderStats(state.entries);
  if (state.entries[0]) state.selected = state.entries[0].id;
  refresh();
  for (const id of ["q", "domain", "kind"]) {
    document.getElementById(id).addEventListener("input", refresh);
    document.getElementById(id).addEventListener("change", refresh);
  }
}

boot().catch((err) => {
  document.getElementById("detail").replaceChildren(el("p", {}, String(err.message || err)));
});
