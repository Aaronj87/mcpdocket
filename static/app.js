/* MCP Docket frontend. All server content is treated as untrusted and is
   only ever inserted with textContent or escaped helpers below. */
"use strict";

const $ = (sel) => document.querySelector(sel);
const state = { servers: [], currentServer: null, discovery: null, currentTool: null, suites: [] };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(path, options) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await resp.json().catch(() => ({}));
  return { status: resp.status, data };
}

function highlightJson(obj) {
  let text = typeof obj === "string" ? obj : JSON.stringify(obj, null, 2);
  text = esc(text);
  return text
    .replace(/&quot;([^&]+?)&quot;:/g, '<span class="tok-key">"$1"</span>:')
    .replace(/: &quot;(.*?)&quot;/g, ': <span class="tok-str">"$1"</span>')
    .replace(/: (-?\d+\.?\d*)/g, ': <span class="tok-num">$1</span>')
    .replace(/: (true|false|null)/g, ': <span class="tok-bool">$1</span>');
}

function setJson(el, obj) { el.innerHTML = highlightJson(obj ?? {}); }

/* ---------- navigation & theme ---------- */
document.querySelectorAll(".navbtn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".navbtn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    $("#view-" + btn.dataset.view).classList.add("active");
    if (btn.dataset.view === "demo") loadDemo();
    if (btn.dataset.view === "history") loadHistory();
    if (btn.dataset.view === "compare") renderComparePick();
    if (btn.dataset.view === "suites") loadSuites();
    if (btn.dataset.view === "playground") fillServerSelects();
  });
});
$("#themeToggle").addEventListener("click", () => {
  const html = document.documentElement;
  html.dataset.theme = html.dataset.theme === "dark" ? "light" : "dark";
});

/* ---------- servers ---------- */
async function loadServers() {
  const { data } = await api("/api/servers");
  state.servers = data;
  const list = $("#serverList");
  list.innerHTML = "";
  for (const s of data) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `<div class="row">
        <span class="name">${esc(s.name)}</span>
        <span class="pill">${esc(s.transport)}</span>
        <span class="pill ${s.connected ? "on" : "off"}">${s.connected ? "connected" : "not connected"}</span>
        <span class="small">${esc(s.transport === "stdio" ? (s.command + " " + (s.args || []).join(" ")) : s.url)}</span>
      </div>
      <div class="row">
        <button data-act="detail">Detail</button>
        <button data-act="connect">${s.connected ? "Reconnect" : "Connect"}</button>
        <button data-act="doctor">Connection Doctor</button>
        <button data-act="delete">Delete</button>
      </div>`;
    card.querySelector('[data-act="detail"]').onclick = () => showServerDetail(s.id);
    card.querySelector('[data-act="connect"]').onclick = () => connectServer(s.id);
    card.querySelector('[data-act="doctor"]').onclick = () => runDoctor(s.id);
    card.querySelector('[data-act="delete"]').onclick = async () => {
      if (confirm("Delete this server configuration?")) {
        await api("/api/servers/" + s.id, { method: "DELETE" });
        loadServers();
      }
    };
    list.appendChild(card);
  }
  fillServerSelects();
}

function fillServerSelects() {
  for (const sel of ["#pgServer", "#suiteServer"]) {
    const el = $(sel);
    if (!el) continue;
    const current = el.value;
    el.innerHTML = "";
    for (const s of state.servers) {
      const opt = document.createElement("option");
      opt.value = s.id; opt.textContent = s.name;
      el.appendChild(opt);
    }
    if (current) el.value = current;
  }
  const hist = $("#histServer");
  if (hist) {
    const current = hist.value;
    hist.innerHTML = '<option value="">All servers</option>';
    for (const s of state.servers) {
      const opt = document.createElement("option");
      opt.value = s.id; opt.textContent = s.name;
      hist.appendChild(opt);
    }
    hist.value = current;
  }
}

