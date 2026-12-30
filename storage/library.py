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

            db.execute("""CREATE TABLE IF NOT EXISTS feedback(
                image_id TEXT PRIMARY KEY, score INTEGER NOT NULL, reason TEXT NOT NULL DEFAULT '')""")

    def rate(self, key, score, reason=""):
        if type(score) is not int or not 0 <= score <= 5 or not isinstance(reason, str):
            raise ValueError("Неверная оценка.")
        with self.connection() as db:
            if not db.execute(
                "SELECT id FROM images WHERE id=? AND state='COMPLETED'", (key,)
            ).fetchone():
                raise ValueError("Кадр отсутствует в текущей галерее.")
            if score:
                db.execute(
                    "INSERT OR REPLACE INTO feedback VALUES(?,?,?)",
                    (key, score, reason[:60] if score < 4 else ""),
                )
            else:
                db.execute("DELETE FROM feedback WHERE image_id=?", (key,))

    def performance(self, checkpoint):
        import json
        from statistics import median

        samples = {}
        if not checkpoint:
            return []
        with self.connection() as db:
            rows = db.execute("SELECT state,metadata FROM images ORDER BY rowid DESC LIMIT 200")
            for row in rows:
                try:
                    p = json.loads(row["metadata"])
                except ValueError:
                    continue
                if (
                    not isinstance(p, dict)
                    or p.get("checkpoint") != checkpoint
                    or p.get("operation", "txt2img") != "txt2img"
                    or p.get("batch_size", 1) != 1
                    or p.get("hires", 1) != 1
                ):
                    continue
                w, h = p.get("width"), p.get("height")
                if not all(isinstance(v, int) and v > 0 for v in (w, h)):
                    continue
                record = samples.setdefault((w, h), [[], 0, 0])
                if row["state"] == "FAILED":
                    record[1] += 1
                elif (
                    row["state"] == "COMPLETED"
                    and isinstance(p.get("seconds"), (int, float))
                    and p["seconds"] > 0
                ):
                    record[0].append(p["seconds"])
                    record[2] += int(bool(p.get("warning")))
        return [
            [w, h, len(times), errors, warnings, round(median(times), 1) if times else None]
            for (w, h), (times, errors, warnings) in samples.items()
            if times or errors
        ]

    def feedback(self, checkpoint):
        import json
        from collections import Counter

        scores = {}
        settings = Counter()
        attempts = Counter()
        signals = Counter()
        wins = Counter()
        examples = {}
        reasons = Counter()
        sizes = Counter()
        from itertools import combinations

        pair_stats = {}
        combos = Counter()
        count = 0
        with self.connection() as db:
            for row in db.execute(
                "SELECT f.*,i.metadata,i.path FROM feedback f JOIN images i ON f.image_id=i.id"
            ):
                scores[row["image_id"]] = [row["score"], row["reason"]]
                params = json.loads(row["metadata"])
                if row["score"] >= 4 and row["path"] and params.get("checkpoint"):
                    names = ["checkpoint:" + params["checkpoint"]]
                    names.extend(
                        adapter["name"]
                        for adapter in params.get("loras", [])
                        if adapter.get("enabled", True) and adapter.get("name")
                    )
                    for name in names:
                        if name not in examples or examples[name][0] < row["score"]:
                            examples[name] = (row["score"], row["path"])
                if params.get("checkpoint") != checkpoint:
                    continue
                count += 1
                tags = {
                    t.strip().lower().replace("_", " ")
                    for t in (params.get("positive") or "").split(",")[:80]
                    if 2 <= len(t.strip()) <= 45
                }
                features = {("tag", t) for t in tags}
                features.update(
                    ("lora", lora["name"])
                    for lora in params.get("loras", [])
                    if lora.get("enabled", True) and lora.get("name")
                )
                names = sorted(name for kind, name in features if kind == "lora")[:16]
                for pair in combinations(names, 2):
                    stats = pair_stats.setdefault(pair, [0, 0, Counter()])
                    stats[0] += 1
                    stats[1] += int(row["score"] >= 4)
                    if row["score"] < 4 and row["reason"]:
                        stats[2][row["reason"]] += 1
                signals.update(features)
                if row["score"] >= 4:
                    wins.update(features)
                if row["reason"]:
                    reasons[row["reason"]] += 1
                key = (
                    params.get("steps"),
                    params.get("cfg"),
                    params.get("sampler", ""),
                    params.get("scheduler", ""),
                )
                attempts[key] += 1
                if row["score"] >= 4 and params.get("steps") and params.get("cfg"):
                    if params.get("width") and params.get("height"):
                        sizes[f"{params['width']} × {params['height']}"] += 1
                    combo = tuple(
                        sorted(
                            (item["name"], item.get("strength_model", 1))
                            for item in params.get("loras", [])
                            if item.get("enabled", True) and item.get("name")
                        )
                    )
                    if combo:
                        combos[combo] += 1
                    settings[
                        (
                            params["steps"],
                            params["cfg"],
                            params.get("sampler", ""),
                            params.get("scheduler", ""),
                        )
                    ] += 1
        top = sorted(
            ((k, n) for k, n in settings.items() if n >= 3),
            key=lambda item: ((item[1] + 1) / (attempts[item[0]] + 2), item[1]),
            reverse=True,
        )

        return {
            "sizes": [item for item in sizes.most_common(2) if count >= 5 and item[1] >= 3],
            "bundles": [item for item in combos.most_common(2) if count >= 5 and item[1] >= 3],
            "scores": scores,
            "count": count,
            "reasons": reasons.most_common(3),
            "signals": [
                [kind, name, wins[(kind, name)], n]
                for (kind, name), n in signals.most_common(160)
                if n >= 4 and (wins[(kind, name)] / n >= 0.75 or wins[(kind, name)] / n <= 0.25)
            ],
            "pairs": [
                [a, b, n, w, why.most_common(1)]
                for (a, b), (n, w, why) in sorted(pair_stats.items(), key=lambda x: -x[1][0])[:80]
            ],
            "_examples": {k: v[1] for k, v in examples.items()},
            "attempts": attempts[top[0][0]] if top else 0,
            "best": top[0] if count >= 5 and top and top[0][1] >= 3 else None,
        }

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
            db.execute("DELETE FROM feedback WHERE image_id=?", (identifier,))
            db.execute("DELETE FROM images WHERE id=?", (identifier,))
