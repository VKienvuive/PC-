"""Battery health capacity reader and reference classifier."""
from __future__ import annotations

import math
from pathlib import Path
import platform
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def evaluate_health(design: float | None, full: float | None) -> tuple[float | None, str, str]:
    """Evaluate battery health % using reference thresholds (80% / 50%)."""
    if design is None or full is None or not (math.isfinite(design) and math.isfinite(full)) or design <= 0 or full < 0:
        return None, "Không có dữ liệu", "Dữ liệu dung lượng không hợp lệ hoặc máy không có cảm biến pin."

    pct = round(full / design * 100.0, 2)
    note = " (Lưu ý: mức sạc đầy > thiết kế, cảm biến có thể sai lệch)." if full > design else ""
    if pct >= 80:
        return min(pct, 100.0), "Tốt (tham khảo)", f"Pin còn tốt, nên giữ mức sạc 20% - 80%.{note}"
    if pct >= 50:
        return pct, "Trung bình (tham khảo)", "Pin đã chai nhẹ, hạn chế vừa sạc vừa tải nặng."
    return pct, "Cần kiểm tra (tham khảo)", "Pin giảm dưới 50%, nên kiểm tra hoặc thay pin."


def scan_system_health() -> tuple[float | None, float | None, str]:
    """Read design and full-charge capacity (mWh) on Windows via WMI or powercfg."""
    if platform.system() != "Windows":
        return None, None, "Không hỗ trợ ngoài Windows"

    try:
        import wmi  # type: ignore
        c = wmi.WMI(namespace="root\\wmi")
        d = float(getattr(c.BatteryStaticData()[0], "DesignedCapacity", 0) or 0)
        f = float(getattr(c.BatteryFullChargedCapacity()[0], "FullChargedCapacity", 0) or 0)
        if d > 0 and f >= 0:
            return d, f, "Windows WMI"
    except Exception:
        pass

    try:
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "br.xml"
            cmd = ["powercfg", "/batteryreport", "/xml", "/output", str(xml)]
            if subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0 and xml.exists():
                tags = {e.tag.split("}")[-1]: float(e.text) for e in ET.parse(xml).getroot().iter()
                        if e.text and e.tag.split("}")[-1] in ("DesignCapacity", "FullChargeCapacity")}
                if tags.get("DesignCapacity", 0) > 0 and tags.get("FullChargeCapacity", -1) >= 0:
                    return tags["DesignCapacity"], tags["FullChargeCapacity"], "powercfg XML"
    except Exception:
        pass
    return None, None, "Không khả dụng"
