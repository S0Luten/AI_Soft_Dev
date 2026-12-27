import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Library:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("The library requires a newer Local AI Studio.")
            if version == 0:
                if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                    with sqlite3.connect(path.with_suffix(".before-v1.bak")) as backup:
                        db.backup(backup)
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS images (
                        id TEXT PRIMARY KEY, created TEXT NOT NULL, state TEXT NOT NULL,
                        path TEXT, metadata TEXT NOT NULL, favorite INTEGER NOT NULL DEFAULT 0
                    );
                    PRAGMA user_version=1;
                    COMMIT;
                """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(
        self, identifier: str, created: str, state: str, path: str | None, metadata: str
    ) -> None:
        if path:
            image = Path(path)
            directory = self.path.resolve().parent
            if image.is_absolute() and image.is_relative_to(directory):
                path = image.relative_to(directory).as_posix()
        with self.connection() as db:
            db.execute(
                "INSERT INTO images(id, created, state, path, metadata) VALUES(?,?,?,?,?)",
                (identifier, created, state, path, metadata),
            )

    def search(self, query: str = "", favorite: bool = False, newest: bool = True) -> list[dict]:
        direction = "DESC" if newest else "ASC"
        with self.connection() as db:
            rows = db.execute(
                f"SELECT * FROM images WHERE instr(metadata, ?) AND favorite >= ? "
                f"ORDER BY created {direction}",
                (query, int(favorite)),
            )
            result = [dict(row) for row in rows]
        directory = self.path.resolve().parent
        for row in result:
            if row["path"] and not Path(row["path"]).is_absolute():
                image = (directory / row["path"]).resolve()
                row["path"] = str(image) if image.is_relative_to(directory) else None
        return result

    def favorite(self, identifier: str, enabled: bool) -> None:
        with self.connection() as db:
            db.execute("UPDATE images SET favorite=? WHERE id=?", (enabled, identifier))

    def remove(self, identifier: str) -> None:
        with self.connection() as db:
            db.execute("DELETE FROM images WHERE id=?", (identifier,))
