"""
Memória da integração (SQLite): o que ela própria criou/enviou ao PoloTrial.

- visit_links: instância REDCap -> visita PoloTrial (permite duas visitas não programadas na mesma data)
- sent_dates:  data enviada por procedimento (para alertar quando o REDCap deixar de ter o que foi enviado)

Guarda apenas ids e datas. `scope` é a URL do PoloTrial.
Caminho: STATE_DB_PATH (padrão data/state.db). Faça backup junto com o servidor.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS visit_links (
    scope TEXT, participant INTEGER, visit_key TEXT, visit_id INTEGER,
    PRIMARY KEY (scope, participant, visit_key));
CREATE TABLE IF NOT EXISTS sent_dates (
    scope TEXT, procedure_id INTEGER, sent_date TEXT,
    PRIMARY KEY (scope, procedure_id));
"""


def _connect() -> sqlite3.Connection:
    path = Path(os.getenv("STATE_DB_PATH") or "data/state.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.executescript(_SCHEMA)
    return conn


def _execute(sql: str, params: tuple) -> list[tuple]:
    with closing(_connect()) as conn, conn:
        return conn.execute(sql, params).fetchall()


def scope_of(polotrial: Any) -> str:
    return str(getattr(polotrial, "base_url", "") or "")


def get_visit_links(scope: str, participant: int) -> dict[str, int]:
    return dict(_execute(
        "SELECT visit_key, visit_id FROM visit_links WHERE scope=? AND participant=?", (scope, participant)))


def save_visit_link(scope: str, participant: int, visit_key: str, visit_id: int) -> None:
    _execute("INSERT OR REPLACE INTO visit_links VALUES (?,?,?,?)", (scope, participant, visit_key, visit_id))


def get_sent_date(scope: str, procedure_id: int) -> Optional[str]:
    rows = _execute("SELECT sent_date FROM sent_dates WHERE scope=? AND procedure_id=?", (scope, procedure_id))
    return rows[0][0] if rows else None


def save_sent_date(scope: str, procedure_id: int, sent_date: str) -> None:
    _execute("INSERT OR REPLACE INTO sent_dates VALUES (?,?,?)", (scope, procedure_id, sent_date))
