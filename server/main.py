from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Optional
import json

from .db import get_conn, init_db

app = FastAPI(title="Packaging API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class CaseIn(BaseModel):
    command_id: str
    author: str
    shipment_code: str
    recipient: str
    files: list[dict]


class ReceiptIn(BaseModel):
    command_id: str
    author: str
    package_code: str
    result: str
    reason: Optional[str] = None

class CaseUpdateIn(BaseModel):
    command_id: str
    author: str
    recipient: str
    files: Optional[list[dict]] = None

@app.get("/api/ping")
def ping():
    conn = get_conn()
    tables = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
    ).fetchone()[0]
    conn.close()
    return {"ok": True, "schema_tables": tables}


@app.post("/api/cases")
def create_case(body: CaseIn):
    conn = get_conn()
    row = conn.execute(
        "SELECT result FROM command WHERE id=?", (body.command_id,)
    ).fetchone()
    if row:
        conn.close()
        return json.loads(row["result"])

    cur = conn.execute(
        "INSERT INTO shipment(code, date, recipient) VALUES (?,?,?)",
        (body.shipment_code, now_iso(), body.recipient),
    )
    shipment_id = cur.lastrowid

    for f in body.files:
        conn.execute(
            "INSERT INTO file(shipment_id, code, size_mb, position) VALUES (?,?,?,?)",
            (shipment_id, f["code"], int(f["size_mb"]), int(f["position"])),
        )

    cur = conn.execute(
        "INSERT INTO plan(shipment_id, number, state) VALUES (?,?,?)",
        (shipment_id, 1, "prepared"),
    )
    plan_id = cur.lastrowid

    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (now_iso(), body.author, "plan", plan_id, None, "prepared", body.command_id),
    )

    result = {"caseId": shipment_id, "planId": plan_id, "version": 1, "state": "prepared"}
    conn.execute(
        "INSERT INTO command(id, kind, payload, result) VALUES (?,?,?,?)",
        (body.command_id, "create_case", json.dumps(body.model_dump()), json.dumps(result)),
    )
    conn.commit()
    conn.close()
    return result


@app.get("/api/cases")
def list_cases(
    shipment: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
):
    conn = get_conn()
    sql = """
      SELECT s.id AS caseId, s.code AS shipment, s.recipient,
             p.id AS planId, p.state, p.number
      FROM shipment s LEFT JOIN plan p ON p.shipment_id = s.id
      WHERE 1=1
    """
    args = []
    if shipment:
        sql += " AND s.code LIKE ?"
        args.append(f"%{shipment}%")
    if status:
        sql += " AND p.state = ?"
        args.append(status)

    total = conn.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    sql += " LIMIT ? OFFSET ?"
    args += [page_size, (page - 1) * page_size]

    rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
    conn.close()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@app.get("/api/packages")
def list_packages(plan_id: Optional[int] = None):
    conn = get_conn()
    sql = """
      SELECT pk.id, pk.code, pk.status, pk.plan_id,
             COALESCE(SUM(f.size_mb),0) AS filled_mb,
             COUNT(f.id) AS files_count
      FROM package pk
      LEFT JOIN package_item pi ON pi.package_id = pk.id
      LEFT JOIN file f ON f.id = pi.file_id
      WHERE 1=1
    """
    args = []
    if plan_id:
        sql += " AND pk.plan_id = ?"
        args.append(plan_id)
    sql += " GROUP BY pk.id ORDER BY pk.code"

    rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
    conn.close()
    return {"items": rows}


@app.post("/api/receipts")
def create_receipt(body: ReceiptIn):
    conn = get_conn()
    row = conn.execute(
        "SELECT result FROM command WHERE id=?", (body.command_id,)
    ).fetchone()
    if row:
        conn.close()
        return json.loads(row["result"])

    pkg = conn.execute(
        "SELECT id, status FROM package WHERE code=?", (body.package_code,)
    ).fetchone()
    if not pkg:
        conn.close()
        raise HTTPException(404, "Пакет не найден")

    conn.execute(
        "INSERT INTO receipt(package_id, moment, result, reason) VALUES (?,?,?,?)",
        (pkg["id"], now_iso(), body.result, body.reason),
    )

    new_status = "confirmed" if body.result == "ok" else "sent"
    conn.execute("UPDATE package SET status=? WHERE id=?", (new_status, pkg["id"]))

    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, reason, command_id)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (now_iso(), body.author, "package", pkg["id"],
         pkg["status"], new_status, body.reason, body.command_id),
    )

    result = {"packageId": pkg["id"], "status": new_status}
    conn.execute(
        "INSERT INTO command(id, kind, payload, result) VALUES (?,?,?,?)",
        (body.command_id, "receipt", json.dumps(body.model_dump()), json.dumps(result)),
    )
    conn.commit()
    conn.close()
    return result


