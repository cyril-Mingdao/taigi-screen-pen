# -*- coding: utf-8 -*-
"""
螢幕錄影 v5 —— 有錄影框、熱鍵、截圖、攝影機泡泡、倒數、浮動控制列、
錄影中畫筆、錄完預覽修剪的 Windows 單檔螢幕錄影程式。

著作權所有 (c) 2026 詹宗龍（臺中明道中學）
本程式是自由軟體，依 GNU 通用公共授權條款 第 3 版（GPL-3.0-only）授權，可自由使用、修改、散布；
不附任何擔保。授權全文見同資料夾的 LICENSE。
SPDX-License-Identifier: GPL-3.0-only
"""
import os
import sys
import json
import time
import math
import queue
import ctypes
import threading
import datetime
import subprocess
import collections
import warnings
from ctypes import wintypes
from fractions import Fraction

import numpy as np
import av
import av.logging

from PySide6.QtCore import (Qt, QTimer, QRect, QRectF, QPoint, QPointF, QSize, QObject, Signal,
                            QThread, QUrl, QMimeData, QStandardPaths, QAbstractNativeEventFilter)
from PySide6.QtGui import (QColor, QPainter, QPen, QBrush, QFont, QFontDatabase, QIcon, QPixmap,
                           QImage, QPainterPath, QGuiApplication, QCursor, QAction, QKeySequence,
                           QShortcut)
from PySide6.QtWidgets import (QApplication, QWidget, QDialog, QLabel, QPushButton, QToolButton,
                               QComboBox, QCheckBox, QSlider, QSpinBox, QLineEdit, QListWidget,
                               QListWidgetItem, QHBoxLayout, QVBoxLayout, QGridLayout, QFormLayout,
                               QFrame, QFileDialog, QMessageBox, QMenu, QSystemTrayIcon, QProgressBar,
                               QSizePolicy, QButtonGroup)

warnings.filterwarnings("ignore")
try:
    import soundcard as sc
except Exception:  # 沒有音訊裝置時仍可錄純畫面
    sc = None

APP_NAME = "螢幕錄影"
APP_VER = "v5"
COPYRIGHT = "© 2026 詹宗龍（臺中明道中學）"

BLACK, YELLOW, WHITE = "#111111", "#FFD400", "#FFFFFF"
GRAY, LIGHT, RED, GREEN = "#2A2A2A", "#F5F5F5", "#E53935", "#2EBD59"
SR = 48000          # 音訊取樣率
ABLOCK = 1024       # AAC 一個 frame 的取樣數

# ====================================================================== Win32
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
dwmapi = ctypes.WinDLL("dwmapi")
kernel32 = ctypes.WinDLL("kernel32")

HANDLE = ctypes.c_void_p


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", HANDLE),
                ("ptScreenPos", wintypes.POINT)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", HANDLE), ("hbmColor", HANDLE)]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


user32.GetDC.restype = HANDLE
user32.GetDC.argtypes = [HANDLE]
user32.ReleaseDC.argtypes = [HANDLE, HANDLE]
user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
user32.GetIconInfo.argtypes = [HANDLE, ctypes.POINTER(ICONINFO)]
user32.DrawIconEx.argtypes = [HANDLE, ctypes.c_int, ctypes.c_int, HANDLE, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT, HANDLE, wintypes.UINT]
user32.GetWindowRect.argtypes = [HANDLE, ctypes.POINTER(wintypes.RECT)]
user32.SetWindowDisplayAffinity.argtypes = [HANDLE, wintypes.DWORD]
user32.RegisterHotKey.argtypes = [HANDLE, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [HANDLE, ctypes.c_int]
user32.GetMonitorInfoW.argtypes = [HANDLE, ctypes.POINTER(MONITORINFOEXW)]
user32.IsWindowVisible.argtypes = [HANDLE]
user32.IsIconic.argtypes = [HANDLE]
user32.GetWindowTextLengthW.argtypes = [HANDLE]
user32.GetWindowTextW.argtypes = [HANDLE, ctypes.c_wchar_p, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [HANDLE, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowLongW.argtypes = [HANDLE, ctypes.c_int]
gdi32.CreateCompatibleDC.restype = HANDLE
gdi32.CreateCompatibleDC.argtypes = [HANDLE]
gdi32.CreateDIBSection.restype = HANDLE
gdi32.CreateDIBSection.argtypes = [HANDLE, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), HANDLE, wintypes.DWORD]
gdi32.SelectObject.restype = HANDLE
gdi32.SelectObject.argtypes = [HANDLE, HANDLE]
gdi32.DeleteObject.argtypes = [HANDLE]
gdi32.DeleteDC.argtypes = [HANDLE]
gdi32.BitBlt.argtypes = [HANDLE, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, HANDLE,
                         ctypes.c_int, ctypes.c_int, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.argtypes = [HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

SRCCOPY, CAPTUREBLT = 0x00CC0020, 0x40000000
WDA_EXCLUDEFROMCAPTURE = 0x11
WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
FKEYS = ["F%d" % i for i in range(1, 13)]


def vk_of(name):
    return 0x70 + FKEYS.index(name) if name in FKEYS else 0


def exclude_from_capture(widget):
    """讓這個視窗不會被錄進影片（Windows 10 2004 以上）。"""
    try:
        hwnd = HANDLE(int(widget.winId()))
        user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        on = ctypes.c_int(1)   # 深色標題列，配合黑黃白主視覺
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)
    except Exception:
        pass


def hwnd_rect(widget):
    r = wintypes.RECT()
    user32.GetWindowRect(HANDLE(int(widget.winId())), ctypes.byref(r))
    return (r.left, r.top, r.right - r.left, r.bottom - r.top)


def native_monitors():
    res = {}
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HANDLE, HANDLE, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, hdc, lprc, lp):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            res[mi.szDevice] = (r.left, r.top, r.right - r.left, r.bottom - r.top)
        return True
    user32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    return res


def screen_native_rect(screen):
    r = native_monitors().get(screen.name())
    if r:
        return r
    g, d = screen.geometry(), screen.devicePixelRatio()
    return (round(g.x() * d), round(g.y() * d), round(g.width() * d), round(g.height() * d))


def virtual_rect():
    sm = user32.GetSystemMetrics
    return (sm(76), sm(77), sm(78), sm(79))


def screen_of_phys(x, y):
    for s in QGuiApplication.screens():
        nx, ny, nw, nh = screen_native_rect(s)
        if nx <= x < nx + nw and ny <= y < ny + nh:
            return s
    return QGuiApplication.primaryScreen()


def phys_to_logical_rect(screen, r):
    nx, ny, _, _ = screen_native_rect(screen)
    g, d = screen.geometry(), screen.devicePixelRatio()
    return QRect(round(g.x() + (r[0] - nx) / d), round(g.y() + (r[1] - ny) / d),
                 round(r[2] / d), round(r[3] / d))


def logical_to_phys(screen, x, y):
    nx, ny, _, _ = screen_native_rect(screen)
    g, d = screen.geometry(), screen.devicePixelRatio()
    return nx + round((x - g.x()) * d), ny + round((y - g.y()) * d)


def list_windows():
    """由上到下列出可見的頂層視窗（標題, 實體座標矩形）。"""
    out, me = [], os.getpid()
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HANDLE, wintypes.LPARAM)

    def cb(hwnd, lp):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == me:
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        r = wintypes.RECT()
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w >= 60 and h >= 40:
            out.append((buf.value, (r.left, r.top, w, h)))
        return True
    user32.EnumWindows(PROC(cb), 0)
    return out


def _disk(r, ring=False):
    yy, xx = np.mgrid[-r:r, -r:r] + 0.5
    d = np.sqrt(xx * xx + yy * yy)
    if ring:
        a = np.clip(1.0 - np.abs(d - (r - 4)) / 2.5, 0, 1)
    else:
        a = np.clip(r - d, 0, 1) * (1 - d / r) ** 0.5 * 0.55
    return a.astype(np.float32)[..., None]


class GdiGrabber:
    """用 GDI BitBlt 擷取螢幕區塊，並自己畫上滑鼠游標、光暈與點擊特效。"""

    def __init__(self, rect, cursor=True, clicks=True, halo=False):
        self.x, self.y, self.w, self.h = rect
        self.cursor, self.clicks, self.halo = cursor, clicks, halo
        self.sdc = user32.GetDC(None)
        self.mdc = gdi32.CreateCompatibleDC(self.sdc)
        bmi = BITMAPINFO()
        hd = bmi.bmiHeader
        hd.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hd.biWidth, hd.biHeight, hd.biPlanes, hd.biBitCount = self.w, -self.h, 1, 32
        bits = ctypes.c_void_p()
        self.bmp = gdi32.CreateDIBSection(self.mdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not self.bmp:
            raise RuntimeError("無法建立擷取緩衝區（範圍太大？）")
        self.old = gdi32.SelectObject(self.mdc, self.bmp)
        buf = (ctypes.c_ubyte * (self.w * self.h * 4)).from_address(bits.value)
        self.arr = np.frombuffer(buf, dtype=np.uint8).reshape(self.h, self.w, 4)
        self.hot = {}
        self.halo_mask = _disk(34)
        self.ring_mask = _disk(26, ring=True)

    def _hotspot(self, hcur):
        if hcur not in self.hot:
            ii = ICONINFO()
            if user32.GetIconInfo(hcur, ctypes.byref(ii)):
                self.hot[hcur] = (ii.xHotspot, ii.yHotspot)
                if ii.hbmMask:
                    gdi32.DeleteObject(ii.hbmMask)
                if ii.hbmColor:
                    gdi32.DeleteObject(ii.hbmColor)
            else:
                self.hot[hcur] = (0, 0)
        return self.hot[hcur]

    def _blend(self, cx, cy, mask, bgr):
        r = mask.shape[0] // 2
        x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
        sx0, sy0 = max(0, -x0), max(0, -y0)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(self.w, x1), min(self.h, y1)
        if x1 <= x0 or y1 <= y0:
            return
        m = mask[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
        reg = self.arr[y0:y1, x0:x1, :3].astype(np.float32)
        reg += (np.array(bgr, np.float32) - reg) * m
        self.arr[y0:y1, x0:x1, :3] = reg.astype(np.uint8)

    def grab(self, copy=True):
        gdi32.BitBlt(self.mdc, 0, 0, self.w, self.h, self.sdc, self.x, self.y, SRCCOPY | CAPTUREBLT)
        gdi32.GdiFlush()
        if self.cursor or self.clicks or self.halo:
            ci = CURSORINFO()
            ci.cbSize = ctypes.sizeof(CURSORINFO)
            if user32.GetCursorInfo(ctypes.byref(ci)):
                cx, cy = ci.ptScreenPos.x - self.x, ci.ptScreenPos.y - self.y
                if self.halo:
                    self._blend(cx, cy, self.halo_mask, (0, 212, 255))
                if self.clicks:
                    if user32.GetAsyncKeyState(0x01) & 0x8000:
                        self._blend(cx, cy, self.ring_mask, (0, 212, 255))
                    elif user32.GetAsyncKeyState(0x02) & 0x8000:
                        self._blend(cx, cy, self.ring_mask, (57, 57, 229))
                if self.cursor and (ci.flags & 1) and ci.hCursor:
                    hx, hy = self._hotspot(ci.hCursor)
                    user32.DrawIconEx(self.mdc, cx - hx, cy - hy, ci.hCursor, 0, 0, 0, None, 3)
                    gdi32.GdiFlush()
        return self.arr.copy() if copy else self.arr

    def close(self):
        if self.mdc:
            gdi32.SelectObject(self.mdc, self.old)
            gdi32.DeleteObject(self.bmp)
            gdi32.DeleteDC(self.mdc)
            user32.ReleaseDC(None, self.sdc)
            self.mdc = None


def grab_qimage(rect):
    g = GdiGrabber(rect, cursor=False, clicks=False)
    try:
        a = g.grab()
    finally:
        g.close()
    return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB32).copy()


# ====================================================================== 設定
def app_dir():
    p = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "螢幕錄影")
    os.makedirs(p, exist_ok=True)
    return p


def desktop_dir():
    d = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    return d or os.path.join(os.path.expanduser("~"), "Desktop")


DEFAULTS = dict(out_dir="", fps=30, quality="中", encoder="libx264", cursor=True, clicks=True,
                halo=False, countdown=True, hide_main=True, mic_on=True, mic="", sys_on=True,
                cam="", mic_gain=100, sys_gain=100, hk_rec="F2", hk_pause="F3", hk_shot="F11",
                mode="screen:0", region=None, bubble_size=200, bubble_shape="circle",
                mirror=True, fade=False)


class Config(dict):
    path = None

    @classmethod
    def load(cls):
        c = cls(DEFAULTS)
        c.path = os.path.join(app_dir(), "settings.json")
        try:
            with open(c.path, encoding="utf-8") as f:
                c.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
        except Exception:
            pass
        if not c["out_dir"]:
            c["out_dir"] = desktop_dir()
        return c

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, ensure_ascii=False, indent=1)
        except Exception:
            pass


# ====================================================================== 裝置
def com_init():
    """讓目前執行緒加入 COM 多執行緒公寓（WASAPI 錄音需要）。"""
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
    except Exception:
        pass


def list_cameras():
    # v2：FFmpeg 的 dshow 列裝置時會在呼叫的執行緒 CoUninitialize，
    # 若在主執行緒執行會把 soundcard 用的 COM 拆掉，之後麥克風與系統聲音全部失效（錄成靜音）。
    # 所以一律放到獨立執行緒跑，讓它自己初始化、自己收尾。
    res = []
    t = threading.Thread(target=lambda: res.extend(_list_cameras()), daemon=True)
    t.start()
    t.join(15)
    return res


def _list_cameras():
    names = []
    try:
        av.logging.set_level(av.logging.INFO)
        with av.logging.Capture(True) as logs:
            try:
                av.open("dummy", format="dshow", options={"list_devices": "true"})
            except Exception:
                pass
        av.logging.set_level(av.logging.ERROR)
        text = "".join(str(l[2]) for l in logs)
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('"') and "(video)" in line:
                names.append(line.split('"')[1])
    except Exception:
        pass
    return names


