"""Battery health capacity reader and classifier."""
from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def evaluate_health(design: float | None, full: float | None) -> tuple[float | None, str, str]:
    if not design or design <= 0 or full is None or full < 0:
        return None, "Không có dữ liệu", "Không đọc được dung lượng pin (Desktop hoặc bị giới hạn quyền)."
    pct = min(100.0, round(full / design * 100.0, 2))
    if pct >= 80:
        return pct, "Tốt", "Pin còn tốt, nên duy trì mức sạc 20% - 80%."
    if pct >= 50:
        return pct, "Trung bình", "Pin đã chai nhẹ, hạn chế vừa sạc vừa chạy tác vụ nặng."
    return pct, "Cần kiểm tra", "Pin giảm dưới 50%, nên kiểm tra hoặc thay thế."


def scan_system_health() -> tuple[float | None, float | None, str]:
    try:
        import wmi  # type: ignore
        c = wmi.WMI(namespace="root\\wmi")
        d = float(getattr(c.BatteryStaticData()[0], "DesignedCapacity", 0) or 0)
        f = float(getattr(c.BatteryFullChargedCapacity()[0], "FullChargedCapacity", 0) or 0)
        if d > 0:
            return d, f, "Windows WMI"
    except Exception:
        pass

    try:
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "br.xml"
            if subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", str(xml)], capture_output=True, timeout=10).returncode == 0 and xml.exists():
                tags = {e.tag.split("}")[-1]: float(e.text) for e in ET.parse(xml).getroot().iter()
                        if e.text and e.tag.split("}")[-1] in ("DesignCapacity", "FullChargeCapacity")}
                if tags.get("DesignCapacity", 0) > 0 and "FullChargeCapacity" in tags:
                    return tags["DesignCapacity"], tags["FullChargeCapacity"], "powercfg XML"
    except Exception:
        pass
    return None, None, "Không khả dụng"
