#!/usr/bin/env python3
"""
ROG Control Center — ASUS ROG laptop management tool
PyQt6 GUI + CLI for managing battery, performance, GPU, fans, display.
"""

import sys
import os
import subprocess
import argparse
import json
from pathlib import Path

HELPER = "/usr/local/bin/rog-cc-helper"
APP_NAME = "ROG Control Center"
APP_VERSION = "1.0.0"

# --- Backend (no-GUI helpers) ---

def helper_get(key: str) -> str:
    """Read a value via helper script (no root needed for get)."""
    try:
        r = subprocess.run(
            [HELPER, "get", key],
            capture_output=True, text=True, timeout=5
        )
        return r.stdout.strip() if r.returncode == 0 else "N/A"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "N/A"


def helper_get_all() -> dict:
    """Read all values at once."""
    try:
        r = subprocess.run(
            [HELPER, "get", "all"],
            capture_output=True, text=True, timeout=5
        )
        if r.returncode != 0:
            return {}
        data = {}
        for line in r.stdout.strip().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
        return data
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {}


def helper_set(key: str, value: str) -> tuple[bool, str]:
    """Write a value via pkexec helper."""
    try:
        r = subprocess.run(
            ["pkexec", HELPER, "set", key, str(value)],
            capture_output=True, text=True, timeout=60
        )
        msg = r.stdout.strip() or r.stderr.strip()
        return r.returncode == 0, msg
    except FileNotFoundError:
        return False, f"{HELPER} not found. Run install.sh first."
    except subprocess.TimeoutExpired:
        return False, "Timeout — authorization dialog dismissed?"