$("#serverForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  const payload = {
    name: fd.get("name"), transport: fd.get("transport"),
    command: fd.get("command") || "",
    args: (fd.get("args") || "").split(/\s+/).filter(Boolean),
    cwd: fd.get("cwd") || "", url: fd.get("url") || "",
    auth_token_ref: fd.get("auth_token_ref") || "",
    timeout_s: Number(fd.get("timeout_s") || 30),
    allow_local: fd.get("allow_local") === "on",
  };
  await api("/api/servers", { method: "POST", body: JSON.stringify(payload) });
  ev.target.reset();
  loadServers();
});

async function connectServer(id) {
  const { status, data } = await api(`/api/servers/${id}/connect`, { method: "POST" });
  if (status !== 200) { alert("Connection failed: " + (data.error || status)); return null; }
  state.discovery = data.discovery;
  await loadServers();
  showServerDetail(id);
  return data;
}

async function showServerDetail(id) {
  state.currentServer = id;
  const { data: server } = await api("/api/servers/" + id);
  const box = $("#serverDetail");
  const disc = server.last_discovery;
  let html = `<h3>${esc(server.name)}</h3>`;
  html += `<p class="small">Transport: ${esc(server.transport)} · Timeout: ${esc(server.timeout_s)}s` +
    (disc ? ` · Last discovery: ${disc.tools.length} tools, ${disc.resources.length} resources, ${disc.prompts.length} prompts` : " · Never connected") + "</p>";
  html += `<div id="healthBox"><p class="hint">Loading health…</p></div>`;
  html += `<div class="row"><button id="dDoctor">Run Connection Doctor</button>
           <button id="dCode">Integration code</button></div>`;
  html += `<div id="doctorOut"></div><div id="codeOut"></div>`;
  html += `<h3>Session timeline</h3><div id="timelineBox" class="timeline"></div>`;
  box.innerHTML = html;
  $("#dDoctor").onclick = () => runDoctor(id, "#doctorOut");
  $("#dCode").onclick = () => loadCodegen(id);
  loadHealth(id);
  loadTimeline(id);
}

async function loadHealth(id) {
  const { data } = await api(`/api/servers/${id}/health`);
  const box = $("#healthBox");
  if (!box) return;
  if (data.score === null || data.score === undefined) {
    box.innerHTML = `<p class="hint">Health score: not enough measured data yet. ${esc(data.note || "")}</p>`;
    return;
  }
  let html = `<p><b>Health score: ${data.score} / 100</b> <span class="small">${esc(data.note)}</span></p>
    <div class="healthbar"><div style="width:${data.score}%"></div></div>`;
  for (const [name, c] of Object.entries(data.components)) {
    html += `<p class="small">${esc(name)}: <b>${Math.round(c.score)}</b> (weight ${c.weight}) · ${esc(c.detail)}</p>`;
  }
  box.innerHTML = html;
}

async function runDoctor(id, outSel) {
  const out = outSel ? $(outSel) : $("#serverDetail");
  if (!outSel) await showServerDetail(id);
  const target = outSel ? $(outSel) : $("#doctorOut");
  if (target) target.innerHTML = '<p class="hint">Running diagnostics…</p>';
  const { data } = await api(`/api/servers/${id}/doctor`, { method: "POST", body: "{}" });
  if (!target) return;
  let html = `<h3>Connection Doctor</h3><p class="small">Connected: ${data.connected ? "yes" : "no"}</p>`;
  for (const f of data.findings || []) {
    html += `<div class="card"><span class="sev-${esc(f.severity)}"><b>${esc(f.severity.toUpperCase())}</b></span>
      <b>${esc(f.check)}</b><br>${esc(f.evidence)}` +
      (f.recommendation ? `<br><span class="small">Recommendation: ${esc(f.recommendation)}</span>` : "") + "</div>";
  }
  target.innerHTML = html;
  loadHealth(id);
  loadTimeline(id);
}

