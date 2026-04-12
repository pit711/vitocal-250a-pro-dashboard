"""
SQLite history logger for Vitocal dashboard.
---------------------------------------------
Stores all polled Modbus values with timestamps.
Designed for append-heavy write and date-range read.

Schema:
  samples(ts REAL, key TEXT, value REAL)
  - ts: Unix timestamp (float, seconds)
  - key: register key from REGS table (e.g. "t_flow_main")
  - value: decoded numeric value

One row per register per poll cycle (~30 keys * 1 row/3s = ~860k rows/day).
A day of data is ~35 MB uncompressed — acceptable for local use.
"""
from __future__ import annotations
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

import sys as _sys
_BASE_DIR = os.path.dirname(os.path.abspath(_sys.executable if getattr(_sys, 'frozen', False) else __file__))
DB_PATH = os.path.join(_BASE_DIR, "vitocal_history.db")

_local = threading.local()


def _conn() -> sqlite3.Connection:
    """One connection per thread (SQLite requirement)."""
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.conn = c
    return c


def init():
    """Create table and indices if they don't exist."""
    c = _conn()
    c.execute("""
        CREATE TABLE IF NOT EXISTS samples (
            ts    REAL NOT NULL,
            key   TEXT NOT NULL,
            value REAL
        )
    """)
    c.execute("""
        CREATE INDEX IF NOT EXISTS idx_samples_ts ON samples(ts)
    """)
    c.execute("""
        CREATE INDEX IF NOT EXISTS idx_samples_key_ts ON samples(key, ts)
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS changelog (
            ts       REAL NOT NULL,
            addr     INTEGER NOT NULL,
            key      TEXT NOT NULL,
            label    TEXT,
            old_val  REAL,
            new_val  REAL,
            verified INTEGER DEFAULT 0,
            read_back REAL
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_changelog_ts ON changelog(ts)")
    c.commit()


def log_snapshot(values: dict):
    """
    Write one poll cycle to the DB.
    values: dict of {key: {value: float, ...}} as produced by _decode().
    """
    ts = time.time()
    rows = []
    for key, info in values.items():
        v = info.get("value")
        if v is not None and isinstance(v, (int, float)):
            rows.append((ts, key, float(v)))
    if not rows:
        return
    c = _conn()
    c.executemany("INSERT INTO samples(ts, key, value) VALUES (?, ?, ?)", rows)
    c.commit()


def query_day(date_str: str, keys: list[str] | None = None) -> dict:
    """
    Fetch all samples for a given date (YYYY-MM-DD), optionally filtered by keys.
    Returns: {key: [[ts_ms, value], ...], ...} sorted by timestamp.
    ts_ms is milliseconds since epoch (for JS).
    """
    import datetime
    try:
        day = datetime.date.fromisoformat(date_str)
    except ValueError:
        return {}

    ts_start = datetime.datetime(day.year, day.month, day.day,
                                  tzinfo=datetime.timezone.utc).timestamp()
    # Use local timezone offset for correct day boundaries
    import calendar
    local_start = time.mktime(time.strptime(date_str, "%Y-%m-%d"))
    local_end = local_start + 86400

    c = _conn()
    if keys:
        placeholders = ",".join("?" for _ in keys)
        sql = f"SELECT ts, key, value FROM samples WHERE ts >= ? AND ts < ? AND key IN ({placeholders}) ORDER BY ts"
        rows = c.execute(sql, [local_start, local_end] + keys).fetchall()
    else:
        sql = "SELECT ts, key, value FROM samples WHERE ts >= ? AND ts < ? ORDER BY ts"
        rows = c.execute(sql, [local_start, local_end]).fetchall()

    result: dict[str, list] = {}
    for ts, key, value in rows:
        if key not in result:
            result[key] = []
        result[key].append([int(ts * 1000), value])
    return result


def available_days() -> list[str]:
    """Return list of dates (YYYY-MM-DD) that have data, most recent first."""
    c = _conn()
    rows = c.execute("""
        SELECT DISTINCT date(ts, 'unixepoch', 'localtime') as d
        FROM samples ORDER BY d DESC LIMIT 365
    """).fetchall()
    return [r[0] for r in rows if r[0]]


def downsample(series: list, max_points: int = 2000) -> list:
    """Reduce a [[ts, val], ...] series to max_points using LTTB-like min/max."""
    if len(series) <= max_points:
        return series
    step = len(series) / max_points
    out = [series[0]]
    i = step
    while i < len(series) - 1:
        idx = int(i)
        out.append(series[idx])
        i += step
    out.append(series[-1])
    return out


def log_change(addr, key, label, old_val, new_val, verified, read_back):
    """Log a Holding Register write to the changelog."""
    c = _conn()
    c.execute(
        "INSERT INTO changelog(ts,addr,key,label,old_val,new_val,verified,read_back) "
        "VALUES (?,?,?,?,?,?,?,?)",
        [time.time(), addr, key, label, old_val, new_val, 1 if verified else 0, read_back],
    )
    c.commit()


def query_changelog(limit=100):
    """Return recent changelog entries, newest first."""
    c = _conn()
    rows = c.execute(
        "SELECT ts, addr, key, label, old_val, new_val, verified, read_back "
        "FROM changelog ORDER BY ts DESC LIMIT ?", [limit]
    ).fetchall()
    return [
        {"ts": r[0], "addr": r[1], "key": r[2], "label": r[3],
         "old_val": r[4], "new_val": r[5], "verified": bool(r[6]), "read_back": r[7]}
        for r in rows
    ]


def cleanup_old(days: int = 90):
    """Delete samples older than N days."""
    cutoff = time.time() - days * 86400
    c = _conn()
    c.execute("DELETE FROM samples WHERE ts < ?", [cutoff])
    c.execute("DELETE FROM changelog WHERE ts < ?", [cutoff])
    c.commit()
