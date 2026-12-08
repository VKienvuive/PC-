"""SQLite storage helpers for battery and power history."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "power_history.db"


@contextmanager
def _db(path: Path = DB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS battery_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, percent REAL, "
            "is_plugged INTEGER, secs_left INTEGER, power_watts REAL, cpu_percent REAL, "
            "source TEXT DEFAULT 'Thực tế')"
        )
        try:
            conn.execute("ALTER TABLE battery_history ADD COLUMN source TEXT DEFAULT 'Thực tế'")
        except sqlite3.OperationalError:
            pass
        yield conn
        conn.commit()
    finally:
        conn.close()


def add_record(
    pct: float,
    plugged: bool,
    secs: int | None,
    watts: float,
    cpu: float,
    ts: str | None = None,
    path: Path = DB_PATH,
    source: str = "Thực tế",
) -> None:
    ts = ts or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db(path) as c:
        c.execute(
            "INSERT INTO battery_history (timestamp, percent, is_plugged, secs_left, power_watts, cpu_percent, source) "
            "VALUES (?,?,?,?,?,?,?)",
            (ts, float(pct), int(plugged), secs, float(watts), float(cpu), source),
        )


def get_records(limit: int = 300, asc: bool = False, path: Path = DB_PATH) -> list[dict]:
    order = "ASC" if asc else "DESC"
    with _db(path) as c:
        rows = c.execute(f"SELECT * FROM battery_history ORDER BY id {order} LIMIT ?", (limit,)).fetchall()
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
        add_record(pct, False, int(pct * 144), round(base_watts * (0.65 + cpu / 120.0), 2), cpu, ts, path, source="Demo")
    return count
