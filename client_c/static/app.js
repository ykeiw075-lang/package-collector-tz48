const API = "http://127.0.0.1:8000/api";
const state = { currentPackage: null, expected: [], lastDiff: null };

async function ping() {
  try {
    const r = await fetch(`${API}/ping`);
    const d = await r.json();
    document.getElementById("server-status").textContent = `сервер: ок (таблиц ${d.schema_tables})`;
  } catch {
    document.getElementById("server-status").textContent = "сервер: НЕДОСТУПЕН";
  }
}

function show(id) {
  document.getElementById("screen-c1").hidden = (id !== "screen-c1");
  document.getElementById("screen-c2").hidden = (id !== "screen-c2");
}

async function loadPackages() {
  const r = await fetch(`${API}/packages`);
  const d = await r.json();
  const tbody = document.querySelector("#table-packages tbody");
  tbody.innerHTML = "";
  if (!d.items.length) {
    tbody.innerHTML = `<tr><td colspan="5">Пакетов нет</td></tr>`;
    return;
  }
  for (const p of d.items) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${p.id}</td><td>${p.code}</td><td>${p.status}</td><td>${p.files_count}</td><td>${p.filled_mb}</td>`;
    tr.onclick = () => openPackage(p);
    tbody.appendChild(tr);
  }
}

async function openPackage(p) {
  state.currentPackage = p;
  state.lastDiff = null;
  document.getElementById("c2-msg").textContent = "";
  document.getElementById("compare-result").innerHTML = "";
  document.getElementById("actual-files").value = "";

  const r = await fetch(`${API}/packages/${p.id}/items`);
  const d = await r.json();
  state.expected = d.items || [];

  document.getElementById("c2-header").innerHTML =
    `<strong>Пакет ${p.code}</strong> (ID ${p.id}) · статус: ${p.status} · ${p.filled_mb}/10 МБ`;

  const expBody = document.querySelector("#table-expected tbody");
  expBody.innerHTML = state.expected.map(it =>
    `<tr><td>${it.code}</td><td>${it.size_mb}</td><td>${it.position}</td></tr>`
  ).join("") || `<tr><td colspan="3">Нет файлов</td></tr>`;

  show("screen-c2");
}

function parseActual(str) {
  const parts = str.split(",").map(x => x.trim()).filter(Boolean);
  const result = [];
  for (const p of parts) {
    const [code, sizeStr] = p.split(":");
    const size = parseInt(sizeStr, 10);
    if (!code || isNaN(size) || size <= 0) {
      return { ok: false, error: `Неверный формат: "${p}". Ожидается "код:размер"` };
    }
    result.push({ code: code.trim(), size_mb: size });
  }
  return { ok: true, files: result };
}

document.getElementById("btn-check").onclick = () => {
  const raw = document.getElementById("actual-files").value.trim();
  const box = document.getElementById("compare-result");
  box.innerHTML = "";
  state.lastDiff = null;

  const parsed = parseActual(raw);
  if (!parsed.ok) {
    box.innerHTML = `<div class="error">${parsed.error}</div>`;
    return;
  }

  const actual = parsed.files;
  const actualByCode = new Map(actual.map(f => [f.code, f.size_mb]));
  const expectedByCode = new Map(state.expected.map(f => [f.code, f.size_mb]));

  const missing = [];
  const sizeMismatch = [];
  const extra = [];

  for (const exp of state.expected) {
    if (!actualByCode.has(exp.code)) missing.push(exp);
    else if (actualByCode.get(exp.code) !== exp.size_mb)
      sizeMismatch.push({ code: exp.code, expected: exp.size_mb, actual: actualByCode.get(exp.code) });
  }
  for (const act of actual) {
    if (!expectedByCode.has(act.code)) extra.push(act);
  }

  const diffs = [];
  if (missing.length) diffs.push(`Не хватает: ${missing.map(f => `${f.code}(${f.size_mb} МБ)`).join(", ")}`);
  if (sizeMismatch.length) diffs.push(`Неверный размер: ${sizeMismatch.map(x => `${x.code} ожидалось ${x.expected}, пришло ${x.actual}`).join("; ")}`);
  if (extra.length) diffs.push(`Лишние коды: ${extra.map(f => `${f.code}(${f.size_mb} МБ)`).join(", ")}`);

  state.lastDiff = diffs;

  if (!diffs.length) {
    box.innerHTML = `<div class="expected">Состав совпадает полностью.</div>`;
  } else {
    box.innerHTML = `<div class="missing">Обнаружены отличия:</div><ul>` +
      diffs.map(d => `<li>${d}</li>`).join("") + `</ul>`;
  }
};

async function sendReceipt(result) {
  const p = state.currentPackage;
  if (!p) return;
  const msg = document.getElementById("c2-msg");
  msg.textContent = "";

  if (result === "fail" && (!state.lastDiff || !state.lastDiff.length)) {
    msg.textContent = "Сначала нажмите «Сверить» и убедитесь, что есть отличия.";
    return;
  }

  const reason = result === "fail" ? state.lastDiff.join(" | ") : null;
  const body = {
    command_id: "rcpt-" + Date.now(),
    author: "recipient1",
    package_code: p.code,
    result,
    reason
  };

  const r = await fetch(`${API}/receipts`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body)
  });
  const text = await r.text();
  if (!r.ok) {
    msg.textContent = "ОШИБКА: " + text;
    return;
  }
  msg.textContent = "Квитанция сохранена: " + text;
  await loadPackages();
}

document.getElementById("btn-accept").onclick = () => sendReceipt("ok");
document.getElementById("btn-reject").onclick = () => sendReceipt("fail");
document.getElementById("btn-back2").onclick = () => { show("screen-c1"); loadPackages(); };

ping();
loadPackages();