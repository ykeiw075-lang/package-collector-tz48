from fastapi import FastAPI, HTTPException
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