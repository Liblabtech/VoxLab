import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .security import sanitize


class EventLog:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    content TEXT NOT NULL,
                    data TEXT NOT NULL
                )
                """
            )
            self._connection.commit()

    def emit(
        self,
        kind: str,
        content: str,
        *,
        agent: str = "système",
        data: Any = None,
    ) -> dict[str, Any]:
        created_at = datetime.now(UTC).isoformat()
        cleaned = sanitize(data)
        with self._lock:
            cursor = self._connection.execute(
                "INSERT INTO events (created_at, kind, agent, content, data) "
                "VALUES (?, ?, ?, ?, ?)",
                (created_at, kind, agent, content[:4000], json.dumps(cleaned, ensure_ascii=False)),
            )
            self._connection.execute(
                "DELETE FROM events WHERE created_at < ?",
                ((datetime.now(UTC) - timedelta(days=7)).isoformat(),),
            )
            self._connection.commit()
            event_id = int(cursor.lastrowid)
        return {
            "id": event_id,
            "created_at": created_at,
            "kind": kind,
            "agent": agent,
            "content": content[:4000],
            "data": cleaned,
        }

    def after(self, event_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM events WHERE id > ? ORDER BY id",
                (event_id,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "kind": row["kind"],
                "agent": row["agent"],
                "content": row["content"],
                "data": json.loads(row["data"]),
            }
            for row in rows
        ]

    def close(self) -> None:
        with self._lock:
            self._connection.close()