def list_mics():
    if sc is None:
        return []
    try:
        return [m.name for m in sc.all_microphones()]
    except Exception:
        return []


def find_mic(name):
    if sc is None:
        return None
    try:
        for m in sc.all_microphones():
            if m.name == name:
                return m
        return sc.default_microphone()
    except Exception:
        return None


# ====================================================================== 編碼
ENCODERS = [("libx264", "CPU 編碼（x264，相容性最好）"), ("h264_qsv", "Intel 內顯（QSV）"),
            ("h264_nvenc", "NVIDIA 顯示卡（NVENC）"), ("h264_amf", "AMD 顯示卡（AMF）")]


def video_setup(name, quality, w, h, fps):
    if name == "libx264":
        crf = {"高": "20", "中": "24", "低": "29"}.get(quality, "24")
        return "yuv420p", {"preset": "veryfast", "crf": crf}, None
    br = int(w * h * fps * {"高": 0.16, "中": 0.09, "低": 0.05}.get(quality, 0.09))
    if name == "h264_qsv":
        return "nv12", {"preset": "veryfast"}, br
    if name == "h264_nvenc":
        return "yuv420p", {"preset": "p4"}, br
    return "nv12", {"quality": "speed"}, br


def encoder_ok(name, w, h, fps):
    try:
        pix, opts, br = video_setup(name, "中", w, h, fps)
        cc = av.CodecContext.create(name, "w")
        cc.width, cc.height, cc.pix_fmt = w, h, pix
        cc.time_base = Fraction(1, fps)
        cc.framerate = Fraction(fps, 1)
        if br:
            cc.bit_rate = br
        cc.options = opts
        cc.open()
        del cc
        return True
    except Exception:
        return False


AUDIO_NAME = {"mic": "麥克風", "sys": "電腦聲音"}


class AudioSource:
    def __init__(self, device, gain=1.0, keepalive=None, label=""):
        self.dev, self.gain, self.keepalive, self.label = device, gain, keepalive, label
        self.buf = collections.deque()
        self.n = 0
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.stop_ev = threading.Event()
        self.err = None
        self.level = 0.0
        self.peak = 0.0         # 上次讀取後的最大音量
        self.muted = False      # 錄影中關掉：裝置照常收音，但不寫進影片
        self._g = gain          # 目前實際套用的音量（切換時淡入淡出，避免爆音）

    def pop_peak(self):
        p, self.peak = self.peak, 0.0
        return p

    def mix(self, k):
        g = 0.0 if self.muted else self.gain
        d = self.take(k)
        if g != self._g:
            d = d * np.linspace(self._g, g, k, dtype=np.float32)[:, None]
            self._g = g
        else:
            d = d * g
        return d

    def prefill(self, k):
        """錄到一半才打開的裝置：補上前面的空白，聲音和畫面才對得準。"""
        with self.lock:
            self.buf.clear()
            self.n = max(0, k)
            if k > 0:
                self.buf.append(np.zeros((k, 2), np.float32))

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        if self.keepalive is not None:
            threading.Thread(target=self._silence, daemon=True).start()

    def _silence(self):
        # 系統聲音沒有播放時 WASAPI loopback 不送資料，播一段靜音讓它持續運作
        com_init()
        try:
            with self.keepalive.player(samplerate=SR, channels=2) as p:
                z = np.zeros((SR // 20, 2), np.float32)
                while not self.stop_ev.is_set():
                    p.play(z)
        except Exception:
            pass

    def _run(self):
        com_init()
        try:
            with self.dev.recorder(samplerate=SR, blocksize=SR // 100) as r:
                self.ready.set()
                while not self.stop_ev.is_set():
                    d = r.record(numframes=SR // 100)
                    if d.ndim == 1:
                        d = d[:, None]
                    if d.shape[1] == 1:
                        d = np.repeat(d, 2, axis=1)
                    elif d.shape[1] > 2:
                        d = d[:, :2]
                    d = d.astype(np.float32)
                    self.level = float(np.abs(d).max()) if len(d) else 0.0
                    self.peak = max(self.peak, self.level)
                    with self.lock:
                        self.buf.append(d)
                        self.n += len(d)
        except Exception as e:
            self.err = e
            self.ready.set()

    def clear(self):
        with self.lock:
            self.buf.clear()
            self.n = 0

    def take(self, k):
        out = np.zeros((k, 2), np.float32)
        i = 0
        with self.lock:
            while i < k and self.buf:
                c = self.buf[0]
                m = min(k - i, len(c))
                out[i:i + m] = c[:m]
                i += m
                if m == len(c):
                    self.buf.popleft()
                else:
                    self.buf[0] = c[m:]
                self.n -= m
        return out

    def trim(self, maxn):
        with self.lock:
            while self.n > maxn and self.buf:
                self.n -= len(self.buf.popleft())

    def stop(self):
        self.stop_ev.set()


class Recorder(QObject):
    finished = Signal(str, str)   # (檔案路徑, 錯誤訊息)；取消時路徑為空字串

    def __init__(self, cfg, rect, path):
        super().__init__()
        self.cfg, self.rect, self.path = cfg, rect, path
        self.part = path + ".part"
        self.fps = int(cfg["fps"])
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()
        self.q = queue.Queue(maxsize=max(8, self.fps))
        self.t0 = None
        self.paused = False
        self._pause_t = 0.0
        self._paused_total = 0.0
        self._frozen = None
        self.cancelled = False
        self.error = ""
        self.sources = []
        self.audio_warn = []
        self.pending = []       # 錄影中才打開、還沒接上的音源
        self.gaps = []          # 錄影中關掉聲音的時段 [名稱, 起, 迄]
        self.fx = {"clicks": bool(cfg["clicks"]), "halo": bool(cfg["halo"])}   # 錄影中可切換，只管這一次
        self.cam0 = False       # 開始錄影時攝影機泡泡有沒有開
        self.dropped = 0
        self.threads = []
        self.vs = self.as_ = None

    # ---- 時間
    def elapsed(self):
        if self._frozen is not None:
            return self._frozen
        if self.t0 is None:
            return 0.0
        now = self._pause_t if self.paused else time.perf_counter()
        return max(0.0, now - self.t0 - self._paused_total)

    def pause(self):
        if not self.paused and self._frozen is None:
            self._pause_t = time.perf_counter()
            self.paused = True

    def resume(self):
        if self.paused:
            self._paused_total += time.perf_counter() - self._pause_t
            self.paused = False

    def size(self):
        try:
            return os.path.getsize(self.part)
        except OSError:
            return 0

    def mic_level(self):
        s = self.source("mic")
        return s.level if s and not s.muted else 0.0

    # ---- 錄影中的聲音開關
    def source(self, label):
        return next((s for s in self.sources + self.pending if s.label == label and s.err is None), None)

    def is_live(self, label):
        s = self.source(label)
        return bool(s and not s.muted)

    def _open_source(self, label):
        cfg = self.cfg
        if sc is None:
            raise RuntimeError("找不到音訊模組")
        if label == "mic":
            m = find_mic(cfg["mic"])
            if m is None:
                raise RuntimeError("找不到麥克風")
            return AudioSource(m, cfg["mic_gain"] / 100, label="mic")
        spk = sc.default_speaker()
        lb = sc.get_microphone(id=str(spk.name), include_loopback=True)
        return AudioSource(lb, cfg["sys_gain"] / 100, keepalive=spk, label="sys")

    def set_live(self, label, on):
        """只影響這一次錄影，不改設定。裝置開不了時丟出例外。"""
        s = self.source(label)
        if on and s is None:
            s = self._open_source(label)
            s._g = 0.0
            s.start()
            self.pending.append(s)
        if s is not None:
            s.muted = not on
        t = self.elapsed()
        g = next((x for x in self.gaps if x[0] == label and x[2] is None), None)
        if on and g:
            g[2] = t
        elif not on and not g:
            self.gaps.append([label, t, None])

    def gap_note(self):
        end = self.elapsed()
        r = ["%s %s～%s" % (AUDIO_NAME[k], fmt_time(a), fmt_time(end if b is None else b))
             for k, a, b in self.gaps if (end if b is None else b) - a >= 1]
        return "錄影中關掉過聲音：" + "、".join(r) if r else ""

    # ---- 開始
    def start(self):
        cfg = self.cfg
        if self.rect:
            x, y, w, h = self.rect
            w, h = w - w % 2, h - h % 2
            if w < 16 or h < 16:
                raise RuntimeError("錄影範圍太小了。")
            self.rect = (x, y, w, h)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        # 音訊來源
        self.audio_warn = []
        if sc is None and (cfg["mic_on"] or cfg["sys_on"]):
            self.audio_warn.append("找不到音訊模組，這次只錄畫面")
        if sc is not None:
            if cfg["mic_on"]:
                try:
                    self.sources.append(self._open_source("mic"))
                except Exception as e:
                    self.audio_warn.append(str(e))
            if cfg["sys_on"]:
                try:
                    self.sources.append(self._open_source("sys"))
                except Exception as e:
                    self.audio_warn.append("無法錄電腦聲音（%s）" % e)
        if not self.rect and not self.sources:
            raise RuntimeError("「僅錄音」需要至少開啟麥克風或系統聲音。")
        self.out = av.open(self.part, "w", format="mp4")
        try:
            if self.rect:
                enc = cfg["encoder"]
                if enc != "libx264" and not encoder_ok(enc, w, h, self.fps):
                    enc = "libx264"
                pix, opts, br = video_setup(enc, cfg["quality"], w, h, self.fps)
                self.pix = pix
                vs = self.out.add_stream(enc, rate=self.fps, options=opts)
                vs.width, vs.height, vs.pix_fmt = w, h, pix
                vs.codec_context.time_base = Fraction(1, self.fps)
                vs.codec_context.gop_size = self.fps * 2
                if br:
                    vs.bit_rate = br
                self.vs = vs
                self.encoder = enc
            if True:  # 一律有音軌，錄到一半才打開聲音也接得上
                a = self.out.add_stream("aac", rate=SR)
                a.layout = "stereo"
                a.bit_rate = 160000
                self.as_ = a
        except Exception:
            self.out.close()
            self._rm(self.part)
            raise
        for s in self.sources:
            s.start()
        deadline = time.perf_counter() + 2.0
        for s in self.sources:
            s.ready.wait(max(0.0, deadline - time.perf_counter()))
        for s in self.sources:
            if s.err is not None:
                self.audio_warn.append("%s開啟失敗（%s）" % ({"mic": "麥克風", "sys": "電腦聲音"}.get(s.label, "音訊"), s.err))
        self.sources = [s for s in self.sources if s.err is None]
        if self.as_ is not None and not self.sources:
            pass  # 裝置都開失敗：照樣寫靜音軌，避免播放器出錯
        time.sleep(0.05)
        for s in self.sources:
            s.clear()
        self.t0 = time.perf_counter()
        if self.vs is not None:
            self.threads += [threading.Thread(target=self._cap_loop, daemon=True),
                             threading.Thread(target=self._enc_loop, daemon=True)]
        if self.as_ is not None:
            self.threads.append(threading.Thread(target=self._mix_loop, daemon=True))
        for t in self.threads:
            t.start()

    def _fail(self, e):
        if not self.error:
            self.error = str(e)
        self.stop_ev.set()

    # ---- 影像
    def _cap_loop(self):
        try:
            g = GdiGrabber(self.rect, self.cfg["cursor"], self.fx["clicks"], self.fx["halo"])
        except Exception as e:
            self._fail(e)
            self.q.put(None)
            return
        interval = 1.0 / self.fps
        nxt = time.perf_counter()
        last = -1
        try:
            while not self.stop_ev.is_set():
                if self.paused:
                    time.sleep(0.02)
                    nxt = time.perf_counter()
                    continue
                pts = int(self.elapsed() * self.fps)
                if pts > last:
                    g.clicks, g.halo = self.fx["clicks"], self.fx["halo"]
                    img = g.grab()
                    try:
                        self.q.put_nowait((pts, img))
                        last = pts
                    except queue.Full:
                        self.dropped += 1
                nxt += interval
                d = nxt - time.perf_counter()
                if d > 0:
                    time.sleep(d)
                else:
                    nxt = time.perf_counter()
        except Exception as e:
            self._fail(e)
        finally:
            g.close()
            self.q.put(None)

    def _enc_loop(self):
        tb = Fraction(1, self.fps)
        try:
            while True:
                item = self.q.get()
                if item is None:
                    break
                pts, img = item
                f = av.VideoFrame.from_ndarray(img, format="bgra").reformat(format=self.pix)
                f.pts, f.time_base = pts, tb
                pk = self.vs.encode(f)
                with self.lock:
                    self.out.mux(pk)
            pk = self.vs.encode(None)
            with self.lock:
                self.out.mux(pk)
        except Exception as e:
            self._fail(e)
            while self.q.get() is not None:  # 清空，讓擷取執行緒能結束
                pass

    # ---- 聲音
    def _mix_loop(self):
        tb = Fraction(1, SR)
        written = 0
        LAG = 0.15
        try:
            while True:
                stopping = self.stop_ev.is_set()
                t = self.elapsed()
                for s in [s for s in self.pending if s.ready.is_set()]:
                    if s.err is None:
                        s.prefill(int(t * SR) - written)
                    self.sources = self.sources + [s]   # 開失敗的也留著，介面才會提醒
                    self.pending.remove(s)
                target = int(t * SR) if (stopping or self.paused) else int((t - LAG) * SR)
                while written + ABLOCK <= target:
                    mix = np.zeros((ABLOCK, 2), np.float32)
                    for s in self.sources:
                        mix += s.mix(ABLOCK)
                    np.clip(mix, -1.0, 1.0, out=mix)
                    fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(mix.T), format="fltp",
                                                    layout="stereo")
                    fr.sample_rate = SR
                    fr.pts, fr.time_base = written, tb
                    pk = self.as_.encode(fr)
                    with self.lock:
                        self.out.mux(pk)
                    written += ABLOCK
                if stopping:
                    break
                for s in self.sources:
                    if self.paused:
                        s.clear()
                    else:
                        s.trim(int(0.5 * SR))
                time.sleep(0.01)
            pk = self.as_.encode(None)
            with self.lock:
                self.out.mux(pk)
        except Exception as e:
            self._fail(e)

    # ---- 結束
    def stop(self, cancel=False):
        if self._frozen is not None:
            return
        self.cancelled = cancel
        self._frozen = self.elapsed()
        threading.Thread(target=self._finish, daemon=True).start()

    @staticmethod
    def _rm(p):
        try:
            os.remove(p)
        except OSError:
            pass

    def _finish(self):
        self.stop_ev.set()
        for t in self.threads:
            t.join(10)
        for s in self.sources + self.pending:
            s.stop()
        try:
            with self.lock:
                self.out.close()
        except Exception as e:
            if not self.error:
                self.error = str(e)
        if self.cancelled:
            self._rm(self.part)
            self.finished.emit("", "")
            return
        if self.error and self.size() < 2048:
            self._rm(self.part)
            self.finished.emit("", self.error)
            return
        try:
            os.replace(self.part, self.path)
        except OSError as e:
            self.finished.emit(self.part, str(e))
            return
        err = self.error
        if self.audio_warn and not err:
            err = "影片已存好，但聲音有問題：\n" + "\n".join("・" + w for w in self.audio_warn)
        self.finished.emit(self.path, err)


# ====================================================================== 媒體工具
def media_info(path):
    with av.open(path) as c:
        dur = (c.duration or 0) / 1_000_000
        vs = c.streams.video[0] if c.streams.video else None
        return dict(duration=dur, width=vs.codec_context.width if vs else 0,
                    height=vs.codec_context.height if vs else 0,
                    fps=float(vs.average_rate or 0) if vs else 0, has_video=vs is not None)


def video_frame_at(path, t, maxw=640):
    with av.open(path) as c:
        if not c.streams.video:
            return None
        vs = c.streams.video[0]
        c.seek(int(max(0.0, t) * 1_000_000))
        frame = None
        for f in c.decode(vs):
            frame = f
            if f.time is None or f.time >= t - 0.02:
                break
        if frame is None:
            return None
        w, h = frame.width, frame.height
        if w > maxw:
            w, h = maxw, max(2, int(h * maxw / frame.width) // 2 * 2)
        a = np.ascontiguousarray(frame.reformat(width=w, height=h, format="rgb24").to_ndarray())
        return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy()


def fmt_time(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%02d:%02d" % (s // 60, s % 60)


def fmt_size(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%.0f %s" if u in ("B", "KB") else "%.1f %s") % (n, u)
        n /= 1024


class TrimWorker(QThread):
    progress = Signal(int)
    done = Signal(str, str)

    def __init__(self, src, dst, start, end):
        super().__init__()
        self.src, self.dst, self.start_t, self.end_t = src, dst, start, end

    def run(self):
        part = self.dst + ".part"
        try:
            inp = av.open(self.src)
            vin = inp.streams.video[0] if inp.streams.video else None
            ain = inp.streams.audio[0] if inp.streams.audio else None
            out = av.open(part, "w", format="mp4")
            fps = 30
            if vin:
                fps = max(1, int(round(float(vin.average_rate or 30))))
                vout = out.add_stream("libx264", rate=fps, options={"preset": "veryfast", "crf": "21"})
                vout.width, vout.height = vin.codec_context.width, vin.codec_context.height
                vout.pix_fmt = "yuv420p"
                vout.codec_context.time_base = Fraction(1, fps)
            if ain:
                aout = out.add_stream("aac", rate=SR)
                aout.layout = "stereo"
                aout.bit_rate = 160000
            s0, s1 = self.start_t, self.end_t
            inp.seek(int(s0 * 1_000_000))
            vdone, adone = vin is None, ain is None
            last_v, a_next = -1, None
            vtb, atb = Fraction(1, fps), Fraction(1, SR)
            streams = [s for s in (vin, ain) if s is not None]
            for pkt in inp.demux(*streams):
                if vdone and adone:
                    break
                for fr in pkt.decode():
                    t = fr.time
                    if t is None:
                        continue
                    if pkt.stream is vin:
                        if t < s0 - 0.001 or vdone:
                            continue
                        if t > s1:
                            vdone = True
                            continue
                        pts = int(round((t - s0) * fps))
                        if pts <= last_v:
                            continue
                        last_v = pts
                        nf = fr.reformat(format="yuv420p")
                        nf.pts, nf.time_base = pts, vtb
                        out.mux(vout.encode(nf))
                        self.progress.emit(int(100 * (t - s0) / max(0.01, s1 - s0)))
                    else:
                        if t < s0 or adone:
                            continue
                        if t > s1:
                            adone = True
                            continue
                        if a_next is None:
                            a_next = int(round((t - s0) * SR))
                        fr.pts, fr.time_base = a_next, atb
                        a_next += fr.samples
                        out.mux(aout.encode(fr))
                        if vin is None:
                            self.progress.emit(int(100 * (t - s0) / max(0.01, s1 - s0)))
            if vin:
                out.mux(vout.encode(None))
            if ain:
                out.mux(aout.encode(None))
            out.close()
            inp.close()
            os.replace(part, self.dst)
            self.done.emit(self.dst, "")
        except Exception as e:
            try:
                os.remove(part)
            except OSError:
                pass
            self.done.emit("", str(e))


class ThumbWorker(QThread):
    ready = Signal(str, QImage, dict)

    def __init__(self, paths):
        super().__init__()
        self.paths = paths

    def run(self):
        for p in self.paths:
            try:
                info = media_info(p)
                img = video_frame_at(p, min(1.0, info["duration"] / 2), 192) if info["has_video"] else None
                self.ready.emit(p, img or QImage(), info)
            except Exception:
                pass


# ====================================================================== 圖示
_ICON_FAMILY = None


def icon_family():
    global _ICON_FAMILY
    if _ICON_FAMILY is None:
        fams = set(QFontDatabase.families())
        _ICON_FAMILY = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), "")
    return _ICON_FAMILY


G = dict(pause="", stop="", shot="", cam="", pen="", folder="",
         gear="", restart="", trash="", play="", cut="", copy="",
         mic="", speaker="", region="", screen="", undo="",
         clear="", hl="", rename="", close="", fade="")


def glyph_icon(name, color=WHITE, size=32):
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    if name == "rec":
        p.setPen(QPen(QColor(WHITE), size * 0.16))
        p.setBrush(QColor(RED))
        r = size * 0.62
        p.drawEllipse(QPointF(size, size), r, r)
    elif name in ("clicks", "halo"):   # 點擊特效＝兩圈漣漪；光暈＝游標後面一團光
        c = QColor(color)
        if name == "clicks":
            p.setPen(QPen(c, size * 0.16))
            p.drawEllipse(QPointF(size, size), size * 0.7, size * 0.7)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(size, size), size * 0.28, size * 0.28)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 95))
            p.drawEllipse(QPointF(size, size), size * 0.85, size * 0.85)
            p.setBrush(c)
            p.drawPolygon([QPointF(size * x, size * y) for x, y in
                           ((0.72, 0.5), (0.72, 1.4), (0.94, 1.2), (1.12, 1.55), (1.28, 1.47), (1.12, 1.13), (1.4, 1.1))])
    else:
        p.setPen(QColor(color))
        f = QFont(icon_family())
        f.setPixelSize(int(size * 1.25))
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, G.get(name.replace("_off", ""), "?"))
        if name.endswith("_off"):
            p.setPen(QPen(QColor(color), size * 0.18, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(size * 0.35, size * 0.35), QPointF(size * 1.65, size * 1.65))
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def build_qss():
    """產生勾選框的打勾圖檔，回傳完整樣式表。"""
    path = os.path.join(app_dir(), "check.png")
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(BLACK), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline([QPointF(7, 17), QPointF(13, 23), QPointF(25, 9)])
    p.end()
    pm.save(path)
    return QSS.replace("%CHECK%", path.replace("\\", "/"))


def app_icon(size=256):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(YELLOW))
    p.drawRoundedRect(QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92), size * 0.22, size * 0.22)
    p.setBrush(QColor(BLACK))
    p.drawEllipse(QPointF(size / 2, size / 2), size * 0.33, size * 0.33)
    p.setBrush(QColor(RED))
    p.drawEllipse(QPointF(size / 2, size / 2), size * 0.18, size * 0.18)
    p.end()
    return QIcon(pm)


