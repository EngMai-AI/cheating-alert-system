"""Local SQLite alert database (always works, no setup)."""
import sqlite3
from pathlib import Path


class AlertDB:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                video_name TEXT,
                student_id INTEGER,
                behavior TEXT NOT NULL,
                confidence REAL,
                video_time REAL,
                screenshot_path TEXT,
                firebase_url TEXT DEFAULT ''
            )""")

    def _conn(self):
        return sqlite3.connect(self.path, timeout=10)

    def add_alert(self, rec: dict) -> int:
        with self._conn() as c:
            cur = c.execute(
                """INSERT INTO alerts (created_at, video_name, student_id, behavior,
                   confidence, video_time, screenshot_path, firebase_url)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (rec["created_at"], rec["video_name"], rec["student_id"], rec["behavior"],
                 rec["confidence"], rec["video_time"], rec["screenshot_path"], rec.get("firebase_url", "")))
            return cur.lastrowid

    def set_firebase_url(self, alert_id: int, url: str):
        with self._conn() as c:
            c.execute("UPDATE alerts SET firebase_url=? WHERE id=?", (url, alert_id))

    def get_alerts(self):
        with self._conn() as c:
            return c.execute(
                """SELECT id, created_at, video_name, student_id, behavior, confidence,
                          video_time, screenshot_path, firebase_url
                   FROM alerts ORDER BY id DESC""").fetchall()

    def delete(self, alert_id: int):
        with self._conn() as c:
            c.execute("DELETE FROM alerts WHERE id=?", (alert_id,))
