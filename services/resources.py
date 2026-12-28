"""Best-effort local hardware telemetry, run outside the Qt thread."""

import ctypes
import os
import subprocess


def sample():
    data = {}
    if os.name == "nt":
        values = (ctypes.c_uint64 * 8)()
        values[0] = ctypes.sizeof(values)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(values)):
            data.update(
                ram=round((values[1] - values[2]) / 2**30, 1), ramTotal=round(values[1] / 2**30, 1)
            )
    try:
        info = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            timeout=3,
            check=True,
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        name, load, temp, used, total = info.stdout.splitlines()[0].split(", ")
        data.update(
            gpu=name,
            load=int(load),
            temperature=round(float(temp)),
            vram=int(used),
            vramTotal=int(total),
        )
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return data
