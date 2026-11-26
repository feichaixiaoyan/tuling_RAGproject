"""SQLite 保存微信消息游标、回复记录和待处理事件。"""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from mildoc_chat.services.sqlite_compat import load_sqlite3

sqlite3 = load_sqlite3()
from threading import RLock
import time


class CursorManager:
    def __init__(self, db_path: str):
        self.db_path = str(Path(db_path).resolve())
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        with self._connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS kf_cursors (
                    open_kfid TEXT PRIMARY KEY, cursor TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS processed_messages (
                    open_kfid TEXT NOT NULL, msgid TEXT NOT NULL,
                    status TEXT NOT NULL, reply_text TEXT,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (open_kfid, msgid)
                );
                CREATE TABLE IF NOT EXISTS callback_events (
                    event_id TEXT PRIMARY KEY, open_kfid TEXT NOT NULL,
                    callback_token TEXT NOT NULL, attempts INTEGER DEFAULT 0,
                    available_at REAL NOT NULL, status TEXT DEFAULT 'pending',
                    generation INTEGER DEFAULT 1
                );
            """)

    @contextmanager
    def _connection(self):
        with self._lock:
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    def get_cursor(self, open_kfid: str) -> str:
        with self._connection() as conn:
            row = conn.execute("SELECT cursor FROM kf_cursors WHERE open_kfid=?", (open_kfid,)).fetchone()
            return row["cursor"] if row else ""

    def save_cursor(self, open_kfid: str, cursor: str):
        with self._connection() as conn:
            conn.execute("INSERT INTO kf_cursors VALUES (?,?) ON CONFLICT(open_kfid) DO UPDATE SET cursor=excluded.cursor", (open_kfid, cursor))

    def get_message(self, open_kfid: str, msgid: str) -> dict | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM processed_messages WHERE open_kfid=? AND msgid=?", (open_kfid, msgid)).fetchone()
            return dict(row) if row else None

    def save_message(self, open_kfid: str, msgid: str, status: str, reply_text: str | None = None):
        with self._connection() as conn:
            conn.execute("""INSERT INTO processed_messages VALUES (?,?,?,?,?)
                ON CONFLICT(open_kfid,msgid) DO UPDATE SET status=excluded.status,
                reply_text=COALESCE(excluded.reply_text,processed_messages.reply_text),
                updated_at=excluded.updated_at""", (open_kfid, msgid, status, reply_text, time.time()))

    def enqueue_event(self, token: str, open_kfid: str):
        event_id = sha256((open_kfid + ":" + token).encode()).hexdigest()
        with self._connection() as conn:
            conn.execute("""INSERT INTO callback_events(event_id,open_kfid,callback_token,available_at)
                VALUES (?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET
                status='pending', attempts=0, available_at=excluded.available_at,
                generation=callback_events.generation+1""",
                (event_id, open_kfid, token, time.time()))

    def next_event(self) -> dict | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM callback_events WHERE status='pending' AND available_at<=? ORDER BY available_at LIMIT 1", (time.time(),)).fetchone()
            return dict(row) if row else None

    def finish_event(self, event_id: str, generation: int):
        with self._connection() as conn:
            # 处理期间到达的新通知会增加版本，保留给下一轮处理。
            conn.execute("DELETE FROM callback_events WHERE event_id=? AND generation=?", (event_id, generation))

    def retry_event(self, event_id: str, generation: int):
        with self._connection() as conn:
            conn.execute("""UPDATE callback_events SET attempts=attempts+1,
                available_at=?, status=CASE WHEN attempts+1>=3 THEN 'failed' ELSE 'pending' END
                WHERE event_id=? AND generation=?""", (time.time() + 10, event_id, generation))
