import asyncio

from PySide6.QtWidgets import QDialog


async def show_dialog(dialog: QDialog) -> int:
    result = asyncio.get_running_loop().create_future()

    def finish(code: int) -> None:
        if not result.done():
            result.set_result(code)

    dialog.finished.connect(finish)
    dialog.open()
    try:
        return await result
    finally:
        dialog.finished.disconnect(finish)
        dialog.close()
