const API = "http://127.0.0.1:8000/api";
const state = { page: 1, pageSize: 20, total: 0, selected: null, currentCase: null };

function show(id) {
  ["screen-b1","screen-b2","screen-b3","screen-b4"].forEach(x => {
    document.getElementById(x).hidden = (x !== id);
  });
}

async function ping() {
  try {
    const r = await fetch(`${API}/ping`);
    const d = await r.json();
    document.getElementById("server-status").textContent =
      `сервер: ок (таблиц ${d.schema_tables})`;
  } catch {
    document.getElementById("server-status").textContent = "сервер: НЕДОСТУПЕН";
  }
}

async function loadCases() {
  const params = new URLSearchParams({ page: state.page, page_size: state.pageSize });
  const s = document.getElementById("f-shipment").value.trim();
  const st = document.getElementById("f-status").value;
  if (s) params.set("shipment", s);
  if (st) params.set("status", st);

  const r = await fetch(`${API}/cases?${params}`);
  const d = await r.json();
  state.total = d.total;
  document.getElementById("match-count").textContent = `Совпадений: ${d.total}`;

  const tbody = document.querySelector("#table-cases tbody");
  tbody.innerHTML = "";
  if (!d.items.length) {
    tbody.innerHTML = `<tr><td colspan="5">Ничего не найдено. Измените фильтр.</td></tr>`;
  }
  for (const c of d.items) {
    const tr = document.createElement("tr");
    if (state.selected === c.caseId) tr.classList.add("selected");
    tr.innerHTML = `<td>${c.caseId}</td><td>${c.shipment}</td><td>${c.recipient}</td>
                    <td>${c.planId ?? "—"}</td><td>${c.state ?? "—"}</td>`;
    tr.onclick = () => openCard(c);
    tbody.appendChild(tr);
  }
  document.getElementById("page-info").textContent = `стр. ${state.page}`;
}

async function openCard(c) {
  state.selected = c.caseId;
  state.currentCase = c;
  const r = await fetch(`${API}/packages?plan_id=${c.planId ?? ""}`);
  const d = await r.json();

  const html = d.items.map(p => {
    const pct = Math.round((p.filled_mb / 10) * 100);
    return `<div class="card"><strong>Пакет ${p.code}</strong> · ${p.status} ·
      ${p.files_count} файлов · ${p.filled_mb}/10 МБ
      <div class="bar"><div style="width:${pct}%"></div></div></div>`;
  }).join("") || "<p>Пакетов пока нет. Перейди в B3 и выполни упаковку.</p>";

  document.getElementById("b2-content").innerHTML =
    `<h3>Дело ${c.caseId} · ${c.shipment} → ${c.recipient} (план ${c.planId ?? "—"})</h3>${html}`;
  show("screen-b2");
}

// ---- B3: создание/редактирование ----
document.getElementById("form-case").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const errBox = document.getElementById("err-case");
  errBox.textContent = "";

  const raw = f.files.value.trim();
  let files = [];
  if (raw) {
    const parts = raw.split(",").map(x => x.trim()).filter(Boolean);
    for (let i = 0; i < parts.length; i++) {
      const [code, sizeStr] = parts[i].split(":");
      const size = parseInt(sizeStr, 10);
      if (!code || isNaN(size)) {
        errBox.textContent = `Ошибка в файле ${parts[i]}: ожидается "код:размер"`;
        return;
      }
      if (size <= 0) {
        errBox.textContent = `Файл ${code}: объём должен быть положительным`;
        return;
      }
      files.push({ code: code.trim(), size_mb: size, position: i + 1 });
    }
  }
  if (!files.length) {
    errBox.textContent = "Нужно указать хотя бы один файл";
    return;
  }

  const editId = f.id.value.trim();
  let r;
  if (editId) {
    const body = {
      command_id: "upd-" + Date.now(),
      author: "author1",
      recipient: f.recipient.value.trim(),
      files
    };
    r = await fetch(`${API}/cases/${editId}`, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)
    });
  } else {
    const body = {
      command_id: "case-" + Date.now(),
      author: "author1",
      shipment_code: f.shipment.value.trim(),
      recipient: f.recipient.value.trim(),
      files
    };
    r = await fetch(`${API}/cases`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)
    });
  }

  if (!r.ok) {
    errBox.textContent = "Ошибка: " + (await r.text());
    return;
  }
  const res = await r.json();
  alert("Сохранено: " + JSON.stringify(res));
  f.reset();
  state.page = 1;
  loadCases();
};