async function loadTimeline(id) {
  const box = $("#timelineBox");
  if (!box) return;
  const { data } = await api(`/api/history?server_id=${id}`);
  const events = data.slice().reverse().slice(-40);
  if (!events.length) { box.innerHTML = '<p class="hint">No events yet.</p>'; return; }
  box.innerHTML = events.map((e) => {
    const when = new Date(e.ts * 1000).toLocaleTimeString();
    const lat = e.latency_ms != null ? ` · ${Math.round(e.latency_ms)} ms` : "";
    return `<div class="ev ${e.status === "error" ? "error" : ""}">
      <b>${esc(e.kind)}</b> ${esc(e.method || "")} ${esc(e.tool_name || "")}
      <span class="small">${when}${lat}</span>
      ${e.error ? `<br><span class="sev-error">${esc(e.error)}</span>` : ""}</div>`;
  }).join("");
}

async function loadCodegen(id) {
  const tool = state.currentTool || "echo";
  const { data } = await api(`/api/servers/${id}/codegen?tool=${encodeURIComponent(tool)}`);
  const box = $("#codeOut");
  box.innerHTML = `<h3>Integration code</h3>
    <p class="small">${esc(data.note || "")}</p>
    <h4>Client config (mcpServers)</h4><pre class="json">${esc(data.client_config_json)}</pre>
    <h4>Python</h4><pre class="json">${esc(data.python)}</pre>
    <h4>JavaScript</h4><pre class="json">${esc(data.javascript)}</pre>`;
}

/* ---------- playground ---------- */
$("#pgConnect").addEventListener("click", async () => {
  const id = Number($("#pgServer").value);
  if (!id) return;
  $("#pgStatus").textContent = "Connecting…";
  const data = await connectServer(id);
  if (!data) { $("#pgStatus").textContent = "Connection failed."; return; }
  state.currentServer = id;
  $("#pgStatus").textContent =
    `Connected: ${data.info.serverInfo?.name || ""} ${data.info.serverInfo?.version || ""} · protocol ${data.info.protocolVersion}`;
  renderDiscovery(data.discovery);
});

function renderDiscovery(disc) {
  state.discovery = disc;
  const tl = $("#toolList");
  tl.innerHTML = "";
  for (const tool of disc.tools) {
    const btn = document.createElement("button");
    btn.className = "toolbtn";
    const flags = tool.security_flags || [];
    btn.innerHTML = `<b>${esc(tool.name)}</b> ${flags.map(() =>
      '<span class="badge flag">advisory</span>').join("")}<br>
      <span class="small">${esc(tool.description || "")}</span>`;
    btn.onclick = () => openTool(tool);
    tl.appendChild(btn);
  }
  const rl = $("#resourceList");
  rl.innerHTML = (disc.resources || []).map((r) =>
    `<div class="card"><b>${esc(r.name || r.uri)}</b><br><span class="small">${esc(r.uri)}</span>
     <br><button data-uri="${esc(r.uri)}">Read</button></div>`).join("") ||
    '<p class="hint">None.</p>';
  rl.querySelectorAll("button[data-uri]").forEach((b) => {
    b.onclick = async () => {
      const { data } = await api("/api/read_resource", {
        method: "POST",
        body: JSON.stringify({ server_id: state.currentServer, uri: b.dataset.uri }),
      });
      setJson($("#respJson"), data.result || data);
      $("#respMeta").textContent = data.latency_ms != null ? `${Math.round(data.latency_ms)} ms` : "";
    };
  });
  const pl = $("#promptList");
  pl.innerHTML = (disc.prompts || []).map((p) =>
    `<div class="card"><b>${esc(p.name)}</b><br><span class="small">${esc(p.description || "")}</span></div>`).join("") ||
    '<p class="hint">None.</p>';
}

