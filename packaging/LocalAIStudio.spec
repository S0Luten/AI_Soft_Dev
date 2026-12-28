from pathlib import Path
from runpy import run_path
from importlib.metadata import distributions
import sys

from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct,
    VarFileInfo, VarStruct,
)

root = Path(SPECPATH).parent
version = run_path(str(root / "app/version.py"))["VERSION"]
stamp = tuple(map(int, version.split("."))) + (0,)
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=stamp, prodvers=stamp, mask=0x3f, flags=0,
                      OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("FileDescription", "Sad0Loje SoftDev"),
        StringStruct("ProductName", "Sad0Loje SoftDev"),
        StringStruct("FileVersion", version),
        StringStruct("ProductVersion", version),
    ])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])],
)
runtime = {
    "pyside6-essentials", "pyside6-addons", "shiboken6", "pillow", "pyyaml", "qasync", "httpx", "httpcore",
    "pydantic", "pydantic-core", "websockets", "h11", "certifi", "anyio", "idna",
    "annotated-types", "typing-extensions", "typing-inspection",
}
datas = [(str(root / f"ui/{theme}.qss"), "ui") for theme in ("layout", "dark", "light")]
frontend = root / "frontend/dist"
if not (frontend / "index.html").is_file() or not (frontend / "app.js").is_file():
    raise SystemExit("Build the React frontend with npm ci and npm run build in frontend/.")
datas.append((str(frontend), "frontend/dist"))
datas += [(str(root / name), "licenses") for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]
datas.append((str(root / "resources/studio.ico"), "resources"))
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.exists():
    datas.append((str(python_license), "licenses/python"))
for dist in distributions():
    name = dist.metadata["Name"].lower().replace("_", "-")
    if name not in runtime:
        continue
    for item in dist.files or []:
        if ".dist-info" in str(item) and any(
            term in item.name.lower() for term in ("license", "notice", "copying", "copyright")
        ):
            datas.append((str(dist.locate_file(item)), f"licenses/{name}"))

analysis = Analysis(
    [str(root / "main.py")], pathex=[str(root)], datas=datas, binaries=[],
    hiddenimports=["websockets.asyncio.client"], excludes=["tkinter", "PyQt5", "PyQt6"],
)
archive = PYZ(analysis.pure)
exe = EXE(archive, analysis.scripts, [], exclude_binaries=True, name="LocalAIStudio",
          console=False, upx=False, version=info, icon=str(root / "resources/studio.ico"))
collect = COLLECT(exe, analysis.binaries, analysis.datas, name="LocalAIStudio", upx=False)
