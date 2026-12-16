const API = "http://127.0.0.1:8000/api";
let files = [
  { code: "F1", size_mb: 6 },
  { code: "F2", size_mb: 4 }
];

async function ping() {
  try {
    const r = await fetch(`${API}/ping`);
    const d = await r.json();
    document.getElementById("server-status").textContent = `сервер: ок (таблиц ${d.schema_tables})`;
  } catch {
    document.getElementById("server-status").textContent = "сервер: НЕДОСТУПЕН";
  }
}

function renderFiles() {
  const box = document.getElementById("a-files");
  box.innerHTML = "";
  files.forEach((f, i) => {
    const row = document.createElement("div");
    row.className = "file-row";
    row.innerHTML = `
      <span>${i + 1}.</span>
      <input value="${f.code}" data-code="${i}" placeholder="F1">
      <input type="number" value="${f.size_mb}" data-size="${i}" placeholder="МБ">
      <span>МБ</span>
      <button data-up="${i}" ${i === 0 ? "disabled" : ""}>↑</button>
      <button data-down="${i}" ${i === files.length - 1 ? "disabled" : ""}>↓</button>
      <button data-del="${i}">×</button>
    `;
    box.appendChild(row);
  });

  box.querySelectorAll("input[data-code]").forEach(inp => {
    inp.oninput = () => { files[+inp.dataset.code].code = inp.value.trim(); };
  });
  box.querySelectorAll("input[data-size]").forEach(inp => {
    inp.oninput = () => { files[+inp.dataset.size].size_mb = parseInt(inp.value, 10) || 0; };
  });
  box.querySelectorAll("button[data-up]").forEach(btn => {
    btn.onclick = () => { const i = +btn.dataset.up; if (i > 0) { [files[i - 1], files[i]] = [files[i], files[i - 1]]; renderFiles(); } };
  });
  box.querySelectorAll("button[data-down]").forEach(btn => {
    btn.onclick = () => { const i = +btn.dataset.down; if (i < files.length - 1) { [files[i + 1], files[i]] = [files[i], files[i + 1]]; renderFiles(); } };
  });
  box.querySelectorAll("button[data-del]").forEach(btn => {
    btn.onclick = () => { const i = +btn.dataset.del; files.splice(i, 1); renderFiles(); };
  });
}

document.getElementById("a-add").onclick = () => {
  files.push({ code: "F" + (files.length + 1), size_mb: 5 });
  renderFiles();
};

document.getElementById("a-send").onclick = async () => {
  const msg = document.getElementById("a-msg");
  msg.textContent = "";
  const shipment = document.getElementById("a-shipment").value.trim();
  const recipient = document.getElementById("a-recipient").value.trim();
  if (!shipment || !recipient) { msg.textContent = "Заполни код отправки и адресата"; return; }
  if (!files.length) { msg.textContent = "Нужен хотя бы один файл"; return; }
  for (const f of files) {
    if (!f.code) { msg.textContent = "Пустой код файла"; return; }
    if (!f.size_mb || f.size_mb <= 0) { msg.textContent = `Файл ${f.code}: размер должен быть > 0`; return; }
  }

  const body = {
    command_id: "a-case-" + Date.now(),
    author: "author1",
    shipment_code: shipment,
    recipient: recipient,
    files: files.map((f, i) => ({ code: f.code, size_mb: f.size_mb, position: i + 1 }))
  };

  const r = await fetch(`${API}/cases`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body)
  });
  const text = await r.text();
  if (!r.ok) { msg.textContent = "ОШИБКА: " + text; return; }
  msg.textContent = "Отправлено: " + text;
};

ping();
renderFiles();