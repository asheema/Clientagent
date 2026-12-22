import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

from app.config import settings


class Store:
    def __init__(self):
        Path(settings.database_path).parent.mkdir(
            parents=True,
            exist_ok=True
        )
        self.init()

    def connect(self):
        connection = sqlite3.connect(
            settings.database_path,
            timeout=30
        )
        connection.row_factory = sqlite3.Row
        return connection

    def init(self):
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    channel_id TEXT,
                    client_name TEXT,
                    transcript TEXT DEFAULT '',
                    profile_json TEXT DEFAULT '{}',
                    sections_json TEXT DEFAULT '{}',
                    context_json TEXT DEFAULT '[]',
                    latest_docx TEXT,
                    status TEXT DEFAULT 'intake',
                    created_at TEXT,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    role TEXT,
                    content TEXT,
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    action TEXT,
                    user_id TEXT,
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    filename TEXT,
                    source_type TEXT,
                    created_at TEXT
                );
            """)

            # Migrate existing databases without deleting existing data.
            columns = {
                row["name"]
                for row in c.execute(
                    "PRAGMA table_info(sessions)"
                ).fetchall()
            }

            if "context_json" not in columns:
                c.execute(
                    "ALTER TABLE sessions "
                    "ADD COLUMN context_json TEXT DEFAULT '[]'"
                )

    def create_session(self, user_id, channel_id):
        sid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        with self.connect() as c:
            c.execute(
                """
                INSERT INTO sessions (
                    id,
                    user_id,
                    channel_id,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (sid, user_id, channel_id, now, now)
            )

        return sid

    def get_session(self, sid):
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (sid,)
            ).fetchone()

        return dict(row) if row else None

    def find_active(self, user_id, channel_id):
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM sessions
                WHERE user_id = ? AND channel_id = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (user_id, channel_id)
            ).fetchone()

        return dict(row) if row else None

    def update(self, sid, **fields):
        fields["updated_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        allowed = {
            "transcript",
            "profile_json",
            "sections_json",
            "context_json",
            "latest_docx",
            "status",
            "client_name",
            "channel_id"
        }

        fields = {
            key: value
            for key, value in fields.items()
            if key in allowed or key == "updated_at"
        }

        if not fields:
            return

        query = (
            "UPDATE sessions SET "
            + ", ".join(f"{key} = ?" for key in fields)
            + " WHERE id = ?"
        )

        with self.connect() as c:
            c.execute(
                query,
                (*fields.values(), sid)
            )

    def add_message(self, sid, role, content):
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO messages (
                    session_id,
                    role,
                    content,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    sid,
                    role,
                    content,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    def history(self, sid, limit=30):
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT role, content
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (sid, limit)
            ).fetchall()

        return [
            dict(row)
            for row in reversed(rows)
        ]

    def add_approval(self, sid, action, user):
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO approvals (
                    session_id,
                    action,
                    user_id,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    sid,
                    action,
                    user,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    def add_document(self, sid, filename, source_type):
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO documents (
                    session_id,
                    filename,
                    source_type,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    sid,
                    filename,
                    source_type,
                    datetime.now(timezone.utc).isoformat()
                )
            )


store = Store()
