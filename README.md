# Hệ thống Giám sát, Phân tích và Dự báo Tiêu thụ Điện năng Desktop/Laptop

Dự án Python cấu trúc mô-đun gọn nhẹ, tích hợp đầy đủ 5 chức năng + dự báo tiêu thụ điện năng:

1. **Theo dõi tình trạng pin & công suất** (`src/monitor.py`): `%` pin, trạng thái sạc, thời gian còn lại (`psutil`), tự động nhận diện TDP từ CPU máy (`detect_system_tdp`) và đo công suất Watt (WMI / ước lượng TDP), CPU/RAM.
2. **Đánh giá sức khỏe pin** (`src/health.py`): Đọc dung lượng thiết kế & sạc đầy (WMI / `powercfg`) hoặc nhập thủ công, phân loại **Tốt / Trung bình / Cần kiểm tra**.
3. **Lưu lịch sử SQLite** (`src/database.py`): Tự động ghi hoặc ghi ngay vào `data/power_history.db`, xem lại, tạo mẫu Demo, xuất CSV, xóa dòng hoặc xóa tất cả.
4. **Thống kê, biểu đồ, tính tiền điện EVN & Dự báo** (`src/analytics.py`): Thống kê trung bình/cao nhất/thấp nhất, tính tiền điện theo **biểu giá 5 bậc EVN (QĐ 2892/QĐ-BCT + VAT 8%)**, dự báo 60 phút tới bằng **NumPy (`polyfit`)** và vẽ biểu đồ **Matplotlib**.
5. **Giao diện Tkinter & Cảnh báo pin yếu** (`src/gui.py`, `main.py`): 4 tab trực quan, tùy chỉnh ngưỡng cảnh báo (mặc định `20%`), hiển thị banner + popup.

## Cấu trúc thư mục

```text
power-battery-monitor/
├── main.py               # Điểm khởi chạy ứng dụng
├── requirements.txt
├── README.md
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── database.py       # SQLite CRUD & dữ liệu mẫu
│   ├── monitor.py        # Đọc pin (psutil) & công suất (WMI/TDP)
│   ├── health.py         # Đánh giá sức khỏe pin
│   ├── analytics.py      # Thống kê Pandas & dự báo NumPy
│   └── gui.py            # Giao diện Tkinter + biểu đồ Matplotlib
└── tests/
    └── test_core.py
```

## Chạy ứng dụng & Kiểm thử

```bash
pip install -r requirements.txt
python main.py
python -m unittest discover -s tests -v
```