@app.get("/api/history/{object_type}/{object_id}")
def history(object_type: str, object_id: int):
    conn = get_conn()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM event WHERE object_type=? AND object_id=? ORDER BY id",
            (object_type, object_id),
        ).fetchall()
    ]
    conn.close()
    return {"items": rows}

@app.put("/api/cases/{shipment_id}")
def update_case(shipment_id: int, body: CaseUpdateIn):
    conn = get_conn()
    row = conn.execute("SELECT result FROM command WHERE id=?", (body.command_id,)).fetchone()
    if row:
        conn.close()
        return json.loads(row["result"])

    ship = conn.execute("SELECT * FROM shipment WHERE id=?", (shipment_id,)).fetchone()
    if not ship:
        conn.close()
        raise HTTPException(404, "Отправка не найдена")

    # проверяем: есть ли уже пакеты по этой отправке
    pkg_count = conn.execute(
        "SELECT COUNT(*) FROM package pk JOIN plan p ON p.id=pk.plan_id WHERE p.shipment_id=?",
        (shipment_id,)
    ).fetchone()[0]
    confirmed = conn.execute(
        "SELECT COUNT(*) FROM package pk JOIN plan p ON p.id=pk.plan_id "
        "WHERE p.shipment_id=? AND pk.status='confirmed'", (shipment_id,)
    ).fetchone()[0]
    if confirmed > 0:
        conn.close()
        raise HTTPException(400, "Нельзя менять содержимое: есть подтверждённые пакеты")

    # валидация файлов, если переданы
    new_files = None
    if body.files is not None:
        if pkg_count > 0:
            conn.close()
            raise HTTPException(400, "Пакеты уже сформированы — менять состав файлов нельзя")
        if not isinstance(body.files, list) or len(body.files) == 0:
            conn.close()
            raise HTTPException(400, "Список файлов пуст")
        seen = set()
        new_files = []
        for i, f in enumerate(body.files, start=1):
            code = str(f.get("code", "")).strip()
            if not code:
                conn.close()
                raise HTTPException(400, f"Строка {i}: пустой код файла")
            if code in seen:
                conn.close()
                raise HTTPException(400, f"Повтор кода файла внутри отправки: {code}")
            seen.add(code)
            try:
                size = int(f.get("size_mb"))
                pos = int(f.get("position", i))
            except Exception:
                conn.close()
                raise HTTPException(400, f"Файл {code}: размер и позиция должны быть числами")
            if size <= 0:
                conn.close()
                raise HTTPException(400, f"Файл {code}: объём должен быть положительным")
            if pos < 1:
                conn.close()
                raise HTTPException(400, f"Файл {code}: позиция должна быть >= 1")
            new_files.append({"code": code, "size_mb": size, "position": pos})

    conn.execute("UPDATE shipment SET recipient=? WHERE id=?", (body.recipient, shipment_id))
    if new_files is not None:
        conn.execute("DELETE FROM file WHERE shipment_id=?", (shipment_id,))
        for f in new_files:
            conn.execute(
                "INSERT INTO file(shipment_id, code, size_mb, position) VALUES (?,?,?,?)",
                (shipment_id, f["code"], f["size_mb"], f["position"])
            )

    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (now_iso(), body.author, "shipment", shipment_id,
         ship["recipient"], body.recipient, body.command_id)
    )
    result = {"caseId": shipment_id, "recipient": body.recipient, "updated": True}
    conn.execute(
        "INSERT INTO command(id, kind, payload, result) VALUES (?,?,?,?)",
        (body.command_id, "update_case", json.dumps(body.model_dump()), json.dumps(result))
    )
    conn.commit()
    conn.close()
    return result