QSS = f"""
* {{ font-family: "Microsoft JhengHei UI", "Microsoft JhengHei"; font-size: 14px; }}
QWidget#root, QDialog {{ background: {BLACK}; color: {WHITE}; }}
QLabel {{ color: {WHITE}; background: transparent; }}
QLabel#muted {{ color: #9a9a9a; font-size: 12px; }}
QLabel#title {{ color: {YELLOW}; font-size: 15px; font-weight: bold; }}
QLabel#status {{ color: {YELLOW}; font-weight: bold; }}
QToolButton {{ background: #1b1b1b; color: {WHITE}; border: 1px solid {GRAY}; border-radius: 10px;
              padding: 6px 4px; font-size: 13px; }}
QToolButton:hover {{ border: 1px solid {YELLOW}; }}
QToolButton:checked {{ background: {YELLOW}; color: {BLACK}; border: 1px solid {YELLOW}; }}
QToolButton:disabled {{ color: #555; }}
QToolButton#recbtn {{ background: {YELLOW}; color: {BLACK}; font-weight: bold; border: none; }}
QToolButton#recbtn:hover {{ background: #ffe14d; }}
QToolButton#recbtn[recording="true"] {{ background: {RED}; color: {WHITE}; }}
QPushButton {{ background: {GRAY}; color: {WHITE}; border: 1px solid #3a3a3a; border-radius: 8px;
              padding: 6px 14px; }}
QPushButton:hover {{ border: 1px solid {YELLOW}; }}
QPushButton:disabled {{ color: #666; }}
QPushButton#primary {{ background: {YELLOW}; color: {BLACK}; font-weight: bold; border: none; }}
QPushButton#primary:hover {{ background: #ffe14d; }}
QPushButton#danger:hover {{ border: 1px solid {RED}; color: #ff8a80; }}
QComboBox, QLineEdit, QSpinBox {{ background: {GRAY}; color: {WHITE}; border: 1px solid #3a3a3a;
              border-radius: 6px; padding: 4px 8px; min-height: 22px; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{ border: 1px solid {YELLOW}; }}
QComboBox QAbstractItemView {{ background: {GRAY}; color: {WHITE}; selection-background-color: {YELLOW};
              selection-color: {BLACK}; border: 1px solid {YELLOW}; outline: none; }}
QCheckBox {{ color: {WHITE}; spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 2px solid {YELLOW};
              background: {BLACK}; }}
QCheckBox::indicator:checked {{ background: {YELLOW}; image: url(%CHECK%); }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QListWidget {{ background: #1a1a1a; color: {WHITE}; border: 1px solid {GRAY}; border-radius: 8px;
              outline: none; }}
QListWidget::item {{ padding: 4px; border-radius: 6px; }}
QListWidget::item:hover {{ background: {GRAY}; }}
QListWidget::item:selected {{ background: {YELLOW}; color: {BLACK}; }}
QSlider::groove:horizontal {{ height: 6px; background: {GRAY}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {YELLOW}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {WHITE}; width: 16px; margin: -6px 0; border-radius: 8px;
              border: 2px solid {YELLOW}; }}
QProgressBar {{ background: {GRAY}; border: none; border-radius: 4px; color: {BLACK}; text-align: center;
              height: 14px; }}
QProgressBar::chunk {{ background: {YELLOW}; border-radius: 4px; }}
QMenu {{ background: #1b1b1b; color: {WHITE}; border: 1px solid {YELLOW}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {YELLOW}; color: {BLACK}; }}
QMenu::separator {{ height: 1px; background: {GRAY}; margin: 4px 8px; }}
QFrame#line {{ background: {GRAY}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#card {{ background: #1a1a1a; border: 1px solid {GRAY}; border-radius: 10px; }}
QMessageBox {{ background: {BLACK}; }}
"""


# ====================================================================== 疊加視窗
class Toast(QWidget):
    _live = []

    def __init__(self, text, screen=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = text
        f = QFont("Microsoft JhengHei UI")
        f.setPixelSize(15)
        f.setBold(True)
        self.font_ = f
        w = QFontMetricsWidth(f, text) + 48
        self.resize(w, 46)
        s = screen or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = s.availableGeometry()
        self.move(g.right() - w - 24, g.bottom() - 46 - 24)
        Toast._live.append(self)
        QTimer.singleShot(2600, self._done)
        self.show()
        exclude_from_capture(self)

    def _done(self):
        self.close()
        if self in Toast._live:
            Toast._live.remove(self)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(YELLOW), 2))
        p.setBrush(QColor(17, 17, 17, 235))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        p.setFont(self.font_)
        p.setPen(QColor(YELLOW))
        p.drawText(self.rect(), Qt.AlignCenter, self.text)


def QFontMetricsWidth(font, text):
    from PySide6.QtGui import QFontMetrics
    return QFontMetrics(font).horizontalAdvance(text)