function fieldInput(prop, schema) {
  const wrap = document.createElement("label");
  wrap.textContent = prop;
  let input;
  if (schema.enum) {
    input = document.createElement("select");
    for (const v of schema.enum) {
      const o = document.createElement("option");
      o.value = v; o.textContent = v;
      input.appendChild(o);
    }
  } else if (schema.type === "boolean") {
    input = document.createElement("input"); input.type = "checkbox";
  } else if (schema.type === "number" || schema.type === "integer") {
    input = document.createElement("input"); input.type = "number";
    if (schema.type === "integer") input.step = "1";
  } else if (schema.type === "object" || schema.type === "array") {
    input = document.createElement("textarea"); input.rows = 3;
    input.placeholder = "JSON";
  } else {
    input = document.createElement("input"); input.type = "text";
  }
  input.dataset.prop = prop;
  input.dataset.type = schema.type || "string";
  if (schema.default !== undefined && input.type !== "checkbox") input.value = schema.default;
  wrap.appendChild(input);
  if (schema.description) {
    const d = document.createElement("span");
    d.className = "small"; d.textContent = schema.description;
    wrap.appendChild(d);
  }
  return wrap;
}

function openTool(tool) {
  state.currentTool = tool.name;
  const panel = $("#toolPanel");
  const schema = tool.inputSchema || { type: "object", properties: {} };
  const props = schema.properties || {};
  const flags = tool.security_flags || [];
  let html = `<h3>${esc(tool.name)}</h3><p class="small">${esc(tool.description || "")}</p>`;
  if (flags.length) {
    html += `<div class="card"><b class="sev-warning">Security Inspector advisory</b>
      <p class="small">Heuristic flags only, not a guarantee of danger or safety:</p>` +
      flags.map((f) => `<p class="small">· ${esc(f.category)}: ${esc(f.reason)} (matched: ${esc(f.matched.join(", "))})</p>`).join("") +
      `<label class="check"><input type="checkbox" id="confirmFlag">
       I understand and want to run this tool anyway</label></div>`;
  }
  html += `<form id="callForm" class="gridform"></form>
    <label class="check"><input type="checkbox" id="rawMode"> Raw JSON mode</label>
    <textarea id="rawArgs" rows="5" style="width:100%;display:none">{}</textarea>
    <div class="row"><button id="callBtn" class="primary">Execute tool call</button>
    <span id="callMeta" class="hint"></span></div>`;
  panel.innerHTML = html;
  const form = $("#callForm");
  for (const [prop, ps] of Object.entries(props)) {
    form.appendChild(fieldInput(prop, ps || {}));
  }
  $("#rawMode").addEventListener("change", (ev) => {
    $("#rawArgs").style.display = ev.target.checked ? "block" : "none";
    form.style.display = ev.target.checked ? "none" : "grid";
    if (ev.target.checked) $("#rawArgs").value = JSON.stringify(collectArgs(form), null, 2);
  });
  $("#callBtn").onclick = () => executeCall(tool);
}

function collectArgs(form) {
  const args = {};
  form.querySelectorAll("[data-prop]").forEach((input) => {
    const prop = input.dataset.prop, type = input.dataset.type;
    if (input.type === "checkbox") { args[prop] = input.checked; return; }
    const v = input.value;
    if (v === "") return;
    if (type === "number") args[prop] = Number(v);
    else if (type === "integer") args[prop] = parseInt(v, 10);
    else if (type === "object" || type === "array") {
      try { args[prop] = JSON.parse(v); } catch { args[prop] = v; }
    } else args[prop] = v;
  });
  return args;
}