def _build_preview(conn, plan_id):
    plan = conn.execute("SELECT * FROM plan WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        return None, "План не найден"
    files = conn.execute(
        "SELECT id, code, size_mb, position FROM file WHERE shipment_id=? ORDER BY position, id",
        (plan["shipment_id"],)
    ).fetchall()
    sizes = [f["size_mb"] for f in files]
    from packer.packer import pack_v1
    res = pack_v1(sizes)
    if not res["ok"]:
        return None, res["reason"]

    packages = []
    idx = 0
    for i, p_sizes in enumerate(res["packages"], start=1):
        p_files = files[idx:idx + len(p_sizes)]
        idx += len(p_sizes)
        total = sum(p_sizes)
        packages.append({
            "index": i,
            "suggest_code": f"P{plan_id}-{i}",
            "total_mb": total,
            "free_mb": 10 - total,
            "files": [dict(f) for f in p_files],
        })
    return {"ok": True, "planId": plan_id, "algorithm": "v1", "packages": packages}, None


@app.post("/api/plans/{plan_id}/pack-preview")
def pack_preview(plan_id: int):
    conn = get_conn()
    data, err = _build_preview(conn, plan_id)
    conn.close()
    if err:
        raise HTTPException(400, err)
    return data


class PackApplyIn(BaseModel):
    command_id: str
    author: str
    expected_package_count: int = 0


@app.post("/api/plans/{plan_id}/pack-apply")
def pack_apply(plan_id: int, body: PackApplyIn):
    conn = get_conn()
    row = conn.execute("SELECT result FROM command WHERE id=?", (body.command_id,)).fetchone()
    if row:
        conn.close()
        return json.loads(row["result"])

    plan = conn.execute("SELECT * FROM plan WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        conn.close()
        raise HTTPException(404, "План не найден")

    current_count = conn.execute(
        "SELECT COUNT(*) FROM package WHERE plan_id=?", (plan_id,)
    ).fetchone()[0]
    if current_count != body.expected_package_count or current_count > 0:
        conn.close()
        raise HTTPException(
            409,
            f"Состояние изменилось: пакетов уже {current_count}. Обновите данные и повторите."
        )

    data, err = _build_preview(conn, plan_id)
    if err:
        conn.close()
        raise HTTPException(400, err)

    created = []
    for p in data["packages"]:
        cur = conn.execute(
            "INSERT INTO package(code, plan_id, status) VALUES (?,?,?)",
            (p["suggest_code"], plan_id, "sent")
        )
        pkg_id = cur.lastrowid
        for pos, f in enumerate(p["files"], start=1):
            conn.execute(
                "INSERT INTO package_item(package_id, file_id, position) VALUES (?,?,?)",
                (pkg_id, f["id"], pos)
            )
        conn.execute(
            "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
            " VALUES (?,?,?,?,?,?,?)",
            (now_iso(), body.author, "package", pkg_id, None, "sent", body.command_id)
        )
        created.append({"id": pkg_id, "code": p["suggest_code"], "total_mb": p["total_mb"]})

    conn.execute("UPDATE plan SET state='sent' WHERE id=?", (plan_id,))
    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (now_iso(), body.author, "plan", plan_id, plan["state"], "sent", body.command_id)
    )

    result = {"planId": plan_id, "packages": created}
    conn.execute(
        "INSERT INTO command(id, kind, payload, result) VALUES (?,?,?,?)",
        (body.command_id, "pack_apply", json.dumps(body.model_dump()), json.dumps(result))
    )
    conn.commit()
    conn.close()
    return result

def _log_import(conn, filename, author, accepted, skipped, reason):
    conn.execute(
        "INSERT INTO import_log(filename, author, accepted, skipped, reason, moment) "
        "VALUES (?,?,?,?,?,?)",
        (filename or "unknown.csv", author, accepted, skipped, reason, now_iso())
    )


@app.post("/api/import-csv/{shipment_code}")
async def import_csv(
    shipment_code: str,
    file: UploadFile = File(...),
    author: str = "coordinator",
    preview: bool = True,
):
    raw = await file.read()
    filename = file.filename or "upload.csv"
    try:
        text = raw.decode("utf-8")
    except Exception:
        conn = get_conn()
        _log_import(conn, filename, author, 0, 0, "Файл не в UTF-8")
        conn.commit(); conn.close()
        raise HTTPException(400, "Файл должен быть в кодировке UTF-8")

    lines = text.splitlines()
    conn = get_conn()

    def fail(msg):
        _log_import(conn, filename, author, 0, 0, msg)
        conn.commit(); conn.close()
        raise HTTPException(400, msg)

    if not lines:
        fail("Пустой файл")
    if lines[0].strip() != "file;size_mb;position":
        fail("Неверный заголовок CSV. Ожидалось: file;size_mb;position")

    shipment = conn.execute("SELECT id FROM shipment WHERE code=?", (shipment_code,)).fetchone()
    if not shipment:
        fail(f"Отправка {shipment_code} не найдена")

    parsed = []
    for i, line in enumerate(lines[1:], start=2):
        if line.strip() == "":
            continue
        parts = line.split(";")
        if len(parts) != 3:
            fail(f"Строка {i}: ожидалось 3 поля через ';'")
        code = parts[0].strip()
        if not code:
            fail(f"Строка {i}, поле file: пустой код файла")
        try:
            size = int(parts[1].strip())
            pos = int(parts[2].strip())
        except ValueError:
            fail(f"Строка {i}: size_mb и position должны быть целыми числами")
        if size <= 0:
            fail(f"Строка {i}, поле size_mb: объём должен быть положительным")
        if pos < 1:
            fail(f"Строка {i}, поле position: позиция должна быть >= 1")
        parsed.append((code, size, pos))

    if not parsed:
        fail("В файле нет строк с данными")

    seen = set()
    for code, _, _ in parsed:
        if code in seen:
            fail(f"Повтор кода файла внутри CSV: {code}")
        seen.add(code)

    if not preview and author != "coordinator":
        fail("Подтверждать импорт может только Координатор доставки")

    to_insert = []
    skipped = 0
    for code, size, pos in parsed:
        existing = conn.execute(
            "SELECT id, size_mb, position FROM file WHERE shipment_id=? AND code=?",
            (shipment["id"], code)
        ).fetchone()
        if existing:
            if existing["size_mb"] == size and existing["position"] == pos:
                skipped += 1
                continue
            fail(
                f"Конфликт ключа (отправка {shipment_code}, файл {code}): "
                f"в базе {existing['size_mb']} МБ поз.{existing['position']}, "
                f"в файле {size} МБ поз.{pos}. Перезапись запрещена."
            )
        to_insert.append((code, size, pos))

    if preview:
        _log_import(conn, filename, author, len(to_insert), skipped, "preview")
        conn.commit(); conn.close()
        return {
            "preview": True,
            "accepted": len(to_insert),
            "skipped": skipped,
            "rows": [{"file": c, "size_mb": s, "position": p} for c, s, p in parsed],
        }

    for code, size, pos in to_insert:
        conn.execute(
            "INSERT INTO file(shipment_id, code, size_mb, position) VALUES (?,?,?,?)",
            (shipment["id"], code, size, pos)
        )
    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (now_iso(), author, "shipment", shipment["id"], None, "import", f"csv-{now_iso()}")
    )
    _log_import(conn, filename, author, len(to_insert), skipped, None)
    conn.commit(); conn.close()
    return {"preview": False, "accepted": len(to_insert), "skipped": skipped}

