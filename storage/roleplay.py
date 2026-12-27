import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

MEMORY = 1000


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

    def context(self, slot: int) -> str:
        with self.connection() as db:
            row = db.execute("SELECT context FROM chats WHERE slot=?", (slot,)).fetchone()
            return row[0] if row else ""

    def save_context(self, slot: int, context: str) -> None:
        with self.connection() as db:
            db.execute("UPDATE chats SET context=? WHERE slot=?", (context, slot))

    def history(self, slot: int) -> list[dict[str, str]]:
        with self.connection() as db:
            return [
                {"role": role, "content": content}
                for role, content in db.execute(
                    "SELECT role, content FROM messages WHERE slot=? ORDER BY id", (slot,)
                )
            ]

    def append_turn(self, slot: int, message: str, reply: str) -> None:
        with self.connection() as db:
            db.executemany(
                "INSERT INTO messages(slot, role, content) VALUES (?, ?, ?)",
                ((slot, "user", message), (slot, "assistant", reply)),
            )
            db.execute(
                "DELETE FROM messages WHERE slot=? AND id IN "
                "(SELECT id FROM messages WHERE slot=? ORDER BY id DESC LIMIT -1 OFFSET ?)",
                (slot, slot, MEMORY),
            )

    def import_chat(self, context: str, turns: list[tuple[str, str]]) -> int:
        with self.connection() as db:
            slot = db.execute("INSERT INTO chats(context) VALUES (?)", (context,)).lastrowid
            db.executemany(
                "INSERT INTO messages(slot, role, content) VALUES (?, ?, ?)",
                ((slot, role, content) for role, content in turns[-MEMORY:]),
            )
        return slot
