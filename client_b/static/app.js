const API = "http://127.0.0.1:8000/api";
const state = { page: 1, pageSize: 20, total: 0, selected: null };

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
  const params = new URLSearchParams({
    page: state.page,
    page_size: state.pageSize,
  });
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
    tr.innerHTML = `
      <td>${c.caseId}</td>
      <td>${c.shipment}</td>
      <td>${c.recipient}</td>
      <td>${c.planId ?? "—"}</td>
      <td>${c.state ?? "—"}</td>`;
    tr.onclick = () => openCard(c);
    tbody.appendChild(tr);
  }
  document.getElementById("page-info").textContent = `стр. ${state.page}`;
}

async function openCard(c) {
  state.selected = c.caseId;
  const r = await fetch(`${API}/packages?plan_id=${c.planId ?? ""}`);
  const d = await r.json();

  const html = d.items.map(p => {
    const pct = Math.round((p.filled_mb / 10) * 100);
    return `
      <div class="card">
        <strong>Пакет ${p.code}</strong> · ${p.status} · ${p.files_count} файлов · ${p.filled_mb}/10 МБ
        <div class="bar"><div style="width:${pct}%"></div></div>
      </div>`;
  }).join("") || "<p>Пакетов пока нет.</p>";

  document.getElementById("b2-content").innerHTML = `
    <h3>Дело ${c.caseId} · ${c.shipment} → ${c.recipient}</h3>
    ${html}
  `;
  document.getElementById("screen-b1").hidden = true;
  document.getElementById("screen-b2").hidden = false;
}

document.getElementById("btn-search").onclick = () => { state.page = 1; loadCases(); };
document.getElementById("btn-reset").onclick = () => {
  document.getElementById("f-shipment").value = "";
  document.getElementById("f-status").value = "";
  state.page = 1;
  loadCases();
};
document.getElementById("btn-prev").onclick = () => {
  if (state.page > 1) { state.page--; loadCases(); }
};
document.getElementById("btn-next").onclick = () => {
  if (state.page * state.pageSize < state.total) { state.page++; loadCases(); }
};
document.getElementById("btn-back").onclick = () => {
  document.getElementById("screen-b2").hidden = true;
  document.getElementById("screen-b1").hidden = false;
  loadCases();
};

ping();
loadCases();