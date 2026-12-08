"""Real-time battery, CPU/RAM, auto TDP detection, and power consumption reader."""
from __future__ import annotations

from datetime import datetime
import platform
import re
import psutil

MAX_VALID_SECS = 100 * 3600  # Loại bỏ giá trị rác 0xFFFFFFFF (4294967295s ≈ 1193046h) của Windows


def _read_cpu_name() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except Exception:
        return platform.processor() or "Unknown CPU"


def detect_system_tdp() -> tuple[float, str]:
    """Automatically infer system TDP (Watts) from CPU model and laptop/desktop form factor."""
    cpu_name = _read_cpu_name()
    has_bat = psutil.sensors_battery() is not None
    upper = cpu_name.upper()

    if has_bat:
        if re.search(r"\b\d{4,5}H[XK]\b|RYZEN.*\d{4}HX", upper):
            tdp = 55.0
        elif re.search(r"\b\d{4,5}HS\b|RYZEN.*\d{4}HS", upper):
            tdp = 35.0
        elif re.search(r"\b\d{4,5}H\b|RYZEN.*\d{4}H\b", upper):
            tdp = 45.0
        elif re.search(r"\b\d{4,5}P\b", upper):
            tdp = 28.0
        elif re.search(r"\b\d{4,5}[UY]\b|RYZEN.*\d{4}U\b", upper):
            tdp = 15.0
        else:
            tdp = 45.0
    else:
        tdp = 125.0 if re.search(r"\b\d{4,5}K[FS]?\b|RYZEN.*\d{4}X", upper) else 65.0

    short_name = re.sub(r"\s+with\s+.*|\(R\)|\(TM\)|CPU\s*@.*", "", cpu_name, flags=re.I).strip()
    return tdp, short_name or "CPU hệ thống"


def format_time_left(secs: int | None, plugged: bool, has_bat: bool = True) -> str:
    if not has_bat:
        return "Không có pin"
    if plugged:
        return "Đang cắm sạc"
    if secs is None or secs < 0 or secs > MAX_VALID_SECS:
        return "Đang tính toán..."
    return f"{secs // 3600}h {(secs % 3600) // 60}m"


def read_telemetry(rated_watts: float | None = None) -> dict:
    auto_tdp, cpu_model = detect_system_tdp()
    tdp = rated_watts if rated_watts is not None else auto_tdp
    cpu = round(float(psutil.cpu_percent(interval=None)), 1)
    ram = round(float(psutil.virtual_memory().percent), 1)
    bat = psutil.sensors_battery()
    watts, p_src, wmi_secs = None, f"TDP máy ({tdp:.0f}W - {cpu_model})", None

    try:
        import wmi  # type: ignore
        for s in wmi.WMI(namespace="root\\wmi").BatteryStatus():
            discharge = getattr(s, "DischargeRate", 0) or 0
            charge = getattr(s, "ChargeRate", 0) or 0
            rem = getattr(s, "RemainingCapacity", 0) or 0
            rate = discharge or charge
            if rate > 0:
                watts, p_src = round(rate / 1000.0, 2), "Cảm biến WMI"
            if discharge > 0 and rem > 0:
                wmi_secs = int((rem / discharge) * 3600)
            if watts is not None:
                break
    except Exception:
        pass

    if watts is None:
        load = (0.3 + 0.7 * cpu / 100.0) * (1.08 if (bat is None or bat.power_plugged) else 1.0)
        watts = round(tdp * load, 2)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if bat is None:
        return dict(ts=now, has_bat=False, pct=100.0, plugged=True, secs=None, status="Nguồn trực tiếp (Desktop)",
                    time_left="Không có pin", watts=watts, p_src=p_src, cpu=cpu, ram=ram, tdp=tdp, cpu_model=cpu_model)

    plugged = bool(bat.power_plugged)
    raw_secs = bat.secsleft
    secs = int(raw_secs) if (raw_secs is not None and 0 <= raw_secs <= MAX_VALID_SECS) else wmi_secs
    if secs is not None and not (0 <= secs <= MAX_VALID_SECS):
        secs = None
    return dict(ts=now, has_bat=True, pct=round(float(bat.percent), 1), plugged=plugged, secs=secs,
                status="Đang sạc" if plugged else "Không sạc", time_left=format_time_left(secs, plugged, True),
                watts=watts, p_src=p_src, cpu=cpu, ram=ram, tdp=tdp, cpu_model=cpu_model)
