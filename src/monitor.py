"""Real-time battery, CPU/RAM, auto TDP detection, and power estimation."""
from __future__ import annotations

from datetime import datetime
import platform
import re
import psutil

MAX_VALID_SECS = 100 * 3600  # Lọc giá trị sentinel 0xFFFFFFFF của Windows


def detect_system_tdp() -> tuple[float, str]:
    """Infer approximate CPU TDP (Watts) and model name from Windows Registry or platform."""
    cpu_name = ""
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                cpu_name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    cpu_name = cpu_name or platform.processor() or "CPU hệ thống"
    up = cpu_name.upper()
    has_bat = psutil.sensors_battery() is not None

    if has_bat:
        rules = [(r"\b\d{4,5}H[XK]\b|RYZEN.*\d{4}HX", 55.0), (r"\b\d{4,5}HS\b|RYZEN.*\d{4}HS", 35.0),
                 (r"\b\d{4,5}H\b|RYZEN.*\d{4}H\b", 45.0), (r"\b\d{4,5}P\b", 28.0),
                 (r"\b\d{4,5}[UY]\b|RYZEN.*\d{4}U\b", 15.0)]
        tdp = next((w for pat, w in rules if re.search(pat, up)), 45.0)
    else:
        tdp = 125.0 if re.search(r"\b\d{4,5}K[FS]?\b|RYZEN.*\d{4}X", up) else 65.0

    short = re.sub(r"\s+with\s+.*|\(R\)|\(TM\)|CPU\s*@.*", "", cpu_name, flags=re.I).strip()
    return tdp, short or "CPU hệ thống"


def format_time_left(secs: int | None, plugged: bool, has_bat: bool = True) -> str:
    if not has_bat:
        return "Không có pin"
    if plugged:
        return "Đang cắm sạc"
    if secs is None or secs < 0 or secs > MAX_VALID_SECS:
        return "Đang tính toán..."
    return f"{secs // 3600}h {(secs % 3600) // 60}m"


def read_telemetry(tdp_info: tuple[float, str] | None = None) -> dict:
    """Collect battery state, CPU/RAM usage, and measured/estimated power (W)."""
    tdp, cpu_model = tdp_info if tdp_info else detect_system_tdp()
    cpu = round(float(psutil.cpu_percent(interval=None)), 1)
    ram = round(float(psutil.virtual_memory().percent), 1)
    bat = psutil.sensors_battery()
    plugged = True if bat is None else bool(bat.power_plugged)

    watts, power_kind, wmi_secs = None, "Ước tính từ TDP", None
    if not plugged and platform.system() == "Windows":
        try:
            import wmi  # type: ignore
            for s in wmi.WMI(namespace="root\\wmi").BatteryStatus():
                discharge = getattr(s, "DischargeRate", 0) or 0
                rem = getattr(s, "RemainingCapacity", 0) or 0
                if discharge > 0:
                    watts, power_kind = round(discharge / 1000.0, 2), "Đo xả pin (WMI)"
                    if rem > 0:
                        wmi_secs = int((rem / discharge) * 3600)
                    break
        except Exception:
            pass

    if watts is None:
        load = (0.3 + 0.7 * cpu / 100.0) * (1.08 if plugged else 1.0)
        watts = round(tdp * load, 2)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if bat is None:
        return dict(ts=now, has_bat=False, pct=None, plugged=True, secs=None, status="Nguồn trực tiếp (Desktop)",
                    time_left="Không có pin", watts=watts, power_kind=power_kind, cpu=cpu, ram=ram, tdp=tdp, cpu_model=cpu_model)

    raw_secs = bat.secsleft
    secs = int(raw_secs) if (raw_secs is not None and 0 <= raw_secs <= MAX_VALID_SECS) else wmi_secs
    if secs is not None and not (0 <= secs <= MAX_VALID_SECS):
        secs = None
    return dict(ts=now, has_bat=True, pct=round(float(bat.percent), 1), plugged=plugged, secs=secs,
                status="Đang sạc" if plugged else "Không sạc", time_left=format_time_left(secs, plugged, True),
                watts=watts, power_kind=power_kind, cpu=cpu, ram=ram, tdp=tdp, cpu_model=cpu_model)
