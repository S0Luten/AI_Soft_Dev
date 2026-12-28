import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

PAGE_SIZE = 80


class RoleplayStore:
    def __init__(self, library: Path):
        self.path = library.with_suffix(".roleplay.sqlite3")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                self.initialize(db)
            elif version != 1:
                raise ValueError("Эта база чатов требует более новой версии Studio.")

            db.execute("""CREATE TABLE IF NOT EXISTS recaps (
                slot INTEGER PRIMARY KEY REFERENCES chats(slot), cursor INTEGER NOT NULL,
                summary TEXT NOT NULL)""")

    def recap(self, slot):
        with self.connection() as db:
            return db.execute(
                "SELECT cursor,summary FROM recaps WHERE slot=?", (slot,)
            ).fetchone() or (0, "")

    def pending(self, slot, cursor):
        with self.connection() as db:
            return db.execute(
                "SELECT id,role,content FROM messages WHERE slot=? AND id>? ORDER BY id LIMIT 12",
                (slot, cursor),
            ).fetchall()

    def save_recap(self, slot, cursor, summary):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO recaps VALUES(?,?,?)", (slot, cursor, summary))

    def initialize(self, db: sqlite3.Connection) -> None:
        legacy = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='messages'"
        ).fetchone()
        if legacy:
            with (
                closing(sqlite3.connect(self.path)) as source,
                closing(sqlite3.connect(self.path.with_suffix(".before-v1.bak"))) as backup,
            ):
                source.backup(backup)
            db.execute("ALTER TABLE messages RENAME TO old_messages")
            db.execute("ALTER TABLE contexts RENAME TO old_contexts")
        db.execute(
            "CREATE TABLE chats (slot INTEGER PRIMARY KEY AUTOINCREMENT, context TEXT NOT NULL DEFAULT '')"
        )
        db.execute("""CREATE TABLE messages (
            id INTEGER PRIMARY KEY, slot INTEGER NOT NULL REFERENCES chats(slot),
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')), content TEXT NOT NULL
        )""")
        db.executemany("INSERT INTO chats(slot) VALUES (?)", ((1,), (2,), (3,)))
        if legacy:
            db.execute(
                "UPDATE chats SET context=COALESCE((SELECT context FROM old_contexts WHERE slot=chats.slot), '')"
            )
            db.execute("INSERT INTO messages SELECT * FROM old_messages")
            db.execute("DROP TABLE old_messages")
            db.execute("DROP TABLE old_contexts")
        db.execute("CREATE INDEX messages_slot ON messages(slot, id)")
        db.execute("PRAGMA user_version=1")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def slots(self) -> list[int]:
        with self.connection() as db:
            return [row[0] for row in db.execute("SELECT slot FROM chats ORDER BY slot")]

    def create(self) -> int:
        with self.connection() as db:
            return db.execute("INSERT INTO chats DEFAULT VALUES").lastrowid

    def delete_chat(self, slot: int) -> int:
        """Remove one conversation atomically and return the next usable slot."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM recaps WHERE slot=?", (slot,))
            db.execute("DELETE FROM messages WHERE slot=?", (slot,))
            if not db.execute("DELETE FROM chats WHERE slot=?", (slot,)).rowcount:
                raise ValueError("Этот чат уже удалён.")
            row = db.execute(
                "SELECT slot FROM chats ORDER BY slot < ?, abs(slot-?) LIMIT 1", (slot, slot)
            ).fetchone()
            return row[0] if row else db.execute("INSERT INTO chats DEFAULT VALUES").lastrowid

    def context(self, slot: int) -> str:
        with self.connection() as db:
            row = db.execute("SELECT context FROM chats WHERE slot=?", (slot,)).fetchone()
            return row[0] if row else ""

    def save_context(self, slot: int, context: str) -> None:
        with self.connection() as db:
            db.execute("UPDATE chats SET context=? WHERE slot=?", (context, slot))

    def history(self, slot: int, limit: int = -1) -> list[dict[str, str]]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT role, content FROM messages WHERE slot=? ORDER BY id DESC LIMIT ?",
                (slot, limit),
            ).fetchall()
        return [{"role": role, "content": content} for role, content in reversed(rows)]

    def count(self, slot: int) -> int:
        with self.connection() as db:
            return db.execute("SELECT count(*) FROM messages WHERE slot=?", (slot,)).fetchone()[0]

    def edit_turn(self, slot, index, expected, content):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT id,content FROM messages WHERE slot=? ORDER BY id LIMIT 1 OFFSET ?",
                (slot, index),
            ).fetchone()
            if index < 0 or not row or row[1] != expected or not content.strip():
                raise ValueError("История изменилась. Выберите сообщение ещё раз.")
            db.execute(
                "UPDATE messages SET content=? WHERE slot=? AND id=?",
                (content.strip(), slot, row[0]),
            )
            db.execute("DELETE FROM recaps WHERE slot=?", (slot,))

    def append_message(self, slot: int, role: str, content: str) -> None:
        with self.connection() as db:
            db.execute(
                "INSERT INTO messages(slot, role, content) VALUES (?, ?, ?)", (slot, role, content)
            )

    def append_turn(self, slot: int, message: str, reply: str) -> None:
        with self.connection() as db:
            db.executemany(
                "INSERT INTO messages(slot, role, content) VALUES (?, ?, ?)",
                ((slot, "user", message), (slot, "assistant", reply)),
            )

    def import_chat(self, context: str, turns: list[tuple[str, str]]) -> int:
        with self.connection() as db:
            slot = db.execute("INSERT INTO chats(context) VALUES (?)", (context,)).lastrowid
            db.executemany(
                "INSERT INTO messages(slot, role, content) VALUES (?, ?, ?)",
                ((slot, role, content) for role, content in turns),
            )
        return slot