@app.get("/api/packages/{package_id}/items")
def package_items(package_id: int):
    conn = get_conn()
    pkg = conn.execute("SELECT id, code, status, plan_id FROM package WHERE id=?", (package_id,)).fetchone()
    if not pkg:
        conn.close()
        raise HTTPException(404, "Пакет не найден")
    rows = conn.execute("""
        SELECT f.id AS file_id, f.code, f.size_mb, pi.position
        FROM package_item pi
        JOIN file f ON f.id = pi.file_id
        WHERE pi.package_id = ?
        ORDER BY pi.position, f.id
    """, (package_id,)).fetchall()
    conn.close()
    return {
        "package": dict(pkg),
        "items": [dict(r) for r in rows]
    }
    if pkg["status"] == "cancelled":
        conn.execute(
            "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, reason, command_id)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (now_iso(), body.author, "package", pkg["id"],
             "cancelled", "cancelled", "поздняя квитанция проигнорирована", body.command_id)
        )
        conn.commit()
        conn.close()
        return {
            "packageId": pkg["id"],
            "status": "cancelled",
            "applied": False,
            "message": "Пакет погашен после пересборки; поздняя квитанция не применена"
        }
def pack_v2(sizes):
    """V2: каждый файл кладём в первый подходящий пакет по порядку."""
    if not isinstance(sizes, list) or not sizes:
        return {"ok": False, "reason": "Список файлов пуст"}
    for i, s in enumerate(sizes):
        if not isinstance(s, int) or s <= 0:
            return {"ok": False, "reason": f"Файл #{i+1}: неверный размер"}
        if s > PACKAGE_CAPACITY_MB:
            return {"ok": False, "reason": f"Файл #{i+1}: больше лимита"}

    packages = []
    for s in sizes:
        placed = False
        for p in packages:
            if sum(p) + s <= PACKAGE_CAPACITY_MB:
                p.append(s)
                placed = True
                break
        if not placed:
            packages.append([s])
    return {"ok": True, "packages": packages, "sizes": [sum(p) for p in packages]}
