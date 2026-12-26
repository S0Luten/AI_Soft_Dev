import argparse
import asyncio
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox
from qasync import QEventLoop

from app.config import Settings, load_settings, save_settings
from ui.main_window import Window


async def run(window: Window, smoke: bool) -> None:
    window.show()
    if smoke:
        await asyncio.sleep(0.25)
        window.close()
    else:
        if window.settings.first_run:
            from ui.wizard import setup

            await setup(window)
        if window.settings.auto_start:
            window.spawn(window.start_engines())
        else:
            window.spawn(window.discover())
        window.spawn(window.load_gallery())
    await window.closing.wait()
    await window.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Local AI Studio")
    app.setOrganizationName("LocalAIStudio")
    app.setQuitOnLastWindowClosed(False)
    data = Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    config = args.config or Path(os.environ.get("LOCAL_AI_STUDIO_CONFIG", data / "settings.yaml"))
    defaults = Settings(
        output=data / "outputs",
        database=data / "library.sqlite3",
        logs=data / "logs",
        cache=data / "cache",
    )
    try:
        settings = load_settings(config, defaults)
        if not config.exists():
            save_settings(config, settings)
        settings.logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            handlers=[
                RotatingFileHandler(
                    settings.logs / "studio.log",
                    maxBytes=1_000_000,
                    backupCount=3,
                    encoding="utf-8",
                )
            ],
        )
        window = Window(settings, config)
        loop = QEventLoop(app)
        asyncio.set_event_loop(loop)
        with loop:
            loop.run_until_complete(run(window, args.smoke))
    except Exception as error:
        logging.exception("Startup failed")
        if not args.smoke:
            QMessageBox.critical(None, "Local AI Studio", str(error))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
