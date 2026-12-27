"""Back up portable Studio state, excluding generated media, caches and weights."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


def backup(source: Path, destination: Path) -> Path:
    source = source.resolve(strict=True)
    files = [
        f
        for pattern in (
            "*.sqlite3",
            "settings.yaml",
            "interface.ini",
            "*.sfw/*.json",
            "*.18plus/*.json",
        )
        for f in source.glob(pattern)
        if f.is_file() and f.resolve().is_relative_to(source)
    ]
    if not files:
        raise ValueError("Нет данных Studio для резервного копирования.")
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / datetime.now().strftime("Studio-%Y%m%d-%H%M%S-%f.zip")
    with TemporaryDirectory(dir=destination) as temp:
        staged = Path(temp) / target.name
        with ZipFile(staged, "x", compression=ZIP_DEFLATED) as archive:
            for file in files:
                name = file.relative_to(source)
                if file.suffix == ".sqlite3":
                    snapshot = Path(temp) / file.name
                    with (
                        closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db,
                        closing(sqlite3.connect(snapshot)) as copy,
                    ):
                        db.backup(copy)
                        if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                            raise ValueError(f"Ошибка проверки {file.name}")
                    file = snapshot
                archive.write(file, name)
        with ZipFile(staged) as archive:
            if archive.testzip() is not None:
                raise ValueError("Ошибка проверки ZIP")
        staged.rename(target)
    return target


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root / "studio-data")
    parser.add_argument("--destination", type=Path, default=root / "data" / "backups")
    args = parser.parse_args()
    print(backup(args.source, args.destination))
