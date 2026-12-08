"""Unit tests for the modular power-battery-monitor application."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.analytics import analyze_and_forecast, calculate_evn_bill
from src.database import add_record, delete_records, get_records, seed_demo
from src.health import evaluate_health
from src.monitor import detect_system_tdp, format_time_left, read_telemetry


class TestModularApp(unittest.TestCase):
    def test_auto_tdp_and_evn_bill(self) -> None:
        tdp, cpu_name = detect_system_tdp()
        self.assertGreater(tdp, 0)
        self.assertTrue(len(cpu_name) > 0)
        # 150 kWh: 100 * 1901 + 50 * 2289 = 304550; + 8% VAT (24364) = 328914
        bill = calculate_evn_bill(150)
        self.assertEqual(bill["subtotal"], 304550)
        self.assertEqual(bill["vat"], 24364)
        self.assertEqual(bill["total"], 328914)

    def test_time_left_filters_windows_sentinel(self) -> None:
        self.assertEqual(format_time_left(4294967295, plugged=False), "Đang tính toán...")
        self.assertEqual(format_time_left(-1, plugged=False), "Đang tính toán...")
        self.assertEqual(format_time_left(5400, plugged=False), "1h 30m")
        self.assertEqual(format_time_left(4294967295, plugged=True), "Đang cắm sạc")
    def test_health_classification(self) -> None:
        self.assertEqual(evaluate_health(50000, 42000)[1], "Tốt")
        self.assertEqual(evaluate_health(50000, 30000)[1], "Trung bình")
        self.assertEqual(evaluate_health(50000, 20000)[1], "Cần kiểm tra")
        self.assertEqual(evaluate_health(None, None)[1], "Không có dữ liệu")

    def test_sqlite_demo_replace_and_forecast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.db"
            add_record(88.0, False, 7200, 30.0, 15.0, path=db, source="Thực tế")
            self.assertEqual(seed_demo(10, 40.0, db), 10)
            self.assertEqual(seed_demo(10, 40.0, db), 10)
            rows = get_records(50, asc=True, path=db)
            self.assertEqual(len(rows), 11)
            st_4h = analyze_and_forecast(rows, threshold=20, hours_per_day=4)
            st_8h = analyze_and_forecast(rows, threshold=20, hours_per_day=8)
            self.assertEqual(st_4h["count"], 11)
            self.assertGreater(len(st_4h["f_pcts"]), 1)
            self.assertAlmostEqual(st_8h["m_kwh"], round(st_4h["m_kwh"] * 2, 2), places=1)
            self.assertEqual(delete_records(source="Demo", path=db), 10)
            self.assertEqual(len(get_records(50, path=db)), 1)
            self.assertEqual(delete_records(None, db), 1)

    def test_telemetry(self) -> None:
        self.assertGreater(read_telemetry(45.0)["watts"], 0)


if __name__ == "__main__":
    unittest.main()