class AskBox(QWidget):
    """錄影中的提示框：不搶鍵盤（簡報、打字不受影響）、不會被錄進影片、不擋其他按鈕。
    預設不變更：0.6 秒內不收「確定」，防連點；10 秒沒按就維持原樣。"""
    current = None

    def __init__(self, title, text, yes, no, on_yes, near=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        AskBox.dismiss()
        AskBox.current = self
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.on_yes, self.no, self.left = on_yes, no, 10
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 18, 24, 18)
        v.setSpacing(8)
        t = QLabel(title)
        t.setStyleSheet(f"color:{YELLOW}; font-size:19px; font-weight:bold;")
        d = QLabel(text)
        d.setStyleSheet("font-size:15px;")
        for w in (t, d):
            w.setAlignment(Qt.AlignCenter)
            v.addWidget(w)
        v.addSpacing(6)
        h = QHBoxLayout()
        h.setSpacing(10)
        self.b_no = QPushButton()
        self.b_no.setObjectName("primary")
        self.b_no.clicked.connect(self.close)
        self.b_yes = QPushButton(yes)
        self.b_yes.setEnabled(False)
        self.b_yes.clicked.connect(self._yes)
        for b in (self.b_no, self.b_yes):
            b.setMinimumSize(150, 40)
            h.addWidget(b)
        v.addLayout(h)
        QTimer.singleShot(600, self, lambda: self.b_yes.setEnabled(True))
        self.timer = QTimer(self, interval=1000, timeout=self._count)
        self.timer.start()
        self._count()
        self.adjustSize()
        g = (near.screen() if near else QGuiApplication.primaryScreen()).availableGeometry()
        c = near.frameGeometry() if near else g
        x = min(max(g.left() + 8, c.center().x() - self.width() // 2), g.right() - self.width() - 8)
        y = c.top() - self.height() - 10
        if y < g.top() + 8:
            y = min(c.bottom() + 10, g.bottom() - self.height() - 8)
        self.move(x, y)
        self.show()
        self.raise_()

    @staticmethod
    def dismiss():
        if AskBox.current is not None:
            AskBox.current.close()

    def _count(self):
        if self.left <= 0:
            self.close()
            return
        self.b_no.setText("%s（%d）" % (self.no, self.left))
        self.left -= 1

    def _yes(self):
        fn = self.on_yes
        self.close()
        fn()

    def showEvent(self, e):
        exclude_from_capture(self)

    def closeEvent(self, e):
        self.timer.stop()
        if AskBox.current is self:
            AskBox.current = None
        e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(YELLOW), 3))
        p.setBrush(QColor(17, 17, 17, 250))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 16, 16)


class SelectOverlay(QWidget):
    """拖曳選取錄影範圍，或點一下選取視窗（每個螢幕一個）。"""

    def __init__(self, screen, mgr):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.scr, self.mgr = screen, mgr
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.nat = screen_native_rect(screen)
        self.dpr = screen.devicePixelRatio()

    def to_local(self, r):
        return QRectF((r[0] - self.nat[0]) / self.dpr, (r[1] - self.nat[1]) / self.dpr,
                      r[2] / self.dpr, r[3] / self.dpr)

    def to_phys(self, pt):
        return (self.nat[0] + round(pt.x() * self.dpr), self.nat[1] + round(pt.y() * self.dpr))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        m = self.mgr
        f = QFont("Microsoft JhengHei UI")
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        rect, label = None, ""
        if m.drag_start is not None and m.drag_rect is not None:
            rect, label = m.drag_rect, "%d × %d" % (m.drag_rect[2], m.drag_rect[3])
        elif m.hover is not None:
            rect, label = m.hover[1], "%s　%d × %d" % (m.hover[0][:40], m.hover[1][2], m.hover[1][3])
        if rect:
            lr = self.to_local(rect)
            if lr.intersects(QRectF(self.rect())):
                p.setCompositionMode(QPainter.CompositionMode_Source)
                p.fillRect(lr, QColor(255, 212, 0, 28))
                p.setCompositionMode(QPainter.CompositionMode_SourceOver)
                p.setPen(QPen(QColor(YELLOW), 3))
                p.setBrush(Qt.NoBrush)
                p.drawRect(lr)
                tw = QFontMetricsWidth(f, label) + 20
                tr = QRectF(lr.left(), max(0, lr.top() - 30), tw, 26)
                if lr.top() < 30:
                    tr.moveTop(lr.top() + 6)
                    tr.moveLeft(lr.left() + 6)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(YELLOW))
                p.drawRoundedRect(tr, 6, 6)
                p.setPen(QColor(BLACK))
                p.drawText(tr, Qt.AlignCenter, label)
        hint = "拖曳滑鼠選取錄影範圍，或點一下選取整個視窗　　Esc／右鍵 取消"
        tw = QFontMetricsWidth(f, hint) + 36
        hr = QRectF((self.width() - tw) / 2, 24, tw, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(17, 17, 17, 230))
        p.drawRoundedRect(hr, 19, 19)
        p.setPen(QColor(YELLOW))
        p.drawText(hr, Qt.AlignCenter, hint)

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.mgr.finish(None)
            return
        self.mgr.drag_start = self.to_phys(e.position())
        self.mgr.drag_rect = None

    def mouseMoveEvent(self, e):
        pt = self.to_phys(e.position())
        m = self.mgr
        if m.drag_start is not None:
            x0, y0 = m.drag_start
            m.drag_rect = (min(x0, pt[0]), min(y0, pt[1]), abs(pt[0] - x0), abs(pt[1] - y0))
        else:
            m.hover = next(((t, r) for t, r in m.windows
                            if r[0] <= pt[0] < r[0] + r[2] and r[1] <= pt[1] < r[1] + r[3]), None)
        m.repaint_all()

    def mouseReleaseEvent(self, e):
        m = self.mgr
        if e.button() != Qt.LeftButton or m.drag_start is None:
            return
        r = m.drag_rect
        if r is None or (r[2] < 8 and r[3] < 8):
            if m.hover is not None:
                x, y, w, h = m.hover[1]
                vx, vy, vw, vh = virtual_rect()
                x0, y0 = max(x, vx), max(y, vy)
                x1, y1 = min(x + w, vx + vw), min(y + h, vy + vh)
                m.finish((x0, y0, x1 - x0, y1 - y0))
            else:
                m.finish(screen_native_rect(self.scr))
        else:
            m.finish(r)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.mgr.finish(None)


class SelectManager(QObject):
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.windows = list_windows()
        self.drag_start = self.drag_rect = self.hover = None
        self.overlays = [SelectOverlay(s, self) for s in QGuiApplication.screens()]
        for o in self.overlays:
            o.show()
        cur = QGuiApplication.screenAt(QCursor.pos())
        for o in self.overlays:
            if o.scr is cur:
                o.raise_()
                o.activateWindow()
                o.setFocus()

    def repaint_all(self):
        for o in self.overlays:
            o.update()

    def finish(self, rect):
        for o in self.overlays:
            o.close()
        self.overlays = []
        self.done.emit(rect)


