"""Pandas statistics, EVN 5-tier electricity bill calculator, and NumPy forecasting."""
from __future__ import annotations

from datetime import timedelta
import numpy as np
import pandas as pd

# Biểu giá điện sinh hoạt 5 bậc EVN (QĐ 2892/QĐ-BCT, chưa VAT): (số kWh trong bậc, đơn giá đ/kWh)
EVN_TIERS = [
    ("Bậc 1 (0 - 100 kWh)", 100.0, 1901),
    ("Bậc 2 (101 - 200 kWh)", 100.0, 2289),
    ("Bậc 3 (201 - 400 kWh)", 200.0, 2894),
    ("Bậc 4 (401 - 700 kWh)", 300.0, 3456),
    ("Bậc 5 (701+ kWh)", float("inf"), 3844),
]
EVN_MODES = ["Lũy tiến 5 bậc EVN (từ 0 kWh)"] + [name for name, _, _ in EVN_TIERS]


def calculate_evn_bill(kwh: float, mode: str = EVN_MODES[0], vat_rate: float = 0.08) -> dict:
    """Calculate electricity cost using EVN 5-tier progressive tariff + 8% VAT."""
    kwh = max(0.0, float(kwh))
    if mode == EVN_MODES[0]:
        rem, subtotal = kwh, 0.0
        for _, span, rate in EVN_TIERS:
            used = min(rem, span)
            subtotal += used * rate
            rem -= used
            if rem <= 0:
                break
    else:
        rate = next((r for name, _, r in EVN_TIERS if name == mode), EVN_TIERS[0][2])
        subtotal = kwh * rate
    vat = round(subtotal * vat_rate)
    total = round(subtotal + vat)
    return dict(subtotal=round(subtotal), vat=vat, total=total)


def analyze_and_forecast(
    records: list[dict],
    threshold: int = 20,
    evn_mode: str = EVN_MODES[0],
    hours_per_day: float = 8.0,
) -> dict:
    if not records:
        return dict(count=0, summary="Chưa có dữ liệu để thống kê và dự báo.")
    df = pd.DataFrame(records)
    df["dt"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["dt"]).sort_values("dt")
    if df.empty:
        return dict(count=0, summary="Dữ liệu thời gian không hợp lệ.")

    pcts = df["percent"].astype(float).tolist()
    avg_w = round(float(df["power_watts"].mean()), 2)
    hrs = max(0.5, min(24.0, float(hours_per_day)))
    m_kwh = round(avg_w * hrs * 30 / 1000, 2)
    bill = calculate_evn_bill(m_kwh, mode=evn_mode)
    res = dict(
        count=len(df), avg=round(sum(pcts) / len(pcts), 1), min=round(min(pcts), 1), max=round(max(pcts), 1),
        avg_w=avg_w, m_kwh=m_kwh, m_cost=bill["total"], m_sub=bill["subtotal"], m_vat=bill["vat"],
        dts=[t.to_pydatetime() for t in df["dt"]], pcts=pcts, watts=df["power_watts"].astype(float).tolist(),
        f_dts=[], f_pcts=[], summary="Cần ít nhất 3 mẫu khác thời điểm để dự báo.",
    )

    recent = df.tail(20)
    t_min = (recent["dt"] - recent["dt"].iloc[0]).dt.total_seconds().to_numpy(float) / 60.0
    if len(recent) >= 3 and not np.allclose(t_min, t_min[0]):
        slope, intercept = np.polyfit(t_min, recent["percent"].to_numpy(float), 1)
        last_t, last_dt, last_p = float(t_min[-1]), recent["dt"].iloc[-1].to_pydatetime(), float(recent["percent"].iloc[-1])
        res["f_dts"] = [last_dt + timedelta(minutes=10 * i) for i in range(7)]
        res["f_pcts"] = [round(max(0.0, min(100.0, slope * (last_t + 10 * i) + intercept)), 1) for i in range(7)]
        rate_h = abs(slope * 60)
        if slope < -0.005:
            to_warn = max(0.0, (last_p - threshold) / abs(slope))
            res["summary"] = f"Đang giảm {rate_h:.1f}%/giờ • Chạm ngưỡng {threshold}% sau ~{to_warn:.0f} phút • Cạn pin sau ~{last_p/abs(slope):.0f} phút."
        elif slope > 0.005:
            res["summary"] = f"Đang sạc +{rate_h:.1f}%/giờ • Đầy 100% sau ~{max(0.0, (100-last_p)/slope):.0f} phút."
        else:
            res["summary"] = "Mức pin đang ổn định."
    return res