// ---- B3: CSV ----
document.getElementById("btn-csv-preview").onclick = async () => {
  const msg = document.getElementById("csv-msg");
  msg.textContent = "";
  const fileInput = document.getElementById("csv-file");
  if (!fileInput.files.length) { msg.textContent = "Выбери файл CSV"; return; }
  const shipment = document.getElementById("csv-shipment").value.trim();
  if (!shipment) { msg.textContent = "Укажи код отправки"; return; }
  const author = document.getElementById("csv-author").value;

  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  const r = await fetch(`${API}/import-csv/${encodeURIComponent(shipment)}?author=${author}&preview=true`, {
    method: "POST", body: fd
  });
  const text = await r.text();
  if (!r.ok) {
    msg.textContent = "ОШИБКА: " + text;
    document.querySelector("#csv-preview-table tbody").innerHTML = "";
    document.getElementById("btn-csv-confirm").disabled = true;
    return;
  }
  const d = JSON.parse(text);
  const rows = d.rows || [];
  const tbody = document.querySelector("#csv-preview-table tbody");
  tbody.innerHTML = rows.map(x =>
    `<tr><td>${x.file}</td><td>${x.size_mb}</td><td>${x.position}</td></tr>`).join("");
  msg.textContent = `Предпросмотр: новых ${d.accepted}, пропущено ${d.skipped}`;
  document.getElementById("btn-csv-confirm").disabled =
    (document.getElementById("csv-author").value !== "coordinator");
};

document.getElementById("csv-author").onchange = () => {
  document.getElementById("btn-csv-confirm").disabled =
    (document.getElementById("csv-author").value !== "coordinator");
};

document.getElementById("btn-csv-confirm").onclick = async () => {
  const msg = document.getElementById("csv-msg");
  msg.textContent = "";
  const fileInput = document.getElementById("csv-file");
  if (!fileInput.files.length) { msg.textContent = "Выбери файл CSV"; return; }
  const shipment = document.getElementById("csv-shipment").value.trim();
  const author = document.getElementById("csv-author").value;
  if (author !== "coordinator") {
    msg.textContent = "Импорт подтверждает только Координатор доставки";
    return;
  }
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  const r = await fetch(`${API}/import-csv/${encodeURIComponent(shipment)}?author=${author}&preview=false`, {
    method: "POST", body: fd
  });
  const text = await r.text();
  if (!r.ok) {
    msg.textContent = "ОШИБКА: " + text;
    return;
  }
  const d = JSON.parse(text);
  msg.textContent = `Импортировано: принято ${d.accepted}, пропущено ${d.skipped}`;
  loadCases();
};

// ---- B3: упаковка ----
document.getElementById("btn-pack-preview").onclick = async () => {
  const planId = document.getElementById("pack-plan-id").value;
  const msg = document.getElementById("pack-msg");
  const box = document.getElementById("pack-preview");
  msg.textContent = ""; box.innerHTML = "";
  if (!planId) { msg.textContent = "Укажи ID плана"; return; }
  const r = await fetch(`${API}/plans/${planId}/pack-preview`, { method: "POST" });
  const text = await r.text();
  if (!r.ok) { msg.textContent = "ОШИБКА: " + text; return; }
  const d = JSON.parse(text);
  box.innerHTML = d.packages.map(p => {
    const pct = Math.round(p.total_mb / 10 * 100);
    return `<div class="card">
      <strong>Предложение ${p.suggest_code}</strong> · ${p.total_mb}/10 МБ · свободно ${p.free_mb} МБ
      <div class="bar"><div style="width:${pct}%"></div></div>
      <div>Файлы: ${p.files.map(f => `${f.code}(${f.size_mb})`).join(", ")}</div>
    </div>`;
  }).join("");
  msg.textContent = "Это предпросмотр. База не изменена.";
};