class RegionFrame(QWidget):
    """錄影框：拖曳上方標籤移動、拖曳邊框調整大小；本身不會被錄進去。"""
    M = 10
    changed = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setMinimumSize(120, 90)
        self.recording = False
        self.rec_text = ""
        f = QFont("Microsoft JhengHei UI")
        f.setPixelSize(13)
        f.setBold(True)
        self.font_ = f

    def showEvent(self, e):
        exclude_from_capture(self)

    def set_phys(self, r):
        s = screen_of_phys(r[0] + r[2] // 2, r[1] + r[3] // 2)
        self.setGeometry(phys_to_logical_rect(s, r))

    def phys(self):
        return hwnd_rect(self)

    def tab_rect(self):
        x, y, w, h = self.phys()
        txt = self.rec_text if self.recording else "✥  %d × %d" % (w, h)
        tw = QFontMetricsWidth(self.font_, txt) + 22
        return QRect(self.M, self.M, tw, 26), txt

    def set_recording(self, on, text=""):
        self.recording, self.rec_text = on, text
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        col = QColor(RED if self.recording else YELLOW)
        path = QPainterPath()
        path.addRect(QRectF(r))
        path.addRect(QRectF(r.adjusted(self.M, self.M, -self.M, -self.M)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 1))
        p.drawPath(path)
        pen = QPen(col, 3)
        if not self.recording:
            pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(r).adjusted(1.5, 1.5, -1.5, -1.5))
        if not self.recording:
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            hs = 10
            for x in (0, r.width() // 2 - hs // 2, r.width() - hs):
                for y in (0, r.height() // 2 - hs // 2, r.height() - hs):
                    if (x, y) != (r.width() // 2 - hs // 2, r.height() // 2 - hs // 2):
                        p.drawRect(x, y, hs, hs)
        tr, txt = self.tab_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(tr), 6, 6)
        p.setFont(self.font_)
        p.setPen(QColor(WHITE if self.recording else BLACK))
        p.drawText(tr, Qt.AlignCenter, txt)

    def _edges(self, pos):
        m, w, h = self.M, self.width(), self.height()
        ed = Qt.Edges()
        if pos.x() < m:
            ed |= Qt.LeftEdge
        if pos.x() > w - m:
            ed |= Qt.RightEdge
        if pos.y() < m:
            ed |= Qt.TopEdge
        if pos.y() > h - m:
            ed |= Qt.BottomEdge
        return ed

    def mouseMoveEvent(self, e):
        if self.recording:
            self.setCursor(Qt.ArrowCursor)
            return
        pos = e.position().toPoint()
        if self.tab_rect()[0].contains(pos):
            self.setCursor(Qt.SizeAllCursor)
            return
        ed = self._edges(pos)
        L, R, T, B = (bool(ed & x) for x in (Qt.LeftEdge, Qt.RightEdge, Qt.TopEdge, Qt.BottomEdge))
        if (L and T) or (R and B):
            self.setCursor(Qt.SizeFDiagCursor)
        elif (R and T) or (L and B):
            self.setCursor(Qt.SizeBDiagCursor)
        elif L or R:
            self.setCursor(Qt.SizeHorCursor)
        elif T or B:
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, e):
        if self.recording or e.button() != Qt.LeftButton:
            return
        pos = e.position().toPoint()
        if self.tab_rect()[0].contains(pos):
            self.windowHandle().startSystemMove()
            return
        ed = self._edges(pos)
        if ed:
            self.windowHandle().startSystemResize(ed)

    def moveEvent(self, e):
        self.update()
        self.changed.emit()

    def resizeEvent(self, e):
        self.update()
        self.changed.emit()


class Countdown(QWidget):
    done = Signal(bool)   # True：倒數完成；False：取消

    def __init__(self, center_phys, seconds=3):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        s = screen_of_phys(*center_phys)
        r = phys_to_logical_rect(s, (center_phys[0], center_phys[1], 0, 0))
        self.setGeometry(r.x() - 130, r.y() - 130, 260, 300)
        self.total = seconds
        self.t0 = time.perf_counter()
        self.timer = QTimer(self, interval=30, timeout=self._tick)
        self.timer.start()
        self.finished_ = False
        self.show()
        self.activateWindow()
        self.setFocus()
        exclude_from_capture(self)

    def _tick(self):
        if time.perf_counter() - self.t0 >= self.total:
            self._end(True)
        self.update()

    def _end(self, ok):
        if self.finished_:
            return
        self.finished_ = True
        self.timer.stop()
        self.close()
        self.done.emit(ok)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._end(False)

    def mousePressEvent(self, e):
        self._end(e.button() == Qt.LeftButton)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        el = time.perf_counter() - self.t0
        n = max(1, self.total - int(el))
        frac = el - int(el)
        c = QRectF(10, 10, 240, 240)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(17, 17, 17, 225))
        p.drawEllipse(c)
        p.setPen(QPen(QColor(YELLOW), 10, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(c.adjusted(12, 12, -12, -12), 90 * 16, int(-360 * 16 * (1 - frac)))
        f = QFont("Arial Black")
        f.setPixelSize(int(120 + 20 * (1 - frac)))
        p.setFont(f)
        p.setPen(QColor(WHITE))
        p.drawText(c, Qt.AlignCenter, str(n))
        f2 = QFont("Microsoft JhengHei UI")
        f2.setPixelSize(14)
        f2.setBold(True)
        p.setFont(f2)
        p.setPen(QColor(YELLOW))
        p.drawText(QRectF(0, 258, 260, 36), Qt.AlignCenter, "按 Esc 取消・點一下立即開始")


class DrawOverlay(QWidget):
    """錄影中在螢幕上畫重點；會被錄進影片。"""

    def __init__(self, screen):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setGeometry(screen.geometry())
        self.strokes = []   # [path, color, width, born]
        self.cur = None
        self.color = QColor(YELLOW)
        self.width_ = 5
        self.highlighter = False
        self.fade = False
        self.active = False
        self.setCursor(Qt.CrossCursor)
        self.timer = QTimer(self, interval=60, timeout=self._fade_tick)
        self.timer.start()

    def set_active(self, on):
        self.active = on
        vis = self.isVisible()
        self.setWindowFlag(Qt.WindowTransparentForInput, not on)
        if vis or on:
            self.show()
        if on:
            self.raise_()
            self.activateWindow()
        self.update()

    def _fade_tick(self):
        if self.fade and self.strokes:
            now = time.perf_counter()
            before = len(self.strokes)
            self.strokes = [s for s in self.strokes if now - s[3] < 4.0 or s is self.cur]
            if self.strokes or before:
                self.update()

    def clear(self):
        self.strokes = []
        self.update()

    def undo(self):
        if self.strokes:
            self.strokes.pop()
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.active:
            p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        now = time.perf_counter()
        for path, col, w, born in self.strokes:
            c = QColor(col)
            if self.fade and self.cur is not None and path is self.cur[0]:
                pass
            elif self.fade:
                age = now - born
                if age > 3.0:
                    c.setAlphaF(c.alphaF() * max(0.0, 1 - (age - 3.0)))
            p.setPen(QPen(c, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)

    def mousePressEvent(self, e):
        if not self.active:
            return
        if e.button() == Qt.RightButton:
            self.undo()
            return
        path = QPainterPath(e.position())
        c = QColor(self.color)
        w = self.width_
        if self.highlighter:
            c.setAlpha(110)
            w = 22
        self.cur = [path, c, w, time.perf_counter()]
        self.strokes.append(self.cur)

    def mouseMoveEvent(self, e):
        if self.cur is not None:
            self.cur[0].lineTo(e.position())
            self.cur[3] = time.perf_counter()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.cur is not None:
            self.cur[3] = time.perf_counter()
        self.cur = None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.on_escape()
        elif e.key() == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            self.undo()
        elif e.key() == Qt.Key_C:
            self.clear()

    def on_escape(self):
        pass


class CameraWorker(QThread):
    frame = Signal(QImage)
    failed = Signal(str)

    def __init__(self, name):
        super().__init__()
        self.name = name
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        c = None
        for opts in ({"video_size": "1280x720", "framerate": "30", "rtbufsize": "64M"},
                     {"video_size": "640x480", "framerate": "30", "rtbufsize": "64M"},
                     {"rtbufsize": "64M"}):
            if self._stop:
                return
            try:
                c = av.open("video=" + self.name, format="dshow", options=opts)
                break
            except Exception:
                c = None
        if c is None:
            self.failed.emit("無法開啟攝影機「%s」（可能被其他程式使用中）。" % self.name)
            return
        try:
            for f in c.decode(video=0):
                if self._stop:
                    break
                w, h = f.width, f.height
                if w > 640:
                    w, h = 640, int(h * 640 / f.width) // 2 * 2
                a = np.ascontiguousarray(f.reformat(width=w, height=h, format="rgb24").to_ndarray())
                self.frame.emit(QImage(a.data, a.shape[1], a.shape[0], a.strides[0],
                                       QImage.Format_RGB888).copy())
        except Exception as e:
            if not self._stop:
                self.failed.emit("攝影機中斷：%s" % e)
        finally:
            try:
                c.close()
            except Exception:
                pass


class CameraBubble(QWidget):
    """攝影機泡泡：可拖曳、滾輪縮放、右鍵換形狀；會被錄進影片。"""
    closed = Signal()

    def __init__(self, cfg):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.cfg = cfg
        self.img = None
        self.msg = "攝影機啟動中…"
        self.worker = None
        d = int(cfg["bubble_size"])
        self.resize(d, d)
        g = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(g.left() + 40, g.bottom() - d - 40)

    def start(self, name):
        self.stop()
        self.img, self.msg = None, "攝影機啟動中…"
        self.worker = CameraWorker(name)
        self.worker.frame.connect(self._on_frame)
        self.worker.failed.connect(self._on_fail)
        self.worker.start()
        self.show()
        self.update()

    def stop(self):
        if self.worker:
            self.worker.stop()
            self.worker.wait(3000)
            self.worker = None

    def _on_frame(self, img):
        self.img = img
        self.update()

    def _on_fail(self, m):
        self.msg = m
        self.img = None
        self.update()

    def set_size(self, d):
        d = max(100, min(520, int(d)))
        c = self.geometry().center()
        self.resize(d, d if self.cfg["bubble_shape"] != "wide" else int(d * 9 / 16))
        self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)
        self.cfg["bubble_size"] = d

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        path = QPainterPath()
        if self.cfg["bubble_shape"] == "circle":
            path.addEllipse(r)
        else:
            path.addRoundedRect(r, 18, 18)
        p.setClipPath(path)
        p.fillRect(r, QColor(BLACK))
        if self.img is not None and not self.img.isNull():
            img = self.img.mirrored(True, False) if self.cfg["mirror"] else self.img
            iw, ih = img.width(), img.height()
            s = max(r.width() / iw, r.height() / ih)
            sw, sh = r.width() / s, r.height() / s
            src = QRectF((iw - sw) / 2, (ih - sh) / 2, sw, sh)
            p.drawImage(r, img, src)
        else:
            p.setPen(QColor(YELLOW))
            f = QFont("Microsoft JhengHei UI")
            f.setPixelSize(13)
            p.setFont(f)
            p.drawText(r.adjusted(14, 14, -14, -14), Qt.AlignCenter | Qt.TextWordWrap, self.msg)
        p.setClipping(False)
        p.setPen(QPen(QColor(YELLOW), 4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def wheelEvent(self, e):
        self.set_size(self.width() + (20 if e.angleDelta().y() > 0 else -20))

    def contextMenuEvent(self, e):
        m = QMenu(self)
        for label, d in (("小", 140), ("中", 200), ("大", 300), ("特大", 420)):
            m.addAction("大小：" + label, lambda d=d: self.set_size(d))
        m.addSeparator()
        for label, shp in (("圓形", "circle"), ("圓角方形", "square"), ("寬螢幕 16:9", "wide")):
            a = m.addAction("形狀：" + label, lambda s=shp: self._shape(s))
            a.setCheckable(True)
            a.setChecked(self.cfg["bubble_shape"] == shp)
        a = m.addAction("鏡像（左右翻轉）", self._mirror)
        a.setCheckable(True)
        a.setChecked(bool(self.cfg["mirror"]))
        m.addSeparator()
        m.addAction("關閉攝影機", self.close_bubble)
        m.exec(e.globalPos())

    def _shape(self, s):
        self.cfg["bubble_shape"] = s
        self.set_size(self.cfg["bubble_size"])
        self.update()

    def _mirror(self):
        self.cfg["mirror"] = not self.cfg["mirror"]
        self.update()

    def close_bubble(self):
        self.stop()
        self.hide()
        self.closed.emit()


class ControlBar(QWidget):
    """錄影中的浮動控制列；本身不會被錄進去。"""
    act = Signal(str)

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("bar")
        self.setStyleSheet(f"""
            QToolButton {{ background: transparent; border: none; border-radius: 8px; color: {WHITE};
                           padding: 4px; min-width: 34px; min-height: 34px; }}
            QToolButton:hover {{ background: {GRAY}; }}
            QToolButton:checked {{ background: {YELLOW}; color: {BLACK}; }}
            QToolButton#stop {{ background: {RED}; }}
            QToolButton#stop:hover {{ background: #ff5a55; }}
            QToolButton[muted="true"] {{ background: {RED}; }}
            QLabel {{ color: {WHITE}; font-weight: bold; font-size: 15px; background: transparent; }}
            QPushButton {{ border: 2px solid #444; border-radius: 11px; min-width: 18px; max-width: 18px;
                           min-height: 18px; max-height: 18px; padding: 0; }}
            QPushButton:checked {{ border: 3px solid {WHITE}; }}
        """)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.grip = QLabel("⋮⋮")
        self.grip.setStyleSheet("color:#777; font-size:16px; padding:0 4px;")
        self.grip.setCursor(Qt.SizeAllCursor)
        row.addWidget(self.grip)
        self.dot = QLabel("●")
        self.dot.setStyleSheet(f"color:{RED}; font-size:16px;")
        row.addWidget(self.dot)
        self.time = QLabel("00:00")
        self.time.setMinimumWidth(64)
        row.addWidget(self.time)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setFixedSize(36, 6)
        self.level.setToolTip("麥克風音量")
        row.addWidget(self.level)
        self.btns = {}

        def tb(key, icon, tip, checkable=False, obj=None):
            b = QToolButton()
            ic = glyph_icon(icon, WHITE, 20)
            if checkable:   # 打開時黃底配黑圖示
                ic.addPixmap(glyph_icon(icon, BLACK, 20).pixmap(40, 40), QIcon.Normal, QIcon.On)
            b.setIcon(ic)
            b.setIconSize(QSize(20, 20))
            b.setToolTip(tip)
            b.setCheckable(checkable)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(lambda: self.act.emit(key))
            self.btns[key] = b
            row.addWidget(b)
            return b
        tb("mic", "mic", "麥克風")
        tb("sys", "speaker", "電腦聲音")
        gap = QFrame()   # 靜音時按鈕也是紅色，要和「停止」隔開，免得按錯
        gap.setFixedSize(1, 26)
        gap.setStyleSheet(f"background:{GRAY};")
        row.addSpacing(8)
        row.addWidget(gap)
        row.addSpacing(8)
        tb("stop", "stop", "停止並儲存", obj="stop")
        tb("pause", "pause", "暫停／繼續")
        tb("restart", "restart", "重新錄製（捨棄目前內容）")
        tb("delete", "trash", "取消錄影並刪除")
        sep = QFrame()
        sep.setFixedSize(1, 26)
        sep.setStyleSheet(f"background:{GRAY};")
        row.addWidget(sep)
        tb("draw", "pen", "畫筆（Esc 結束）", checkable=True)
        tb("cam", "cam", "攝影機頭像", checkable=True)
        tb("clicks", "clicks", "點擊特效", checkable=True)
        tb("halo", "halo", "游標光暈", checkable=True)
        tb("shot", "shot", "截圖")
        v.addLayout(row)
        # 畫筆工具列
        self.draw_row = QWidget()
        dr = QHBoxLayout(self.draw_row)
        dr.setContentsMargins(4, 0, 4, 0)
        dr.setSpacing(6)
        self.colors = QButtonGroup(self)
        for i, c in enumerate((YELLOW, RED, GREEN, "#2F80ED", WHITE, BLACK)):
            b = QPushButton()
            b.setCheckable(True)
            b.setStyleSheet(f"background:{c};")
            b.clicked.connect(lambda _=False, c=c: self.act.emit("color:" + c))
            self.colors.addButton(b, i)
            dr.addWidget(b)
            if i == 0:
                b.setChecked(True)
        dr.addSpacing(6)
        for key, icon, tip in (("hl", "hl", "螢光筆"), ("fade", "fade", "筆跡自動淡出"),
                               ("undo", "undo", "復原（右鍵也可以）"), ("clear", "clear", "全部清除")):
            b = QToolButton()
            b.setIcon(glyph_icon(icon, WHITE, 18))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setCheckable(key in ("hl", "fade"))
            b.clicked.connect(lambda _=False, k=key: self.act.emit(k))
            self.btns[key] = b
            dr.addWidget(b)
        dr.addStretch()
        self.draw_row.hide()
        v.addWidget(self.draw_row)
        self._blink = QTimer(self, interval=600, timeout=self._do_blink)
        self._blink.start()
        self.paused = False

    def showEvent(self, e):
        exclude_from_capture(self)

    def _do_blink(self):
        if self.paused:
            self.dot.setStyleSheet("color:%s; font-size:16px;" % YELLOW)
        else:
            on = self.dot.property("on") is not True
            self.dot.setProperty("on", on)
            self.dot.setStyleSheet("color:%s; font-size:16px;" % (RED if on else "#5a1d1b"))

    def set_audio(self, mic, sys_):
        for key, icon, on in (("mic", "mic", mic), ("sys", "speaker", sys_)):
            b = self.btns[key]
            b.setIcon(glyph_icon(icon if on else icon + "_off", WHITE, 20))
            b.setProperty("muted", not on)
            b.setToolTip("%s：%s（按一下切換）" % (AUDIO_NAME[key], "開" if on else "關"))
            b.style().unpolish(b)
            b.style().polish(b)

    def set_fx(self, fx, on):
        for k, t in (("clicks", "點擊特效"), ("halo", "游標光暈")):
            self.btns[k].setEnabled(on)
            self.btns[k].setChecked(on and fx[k])
            self.btns[k].setToolTip("%s：%s（按一下切換）" % (t, "開" if on and fx[k] else "關"))

    def set_paused(self, p):
        self.paused = p
        self.btns["pause"].setIcon(glyph_icon("play" if p else "pause", WHITE, 20))
        self.btns["pause"].setToolTip("繼續錄影" if p else "暫停")
        self._do_blink()

    def show_draw_tools(self, on):
        self.draw_row.setVisible(on)
        self.btns["draw"].setChecked(on)
        self.adjustSize()

    def place(self, screen):
        self.adjustSize()
        g = screen.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.bottom() - self.height() - 28)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(YELLOW), 1.5))
        p.setBrush(QColor(17, 17, 17, 240))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()


# ====================================================================== 對話框
class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("設定")
        self.setMinimumWidth(500)
        f = QFormLayout(self)
        f.setLabelAlignment(Qt.AlignRight)
        f.setSpacing(10)
        f.setContentsMargins(20, 18, 20, 18)
        h = QHBoxLayout()
        self.out = QLineEdit(os.path.normpath(cfg["out_dir"]))
        b = QPushButton("瀏覽…")
        b.clicked.connect(self._browse)
        h.addWidget(self.out, 1)
        h.addWidget(b)
        f.addRow("儲存位置", h)
        self.fps = QComboBox()
        for v in (15, 24, 30, 60):
            self.fps.addItem("%d fps" % v, v)
        self.fps.setCurrentIndex(max(0, self.fps.findData(int(cfg["fps"]))))
        f.addRow("影格率", self.fps)
        self.q = QComboBox()
        for v, t in (("高", "高（檔案較大）"), ("中", "中（建議）"), ("低", "低（檔案最小）")):
            self.q.addItem(t, v)
        self.q.setCurrentIndex(max(0, self.q.findData(cfg["quality"])))
        f.addRow("畫質", self.q)
        self.enc = QComboBox()
        for v, t in ENCODERS:
            self.enc.addItem(t, v)
        self.enc.setCurrentIndex(max(0, self.enc.findData(cfg["encoder"])))
        f.addRow("編碼器", self.enc)
        self.cursor = QCheckBox("錄進滑鼠游標")
        self.cursor.setChecked(cfg["cursor"])
        self.clicks = QCheckBox("滑鼠點擊特效（左鍵黃圈、右鍵紅圈）")
        self.clicks.setChecked(cfg["clicks"])
        self.halo = QCheckBox("游標黃色光暈（方便學生看清楚）")
        self.halo.setChecked(cfg["halo"])
        v = QVBoxLayout()
        for w in (self.cursor, self.clicks, self.halo):
            v.addWidget(w)
        f.addRow("滑鼠", v)
        self.cd = QCheckBox("開始前倒數 3 秒")
        self.cd.setChecked(cfg["countdown"])
        self.hide = QCheckBox("錄影時把主視窗縮到旁邊（只留浮動控制列）")
        self.hide.setChecked(cfg["hide_main"])
        v2 = QVBoxLayout()
        v2.addWidget(self.cd)
        v2.addWidget(self.hide)
        f.addRow("錄影", v2)
        self.mg = QSpinBox()
        self.mg.setRange(0, 400)
        self.mg.setSuffix(" %")
        self.mg.setValue(int(cfg["mic_gain"]))
        self.mg.setButtonSymbols(QSpinBox.NoButtons)
        self.sg = QSpinBox()
        self.sg.setRange(0, 400)
        self.sg.setSuffix(" %")
        self.sg.setValue(int(cfg["sys_gain"]))
        self.sg.setButtonSymbols(QSpinBox.NoButtons)
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("麥克風"))
        h2.addWidget(self.mg)
        h2.addSpacing(12)
        h2.addWidget(QLabel("系統聲音"))
        h2.addWidget(self.sg)
        h2.addStretch()
        f.addRow("音量", h2)
        self.hk = {}
        h3 = QHBoxLayout()
        for key, label in (("hk_rec", "錄影／停止"), ("hk_pause", "暫停"), ("hk_shot", "截圖")):
            c = QComboBox()
            c.addItems(FKEYS)
            c.setCurrentText(cfg[key])
            self.hk[key] = c
            h3.addWidget(QLabel(label))
            h3.addWidget(c)
        h3.addStretch()
        f.addRow("熱鍵", h3)
        bb = QHBoxLayout()
        bb.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("儲存")
        ok.setObjectName("primary")
        ok.clicked.connect(self._ok)
        bb.addWidget(cancel)
        bb.addWidget(ok)
        f.addRow(bb)

    def showEvent(self, e):
        exclude_from_capture(self)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "選擇儲存位置", self.out.text())
        d = os.path.normpath(d) if d else d
        if d:
            self.out.setText(d)

    def _ok(self):
        vals = [c.currentText() for c in self.hk.values()]
        if len(set(vals)) < 3:
            QMessageBox.warning(self, "熱鍵重複", "三個熱鍵不能設成同一個按鍵。")
            return
        c = self.cfg
        c["out_dir"] = self.out.text().strip() or desktop_dir()
        c["fps"] = self.fps.currentData()
        c["quality"] = self.q.currentData()
        c["encoder"] = self.enc.currentData()
        c["cursor"], c["clicks"], c["halo"] = (self.cursor.isChecked(), self.clicks.isChecked(),
                                               self.halo.isChecked())
        c["countdown"], c["hide_main"] = self.cd.isChecked(), self.hide.isChecked()
        c["mic_gain"], c["sys_gain"] = self.mg.value(), self.sg.value()
        for k, cb in self.hk.items():
            c[k] = cb.currentText()
        c.save()
        self.accept()