async function executeCall(tool) {
  let args;
  if ($("#rawMode").checked) {
    try { args = JSON.parse($("#rawArgs").value); }
    catch { alert("Raw arguments are not valid JSON."); return; }
  } else {
    args = collectArgs($("#callForm"));
  }
  const confirmed = $("#confirmFlag") ? $("#confirmFlag").checked : false;
  const { status, data } = await api("/api/call", {
    method: "POST",
    body: JSON.stringify({ server_id: state.currentServer, tool: tool.name,
                           arguments: args, confirmed }),
  });
  if (status === 409) {
    $("#callMeta").textContent = "Confirmation required: tick the confirmation box above, then execute again.";
    return;
  }
  if (status === 400 && data.validation_errors) {
    $("#callMeta").textContent = "Validation failed: " + data.validation_errors.join("; ");
    setJson($("#reqJson"), { tool: tool.name, arguments: args });
    return;
  }
  setJson($("#reqJson"), data.request || { tool: tool.name, arguments: args });
  setJson($("#respJson"), data.response || data.result || data);
  $("#respMeta").textContent = data.latency_ms != null
    ? `${Math.round(data.latency_ms)} ms · ${data.status}` : data.status || "";
  $("#callMeta").textContent = data.is_error ? "Tool returned an error result (isError)." : "";
}

/* ---------- suites ---------- */
async function loadSuites() {
  const { data } = await api("/api/suites");
  state.suites = data;
  const list = $("#suiteList");
  list.innerHTML = "";
  for (const s of data) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `<div class="row"><span class="name">${esc(s.name)}</span>
      <span class="pill">${s.cases.length} cases</span></div>
      <div class="row"><button data-act="open">Open</button>
      <button data-act="run">Run suite</button>
      <button data-act="del">Delete</button></div>
      <div class="small" data-runout></div>`;
    card.querySelector('[data-act="open"]').onclick = () => showSuite(s.id);
    card.querySelector('[data-act="run"]').onclick = async () => {
      const out = card.querySelector("[data-runout]");
      out.textContent = "Running…";
      const { status, data: run } = await api(`/api/suites/${s.id}/run`, { method: "POST", body: "{}" });
      out.textContent = status === 200
        ? `Run ${run.id}: ${run.passed} passed, ${run.failed} failed.` : ("Run failed: " + (run.error || status));
      showSuite(s.id);
    };
    card.querySelector('[data-act="del"]').onclick = async () => {
      await api("/api/suites/" + s.id, { method: "DELETE" });
      loadSuites();
    };
    list.appendChild(card);
  }
}

$("#suiteForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  await api("/api/suites", {
    method: "POST",
    body: JSON.stringify({ name: fd.get("name"), server_id: Number(fd.get("server_id")) }),
  });
  ev.target.reset();
  loadSuites();
});

