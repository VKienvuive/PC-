"""Modern, user-friendly Tkinter dashboard with styled KPI cards and Matplotlib charts."""
from __future__ import annotations

import json
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import matplotlib.dates as mdates
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import pandas as pd

from src.analytics import EVN_MODES, analyze_and_forecast, calculate_evn_bill
from src.database import add_record, delete_records, get_records, seed_demo
from src.health import evaluate_health, scan_system_health
from src.monitor import detect_system_tdp, read_telemetry

CFG_PATH = Path(__file__).resolve().parent.parent / "data" / "settings.json"
BG, CARD, BORDER = "#f1f5f9", "#ffffff", "#cbd5e1"
PRIMARY, SUCCESS, WARN, DANGER = "#0284c7", "#16a34a", "#d97706", "#dc2626"
TEXT_DARK, TEXT_MUTED = "#0f172a", "#64748b"


class PowerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Giám sát, Phân tích & Dự báo Tiêu thụ Điện năng")
        self.root.geometry("1040x700")
        self.root.minsize(920, 620)
        self.root.configure(bg=BG)

        self.notified, self.full_notified, self.last_log = False, False, 0.0
        self.auto_tdp, self.cpu_model = detect_system_tdp()
        cfg = self._load_cfg()
        self.v_thresh = tk.IntVar(value=cfg["thresh"])
        self.v_sec = tk.IntVar(value=cfg["sec"])
        self.v_evn_mode = tk.StringVar(value=cfg["evn_mode"])
        self.v_hours = tk.IntVar(value=cfg["hours"])
        self.v_test_kwh = tk.StringVar(value="150")
        self.v_auto = tk.BooleanVar(value=cfg["auto"])
        self.v_alert = tk.BooleanVar(value=cfg["alert"])
        self.v_full_alert = tk.BooleanVar(value=cfg["full_alert"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._setup_styles()
        self._build_header()
        self.banner = tk.Label(root, bg=DANGER, fg="white", font=("Segoe UI", 10, "bold"), pady=6)

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(6, 14))
        tabs = [ttk.Frame(self.nb, style="App.TFrame", padding=12) for _ in range(4)]
        titles = ["⚡ Giám sát & Cảnh báo", "🔋 Sức khỏe pin", "🗂 Lịch sử (SQLite)", "📈 Thống kê & Dự báo"]
        for t, name in zip(tabs, titles):
            self.nb.add(t, text=name)

        self._ui_monitor(tabs[0])
        self._ui_health(tabs[1])
        self._ui_history(tabs[2])
        self._ui_analytics(tabs[3])

        self.refresh_live(force_log=True)
        self.refresh_history()
        self.refresh_charts()
        self._after_id = self.root.after(2000, self._tick)

    def _setup_styles(self) -> None:
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("App.TFrame", background=BG)
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", padding=(16, 8), font=("Segoe UI", 10, "bold"), background="#e2e8f0", foreground=TEXT_DARK)
        st.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", PRIMARY)])
        st.configure("Treeview", rowheight=26, font=("Segoe UI", 9), fieldbackground=CARD, background=CARD)
        st.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#e2e8f0", foreground=TEXT_DARK)
        st.configure("Green.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=SUCCESS)
        st.configure("Warn.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=WARN)
        st.configure("Red.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=DANGER)

    def _card(self, parent: tk.Widget, title: str = "") -> tk.Frame:
        box = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        if title:
            tk.Label(box, text=title, bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))
        return box

    def _btn(self, parent: tk.Widget, text: str, cmd, bg: str = PRIMARY, fg: str = "white") -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
            relief="flat", bd=0, padx=12, pady=6, cursor="hand2", font=("Segoe UI", 9, "bold"),
        )

    def _build_header(self) -> None:
        hdr = tk.Frame(self.root, bg=TEXT_DARK, padx=16, pady=10)
        hdr.pack(fill="x")
        left = tk.Frame(hdr, bg=TEXT_DARK)
        left.pack(side="left")
        tk.Label(left, text="Hệ thống Giám sát, Phân tích & Dự báo Điện năng", bg=TEXT_DARK, fg="white", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        tk.Label(left, text="Desktop / Laptop Power Monitor  •  Tkinter • SQLite • Pandas • NumPy • Matplotlib", bg=TEXT_DARK, fg="#94a3b8", font=("Segoe UI", 9)).pack(anchor="w")
        self.l_pill = tk.Label(hdr, text="● Đang hoạt động", bg="#065f46", fg="#a7f3d0", font=("Segoe UI", 9, "bold"), padx=10, pady=4)
        self.l_pill.pack(side="right", pady=4)

    # --- TAB 1: LIVE MONITOR ---
    def _ui_monitor(self, p: ttk.Frame) -> None:
        grid = tk.Frame(p, bg=BG)
        grid.pack(fill="x", pady=(0, 12))
        grid.columnconfigure((0, 1, 2, 3), weight=1, uniform="kpi")

        c1 = self._card(grid, "MỨC PIN HIỆN TẠI")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.l_pct = tk.Label(c1, text="--%", bg=CARD, fg=PRIMARY, font=("Segoe UI", 26, "bold"))
        self.l_pct.pack(anchor="w")
        self.pb_bat = ttk.Progressbar(c1, maximum=100, style="Green.Horizontal.TProgressbar")
        self.pb_bat.pack(fill="x", pady=(6, 4))
        self.l_bat_status = tk.Label(c1, text="--", bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9))
        self.l_bat_status.pack(anchor="w")

        c2 = self._card(grid, "THỜI GIAN CÒN LẠI")
        c2.grid(row=0, column=1, sticky="nsew", padx=6)
        self.l_time = tk.Label(c2, text="--", bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 16, "bold"), wraplength=190, justify="left")
        self.l_time.pack(anchor="w", pady=(6, 4))
        self.l_updated = tk.Label(c2, text="Cập nhật: --", bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9))
        self.l_updated.pack(anchor="w", side="bottom")

        c3 = self._card(grid, "CÔNG SUẤT TIÊU THỤ")
        c3.grid(row=0, column=2, sticky="nsew", padx=6)
        self.l_watts = tk.Label(c3, text="-- W", bg=CARD, fg=SUCCESS, font=("Segoe UI", 24, "bold"))
        self.l_watts.pack(anchor="w")
        self.l_psrc = tk.Label(c3, text="--", bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9), wraplength=190, justify="left")
        self.l_psrc.pack(anchor="w", pady=(6, 0))

        c4 = self._card(grid, "TẢI HỆ THỐNG")
        c4.grid(row=0, column=3, sticky="nsew", padx=(6, 0))
        self.l_cpu = tk.Label(c4, text="CPU: --%", bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 11, "bold"))
        self.l_cpu.pack(anchor="w", pady=(2, 2))
        self.pb_cpu = ttk.Progressbar(c4, maximum=100)
        self.pb_cpu.pack(fill="x", pady=(0, 8))
        self.l_ram = tk.Label(c4, text="RAM: --%", bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 11, "bold"))
        self.l_ram.pack(anchor="w", pady=(0, 2))
        self.pb_ram = ttk.Progressbar(c4, maximum=100)
        self.pb_ram.pack(fill="x")

        cfg = self._card(p, "CẤU HÌNH CẢNH BÁO PIN YẾU & GHI NHẬN DỮ LIỆU")
        cfg.pack(fill="x", pady=(0, 10))
        r1 = tk.Frame(cfg, bg=CARD)
        r1.pack(fill="x", pady=4)
        for lbl, var, f, t in [("Ngưỡng pin yếu (%):", self.v_thresh, 5, 50), ("Chu kỳ lưu (giây):", self.v_sec, 2, 300)]:
            tk.Label(r1, text=lbl, bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 9)).pack(side="left")
            ttk.Spinbox(r1, from_=f, to=t, width=6, textvariable=var).pack(side="left", padx=(4, 14))
        tk.Label(r1, text="Biểu giá EVN:", bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 9)).pack(side="left")
        cb_evn = ttk.Combobox(r1, textvariable=self.v_evn_mode, values=EVN_MODES, state="readonly", width=27)
        cb_evn.pack(side="left", padx=(4, 14))
        cb_evn.bind("<<ComboboxSelected>>", lambda _e: self.refresh_charts())
        tk.Label(r1, text=f"TDP tự động: {self.auto_tdp:.0f}W ({self.cpu_model})", bg="#f0f9ff", fg=PRIMARY, font=("Segoe UI", 9, "bold"), padx=8, pady=3).pack(side="left")

        r2 = tk.Frame(cfg, bg=CARD)
        r2.pack(fill="x", pady=(6, 8))
        tk.Checkbutton(r2, text="Bật cảnh báo pin yếu", variable=self.v_alert, command=self._save_cfg, bg=CARD, activebackground=CARD, font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        tk.Checkbutton(r2, text="Nhắc rút sạc (>= 90%)", variable=self.v_full_alert, command=self._save_cfg, bg=CARD, activebackground=CARD, font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        tk.Checkbutton(r2, text="Tự động lưu SQLite", variable=self.v_auto, command=self._save_cfg, bg=CARD, activebackground=CARD, font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        self.l_alert_msg = tk.Label(r2, text="", bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9, "italic"))
        self.l_alert_msg.pack(side="right")

        btns = tk.Frame(cfg, bg=CARD)
        btns.pack(fill="x", pady=(4, 0))
        self._btn(btns, "💾 Ghi nhận ngay", lambda: (self.refresh_live(True), self.refresh_history(), self.refresh_charts()), PRIMARY).pack(side="left", padx=(0, 8))
        self._btn(btns, "🔔 Kiểm tra cảnh báo thử", lambda: messagebox.showwarning("Cảnh báo pin yếu", f"Thông báo thử: Pin xuống dưới ngưỡng {self._safe_int(self.v_thresh, 20, 5, 50)}%!"), WARN).pack(side="left", padx=(0, 8))
        self._btn(btns, "✨ Tạo dữ liệu mẫu (Demo)", self._on_seed, "#475569").pack(side="left")

    # --- TAB 2: BATTERY HEALTH ---
    def _ui_health(self, p: ttk.Frame) -> None:
        top = self._card(p, "ĐÁNH GIÁ SỨC KHỎE PIN (DESIGN CAPACITY VS FULL CHARGE)")
        top.pack(fill="x", pady=(0, 12))
        self._btn(top, "🔍 Quét sức khỏe pin từ hệ thống", self._scan_health, PRIMARY).pack(anchor="w", pady=(0, 10))

        row = tk.Frame(top, bg=CARD)
        row.pack(fill="x")
        row.columnconfigure((0, 1, 2, 3), weight=1)
        self.l_h_design = tk.Label(row, text="Thiết kế:\n-- mWh", bg="#f8fafc", fg=TEXT_DARK, font=("Segoe UI", 11, "bold"), padx=10, pady=8, relief="groove")
        self.l_h_full = tk.Label(row, text="Sạc tối đa:\n-- mWh", bg="#f8fafc", fg=TEXT_DARK, font=("Segoe UI", 11, "bold"), padx=10, pady=8, relief="groove")
        self.l_h_pct = tk.Label(row, text="Sức khỏe:\n--%", bg="#f8fafc", fg=PRIMARY, font=("Segoe UI", 11, "bold"), padx=10, pady=8, relief="groove")
        self.l_h_cls = tk.Label(row, text="Phân loại:\n--", bg="#f8fafc", fg=TEXT_DARK, font=("Segoe UI", 11, "bold"), padx=10, pady=8, relief="groove")
        for i, w in enumerate((self.l_h_design, self.l_h_full, self.l_h_pct, self.l_h_cls)):
            w.grid(row=0, column=i, sticky="ew", padx=4)

        self.l_h_adv = tk.Label(top, text="Nhấn nút quét ở trên hoặc nhập thông số thủ công bên dưới để kiểm tra.", bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 10), wraplength=920, justify="left")
        self.l_h_adv.pack(anchor="w", pady=(10, 0))

        man = self._card(p, "TÍNH THỬ THỦ CÔNG (DÙNG CHO DESKTOP HOẶC MÔ PHỎNG)")
        man.pack(fill="x")
        self.v_design, self.v_full = tk.StringVar(value="50000"), tk.StringVar(value="42000")
        m_row = tk.Frame(man, bg=CARD)
        m_row.pack(fill="x")
        tk.Label(m_row, text="Dung lượng thiết kế (mWh):", bg=CARD).pack(side="left")
        ttk.Entry(m_row, width=12, textvariable=self.v_design).pack(side="left", padx=(6, 16))
        tk.Label(m_row, text="Dung lượng sạc đầy (mWh):", bg=CARD).pack(side="left")
        ttk.Entry(m_row, width=12, textvariable=self.v_full).pack(side="left", padx=(6, 16))
        self._btn(m_row, "Tính & Đánh giá", self._manual_health, SUCCESS).pack(side="left")

    # --- TAB 3: HISTORY ---
    def _ui_history(self, p: ttk.Frame) -> None:
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=(0, 8))
        self._btn(bar, "🔄 Làm mới", self.refresh_history, "#475569").pack(side="left", padx=(0, 6))
        self._btn(bar, "✨ Tạo mẫu (Demo)", self._on_seed, PRIMARY).pack(side="left", padx=(0, 6))
        self._btn(bar, "📥 Xuất CSV", self._export_csv, SUCCESS).pack(side="left", padx=(0, 6))
        self._btn(bar, "🗑 Xóa dòng chọn", self._del_selected, WARN).pack(side="left", padx=(0, 6))
        self._btn(bar, "🧹 Xóa mẫu Demo", self._clear_demo, "#64748b").pack(side="left")
        self._btn(bar, "❌ Xóa toàn bộ", self._clear_all, DANGER).pack(side="right")

        card = self._card(p)
        card.pack(fill="both", expand=True)
        cols = ("id", "timestamp", "percent", "plugged", "watts", "cpu", "source")
        heads = [("ID", 50), ("Thời gian ghi nhận", 175), ("Pin (%)", 85), ("Trạng thái sạc", 125), ("Công suất (W)", 110), ("CPU (%)", 85), ("Nguồn", 90)]
        self.tree = ttk.Treeview(card, columns=cols, show="headings")
        for c, (t, w) in zip(cols, heads):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="center")
        self.tree.tag_configure("odd", background="#f8fafc")
        self.tree.tag_configure("even", background=CARD)
        sb = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    # --- TAB 4: ANALYTICS & FORECAST ---
    def _ui_analytics(self, p: ttk.Frame) -> None:
        top = tk.Frame(p, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        self._btn(top, "📊 Phân tích & Vẽ lại biểu đồ", self.refresh_charts, PRIMARY).pack(side="left", padx=(0, 8))
        self._btn(top, "✨ Tạo mẫu (Demo)", self._on_seed, "#475569").pack(side="left", padx=(0, 12))
        tk.Label(top, text="Giờ dùng/ngày:", bg=BG, fg=TEXT_DARK, font=("Segoe UI", 9)).pack(side="left")
        ttk.Spinbox(top, from_=1, to=24, width=4, textvariable=self.v_hours, command=self.refresh_charts).pack(side="left", padx=(4, 12))
        tk.Label(top, text="Thử hóa đơn EVN (kWh):", bg=BG, fg=TEXT_DARK, font=("Segoe UI", 9)).pack(side="left")
        ttk.Entry(top, width=6, textvariable=self.v_test_kwh).pack(side="left", padx=4)
        self._btn(top, "Tính tiền EVN", self._on_calc_evn, SUCCESS).pack(side="left")

        kpis = tk.Frame(p, bg=BG)
        kpis.pack(fill="x", pady=(0, 8))
        kpis.columnconfigure((0, 1, 2, 3), weight=1, uniform="stat")
        self.l_st_cnt = self._make_stat_card(kpis, 0, "SỐ MẪU LỊCH SỬ")
        self.l_st_avg = self._make_stat_card(kpis, 1, "PIN TRUNG BÌNH")
        self.l_st_mm = self._make_stat_card(kpis, 2, "CAO NHẤT / THẤP NHẤT")
        self.l_st_kwh, self.l_st_kwh_title = self._make_stat_card(kpis, 3, "ƯỚC TÍNH (8H/NGÀY)", return_title=True)

        fc_box = tk.Frame(p, bg="#eff6ff", highlightbackground="#93c5fd", highlightthickness=1, padx=12, pady=8)
        fc_box.pack(fill="x", pady=(0, 8))
        self.l_forecast = tk.Label(fc_box, text="Dự báo: Chưa có dữ liệu.", bg="#eff6ff", fg="#1e40af", font=("Segoe UI", 10, "bold"), wraplength=950, justify="left")
        self.l_forecast.pack(anchor="w")

        chart_card = self._card(p)
        chart_card.pack(fill="both", expand=True)
        self.fig = Figure(figsize=(9.2, 4.0), dpi=100, facecolor=CARD)
        self.ax1, self.ax2 = self.fig.add_subplot(121), self.fig.add_subplot(122)
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart_card)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _make_stat_card(self, parent: tk.Frame, col: int, title: str, return_title: bool = False):
        c = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 0 if col == 3 else 5))
        t_lbl = tk.Label(c, text=title, bg=CARD, fg=TEXT_MUTED, font=("Segoe UI", 9, "bold"))
        t_lbl.pack(anchor="w", pady=(0, 6))
        lbl = tk.Label(c, text="--", bg=CARD, fg=TEXT_DARK, font=("Segoe UI", 12, "bold"))
        lbl.pack(anchor="w")
        return (lbl, t_lbl) if return_title else lbl

    def _load_cfg(self) -> dict:
        defaults = dict(thresh=20, sec=10, evn_mode=EVN_MODES[0], hours=8, auto=True, alert=True, full_alert=True)
        try:
            raw = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            defaults.update({k: raw[k] for k in defaults if k in raw})
        except Exception:
            pass
        if defaults["evn_mode"] not in EVN_MODES:
            defaults["evn_mode"] = EVN_MODES[0]
        return defaults

    def _save_cfg(self) -> None:
        try:
            CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
            data = dict(
                thresh=self._safe_int(self.v_thresh, 20, 5, 50),
                sec=self._safe_int(self.v_sec, 10, 2, 300),
                evn_mode=self.v_evn_mode.get(),
                hours=self._safe_int(self.v_hours, 8, 1, 24),
                auto=bool(self.v_auto.get()),
                alert=bool(self.v_alert.get()),
                full_alert=bool(self.v_full_alert.get()),
            )
            CFG_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _on_close(self) -> None:
        self._save_cfg()
        if getattr(self, "_after_id", None):
            self.root.after_cancel(self._after_id)
        self.root.destroy()

    def _safe_int(self, var: tk.IntVar, default: int, lo: int, hi: int) -> int:
        try:
            return max(lo, min(hi, int(var.get())))
        except (tk.TclError, ValueError):
            return default

    # --- LOGIC & UPDATES ---
    def refresh_live(self, force_log: bool = False) -> None:
        s = read_telemetry(self.auto_tdp)
        self.l_pct.config(text=f"{s['pct']}%" if s["has_bat"] else "AC 100%")
        self.pb_bat["value"] = s["pct"]
        self.pb_bat.config(style="Green.Horizontal.TProgressbar" if s["pct"] >= 50 else ("Warn.Horizontal.TProgressbar" if s["pct"] >= 20 else "Red.Horizontal.TProgressbar"))
        self.l_bat_status.config(text=s["status"])
        self.l_time.config(text=s["time_left"])
        self.l_updated.config(text=f"Cập nhật: {s['ts'][11:]}")
        self.l_watts.config(text=f"{s['watts']} W")
        self.l_psrc.config(text=s["p_src"])
        self.l_cpu.config(text=f"CPU: {s['cpu']}%")
        self.pb_cpu["value"] = s["cpu"]
        self.l_ram.config(text=f"RAM: {s['ram']}%")
        self.pb_ram["value"] = s["ram"]

        th = self._safe_int(self.v_thresh, 20, 5, 50)
        interval = self._safe_int(self.v_sec, 10, 2, 300)
        is_low = self.v_alert.get() and s["has_bat"] and not s["plugged"] and s["pct"] < th
        if is_low:
            msg = f"⚠ CẢNH BÁO PIN YẾU: Còn {s['pct']}% (dưới ngưỡng {th}%) — Vui lòng cắm sạc!"
            self.banner.config(text=msg)
            self.l_pill.config(text="⚠ PIN YẾU", bg="#991b1b", fg="#fecaca")
            self.l_alert_msg.config(text=f"Dưới ngưỡng {th}%", fg=DANGER)
            if not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", padx=14, pady=(6, 0), before=self.nb)
            if not self.notified:
                self.notified = True
                self.root.after(50, lambda m=msg: messagebox.showwarning("Cảnh báo pin yếu", m))
        else:
            if self.banner.winfo_ismapped():
                self.banner.pack_forget()
            is_full = self.v_full_alert.get() and s["has_bat"] and s["plugged"] and s["pct"] >= 90
            if is_full:
                self.l_pill.config(text="🔋 Pin >= 90% (Có thể rút sạc)", bg="#0f766e", fg="white")
                self.l_alert_msg.config(text="Pin đầy >= 90% — Có thể rút sạc bảo vệ pin", fg=PRIMARY)
                if not self.full_notified:
                    self.full_notified = True
                    self.root.after(50, lambda p=s["pct"]: messagebox.showinfo("Nhắc bảo vệ pin", f"Pin đã đạt {p:.1f}% (>= 90%). Bạn có thể rút sạc để kéo dài tuổi thọ pin."))
            else:
                self.l_pill.config(text="⚡ Đang cắm sạc" if s["plugged"] else "● Đang dùng pin", bg="#065f46" if s["plugged"] else "#1e3a8a", fg="white")
                self.l_alert_msg.config(text=f"An toàn (>= {th}%)" if s["has_bat"] else "Nguồn AC", fg=SUCCESS)
                if not s["plugged"] or s["pct"] <= 85:
                    self.full_notified = False
            if s["plugged"] or s["pct"] >= th + 3:
                self.notified = False

        now = time.monotonic()
        logged = False
        if force_log or (self.v_auto.get() and now - self.last_log >= interval):
            add_record(s["pct"], s["plugged"], s["secs"], s["watts"], s["cpu"], s["ts"])
            self.last_log = now
            logged = True
        return logged

    def _tick(self) -> None:
        logged = self.refresh_live()
        self.refresh_history()
        if logged and self.nb.index("current") == 3:
            self.refresh_charts()
        self._after_id = self.root.after(2000, self._tick)

    def _on_seed(self) -> None:
        seed_demo(24, self.auto_tdp)
        self.refresh_history()
        self.refresh_charts()
        messagebox.showinfo("Hoàn tất", "Đã tạo 24 mẫu Demo (tự thay thế mẫu Demo cũ) để xem thống kê & dự báo.")

    def _on_calc_evn(self) -> None:
        try:
            kwh = float(self.v_test_kwh.get())
            if kwh < 0:
                raise ValueError
            b = calculate_evn_bill(kwh, self.v_evn_mode.get())
            messagebox.showinfo(
                "Hóa đơn EVN (QĐ 2892/QĐ-BCT)",
                f"Sản lượng: {kwh:,.1f} kWh ({self.v_evn_mode.get()})\n"
                f"Tiền điện chưa VAT: {b['subtotal']:,} đ\n"
                f"Thuế VAT (8%): {b['vat']:,} đ\n"
                f"Tổng thanh toán: {b['total']:,} đ",
            )
        except ValueError:
            messagebox.showerror("Lỗi", "Vui lòng nhập số kWh >= 0.")

    def _show_health(self, d: float | None, f: float | None, src: str) -> None:
        pct, lbl, adv = evaluate_health(d, f)
        color = SUCCESS if lbl == "Tốt" else (WARN if lbl == "Trung bình" else (DANGER if lbl == "Cần kiểm tra" else TEXT_MUTED))
        self.l_h_design.config(text=f"Thiết kế:\n{d:,.0f} mWh" if d else "Thiết kế:\nKhông có")
        self.l_h_full.config(text=f"Sạc tối đa:\n{f:,.0f} mWh" if f is not None else "Sạc tối đa:\nKhông có")
        self.l_h_pct.config(text=f"Sức khỏe:\n{pct}%" if pct is not None else "Sức khỏe:\n--%")
        self.l_h_cls.config(text=f"Phân loại:\n{lbl}", fg=color)
        self.l_h_adv.config(text=f"[{src}] {adv}")

    def _scan_health(self) -> None:
        self._show_health(*scan_system_health())

    def _manual_health(self) -> None:
        try:
            self._show_health(float(self.v_design.get()), float(self.v_full.get()), "Nhập thủ công")
        except ValueError:
            messagebox.showerror("Lỗi nhập liệu", "Vui lòng nhập giá trị số hợp lệ (mWh).")

    def refresh_history(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(get_records()):
            tag = "odd" if idx % 2 else "even"
            src = r.get("source") or "Thực tế"
            self.tree.insert("", "end", tags=(tag,), values=(r["id"], r["timestamp"], f"{r['percent']:.1f}%", "Đang sạc" if r["is_plugged"] else "Không sạc", f"{r['power_watts']:.2f}", f"{r['cpu_percent']:.1f}%", src))

    def _export_csv(self) -> None:
        rows = get_records(limit=5000, asc=True)
        if rows and (p := filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="lich_su_pin.csv")):
            pd.DataFrame(rows).to_csv(p, index=False, encoding="utf-8-sig")

    def _del_selected(self) -> None:
        for item in self.tree.selection():
            delete_records(int(self.tree.item(item, "values")[0]))
        self.refresh_history(); self.refresh_charts()

    def _clear_demo(self) -> None:
        deleted = delete_records(source="Demo")
        self.refresh_history(); self.refresh_charts()
        messagebox.showinfo("Đã xóa Demo", f"Đã xóa {deleted} bản ghi mẫu Demo (giữ nguyên dữ liệu thực tế).")

    def _clear_all(self) -> None:
        if messagebox.askyesno("Xác nhận", "Bạn có chắc muốn xóa toàn bộ lịch sử SQLite?"):
            delete_records(); self.refresh_history(); self.refresh_charts()

    def refresh_charts(self) -> None:
        th = self._safe_int(self.v_thresh, 20, 5, 50)
        hrs = self._safe_int(self.v_hours, 8, 1, 24)
        self._save_cfg()
        self.l_st_kwh_title.config(text=f"ƯỚC TÍNH ({hrs}H/NGÀY)")
        st = analyze_and_forecast(get_records(500, asc=True), th, self.v_evn_mode.get(), hours_per_day=hrs)
        self.ax1.clear(); self.ax2.clear()
        if st["count"] == 0:
            self.l_st_cnt.config(text="0"); self.l_st_avg.config(text="--%"); self.l_st_mm.config(text="--% / --%"); self.l_st_kwh.config(text="-- kWh")
            self.l_forecast.config(text=f"Dự báo: {st['summary']}")
            self.canvas.draw(); return

        self.l_st_cnt.config(text=f"{st['count']} bản ghi")
        self.l_st_avg.config(text=f"{st['avg']}%")
        self.l_st_mm.config(text=f"{st['max']}% / {st['min']}%")
        self.l_st_kwh.config(text=f"{st['m_kwh']} kWh (~{st['m_cost']:,}đ)")
        self.l_forecast.config(
            text=f"Dự báo: {st['summary']}\nTiền điện EVN (QĐ 2892, VAT 8%): {st['m_sub']:,}đ + VAT {st['m_vat']:,}đ = {st['m_cost']:,}đ/tháng"
        )

        for ax in (self.ax1, self.ax2):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(color="#e2e8f0", linestyle="--", linewidth=0.8)

        self.ax1.plot(st["dts"], st["pcts"], "o-", ms=4, lw=2, color=PRIMARY, label="Pin (%)")
        self.ax1.fill_between(st["dts"], st["pcts"], alpha=0.12, color=PRIMARY)
        self._annotate_points(self.ax1, st["dts"], st["pcts"], "{:.0f}%", "#0369a1", offset_y=6)
        if st["f_dts"]:
            self.ax1.plot(st["f_dts"], st["f_pcts"], "x--", lw=2, color="#f97316", label="Dự báo 60p")
            self._annotate_points(self.ax1, st["f_dts"][1:], st["f_pcts"][1:], "{:.0f}%", "#c2410c", offset_y=-12)
        self.ax1.axhline(th, color=DANGER, ls=":", lw=1.4, label=f"Ngưỡng {th}%")
        self.ax1.set_ylim(0, 112)
        self.ax1.set_ylabel("Pin (%)", fontsize=9)
        self.ax1.set_title("Biểu đồ Pin & Dự báo", fontsize=10, fontweight="bold")
        self.ax1.legend(fontsize=8)
        self.ax1.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

        self.ax2.plot(st["dts"], st["watts"], "s-", ms=4, lw=2, color=SUCCESS, label="Công suất (W)")
        self.ax2.fill_between(st["dts"], st["watts"], alpha=0.12, color=SUCCESS)
        self._annotate_points(self.ax2, st["dts"], st["watts"], "{:.1f}W", "#15803d", offset_y=6)
        max_w = max(st["watts"]) if st["watts"] else 10.0
        self.ax2.set_ylim(0, max(12.0, max_w * 1.25))
        self.ax2.set_ylabel("Công suất (W)", fontsize=9)
        self.ax2.set_title(f"Công suất tiêu thụ (TB: {st['avg_w']}W)", fontsize=10, fontweight="bold")
        self.ax2.legend(fontsize=8)
        span_sec = (st["dts"][-1] - st["dts"][0]).total_seconds() if len(st["dts"]) > 1 else 0
        self.ax2.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S" if span_sec < 600 else "%H:%M"))
        self.fig.autofmt_xdate(rotation=25); self.fig.tight_layout(); self.canvas.draw()

    def _annotate_points(self, ax, xs: list, ys: list, fmt: str, color: str, offset_y: int = 6) -> None:
        if not xs:
            return
        step = max(1, len(xs) // 6)
        idxs = set(range(0, len(xs), step)) | {len(xs) - 1}
        for i in sorted(idxs):
            ax.annotate(
                fmt.format(ys[i]), (xs[i], ys[i]),
                textcoords="offset points", xytext=(0, offset_y), ha="center",
                fontsize=7.5, fontweight="bold", color=color,
            )