class FinishDialog(QDialog):
    """錄完的預覽視窗：拖曳時間軸預覽、改名、複製、修剪、刪除。"""
    changed = Signal()

    def __init__(self, path, parent=None, note=""):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.path = path
        self.setWindowTitle("錄影完成 — " + os.path.basename(path))
        self.resize(760, 640)
        try:
            self.info = media_info(path)
        except Exception:
            self.info = dict(duration=0, width=0, height=0, fps=0, has_video=False)
        self.dur = max(0.0, self.info["duration"])
        self.t_in, self.t_out = 0.0, self.dur
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        head = QLabel("✓ 錄影完成")
        head.setObjectName("title")
        v.addWidget(head)
        if note:
            n = QLabel(note)
            n.setWordWrap(True)
            n.setStyleSheet(f"background:{YELLOW}; color:{BLACK}; font-weight:bold; border-radius:8px; padding:6px 10px;")
            v.addWidget(n)
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumHeight(330)
        self.view.setStyleSheet(f"background:#000; border:1px solid {GRAY}; border-radius:8px;")
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        v.addWidget(self.view, 1)
        h = QHBoxLayout()
        self.play = QPushButton(glyph_icon("play", BLACK, 16), " 播放")
        self.play.setObjectName("primary")
        self.play.clicked.connect(lambda: os.startfile(self.path))
        h.addWidget(self.play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, max(1, int(self.dur * 10)))
        self.slider.valueChanged.connect(self._seek)
        h.addWidget(self.slider, 1)
        self.tlabel = QLabel("00:00 / " + fmt_time(self.dur))
        h.addWidget(self.tlabel)
        v.addLayout(h)
        # 修剪
        card = QFrame()
        card.setObjectName("card")
        cg = QHBoxLayout(card)
        cg.setContentsMargins(12, 8, 12, 8)
        cg.addWidget(QLabel("✂ 修剪"))
        b1 = QPushButton("設為開頭")
        b1.clicked.connect(self._set_in)
        b2 = QPushButton("設為結尾")
        b2.clicked.connect(self._set_out)
        self.range_lbl = QLabel()
        self.trim_btn = QPushButton("輸出修剪版")
        self.trim_btn.setObjectName("primary")
        self.trim_btn.clicked.connect(self._trim)
        self.prog = QProgressBar()
        self.prog.setRange(0, 100)
        self.prog.setFixedWidth(110)
        self.prog.hide()
        for w in (b1, b2, self.range_lbl):
            cg.addWidget(w)
        cg.addStretch()
        cg.addWidget(self.prog)
        cg.addWidget(self.trim_btn)
        v.addWidget(card)
        # 檔名
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("檔名"))
        self.name = QLineEdit(os.path.splitext(os.path.basename(path))[0])
        h2.addWidget(self.name, 1)
        rn = QPushButton("重新命名")
        rn.clicked.connect(self._rename)
        h2.addWidget(rn)
        v.addLayout(h2)
        self.meta = QLabel()
        self.meta.setObjectName("muted")
        v.addWidget(self.meta)
        h3 = QHBoxLayout()
        for text, icon, fn, obj in (("開啟資料夾", "folder", self._folder, None),
                                    ("複製檔案", "copy", self._copy, None),
                                    ("刪除", "trash", self._delete, "danger")):
            b = QPushButton(glyph_icon(icon, WHITE, 16), " " + text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            h3.addWidget(b)
        h3.addStretch()
        close = QPushButton("完成")
        close.setObjectName("primary")
        close.clicked.connect(self.close)
        h3.addWidget(close)
        v.addLayout(h3)
        self.seek_timer = QTimer(self, singleShot=True, interval=60, timeout=self._render)
        self._update_meta()
        self._update_range()
        QTimer.singleShot(50, self._render)

    def showEvent(self, e):
        exclude_from_capture(self)

    def _update_meta(self):
        try:
            sz = os.path.getsize(self.path)
        except OSError:
            sz = 0
        i = self.info
        parts = ["時間長度 " + fmt_time(self.dur), fmt_size(sz)]
        if i["has_video"]:
            parts.insert(1, "%d × %d" % (i["width"], i["height"]))
        parts.append(os.path.dirname(self.path))
        self.meta.setText("　·　".join(parts))

    def _update_range(self):
        self.range_lbl.setText("%s → %s（%s）" % (fmt_time(self.t_in), fmt_time(self.t_out),
                                                fmt_time(max(0, self.t_out - self.t_in))))

    def _seek(self, v):
        self.tlabel.setText("%s / %s" % (fmt_time(v / 10), fmt_time(self.dur)))
        self.seek_timer.start()

    def _render(self):
        if not self.info["has_video"]:
            self.view.setText("（僅錄音檔，沒有畫面）\n按「播放」聆聽")
            return
        try:
            img = video_frame_at(self.path, self.slider.value() / 10, 960)
        except Exception:
            img = None
        if img is not None:
            pm = QPixmap.fromImage(img).scaled(self.view.size() - QSize(4, 4), Qt.KeepAspectRatio,
                                               Qt.SmoothTransformation)
            self.view.setPixmap(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.seek_timer.start()

    def _set_in(self):
        self.t_in = min(self.slider.value() / 10, self.t_out - 0.5)
        self.t_in = max(0.0, self.t_in)
        self._update_range()

    def _set_out(self):
        self.t_out = max(self.slider.value() / 10, self.t_in + 0.5)
        self.t_out = min(self.dur, self.t_out)
        self._update_range()

    def _trim(self):
        if self.t_in <= 0.05 and self.t_out >= self.dur - 0.05:
            QMessageBox.information(self, "修剪", "請先拖曳時間軸，按「設為開頭」「設為結尾」選出要保留的片段。")
            return
        base, ext = os.path.splitext(self.path)
        dst = base + "_修剪" + ext
        n = 2
        while os.path.exists(dst):
            dst = "%s_修剪%d%s" % (base, n, ext)
            n += 1
        self.trim_btn.setEnabled(False)
        self.prog.setValue(0)
        self.prog.show()
        self.worker = TrimWorker(self.path, dst, self.t_in, self.t_out)
        self.worker.progress.connect(self.prog.setValue)
        self.worker.done.connect(self._trim_done)
        self.worker.start()

    def _trim_done(self, path, err):
        self.trim_btn.setEnabled(True)
        self.prog.hide()
        if err:
            QMessageBox.warning(self, "修剪失敗", err)
            return
        self.changed.emit()
        QMessageBox.information(self, "修剪完成", "已另存為：\n" + os.path.basename(path))
        FinishDialog.open_for(path, self.parent())
        self.close()

    def _rename(self):
        new = self.name.text().strip()
        bad = '\\/:*?"<>|'
        if not new or any(c in new for c in bad):
            QMessageBox.warning(self, "檔名", '檔名不能空白，也不能含有 \\ / : * ? " < > |')
            return
        dst = os.path.join(os.path.dirname(self.path), new + os.path.splitext(self.path)[1])
        if dst == self.path:
            return
        if os.path.exists(dst):
            QMessageBox.warning(self, "檔名", "已經有同名的檔案了。")
            return
        try:
            os.rename(self.path, dst)
        except OSError as e:
            QMessageBox.warning(self, "重新命名失敗", str(e))
            return
        self.path = dst
        self.setWindowTitle("錄影完成 — " + os.path.basename(dst))
        self._update_meta()
        self.changed.emit()
        Toast("已重新命名")

    def _folder(self):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(self.path)])

    def _copy(self):
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(self.path)])
        QGuiApplication.clipboard().setMimeData(md)
        Toast("已複製檔案，可直接貼到資料夾、LINE 或 Classroom")

    def _delete(self):
        if QMessageBox.question(self, "刪除", "確定要刪除這個錄影檔嗎？\n（會移到資源回收筒）") != QMessageBox.Yes:
            return
        if not send_to_recycle_bin(self.path):
            try:
                os.remove(self.path)
            except OSError as e:
                QMessageBox.warning(self, "刪除失敗", str(e))
                return
        self.changed.emit()
        self.close()

    @staticmethod
    def open_for(path, parent, note=""):
        d = FinishDialog(path, parent, note)
        if parent is not None and hasattr(parent, "refresh_recent"):
            d.changed.connect(parent.refresh_recent)
        d.show()
        d.raise_()
        d.activateWindow()
        return d


def send_to_recycle_bin(path):
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", HANDLE), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", HANDLE), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0"
    op.fFlags = 0x0040 | 0x0010 | 0x0400 | 0x0004  # ALLOWUNDO | NOCONFIRMATION | NOERRORUI | SILENT
    try:
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(path)
    except Exception:
        return False


# ====================================================================== 主視窗
class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, cb):
        super().__init__()
        self.cb = cb

    def nativeEventFilter(self, etype, message):
        try:
            if bytes(etype) == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    QTimer.singleShot(0, lambda h=int(msg.wParam): self.cb(h))
                    return True, 0
        except Exception:
            pass
        return False, 0