async function showSuite(id) {
  const suite = state.suites.find((s) => s.id === id) || (await api("/api/suites")).data.find((s) => s.id === id);
  if (!suite) return;
  const box = $("#suiteDetail");
  let html = `<h3>${esc(suite.name)}</h3>`;
  html += suite.cases.map((c) => `<div class="card"><b>${esc(c.tool_name)}</b>
    <span class="small">${esc(JSON.stringify(c.arguments))}</span><br>
    <span class="small">expect: ${esc(c.expect_status)}` +
    (c.contains_text ? ` · contains "${esc(c.contains_text)}"` : "") +
    (c.jsonpath ? ` · path ${esc(c.jsonpath)} = ${esc(JSON.stringify(c.jsonpath_equals))}` : "") +
    (c.max_latency_ms ? ` · max ${c.max_latency_ms} ms` : "") + `</span></div>`).join("");
  html += `<h4>Add a case</h4>
    <form id="caseForm" class="gridform">
      <label>Tool name <input name="tool_name" required></label>
      <label>Arguments (JSON) <textarea name="arguments" rows="2">{}</textarea></label>
      <label>Expect status <select name="expect_status"><option>success</option><option>error</option></select></label>
      <label>Result contains <input name="contains_text"></label>
      <label>JSON path <input name="jsonpath" placeholder="sum"></label>
      <label>JSON path equals (JSON) <input name="jsonpath_equals" placeholder="5"></label>
      <label>Max latency ms <input name="max_latency_ms" type="number"></label>
      <button type="submit">Add case</button>
    </form>
    <h4>Runs</h4><div id="runList"></div>
    <h4>Regression compare</h4>
    <p class="small">Pick two run IDs from this suite and compare them.</p>
    <input id="cmpA" type="number" placeholder="Baseline run ID" style="width:150px">
    <input id="cmpB" type="number" placeholder="Current run ID" style="width:150px">
    <button id="cmpRuns">Compare runs</button>
    <div id="cmpOut"></div>`;
  box.innerHTML = html;
  $("#caseForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    let argsObj = {}, equals = null;
    try { argsObj = JSON.parse(fd.get("arguments") || "{}"); } catch { alert("Arguments must be JSON."); return; }
    if (fd.get("jsonpath_equals")) {
      try { equals = JSON.parse(fd.get("jsonpath_equals")); } catch { equals = fd.get("jsonpath_equals"); }
    }
    await api(`/api/suites/${id}/cases`, {
      method: "POST",
      body: JSON.stringify({
        tool_name: fd.get("tool_name"), arguments: argsObj,
        expect_status: fd.get("expect_status"),
        contains_text: fd.get("contains_text") || "",
        jsonpath: fd.get("jsonpath") || "", jsonpath_equals: equals,
        max_latency_ms: fd.get("max_latency_ms") ? Number(fd.get("max_latency_ms")) : null,
      }),
    });
    await loadSuites();
    showSuite(id);
  });
  const { data: runs } = await api(`/api/suites/${id}/runs`);
  $("#runList").innerHTML = runs.map((r) =>
    `<div class="card"><b>Run ${r.id}</b> <span class="small">${new Date(r.ts * 1000).toLocaleString()}</span><br>
     <span class="small">${r.passed} passed, ${r.failed} failed</span>` +
     r.results.map((res) => `<br><span class="small">${res.passed ? "✓" : "✗"} ${esc(res.tool_name)}` +
       (res.failures && res.failures.length ? " · " + esc(res.failures.join("; ")) : "") + "</span>").join("") +
     "</div>").join("") || '<p class="hint">No runs yet.</p>';
  $("#cmpRuns").onclick = async () => {
    const a = $("#cmpA").value, b = $("#cmpB").value;
    const { data } = await api(`/api/compare_runs?a=${a}&b=${b}`);
    if (data.error) { $("#cmpOut").innerHTML = `<p class="sev-error">${esc(data.error)}</p>`; return; }
    $("#cmpOut").innerHTML = `<p class="small">Regressed: ${data.summary.regressed} · Fixed: ${data.summary.fixed} ·
      Added: ${data.summary.added} · Removed: ${data.summary.removed} · Unchanged: ${data.summary.unchanged}</p>` +
      data.rows.map((r) => `<div class="small">Case ${r.case_id} (${esc(r.tool_name || "")}): <b>${esc(r.status)}</b>` +
        (r.latency_delta_ms != null ? ` · latency Δ ${r.latency_delta_ms} ms` : "") + "</div>").join("");
  };
}

/* ---------- compare ---------- */
function renderComparePick() {
  const box = $("#comparePick");
  box.innerHTML = state.servers.map((s) =>
    `<label class="check"><input type="checkbox" value="${s.id}"> ${esc(s.name)}</label>`).join(" ");
}
$("#compareBtn").addEventListener("click", async () => {
  const ids = [...document.querySelectorAll("#comparePick input:checked")].map((i) => i.value);
  if (ids.length < 2) { alert("Pick at least two servers."); return; }
  const { data } = await api("/api/compare?ids=" + ids.join(","));
  const cols = ["name", "transport", "tools", "resources", "prompts", "health", "median_latency_ms", "test_pass_rate"];
  let html = "<table><tr><th></th>" + data.map((d) => `<th>${esc(d.name)}</th>`).join("") + "</tr>";
  for (const col of cols) {
    html += `<tr><th>${esc(col)}</th>` + data.map((d) =>
      `<td>${esc(Array.isArray(d[col]) ? d[col].join(", ") : (d[col] ?? "no data"))}</td>`).join("") + "</tr>";
  }
  $("#compareTable").innerHTML = html + "</table>";
});

