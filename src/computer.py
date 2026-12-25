"""How the computer is doing."""

from __future__ import annotations

import ctypes
import os
import time

import psutil


def graphics() -> dict | None:
    """From NVIDIA's own library. None with another card."""
    try:
        lib, card = ctypes.CDLL("nvml.dll"), ctypes.c_void_p()
        if lib.nvmlInit_v2() or lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(card)):
            return None
        name, use, mem, temp = ctypes.create_string_buffer(96), (ctypes.c_uint * 2)(), (ctypes.c_ulonglong * 3)(), ctypes.c_uint()
        lib.nvmlDeviceGetName(card, name, 96)
        if lib.nvmlDeviceGetUtilizationRates(card, use) or lib.nvmlDeviceGetMemoryInfo(card, mem) or \
                lib.nvmlDeviceGetTemperature(card, 0, ctypes.byref(temp)):
            return None
    except (OSError, AttributeError):
        return None
    return {"name": name.value.decode(errors="replace"), "percent": use[0], "used_gb": round(mem[2] / 2**30, 1),
            "total_gb": round(mem[0] / 2**30, 1), "temp_c": temp.value}


def stats(biggest: int = 12) -> dict:
    """Takes half a second, because that is how long it watches the processor."""
    mem, disk = psutil.virtual_memory(), psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    apps: dict[str, dict] = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        name, info = p.info["name"], p.info["memory_info"]
        if name and info and name != "System Idle Process":
            app = apps.setdefault(name, {"name": name, "mb": 0, "count": 0})
            app["mb"] += info.rss / 2**20
            app["count"] += 1
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "ram": {"percent": mem.percent, "used_gb": round(mem.used / 2**30, 1), "total_gb": round(mem.total / 2**30, 1)},
        "disk": {"percent": disk.percent, "free_gb": round(disk.free / 2**30), "total_gb": round(disk.total / 2**30)},
        "graphics": graphics(),
        "hours_on": round((time.time() - psutil.boot_time()) / 3600, 1),
        "apps_using_most_memory": [{**a, "mb": round(a["mb"])} for a in sorted(apps.values(), key=lambda a: -a["mb"])[:biggest]],
    }