document.getElementById("btn-pack-apply").onclick = async () => {
  const planId = document.getElementById("pack-plan-id").value;
  const msg = document.getElementById("pack-msg");
  msg.textContent = "";
  if (!planId) { msg.textContent = "Укажи ID плана"; return; }
  const r = await fetch(`${API}/plans/${planId}/pack-apply`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      command_id: "pack-" + Date.now(),
      author: "secretary",
      expected_package_count: 0
    })
  });
  const text = await r.text();
  if (!r.ok) {
    msg.textContent = "ОШИБКА/РАСХОЖДЕНИЕ: " + text;
    return;
  }
  msg.textContent = "Упаковка проведена: " + text;
  loadCases();
};

// ---- B4: история ----
document.getElementById("btn-hist-load").onclick = async () => {
  const type = document.getElementById("hist-type").value;
  const id = document.getElementById("hist-id").value;
  const box = document.getElementById("hist-content");
  box.innerHTML = "";
  if (!id) { box.textContent = "Укажи ID"; return; }
  const r = await fetch(`${API}/history/${type}/${id}`);
  const d = await r.json();
  if (!d.items.length) { box.textContent = "Событий нет"; return; }
  box.innerHTML = d.items.map(e => `
    <div class="hist-row" data-id="${e.id}">
      #${e.id} · ${e.moment} · ${e.user_name} ·
      ${e.old_state || "—"} → ${e.new_state || "—"}
      ${e.reason ? " · причина: " + e.reason : ""}
    </div>`).join("");
  document.querySelectorAll(".hist-row").forEach(row => {
    row.onclick = () => {
      const ev = d.items.find(x => x.id == row.dataset.id);
      let detail = document.getElementById("hist-detail");
      if (!detail) {
        detail = document.createElement("div");
        detail.id = "hist-detail";
        detail.className = "hist-detail";
        box.appendChild(detail);
      }
      detail.textContent = JSON.stringify(ev, null, 2);
    };
  });
};

// ---- навигация ----
document.getElementById("nav-b1").onclick = () => { show("screen-b1"); loadCases(); };
document.getElementById("nav-b3").onclick = () => { show("screen-b3"); };
document.getElementById("btn-back").onclick = () => { show("screen-b1"); loadCases(); };
document.getElementById("btn-open-b3").onclick = () => {
  if (state.currentCase?.planId) {
    document.getElementById("pack-plan-id").value = state.currentCase.planId;
  }
  show("screen-b3");
};
document.getElementById("btn-open-b4").onclick = () => {
  show("screen-b4");
  if (state.currentCase) {
    document.getElementById("hist-type").value = "plan";
    document.getElementById("hist-id").value = state.currentCase.planId ?? "";
  }
};
document.getElementById("btn-b3-back").onclick = () => { show("screen-b1"); loadCases(); };
document.getElementById("btn-b4-back").onclick = () => { show("screen-b1"); loadCases(); };
document.getElementById("btn-search").onclick = () => { state.page = 1; loadCases(); };
document.getElementById("btn-reset").onclick = () => {
  document.getElementById("f-shipment").value = "";
  document.getElementById("f-status").value = "";
  state.page = 1; loadCases();
};
document.getElementById("btn-prev").onclick = () => { if (state.page > 1) { state.page--; loadCases(); } };
document.getElementById("btn-next").onclick = () => {
  if (state.page * state.pageSize < state.total) { state.page++; loadCases(); }
};

ping();
loadCases();
document.getElementById("btn-rebuild").onclick = async () => {
  const planId = document.getElementById("rebuild-plan-id").value;
  const fileId = document.getElementById("rebuild-file-id").value;
  const msg = document.getElementById("rebuild-msg");
  msg.textContent = "";
  if (!planId || !fileId) { msg.textContent = "Укажи ID плана и ID файла"; return; }

  const r = await fetch(`${API}/plans/${planId}/rebuild?exclude_file_id=${fileId}&author=coordinator`, {
    method: "POST"
  });
  const text = await r.text();
  if (!r.ok) { msg.textContent = "ОШИБКА: " + text; return; }
  msg.textContent = "Пересобрано: " + text;
  loadCases();
};