def read_sysfs(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


# --- CLI mode ---

def run_cli(args):
    if args.status:
        data = helper_get_all()
        if not data:
            # Fallback to direct reads
            data = {
                "battery_capacity": read_sysfs("/sys/class/power_supply/BAT0/capacity") or "N/A",
                "battery_status": read_sysfs("/sys/class/power_supply/BAT0/status") or "N/A",
                "battery_limit": read_sysfs("/sys/class/power_supply/BAT0/charge_control_end_threshold") or "N/A",
                "thermal_policy": read_sysfs("/sys/devices/platform/asus-nb-wmi/throttle_thermal_policy") or "N/A",
                "dgpu_disable": read_sysfs("/sys/devices/platform/asus-nb-wmi/dgpu_disable") or "N/A",
            }
        tp_map = {"0": "Balanced", "1": "Turbo", "2": "Silent"}
        tp = tp_map.get(data.get("thermal_policy", ""), data.get("thermal_policy", "N/A"))
        dgpu = "OFF" if data.get("dgpu_disable") == "1" else "ON"
        print(f"Battery:        {data.get('battery_capacity', 'N/A')}%")
        print(f"Status:         {data.get('battery_status', 'N/A')}")
        print(f"Charge limit:   {data.get('battery_limit', 'N/A')}%")
        print(f"Thermal:        {tp}")
        print(f"dGPU (NVIDIA):  {dgpu}")
        print(f"Panel OD:       {'ON' if data.get('panel_od') == '1' else 'OFF'}")
        ppl1 = data.get("ppt_pl1", "N/A")
        ppl2 = data.get("ppt_pl2", "N/A")
        print(f"PPT SPL:        {ppl1}W")
        print(f"PPT SPPT:       {ppl2}W")
        cpu_t = data.get("cpu_temp", "N/A")
        gpu_t = data.get("gpu_temp", "N/A")
        if cpu_t not in ("N/A", "0"):
            try:
                cpu_t = f"{int(cpu_t) / 1000:.1f}°C"
            except ValueError:
                pass
        if gpu_t not in ("N/A", "0"):
            try:
                gpu_t = f"{int(gpu_t) / 1000:.1f}°C"
            except ValueError:
                pass
        print(f"CPU temp:       {cpu_t}")
        print(f"GPU temp:       {gpu_t}")
        print(f"CPU fan:        {data.get('fan_cpu', '0')} RPM")
        print(f"GPU fan:        {data.get('fan_gpu', '0')} RPM")
        return

    if args.set:
        key, value = args.set
        ok, msg = helper_set(key, value)
        print(msg)
        sys.exit(0 if ok else 1)

    # No CLI args → launch GUI
    run_gui()


# --- GUI ---

def run_gui():
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QPushButton, QLabel, QFrame, QSystemTrayIcon, QMenu, QMessageBox,
        QProgressBar, QTabWidget, QGridLayout, QSlider, QSpinBox,
        QGroupBox, QCheckBox, QStyleFactory, QSizePolicy
    )
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QIcon, QAction, QFont, QPainter, QPen, QColor

    # --- Custom fan curve widget ---
    class FanCurveWidget(QWidget):
        """Visual fan curve editor with 8 draggable points."""
        def __init__(self, label: str, parent=None):
            super().__init__(parent)
            self.label = label
            self.setMinimumSize(300, 200)
            self.setMaximumHeight(220)
            self.points = [(50, 2), (54, 22), (58, 45), (62, 61),
                           (66, 81), (70, 96), (77, 117), (98, 255)]
            self.dragging = -1
            self.setMouseTracking(True)

        def set_points(self, points: list[tuple[int, int]]):
            if len(points) == 8:
                self.points = list(points)
                self.update()

        def get_points(self) -> list[tuple[int, int]]:
            return list(self.points)

        def _to_screen(self, temp: int, pwm: int) -> tuple[int, int]:
            margin = 30
            w = self.width() - 2 * margin
            h = self.height() - 2 * margin
            x = margin + int((temp - 30) / 80 * w)
            y = margin + h - int(pwm / 255 * h)
            return x, y

        def _from_screen(self, sx: int, sy: int) -> tuple[int, int]:
            margin = 30
            w = self.width() - 2 * margin
            h = self.height() - 2 * margin
            temp = int((sx - margin) / w * 80 + 30)
            pwm = int((margin + h - sy) / h * 255)
            temp = max(30, min(110, temp))
            pwm = max(0, min(255, pwm))
            return temp, pwm

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            margin = 30
            w = self.width() - 2 * margin
            h = self.height() - 2 * margin

            # Background
            p.fillRect(margin, margin, w, h, QColor(40, 40, 40, 60))

            # Grid
            p.setPen(QPen(QColor(100, 100, 100, 80), 1))
            for temp in range(30, 111, 10):
                x, _ = self._to_screen(temp, 0)
                p.drawLine(x, margin, x, margin + h)
            for pwm_val in range(0, 256, 51):
                _, y = self._to_screen(30, pwm_val)
                p.drawLine(margin, y, margin + w, y)

            # Axis labels
            p.setPen(QColor(160, 160, 160))
            font = QFont()
            font.setPointSize(7)
            p.setFont(font)
            for temp in range(30, 111, 20):
                x, _ = self._to_screen(temp, 0)
                p.drawText(x - 10, margin + h + 15, f"{temp}°")
            for pct in (0, 25, 50, 75, 100):
                _, y = self._to_screen(30, int(pct / 100 * 255))
                p.drawText(2, y + 4, f"{pct}%")

            # Title
            p.setPen(QColor(200, 200, 200))
            font.setPointSize(9)
            font.setBold(True)
            p.setFont(font)
            p.drawText(margin, margin - 8, self.label)

            # Curve line
            p.setPen(QPen(QColor(39, 174, 96), 2))
            for i in range(len(self.points) - 1):
                x1, y1 = self._to_screen(*self.points[i])
                x2, y2 = self._to_screen(*self.points[i + 1])
                p.drawLine(x1, y1, x2, y2)

            # Points
            for i, (temp, pwm_val) in enumerate(self.points):
                x, y = self._to_screen(temp, pwm_val)
                if i == self.dragging:
                    p.setBrush(QColor(231, 76, 60))
                else:
                    p.setBrush(QColor(39, 174, 96))
                p.setPen(QPen(QColor(255, 255, 255), 1))
                p.drawEllipse(x - 5, y - 5, 10, 10)

            p.end()

        def mousePressEvent(self, event):
            if event.button() != Qt.MouseButton.LeftButton:
                return
            mx, my = int(event.position().x()), int(event.position().y())
            for i, (temp, pwm_val) in enumerate(self.points):
                sx, sy = self._to_screen(temp, pwm_val)
                if abs(mx - sx) < 10 and abs(my - sy) < 10:
                    self.dragging = i
                    break

        def mouseMoveEvent(self, event):
            if self.dragging < 0:
                return
            mx, my = int(event.position().x()), int(event.position().y())
            temp, pwm_val = self._from_screen(mx, my)
            # Enforce ordering
            i = self.dragging
            if i > 0:
                temp = max(temp, self.points[i - 1][0] + 1)
            if i < 7:
                temp = min(temp, self.points[i + 1][0] - 1)
            self.points[i] = (temp, pwm_val)
            self.update()

        def mouseReleaseEvent(self, event):
            self.dragging = -1

    # --- Main window ---
    class RogControlCenter(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(APP_NAME)
            self.setMinimumSize(540, 520)
            self.resize(560, 560)
            self.setWindowIcon(QIcon.fromTheme("preferences-system"))

            self._data: dict = {}

            tabs = QTabWidget()
            self.setCentralWidget(tabs)

            # --- Tab 1: Overview ---
            self.tab_overview = self._build_overview_tab()
            tabs.addTab(self.tab_overview, QIcon.fromTheme("dialog-information"), "Overview")

            # --- Tab 2: Battery ---
            self.tab_battery = self._build_battery_tab()
            tabs.addTab(self.tab_battery, QIcon.fromTheme("battery"), "Battery")

            # --- Tab 3: Performance ---
            self.tab_perf = self._build_performance_tab()
            tabs.addTab(self.tab_perf, QIcon.fromTheme("speedometer"), "Performance")

            # --- Tab 4: GPU ---
            self.tab_gpu = self._build_gpu_tab()
            tabs.addTab(self.tab_gpu, QIcon.fromTheme("video-display"), "GPU")

            # --- Tab 5: Fans ---
            self.tab_fans = self._build_fans_tab()
            tabs.addTab(self.tab_fans, QIcon.fromTheme("preferences-system"), "Fans")

            # --- Tab 6: Display & Misc ---
            self.tab_misc = self._build_misc_tab()
            tabs.addTab(self.tab_misc, QIcon.fromTheme("preferences-desktop-display"), "Display")

            # Status bar
            self.statusBar().showMessage("Ready")

            # System tray
            self.tray = None
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(QIcon.fromTheme("preferences-system"), self)
                tray_menu = QMenu()
                for label, key, val in [
                    ("Battery 80%", "battery-limit", "80"),
                    ("Battery 100%", "battery-limit", "100"),
                ]:
                    a = QAction(label, self)
                    a.triggered.connect(lambda _, k=key, v=val: self._apply(k, v))
                    tray_menu.addAction(a)
                tray_menu.addSeparator()
                for label, key, val in [
                    ("Silent", "thermal-policy", "2"),
                    ("Balanced", "thermal-policy", "0"),
                    ("Turbo", "thermal-policy", "1"),
                ]:
                    a = QAction(label, self)
                    a.triggered.connect(lambda _, k=key, v=val: self._apply(k, v))
                    tray_menu.addAction(a)
                tray_menu.addSeparator()
                a_show = QAction("Show", self)
                a_show.triggered.connect(self._show_raise)
                tray_menu.addAction(a_show)
                a_quit = QAction("Quit", self)
                a_quit.triggered.connect(QApplication.quit)
                tray_menu.addAction(a_quit)
                self.tray.setContextMenu(tray_menu)
                self.tray.activated.connect(self._tray_click)
                self.tray.show()

            # Timer
            self.timer = QTimer()
            self.timer.timeout.connect(self._refresh)
            self.timer.start(3000)
            self._refresh()

        # ---- Tab builders ----

        def _build_overview_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(16, 16, 16, 16)
            layout.setSpacing(12)

            title = QLabel(f"ASUS ROG Strix — Control Center")
            f = QFont(); f.setPointSize(15); f.setBold(True)
            title.setFont(f)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(title)

            grid = QGridLayout()
            grid.setSpacing(8)

            self.ov_labels = {}
            items = [
                ("Battery", "ov_bat"),
                ("Charge Limit", "ov_limit"),
                ("Thermal Profile", "ov_thermal"),
                ("dGPU (NVIDIA)", "ov_dgpu"),
                ("CPU Temp", "ov_cpu_temp"),
                ("GPU Temp", "ov_gpu_temp"),
                ("CPU Fan", "ov_fan_cpu"),
                ("GPU Fan", "ov_fan_gpu"),
                ("Power Draw", "ov_power"),
            ]
            for row, (label, key) in enumerate(items):
                lbl = QLabel(f"  {label}:")
                lbl_f = QFont(); lbl_f.setPointSize(11)
                lbl.setFont(lbl_f)
                val = QLabel("---")
                val_f = QFont(); val_f.setPointSize(11); val_f.setBold(True)
                val.setFont(val_f)
                val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(lbl, row, 0)
                grid.addWidget(val, row, 1)
                self.ov_labels[key] = val

            frame = QGroupBox()
            frame.setLayout(grid)
            layout.addWidget(frame)
            layout.addStretch()
            return w

        def _build_battery_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(20, 20, 20, 20)
            layout.setSpacing(16)

            self.bat_info = QLabel("Battery: ---")
            f = QFont(); f.setPointSize(13)
            self.bat_info.setFont(f)
            self.bat_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.bat_info)

            self.bat_bar = QProgressBar()
            self.bat_bar.setRange(0, 100)
            self.bat_bar.setFixedHeight(24)
            layout.addWidget(self.bat_bar)

            self.bat_limit_label = QLabel("Charge limit: ---")
            f2 = QFont(); f2.setPointSize(12); f2.setBold(True)
            self.bat_limit_label.setFont(f2)
            self.bat_limit_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.bat_limit_label)

            layout.addSpacing(8)

            btn_layout = QHBoxLayout()
            btn_layout.setSpacing(16)
            self.btn_bat80 = QPushButton("80%\nLongevity")
            self.btn_bat80.setFixedHeight(72)
            self.btn_bat80.setCheckable(True)
            bf = QFont(); bf.setPointSize(13); bf.setBold(True)
            self.btn_bat80.setFont(bf)
            self.btn_bat80.clicked.connect(lambda: self._apply("battery-limit", "80"))
            btn_layout.addWidget(self.btn_bat80)

            self.btn_bat100 = QPushButton("100%\nFull Charge")
            self.btn_bat100.setFixedHeight(72)
            self.btn_bat100.setCheckable(True)
            self.btn_bat100.setFont(bf)
            self.btn_bat100.clicked.connect(lambda: self._apply("battery-limit", "100"))
            btn_layout.addWidget(self.btn_bat100)

            layout.addLayout(btn_layout)
            layout.addStretch()
            return w

        def _build_performance_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(20, 16, 20, 16)
            layout.setSpacing(12)

            # Thermal policy
            tg = QGroupBox("Thermal Profile")
            tl = QHBoxLayout(tg)
            tl.setSpacing(12)
            self.thermal_btns = {}
            for label, val, desc in [
                ("Silent", "2", "Quiet, reduced performance"),
                ("Balanced", "0", "Default profile"),
                ("Turbo", "1", "Max performance, louder fans"),
            ]:
                btn = QPushButton(f"{label}\n{desc}")
                btn.setFixedHeight(64)
                btn.setCheckable(True)
                f = QFont(); f.setPointSize(10); f.setBold(True)
                btn.setFont(f)
                btn.clicked.connect(lambda _, v=val: self._apply("thermal-policy", v))
                tl.addWidget(btn)
                self.thermal_btns[val] = btn
            layout.addWidget(tg)

            # PPT limits
            pg = QGroupBox("CPU Power Limits")
            pl = QGridLayout(pg)

            pl.addWidget(QLabel("SPL (Sustained):"), 0, 0)
            self.spin_pl1 = QSpinBox()
            self.spin_pl1.setRange(5, 125)
            self.spin_pl1.setSuffix(" W")
            pl.addWidget(self.spin_pl1, 0, 1)

            pl.addWidget(QLabel("SPPT (Boost):"), 1, 0)
            self.spin_pl2 = QSpinBox()
            self.spin_pl2.setRange(5, 125)
            self.spin_pl2.setSuffix(" W")
            pl.addWidget(self.spin_pl2, 1, 1)

            btn_ppt = QPushButton("Apply Power Limits")
            btn_ppt.clicked.connect(self._apply_ppt)
            pl.addWidget(btn_ppt, 2, 0, 1, 2)
            layout.addWidget(pg)

            layout.addStretch()
            return w

        def _build_gpu_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(20, 20, 20, 20)
            layout.setSpacing(16)

            self.gpu_status_label = QLabel("NVIDIA dGPU: ---")
            f = QFont(); f.setPointSize(14); f.setBold(True)
            self.gpu_status_label.setFont(f)
            self.gpu_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.gpu_status_label)

            info = QLabel(
                "Disabling the discrete NVIDIA GPU saves significant power\n"
                "when running on battery (10-20W savings).\n\n"
                "Note: Requires logout/restart to take full effect."
            )
            info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            info.setWordWrap(True)
            layout.addWidget(info)

            btn_layout = QHBoxLayout()
            btn_layout.setSpacing(16)

            self.btn_dgpu_on = QPushButton("dGPU ON\n(Performance)")
            self.btn_dgpu_on.setFixedHeight(72)
            self.btn_dgpu_on.setCheckable(True)
            bf = QFont(); bf.setPointSize(12); bf.setBold(True)
            self.btn_dgpu_on.setFont(bf)
            self.btn_dgpu_on.clicked.connect(lambda: self._apply("dgpu-disable", "0"))
            btn_layout.addWidget(self.btn_dgpu_on)

            self.btn_dgpu_off = QPushButton("dGPU OFF\n(Power Save)")
            self.btn_dgpu_off.setFixedHeight(72)
            self.btn_dgpu_off.setCheckable(True)
            self.btn_dgpu_off.setFont(bf)
            self.btn_dgpu_off.clicked.connect(lambda: self._apply("dgpu-disable", "1"))
            btn_layout.addWidget(self.btn_dgpu_off)

            layout.addLayout(btn_layout)
            layout.addStretch()
            return w

        def _build_fans_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(12, 12, 12, 12)
            layout.setSpacing(8)

            # Current RPM
            rpm_layout = QHBoxLayout()
            self.fan_cpu_label = QLabel("CPU: 0 RPM")
            self.fan_gpu_label = QLabel("GPU: 0 RPM")
            f = QFont(); f.setPointSize(11); f.setBold(True)
            self.fan_cpu_label.setFont(f)
            self.fan_gpu_label.setFont(f)
            self.fan_cpu_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.fan_gpu_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rpm_layout.addWidget(self.fan_cpu_label)
            rpm_layout.addWidget(self.fan_gpu_label)
            layout.addLayout(rpm_layout)

            # Fan curves
            self.curve_cpu = FanCurveWidget("CPU Fan Curve")
            self.curve_gpu = FanCurveWidget("GPU Fan Curve")
            layout.addWidget(self.curve_cpu)
            layout.addWidget(self.curve_gpu)

            btn_apply = QPushButton("Apply Fan Curves")
            btn_apply.clicked.connect(self._apply_fan_curves)
            layout.addWidget(btn_apply)

            return w

        def _build_misc_tab(self) -> QWidget:
            w = QWidget()
            layout = QVBoxLayout(w)
            layout.setContentsMargins(20, 20, 20, 20)
            layout.setSpacing(16)

            # Panel overdrive
            dg = QGroupBox("Display")
            dl = QVBoxLayout(dg)
            self.chk_panel_od = QCheckBox("Panel Overdrive (faster pixel response)")
            self.chk_panel_od.toggled.connect(
                lambda on: self._apply("panel-od", "1" if on else "0")
            )
            dl.addWidget(self.chk_panel_od)
            layout.addWidget(dg)

            # Boot sound
            bg = QGroupBox("Miscellaneous")
            bl = QVBoxLayout(bg)
            self.chk_boot_sound = QCheckBox("ASUS Boot Sound")
            self.chk_boot_sound.toggled.connect(
                lambda on: self._apply("boot-sound", "1" if on else "0")
            )
            bl.addWidget(self.chk_boot_sound)
            layout.addWidget(bg)

            layout.addStretch()
            return w

        # ---- Actions ----

        def _apply(self, key: str, value: str):
            self.statusBar().showMessage(f"Setting {key} = {value}...")
            self.setEnabled(False)
            QApplication.processEvents()

            ok, msg = helper_set(key, value)
            if ok:
                self.statusBar().showMessage(msg, 5000)
                if self.tray:
                    self.tray.showMessage(APP_NAME, msg,
                                          QSystemTrayIcon.MessageIcon.Information, 3000)
            else:
                if "dismissed" in msg.lower() or "126" in msg:
                    self.statusBar().showMessage("Authorization cancelled", 5000)
                else:
                    self.statusBar().showMessage(f"Error: {msg}", 8000)

            self.setEnabled(True)
            self._refresh()

        def _apply_ppt(self):
            pl1 = str(self.spin_pl1.value())
            pl2 = str(self.spin_pl2.value())
            self._apply("ppt-pl1", pl1)
            self._apply("ppt-pl2", pl2)

        def _apply_fan_curves(self):
            cpu_pts = self.curve_cpu.get_points()
            gpu_pts = self.curve_gpu.get_points()
            cpu_str = ",".join(f"{t}:{p}" for t, p in cpu_pts)
            gpu_str = ",".join(f"{t}:{p}" for t, p in gpu_pts)
            self._apply("fan-curve-cpu", cpu_str)
            self._apply("fan-curve-gpu", gpu_str)

        # ---- Refresh ----

        def _refresh(self):
            data = helper_get_all()
            if not data:
                return
            self._data = data

            # Overview
            cap = data.get("battery_capacity", "N/A")
            status = data.get("battery_status", "N/A")
            limit = data.get("battery_limit", "N/A")
            tp_map = {"0": "Balanced", "1": "Turbo", "2": "Silent"}
            tp = tp_map.get(data.get("thermal_policy", ""), "N/A")
            dgpu = "ON" if data.get("dgpu_disable") == "0" else "OFF"

            def fmt_temp(raw):
                try:
                    return f"{int(raw) / 1000:.0f}°C"
                except (ValueError, TypeError):
                    return "N/A"

            cpu_t = fmt_temp(data.get("cpu_temp"))
            gpu_t = fmt_temp(data.get("gpu_temp"))
            fan_cpu = data.get("fan_cpu", "0")
            fan_gpu = data.get("fan_gpu", "0")

            power_raw = data.get("power_now", "N/A")
            try:
                power_w = f"{int(power_raw) / 1000000:.1f}W"
            except (ValueError, TypeError):
                power_w = "N/A"

            self.ov_labels["ov_bat"].setText(f"{cap}% ({status})")
            self.ov_labels["ov_limit"].setText(f"{limit}%")
            self.ov_labels["ov_thermal"].setText(tp)
            self.ov_labels["ov_dgpu"].setText(dgpu)
            self.ov_labels["ov_cpu_temp"].setText(cpu_t)
            self.ov_labels["ov_gpu_temp"].setText(gpu_t)
            self.ov_labels["ov_fan_cpu"].setText(f"{fan_cpu} RPM")
            self.ov_labels["ov_fan_gpu"].setText(f"{fan_gpu} RPM")
            self.ov_labels["ov_power"].setText(power_w)

            # Battery tab
            try:
                cap_int = int(cap)
                self.bat_bar.setValue(cap_int)
                self.bat_info.setText(f"Battery: {cap}% — {status}")
            except ValueError:
                pass
            self.bat_limit_label.setText(f"Charge limit: {limit}%")
            try:
                lim_int = int(limit)
                self.btn_bat80.setChecked(lim_int <= 80)
                self.btn_bat100.setChecked(lim_int > 80)
            except ValueError:
                pass

            # Performance tab
            tp_val = data.get("thermal_policy", "")
            for k, btn in self.thermal_btns.items():
                btn.setChecked(k == tp_val)
            try:
                self.spin_pl1.setValue(int(data.get("ppt_pl1", "5")))
            except ValueError:
                pass
            try:
                self.spin_pl2.setValue(int(data.get("ppt_pl2", "5")))
            except ValueError:
                pass

            # GPU tab
            dgpu_val = data.get("dgpu_disable", "0")
            self.gpu_status_label.setText(f"NVIDIA dGPU: {dgpu}")
            self.btn_dgpu_on.setChecked(dgpu_val == "0")
            self.btn_dgpu_off.setChecked(dgpu_val == "1")

            # Fans
            self.fan_cpu_label.setText(f"CPU: {fan_cpu} RPM")
            self.fan_gpu_label.setText(f"GPU: {fan_gpu} RPM")

            # Display/misc (block signals to prevent triggering toggled during refresh)
            self.chk_panel_od.blockSignals(True)
            self.chk_panel_od.setChecked(data.get("panel_od") == "1")
            self.chk_panel_od.blockSignals(False)
            self.chk_boot_sound.blockSignals(True)
            self.chk_boot_sound.setChecked(data.get("boot_sound") == "1")
            self.chk_boot_sound.blockSignals(False)

            # Tray tooltip
            if self.tray:
                self.tray.setToolTip(
                    f"Bat: {cap}% ({status}) | Limit: {limit}% | {tp} | dGPU: {dgpu}"
                )

        def _show_raise(self):
            self.show()
            self.raise_()
            self.activateWindow()

        def _tray_click(self, reason):
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                if self.isVisible():
                    self.hide()
                else:
                    self._show_raise()

        def closeEvent(self, event):
            if self.tray and self.tray.isVisible():
                self.hide()
                event.ignore()
            else:
                event.accept()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName("rog-control-center")
    app.setWindowIcon(QIcon.fromTheme("preferences-system"))

    for style in ("Breeze", "Fusion"):
        if style in QStyleFactory.keys():
            app.setStyle(style)
            break

    # Stylesheet for toggle buttons
    app.setStyleSheet("""
        QPushButton[checkable="true"]:checked,
        QPushButton:checked {
            border: 3px solid #27ae60;
            background-color: rgba(39, 174, 96, 40);
        }
        QPushButton:hover {
            background-color: rgba(39, 174, 96, 20);
        }
        QProgressBar {
            border: 1px solid palette(mid);
            border-radius: 4px;
            text-align: center;
        }
        QProgressBar::chunk {
            background-color: #27ae60;
            border-radius: 3px;
        }
    """)

    win = RogControlCenter()
    win.show()

    # Load fan curves from sysfs on startup
    cpu_curve_raw = helper_get("fan-curve-cpu")
    gpu_curve_raw = helper_get("fan-curve-gpu")
    try:
        pts = [tuple(int(x) for x in p.split(":")) for p in cpu_curve_raw.split(",")]
        win.curve_cpu.set_points(pts)
    except (ValueError, IndexError):
        pass
    try:
        pts = [tuple(int(x) for x in p.split(":")) for p in gpu_curve_raw.split(",")]
        win.curve_gpu.set_points(pts)
    except (ValueError, IndexError):
        pass

    sys.exit(app.exec())


def main():
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    parser.add_argument("--status", action="store_true", help="Print system status and exit")
    parser.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"),
                        help="Set a value (e.g. --set battery-limit 80)")
    args = parser.parse_args()
    run_cli(args)


if __name__ == "__main__":
    main()