/* ---------- history ---------- */
async function loadHistory() {
  const sid = $("#histServer").value, kind = $("#histKind").value;
  const params = new URLSearchParams();
  if (sid) params.set("server_id", sid);
  if (kind) params.set("kind", kind);
  const { data } = await api("/api/history?" + params.toString());
  $("#historyList").innerHTML = data.map((e) =>
    `<div class="card"><div class="row"><b>${esc(e.kind)}</b> <span>${esc(e.method || "")}</span>
     <span class="pill ${e.status === "error" ? "" : "on"}">${esc(e.status || "")}</span>
     <span class="small">${new Date(e.ts * 1000).toLocaleString()}${e.latency_ms != null ? " · " + Math.round(e.latency_ms) + " ms" : ""}</span></div>
     ${e.error ? `<div class="sev-error small">${esc(e.error)}</div>` : ""}
     <details><summary>Raw JSON</summary><pre class="json">${esc(JSON.stringify({ request: e.request, response: e.response }, null, 2))}</pre></details></div>`
  ).join("") || '<p class="hint">No events recorded yet.</p>';
}
$("#histRefresh").addEventListener("click", loadHistory);
$("#histServer").addEventListener("change", loadHistory);
$("#histKind").addEventListener("change", loadHistory);

/* ---------- demo (simulated) ---------- */
async function loadDemo() {
  const { data } = await api("/api/demo");
  const box = $("#demoContent");
  let html = `<div class="card"><span class="badge sim">SIMULATED</span>
    <b>${esc(data.server.name)}</b> <span class="small">${esc(data.label)}</span></div>`;
  html += "<h3>Discovered tools (simulated)</h3>" + data.discovery.tools.map((t) =>
    `<div class="card"><b>${esc(t.name)}</b><br><span class="small">${esc(t.description)}</span></div>`).join("");
  html += "<h3>Example calls (simulated)</h3>" + data.calls.calls.map((c) =>
    `<div class="card"><b>${esc(c.tool)}</b> <span class="pill">${esc(c.status)}</span>
     <span class="small">${c.latency_ms} ms</span>
     ${c.note ? `<br><span class="small">${esc(c.note)}</span>` : ""}
     <div class="jsoncols"><div><h4>Request</h4><pre class="json">${esc(JSON.stringify(c.request, null, 2))}</pre></div>
     <div><h4>Response</h4><pre class="json">${esc(JSON.stringify(c.response, null, 2))}</pre></div></div></div>`).join("");
  html += `<div class="card"><b>Connection failure scenario (simulated)</b><br>
    <span class="small">${esc(data.calls.connection_failure.evidence)}<br>
    Doctor: ${esc(data.calls.connection_failure.doctor_recommendation)}</span></div>`;
  html += "<h3>Connection Doctor (simulated)</h3>" + data.doctor.findings.map((f) =>
    `<div class="card"><span class="sev-${esc(f.severity)}"><b>${esc(f.severity.toUpperCase())}</b></span>
     <b>${esc(f.check)}</b><br>${esc(f.evidence)}` +
     (f.recommendation ? `<br><span class="small">${esc(f.recommendation)}</span>` : "") + "</div>").join("");
  html += `<h3>Regression suite (simulated)</h3><div class="card">
    ${esc(data.suite_run.suite_name)}: ${data.suite_run.passed} passed, ${data.suite_run.failed} failed<br>
    <span class="small">${esc(data.suite_run.regression_note)}</span></div>`;
  box.innerHTML = html;
}

/* ---------- init ---------- */
loadServers();