class MainWindow(QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.setObjectName("root")
        self.setWindowTitle("%s %s" % (APP_NAME, APP_VER))
        self.setWindowIcon(app_icon())
        self.rec = None
        self.counting = None
        self.restart_after = False
        self.bubble = None
        self.draw = None
        self.frame = RegionFrame()
        self.frame.changed.connect(self._frame_changed)
        self.bar = ControlBar()
        self.bar.act.connect(self._bar_action)
        self.select_mgr = None
        self.thumbs = {}
        self._build()
        self._populate_devices()
        self._populate_modes()
        self._restore_mode()
        self.tick = QTimer(self, interval=250, timeout=self._tick)
        self.hk_filter = HotkeyFilter(self._on_hotkey)
        QApplication.instance().installNativeEventFilter(self.hk_filter)
        self._register_hotkeys()
        self._tray()
        QGuiApplication.instance().screenAdded.connect(lambda s: self._populate_modes())
        QGuiApplication.instance().screenRemoved.connect(lambda s: self._populate_modes())
        QTimer.singleShot(100, self.refresh_recent)

    # ---------- 介面
    def _build(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.tbtn = {}

        def big(key, icon, text, fn, checkable=False, obj=None, color=WHITE):
            b = QToolButton()
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(glyph_icon(icon, color, 28))
            b.setIconSize(QSize(28, 28))
            b.setText(text)
            b.setCheckable(checkable)
            b.setFixedSize(78, 70)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            self.tbtn[key] = b
            top.addWidget(b)
            return b
        big("rec", "rec", "錄影", self.toggle_record, obj="recbtn")
        big("pause", "pause", "暫停", self.toggle_pause).setEnabled(False)
        big("shot", "shot", "截圖", self.screenshot)
        top.addSpacing(6)
        big("region", "region", "選取範圍", self.select_region)
        big("cam", "cam", "攝影機", lambda: self.toggle_camera(), checkable=True)
        big("draw", "pen", "畫筆", self.toggle_draw, checkable=True)
        top.addStretch()
        big("folder", "folder", "資料夾", self.open_folder)
        big("gear", "gear", "設定", self.open_settings)
        v.addLayout(top)

        card = QFrame()
        card.setObjectName("card")
        g = QGridLayout(card)
        g.setContentsMargins(14, 12, 14, 12)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)

        def lab(icon, text):
            w = QWidget()
            w.setStyleSheet("background:transparent;")
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            ic = QLabel()
            ic.setPixmap(glyph_icon(icon, YELLOW, 18).pixmap(18, 18))
            h.addWidget(ic)
            h.addWidget(QLabel(text))
            return w
        self.mode = QComboBox()
        self.mode.activated.connect(self._mode_activated)
        g.addWidget(lab("screen", "錄影範圍"), 0, 0)
        g.addWidget(self.mode, 0, 1, 1, 3)
        self.mic_on = QCheckBox()
        self.mic_on.setChecked(self.cfg["mic_on"])
        self.mic_on.toggled.connect(self._audio_changed)
        self.mic = QComboBox()
        self.mic.activated.connect(self._audio_changed)
        g.addWidget(lab("mic", "麥克風"), 1, 0)
        g.addWidget(self.mic_on, 1, 1)
        g.addWidget(self.mic, 1, 2, 1, 2)
        self.sys_on = QCheckBox("錄進電腦播放的聲音（影片、簡報音效）")
        self.sys_on.setChecked(self.cfg["sys_on"])
        self.sys_on.toggled.connect(self._audio_changed)
        g.addWidget(lab("speaker", "系統聲音"), 2, 0)
        g.addWidget(self.sys_on, 2, 1, 1, 3)
        self.cam = QComboBox()
        self.cam.activated.connect(self._cam_changed)
        g.addWidget(lab("cam", "攝影機"), 3, 0)
        g.addWidget(self.cam, 3, 1, 1, 3)
        g.setColumnStretch(3, 1)
        g.setColumnMinimumWidth(1, 22)
        v.addWidget(card)

        st = QHBoxLayout()
        self.status = QLabel("就緒")
        self.status.setObjectName("status")
        st.addWidget(self.status)
        st.addStretch()
        self.hk_label = QLabel()
        self.hk_label.setObjectName("muted")
        st.addWidget(self.hk_label)
        v.addLayout(st)

        rh = QHBoxLayout()
        t = QLabel("最近的錄影")
        t.setObjectName("title")
        rh.addWidget(t)
        rh.addStretch()
        rb = QToolButton()
        rb.setIcon(glyph_icon("restart", WHITE, 16))
        rb.setToolTip("重新整理")
        rb.setFixedSize(30, 28)
        rb.clicked.connect(self.refresh_recent)
        rh.addWidget(rb)
        v.addLayout(rh)
        self.recent = QListWidget()
        self.recent.setIconSize(QSize(96, 54))
        self.recent.setSpacing(2)
        self.recent.itemDoubleClicked.connect(lambda it: FinishDialog.open_for(it.data(Qt.UserRole), self))
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        v.addWidget(self.recent, 1)
        foot = QLabel(COPYRIGHT)
        foot.setObjectName("muted")
        foot.setAlignment(Qt.AlignCenter)
        v.addWidget(foot)
        self.resize(700, 600)
        self.setMinimumSize(640, 480)

    def showEvent(self, e):
        exclude_from_capture(self)

    def _populate_devices(self):
        self.mic.clear()
        mics = list_mics()
        if not mics:
            self.mic.addItem("（找不到麥克風）", "")
        for m in mics:
            self.mic.addItem(m, m)
        want = self.cfg["mic"]
        if not want and sc is not None:
            try:
                want = sc.default_microphone().name
            except Exception:
                want = ""
        i = self.mic.findData(want)
        self.mic.setCurrentIndex(max(0, i))
        self.cfg["mic"] = self.mic.currentData() or ""
        self.mic.setEnabled(self.mic_on.isChecked())
        self.cam.clear()
        self.cam.addItem("（不使用攝影機）", "")
        for c in list_cameras():
            self.cam.addItem(c, c)
        i = self.cam.findData(self.cfg["cam"])
        self.cam.setCurrentIndex(i if i > 0 else (1 if self.cam.count() > 1 else 0))

    def _populate_modes(self):
        cur = self.mode.currentData() if self.mode.count() else self.cfg["mode"]
        self.mode.clear()
        for i, s in enumerate(QGuiApplication.screens()):
            r = screen_native_rect(s)
            self.mode.addItem(glyph_icon("screen", WHITE, 16),
                              "全螢幕：螢幕 %d（%d × %d）%s" % (i + 1, r[2], r[3],
                                                              "　主螢幕" if s is QGuiApplication.primaryScreen() else ""),
                              "screen:%d" % i)
        if len(QGuiApplication.screens()) > 1:
            r = virtual_rect()
            self.mode.addItem(glyph_icon("screen", WHITE, 16), "所有螢幕（%d × %d）" % (r[2], r[3]), "all")
        self.mode.addItem(glyph_icon("region", WHITE, 16), "自訂範圍（顯示錄影框，可拖曳調整）", "region")
        self.mode.insertSeparator(self.mode.count())
        for w, h in ((1920, 1080), (1280, 720), (854, 480), (640, 480)):
            self.mode.addItem("　固定大小 %d × %d" % (w, h), "fixed:%dx%d" % (w, h))
        self.mode.insertSeparator(self.mode.count())
        self.mode.addItem(glyph_icon("mic", WHITE, 16), "僅錄音（不錄畫面，存成 m4a）", "audio")
        i = self.mode.findData(cur)
        self.mode.setCurrentIndex(max(0, i))

    def _restore_mode(self):
        m = self.cfg["mode"]
        if m == "region" and self.cfg["region"]:
            self.frame.set_phys(self.cfg["region"])
        i = self.mode.findData(m)
        self.mode.setCurrentIndex(max(0, i))
        self._apply_mode()

    def _mode_activated(self, _i=None):
        d = self.mode.currentData()
        if d and d.startswith("fixed:"):
            w, h = map(int, d[6:].split("x"))
            s = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
            nx, ny, nw, nh = screen_native_rect(s)
            w, h = min(w, nw), min(h, nh)
            self.frame.set_phys((nx + (nw - w) // 2, ny + (nh - h) // 2, w, h))
            self.mode.setCurrentIndex(self.mode.findData("region"))
        elif d == "region" and not self.cfg["region"] and not self.frame.isVisible():
            s = QGuiApplication.primaryScreen()
            nx, ny, nw, nh = screen_native_rect(s)
            w, h = min(1280, nw), min(720, nh)
            self.frame.set_phys((nx + (nw - w) // 2, ny + (nh - h) // 2, w, h))
        self._apply_mode()

    def _apply_mode(self):
        d = self.mode.currentData()
        self.cfg["mode"] = d
        if d == "region":
            self.frame.show()
            self.cfg["region"] = list(self.frame.phys())
        else:
            self.frame.hide()
        self.tbtn["shot"].setEnabled(d != "audio")
        self._update_status_idle()

    def _frame_changed(self):
        if self.frame.isVisible() and not self.frame.recording:
            self.cfg["region"] = list(self.frame.phys())
            self._update_status_idle()

    def _audio_changed(self, *_):
        if self.rec:   # 錄影中：先問再切換，而且只管這一次，不改設定
            for k, box in (("mic", self.mic_on), ("sys", self.sys_on)):
                if box.isChecked() != self.rec.is_live(k):
                    self._sync_audio()
                    self.ask_audio(k, self)
                    return
            return
        self.cfg["mic_on"] = self.mic_on.isChecked()
        self.cfg["mic"] = self.mic.currentData() or ""
        self.cfg["sys_on"] = self.sys_on.isChecked()
        self.mic.setEnabled(self.mic_on.isChecked())
        self.cfg.save()

    def ask_audio(self, k, near):
        r = self.rec
        if not r or r._frozen is not None:
            return
        on, other = not r.is_live(k), r.is_live("sys" if k == "mic" else "mic")
        if on:
            t = "打開後，你和旁邊的聲音都會錄進去。" if k == "mic" else "打開後，電腦播放的聲音會錄進去。"
        elif not other:
            t = "兩種聲音都關掉，接下來會完全沒有聲音。"
        else:
            t = "關掉後，你講的話不會錄進去。" if k == "mic" else "關掉後，電腦播放的聲音不會錄進去。"
        verb = "打開" if on else "關掉"
        AskBox("正在錄影，要%s%s嗎？" % (verb, AUDIO_NAME[k]), t, verb, "不要變更",
               lambda: self._set_audio(r, k, on), near)

    def _set_audio(self, r, k, on):
        if self.rec is not r or r._frozen is not None:
            return
        try:
            r.set_live(k, on)
        except Exception as e:
            Toast("%s沒有打開：%s" % (AUDIO_NAME[k], e), self.bar.screen())
        self.voice = self.hush = 0
        self.told.discard("voice")
        self._sync_audio()

    def _sync_audio(self):
        r = self.rec
        for k, box in (("mic", self.mic_on), ("sys", self.sys_on)):
            box.blockSignals(True)
            box.setChecked(r.is_live(k) if r else bool(self.cfg[k + "_on"]))
            box.blockSignals(False)
        self.mic.setEnabled(not r and self.mic_on.isChecked())
        if r:
            self.bar.set_audio(r.is_live("mic"), r.is_live("sys"))

    def _watch_audio(self, r):
        """麥克風關著卻一直講話、開著卻沒聲音、裝置中途斷線：各提醒一次。"""
        for s in r.sources + r.pending:
            if s.err is not None and id(s) not in self.told:
                self.told.add(id(s))
                r.audio_warn.append("%s起%s中斷" % (fmt_time(r.elapsed()), AUDIO_NAME[s.label]))
                Toast("%s中斷了，聲音沒有錄進去" % AUDIO_NAME[s.label], self.bar.screen())
                self._sync_audio()
        m, y = r.source("mic"), r.source("sys")
        mp, yp = (m.pop_peak() if m else 0.0), (y.pop_peak() if y else 0.0)
        if m is None or r.paused:
            return
        if m.muted:
            self.voice = self.voice + 1 if mp > 0.05 and yp < 0.01 else max(0, self.voice - 0.5)
            if self.voice >= 7 and "voice" not in self.told:
                self.told.add("voice")
                Toast("麥克風還關著，你講的話沒有錄進去", self.bar.screen())
        else:
            self.hush = self.hush + 1 if mp < 0.0005 else 0
            if self.hush >= 80 and "hush" not in self.told:
                self.told.add("hush")
                Toast("20 秒沒收到麥克風的聲音，請檢查麥克風", self.bar.screen())

    def _cam_changed(self, *_):
        self.cfg["cam"] = self.cam.currentData() or ""
        if self.bubble and self.bubble.isVisible():
            if self.cfg["cam"]:
                self.bubble.start(self.cfg["cam"])
            else:
                self.bubble.close_bubble()

    def _update_status_idle(self):
        if self.rec or self.counting:
            return
        r = self.current_rect()
        if r is None:
            self.status.setText("就緒　·　僅錄音")
        else:
            self.status.setText("就緒　·　%d × %d　·　%d fps　·　存到：%s" %
                                (r[2] - r[2] % 2, r[3] - r[3] % 2, self.cfg["fps"],
                                 self._short_dir()))

    def _short_dir(self):
        d = os.path.normpath(self.cfg["out_dir"])
        return "桌面" if d == os.path.normpath(desktop_dir()) else d

    def current_rect(self):
        d = self.mode.currentData() or "screen:0"
        if d == "audio":
            return None
        if d == "all":
            return virtual_rect()
        if d == "region":
            return self.frame.phys()
        scr = QGuiApplication.screens()
        try:
            return screen_native_rect(scr[int(d.split(":")[1])])
        except Exception:
            return screen_native_rect(QGuiApplication.primaryScreen())

    def rect_screen(self, r):
        if r is None:
            return QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        return screen_of_phys(r[0] + r[2] // 2, r[1] + r[3] // 2)

    # ---------- 熱鍵／系統匣
    def _register_hotkeys(self):
        hwnd = HANDLE(int(self.winId()))
        for i in (1, 2, 3):
            user32.UnregisterHotKey(hwnd, i)
        fails = []
        for i, key in ((1, "hk_rec"), (2, "hk_pause"), (3, "hk_shot")):
            if not user32.RegisterHotKey(hwnd, i, MOD_NOREPEAT, vk_of(self.cfg[key])):
                fails.append(self.cfg[key])
        self.hk_label.setText("熱鍵　錄影／停止 %s　暫停 %s　截圖 %s" %
                              (self.cfg["hk_rec"], self.cfg["hk_pause"], self.cfg["hk_shot"]))
        if fails:
            self.hk_label.setText(self.hk_label.text() + "　（%s 被其他程式佔用）" % "、".join(fails))

    def _on_hotkey(self, hid):
        if hid == 1:
            self.toggle_record()
        elif hid == 2:
            self.toggle_pause()
        elif hid == 3:
            self.screenshot()

    def _tray(self):
        self.tray = QSystemTrayIcon(app_icon(64), self)
        m = QMenu()
        self.tray_rec = m.addAction("開始錄影", self.toggle_record)
        m.addAction("暫停／繼續", self.toggle_pause)
        m.addAction("截圖", self.screenshot)
        m.addSeparator()
        m.addAction("顯示主視窗", self.show_main)
        m.addAction("結束", self.close)
        self.tray.setContextMenu(m)
        self.tray.setToolTip("%s %s" % (APP_NAME, APP_VER))
        self.tray.activated.connect(lambda r: self.show_main() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def show_main(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ---------- 範圍選取
    def select_region(self):
        if self.rec or self.counting or self.select_mgr:
            return
        self.hide()
        QTimer.singleShot(180, self._start_select)

    def _start_select(self):
        self.select_mgr = SelectManager()
        self.select_mgr.done.connect(self._select_done)

    def _select_done(self, rect):
        self.select_mgr = None
        self.show_main()
        if rect and rect[2] >= 16 and rect[3] >= 16:
            self.frame.set_phys(rect)
            self.mode.setCurrentIndex(self.mode.findData("region"))
            self._apply_mode()
            QTimer.singleShot(50, self._frame_changed)

    # ---------- 錄影
    def toggle_record(self):
        if self.counting:
            return
        if self.rec:
            self.stop_record()
        else:
            self.start_flow()

    def start_flow(self):
        if self.select_mgr:
            return
        rect = self.current_rect()
        if rect is not None and (rect[2] < 16 or rect[3] < 16):
            QMessageBox.warning(self, APP_NAME, "錄影範圍太小了。")
            return
        self.cfg.save()
        if self.cfg["hide_main"]:
            self.showMinimized()
        if self.cfg["countdown"]:
            if rect is None:
                s = self.rect_screen(None)
                nx, ny, nw, nh = screen_native_rect(s)
                c = (nx + nw // 2, ny + nh // 2)
            else:
                c = (rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
            self.counting = Countdown(c)
            self.counting.done.connect(lambda ok: self._count_done(ok, rect))
            self.status.setText("倒數中…")
        else:
            self.begin_record(rect)

    def _count_done(self, ok, rect):
        self.counting = None
        if ok:
            QTimer.singleShot(60, lambda: self.begin_record(rect))
        else:
            self.show_main()
            self._update_status_idle()

    def begin_record(self, rect):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = ".m4a" if rect is None else ".mp4"
        path = os.path.join(self.cfg["out_dir"], ("錄音_" if rect is None else "錄影_") + stamp + ext)
        rec = Recorder(self.cfg, rect, path)
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            rec.start()
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.show_main()
            QMessageBox.warning(self, "無法開始錄影", str(e))
            return
        QApplication.restoreOverrideCursor()
        rec.finished.connect(self._rec_finished)
        self.rec = rec
        self.restart_after = False
        self.voice, self.hush, self.told = 0, 0, set()
        self._sync_audio()
        scr = self.rect_screen(rect)
        self.bar.set_paused(False)
        rec.cam0 = bool(self.bubble and self.bubble.isVisible())
        self.bar.btns["cam"].setChecked(rec.cam0)
        self.bar.set_fx(rec.fx, rect is not None)
        self.bar.btns["shot"].setEnabled(rect is not None)
        self.bar.btns["draw"].setEnabled(rect is not None)
        self.bar.place(scr)
        self.bar.show()
        if self.cfg["mode"] == "region":
            self.frame.set_recording(True, "● 錄影中")
        self.tbtn["rec"].setProperty("recording", True)
        self.tbtn["rec"].setText("停止")
        self.tbtn["rec"].setIcon(glyph_icon("stop", WHITE, 28))
        self.tbtn["rec"].style().polish(self.tbtn["rec"])
        self.tbtn["pause"].setEnabled(True)
        self.tbtn["region"].setEnabled(False)
        self.mode.setEnabled(False)
        self.tray_rec.setText("停止錄影")
        self.tick.start()
        self._tick()
        if not rec.is_live("mic"):
            Toast("麥克風關著，不會錄到你的聲音" if rec.is_live("sys") else "現在沒有錄任何聲音", scr)

    def toggle_pause(self):
        if not self.rec:
            return
        if self.rec.paused:
            self.rec.resume()
        else:
            self.rec.pause()
        p = self.rec.paused
        self.bar.set_paused(p)
        self.tbtn["pause"].setText("繼續" if p else "暫停")
        self.tbtn["pause"].setIcon(glyph_icon("play" if p else "pause", WHITE, 28))
        self._tick()

    def stop_record(self, cancel=False):
        if not self.rec:
            return
        self.tick.stop()
        AskBox.dismiss()
        self.status.setText("取消中…" if cancel else "儲存中…")
        self.bar.time.setText("儲存中…")
        for b in self.bar.btns.values():
            b.setEnabled(False)
        self._end_draw()
        self.rec.stop(cancel)

    def _rec_finished(self, path, err):
        note = self.rec.gap_note() if self.rec else ""
        cam0 = self.rec.cam0 if self.rec else False
        self.rec = None
        AskBox.dismiss()
        self._sync_audio()
        self.bar.hide()
        for b in self.bar.btns.values():
            b.setEnabled(True)
        # 錄影中關掉或臨時打開的頭像，錄完（或重錄前）恢復成原本的樣子
        if bool(self.bubble and self.bubble.isVisible()) != cam0 and (not cam0 or self.cam.currentData()):
            self.toggle_camera()
        self.frame.set_recording(False)
        rb = self.tbtn["rec"]
        rb.setProperty("recording", False)
        rb.setText("錄影")
        rb.setIcon(glyph_icon("rec", WHITE, 28))
        rb.style().polish(rb)
        self.tbtn["pause"].setEnabled(False)
        self.tbtn["pause"].setText("暫停")
        self.tbtn["pause"].setIcon(glyph_icon("pause", WHITE, 28))
        self.tbtn["region"].setEnabled(True)
        self.mode.setEnabled(True)
        self.tray_rec.setText("開始錄影")
        self._update_status_idle()
        if self.restart_after:
            self.restart_after = False
            self.start_flow()
            return
        self.show_main()
        if err:
            QMessageBox.warning(self, "錄影發生問題", err + ("\n\n已盡量保存的檔案：" + path if path else ""))
        if path:
            self.refresh_recent()
            FinishDialog.open_for(path, self, note)

    def _tick(self):
        r = self.rec
        if not r:
            return
        self._watch_audio(r)
        if r.error and r._frozen is None:   # 錄影自己中斷了（例如磁碟滿）：馬上收尾存檔，不要讓人以為還在錄
            self.stop_record()
            return
        t = fmt_time(r.elapsed())
        txt = ("⏸ 暫停　" if r.paused else "") + t
        self.bar.time.setText(t)
        self.bar.level.setValue(int(min(1.0, r.mic_level() * 1.5) * 100))
        self.status.setText(("暫停中　" if r.paused else "● 錄影中　") + t + "　·　" + fmt_size(r.size()))
        if self.frame.recording:
            self.frame.set_recording(True, ("⏸ 暫停 " if r.paused else "● REC ") + t)
        self.tray.setToolTip("錄影中 " + txt)

    def _bar_action(self, key):
        if key == "stop":
            self.stop_record()
        elif key == "pause":
            self.toggle_pause()
        elif key == "restart":
            self.ask_drop(True)
        elif key == "delete":
            self.ask_drop(False)
        elif key in ("mic", "sys"):
            self.ask_audio(key, self.bar)
        elif key == "draw":
            self.toggle_draw()
        elif key == "cam":
            self.toggle_camera()
        elif key in ("clicks", "halo"):
            if self.rec:
                self.rec.fx[key] = not self.rec.fx[key]
                self.bar.set_fx(self.rec.fx, self.rec.rect is not None)
        elif key == "shot":
            self.screenshot()
        elif self.draw is not None:
            if key.startswith("color:"):
                self.draw.color = QColor(key[6:])
                self.draw.highlighter = False
                self.bar.btns["hl"].setChecked(False)
            elif key == "hl":
                self.draw.highlighter = self.bar.btns["hl"].isChecked()
            elif key == "fade":
                self.draw.fade = self.bar.btns["fade"].isChecked()
                self.cfg["fade"] = self.draw.fade
            elif key == "undo":
                self.draw.undo()
            elif key == "clear":
                self.draw.clear()

    def ask_drop(self, again):
        r = self.rec
        if not r:
            return

        def go():
            if self.rec is r and r._frozen is None:
                self.restart_after = again
                self.stop_record(cancel=True)
        AskBox("要捨棄目前的錄影，重新開始嗎？" if again else "要取消並刪除目前的錄影嗎？",
               "已經錄了 %s，刪除後不能復原。" % fmt_time(r.elapsed()), "重錄" if again else "刪除", "繼續錄影", go, self.bar)

    # ---------- 畫筆
    def toggle_draw(self):
        if self.draw is not None and self.draw.active:
            self._end_draw()
            return
        rect = self.current_rect() if self.rec is None else self.rec.rect
        scr = self.rect_screen(rect)
        if self.draw is None or self.draw.screen() is not scr:
            if self.draw is not None:
                self.draw.close()
            self.draw = DrawOverlay(scr)
            self.draw.on_escape = self._end_draw
            self.draw.fade = bool(self.cfg["fade"])
            self.bar.btns["fade"].setChecked(self.draw.fade)
        self.draw.set_active(True)
        self.bar.show_draw_tools(True)
        self.tbtn["draw"].setChecked(True)
        if not self.rec:
            self.bar.set_fx({}, False)
            self.bar.place(scr)
            self.bar.show()
            self.bar.time.setText("畫筆")
        self.bar.raise_()
        if self.bubble and self.bubble.isVisible():
            self.bubble.raise_()

    def _end_draw(self):
        if self.draw is not None:
            self.draw.clear()
            self.draw.set_active(False)
            self.draw.hide()
        self.bar.show_draw_tools(False)
        self.tbtn["draw"].setChecked(False)
        if not self.rec:
            self.bar.hide()

    # ---------- 攝影機
    def toggle_camera(self, sure=False):
        if self.bubble and self.bubble.isVisible():
            self.bubble.close_bubble()
            return
        r = self.rec
        if r and not r.cam0 and not sure:   # 原本沒打算露臉的錄影，打開前先問
            self._cam_ui(False)
            if r._frozen is None:
                AskBox("正在錄影，要打開頭像嗎？", "打開後，攝影機拍到的你會錄進影片。", "打開", "不要變更",
                       lambda: self.rec is r and r._frozen is None and self.toggle_camera(True), self.bar)
            return
        name = self.cam.currentData()
        if not name:
            if self.cam.count() <= 1:
                QMessageBox.information(self, "攝影機", "找不到攝影機。")
            else:
                self.cam.setCurrentIndex(1)
                name = self.cam.currentData()
                self.cfg["cam"] = name
        if not name:
            self._cam_ui(False)
            return
        if self.bubble is None:
            self.bubble = CameraBubble(self.cfg)
            self.bubble.closed.connect(lambda: self._cam_ui(False))
        self.bubble.start(name)
        self._cam_ui(True)

    def _cam_ui(self, on):
        self.tbtn["cam"].setChecked(on)
        self.bar.btns["cam"].setChecked(on)

    # ---------- 截圖
    def screenshot(self):
        r = self.current_rect()
        if r is None:
            return
        try:
            img = grab_qimage(r)
        except Exception as e:
            QMessageBox.warning(self, "截圖失敗", str(e))
            return
        os.makedirs(self.cfg["out_dir"], exist_ok=True)
        path = os.path.join(self.cfg["out_dir"], "截圖_%s.png" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        img.save(path)
        QGuiApplication.clipboard().setImage(img)
        Toast("已截圖並複製到剪貼簿：" + os.path.basename(path), self.rect_screen(r))

    # ---------- 其他
    def open_folder(self):
        os.makedirs(self.cfg["out_dir"], exist_ok=True)
        os.startfile(self.cfg["out_dir"])

    def open_settings(self):
        d = SettingsDialog(self.cfg, self)
        if d.exec():
            self._register_hotkeys()
            self._update_status_idle()
            self.refresh_recent()

    def refresh_recent(self):
        d = self.cfg["out_dir"]
        try:
            files = [os.path.join(d, f) for f in os.listdir(d)
                     if f.lower().endswith((".mp4", ".m4a")) and (f.startswith(("錄影", "錄音")) or "_修剪" in f)]
        except OSError:
            files = []
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        files = files[:30]
        self.recent.clear()
        if not files:
            it = QListWidgetItem("還沒有錄影。按「錄影」或 %s 開始！" % self.cfg["hk_rec"])
            it.setFlags(Qt.NoItemFlags)
            self.recent.addItem(it)
            return
        todo = []
        for p in files:
            it = QListWidgetItem(self._recent_text(p, None))
            it.setData(Qt.UserRole, p)
            if p in self.thumbs:
                img, info = self.thumbs[p]
                it.setText(self._recent_text(p, info))
                it.setIcon(self._thumb_icon(img, info))
            else:
                it.setIcon(self._thumb_icon(QImage(), None))
                todo.append(p)
            self.recent.addItem(it)
        if todo:
            self._tw = ThumbWorker(todo)
            self._tw.ready.connect(self._thumb_ready)
            self._tw.start()

    def _recent_text(self, p, info):
        try:
            st = os.stat(p)
        except OSError:
            return os.path.basename(p)
        when = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%m/%d %H:%M")
        dur = fmt_time(info["duration"]) if info else "…"
        return "%s\n%s　·　%s　·　%s" % (os.path.basename(p), dur, fmt_size(st.st_size), when)

    def _thumb_icon(self, img, info):
        pm = QPixmap(192, 108)
        pm.fill(QColor(GRAY))
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if img is not None and not img.isNull():
            s = img.scaled(192, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage((192 - s.width()) // 2, (108 - s.height()) // 2, s)
        else:
            p.setPen(QColor(YELLOW))
            f = QFont(icon_family())
            f.setPixelSize(40)
            p.setFont(f)
            p.drawText(pm.rect(), Qt.AlignCenter, G["mic"] if info and not info["has_video"] else G["cam"])
        p.end()
        return QIcon(pm)

    def _thumb_ready(self, p, img, info):
        self.thumbs[p] = (img, info)
        for i in range(self.recent.count()):
            it = self.recent.item(i)
            if it.data(Qt.UserRole) == p:
                it.setIcon(self._thumb_icon(img, info))
                it.setText(self._recent_text(p, info))

    def _recent_menu(self, pos):
        it = self.recent.itemAt(pos)
        if not it or not it.data(Qt.UserRole):
            return
        p = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("播放", lambda: os.startfile(p))
        m.addAction("預覽／修剪／改名…", lambda: FinishDialog.open_for(p, self))
        m.addAction("在資料夾中顯示", lambda: subprocess.Popen(["explorer", "/select,", os.path.normpath(p)]))
        m.addSeparator()

        def rm():
            if QMessageBox.question(self, "刪除", "確定刪除「%s」？\n（會移到資源回收筒）" % os.path.basename(p)) == QMessageBox.Yes:
                if not send_to_recycle_bin(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                self.refresh_recent()
        m.addAction("刪除", rm)
        m.exec(self.recent.mapToGlobal(pos))

    def closeEvent(self, e):
        if self.rec:
            if QMessageBox.question(self, APP_NAME, "正在錄影中，要停止並儲存後結束嗎？") != QMessageBox.Yes:
                e.ignore()
                return
            rec = self.rec
            rec.stop()
            t = time.time()
            while rec.stop_ev.is_set() is False or any(th.is_alive() for th in rec.threads):
                QApplication.processEvents()
                if time.time() - t > 10:
                    break
                time.sleep(0.02)
            time.sleep(0.3)
        hwnd = HANDLE(int(self.winId()))
        for i in (1, 2, 3):
            user32.UnregisterHotKey(hwnd, i)
        if self.bubble:
            self.bubble.stop()
            self.bubble.close()
        for w in (self.frame, self.bar, self.draw):
            if w is not None:
                w.close()
        self.cfg.save()
        self.tray.hide()
        e.accept()
        QApplication.instance().quit()


# ====================================================================== 測試用（命令列）
def _selftest(seconds, out):
    """python screen_recorder.py --selftest 3 out.mp4：不開介面直接錄主螢幕。"""
    app = QApplication.instance() or QApplication(sys.argv)
    cfg = Config.load()
    list_cameras()  # 比照介面啟動流程（v1 錄成靜音的元兇），確保聲音仍錄得到
    rect = screen_native_rect(QGuiApplication.primaryScreen())
    rec = Recorder(cfg, rect, os.path.abspath(out))
    res = {}
    rec.finished.connect(lambda p, e: (res.update(path=p, err=e), app.quit()))
    rec.start()
    QTimer.singleShot(int(seconds * 1000), rec.stop)
    app.exec()
    print(json.dumps(dict(res, dropped=rec.dropped, encoder=getattr(rec, "encoder", "")), ensure_ascii=False))


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--selftest":
        _selftest(float(sys.argv[2]), sys.argv[3])
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mingdao.ScreenRecorder.v5")
    except Exception:
        pass
    av.logging.set_level(av.logging.ERROR)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(build_qss())
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())
    cfg = Config.load()
    w = MainWindow(cfg)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
