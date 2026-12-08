"""SQLite storage helpers for battery/power history."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "power_history.db"
_EXTRA_COLS = {
    "source": "TEXT DEFAULT 'Thực tế'",
    "has_battery": "INTEGER DEFAULT 1",
    "power_kind": "TEXT DEFAULT 'Ước tính từ TDP'",
}


def init_db(path: Path = DB_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS battery_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, percent REAL, "
            "is_plugged INTEGER NOT NULL, secs_left INTEGER, power_watts REAL NOT NULL, "
            "cpu_percent REAL NOT NULL, source TEXT DEFAULT 'Thực tế', "
            "has_battery INTEGER DEFAULT 1, power_kind TEXT DEFAULT 'Ước tính từ TDP')"
        )
        existing = {row[1] for row in conn.execute("PRAGMA table_info(battery_history)")}
        for col, ddl in _EXTRA_COLS.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE battery_history ADD COLUMN {col} {ddl}")
    conn.close()


@contextmanager
def _db(path: Path = DB_PATH):
    init_db(path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def add_record(
    pct: float | None,
    plugged: bool,
    secs: int | None,
    watts: float,
    cpu: float,
    ts: str | None = None,
    path: Path = DB_PATH,
    source: str = "Thực tế",
    has_battery: bool = True,
    power_kind: str = "Ước tính từ TDP",
) -> None:
    if pct is not None and not (0 <= pct <= 100):
        raise ValueError("percent must be between 0 and 100")
    if watts < 0 or cpu < 0:
        raise ValueError("watts and cpu must be non-negative")
    ts = ts or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db(path) as c:
        c.execute(
            "INSERT INTO battery_history (timestamp, percent, is_plugged, secs_left, power_watts, "
            "cpu_percent, source, has_battery, power_kind) VALUES (?,?,?,?,?,?,?,?,?)",
            (ts, pct, int(plugged), secs, float(watts), float(cpu), source, int(has_battery), power_kind),
        )


def get_records(limit: int = 300, asc: bool = False, path: Path = DB_PATH, source: str | None = None) -> list[dict]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    order = "ASC" if asc else "DESC"
    where = "WHERE source = ?" if source else ""
    params = (source, limit) if source else (limit,)
    with _db(path) as c:
        rows = c.execute(f"SELECT * FROM battery_history {where} ORDER BY id {order} LIMIT ?", params).fetchall()
    return [dict(r) for r in rows]


def delete_records(record_id: int | None = None, path: Path = DB_PATH, source: str | None = None) -> int:
    with _db(path) as c:
        if record_id is not None:
            cur = c.execute("DELETE FROM battery_history WHERE id=?", (record_id,))
        elif source is not None:
            cur = c.execute("DELETE FROM battery_history WHERE source=?", (source,))
        else:
            cur = c.execute("DELETE FROM battery_history")
        return cur.rowcount


def seed_demo(count: int = 24, base_watts: float = 45.0, path: Path = DB_PATH) -> int:
    delete_records(source="Demo", path=path)
    start = datetime.now() - timedelta(minutes=count * 5)
    for i in range(count):
        ts = (start + timedelta(minutes=i * 5)).strftime("%Y-%m-%d %H:%M:%S")
        pct = max(12.0, round(92.0 - i * 2.3 + ((i % 3) - 1) * 0.4, 1))
        cpu = round(18.0 + (i % 5) * 6.5, 1)
        add_record(pct, False, int(pct * 144), round(base_watts * (0.65 + cpu / 120.0), 2),
                   cpu, ts, path, source="Demo", has_battery=True, power_kind="Mô phỏng")
    return count