@app.post("/api/plans/{plan_id}/rebuild")
def rebuild_plan(plan_id: int, exclude_file_id: int, author: str = "coordinator"):
    conn = get_conn()
    plan = conn.execute("SELECT * FROM plan WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        conn.close()
        raise HTTPException(404, "План не найден")

    in_conf = conn.execute("""
        SELECT 1 FROM package_item pi
        JOIN package p ON p.id = pi.package_id
        WHERE p.plan_id=? AND p.status='confirmed' AND pi.file_id=?
    """, (plan_id, exclude_file_id)).fetchone()
    if in_conf:
        conn.close()
        raise HTTPException(400, "Нельзя исключить файл из уже подтверждённого пакета")

    files = conn.execute("""
        SELECT DISTINCT f.id, f.code, f.size_mb, f.position
        FROM file f
        JOIN package_item pi ON pi.file_id = f.id
        JOIN package p ON p.id = pi.package_id
        WHERE p.plan_id = ? AND p.status != 'confirmed' AND f.id != ?
        ORDER BY f.position, f.id
    """, (plan_id, exclude_file_id)).fetchall()

    conn.execute(
        "UPDATE package SET status='cancelled' WHERE plan_id=? AND status!='confirmed'",
        (plan_id,)
    )

    from packer.packer import pack_v2
    sizes = [f["size_mb"] for f in files]
    if sizes:
        res = pack_v2(sizes)
        if not res["ok"]:
            conn.close()
            raise HTTPException(400, res["reason"])
    else:
        res = {"packages": []}

    cur = conn.execute(
        "INSERT INTO plan(shipment_id, number, state, algorithm) VALUES (?,?,?,?)",
        (plan["shipment_id"], plan["number"] + 1, "sent", "v2")
    )
    new_plan_id = cur.lastrowid

    created = []
    idx = 0
    for i, p_sizes in enumerate(res["packages"], start=1):
        new_code = f"P{new_plan_id}-{i}"
        cur = conn.execute(
            "INSERT INTO package(code, plan_id, status) VALUES (?,?,?)",
            (new_code, new_plan_id, "sent")
        )
        pkg_id = cur.lastrowid
        for _ in p_sizes:
            f = files[idx]
            idx += 1
            conn.execute(
                "INSERT INTO package_item(package_id, file_id, position) VALUES (?,?,?)",
                (pkg_id, f["id"], f["position"])
            )
        conn.execute(
            "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, command_id)"
            " VALUES (?,?,?,?,?,?,?)",
            (now_iso(), author, "package", pkg_id, None, "sent", f"rebuild-{new_plan_id}")
        )
        created.append({"id": pkg_id, "code": new_code, "total_mb": sum(p_sizes)})

    conn.execute(
        "INSERT INTO event(moment, user_name, object_type, object_id, old_state, new_state, reason, command_id)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (now_iso(), author, "plan", new_plan_id, None, "sent",
         f"пересборка после исключения файла id={exclude_file_id}", f"rebuild-{new_plan_id}")
    )

    conn.commit()
    conn.close()
    return {"newPlanId": new_plan_id, "packages": created}