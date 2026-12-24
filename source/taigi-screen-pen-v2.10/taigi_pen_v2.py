# -*- coding: utf-8 -*-
"""
台語螢幕畫筆 Taigi Screen Pen v2.10
著作權所有 (c) 2026 詹宗龍（臺中明道中學）
本程式是自由軟體，依 GNU Affero 通用公共授權條款 第 3 版（AGPL-3.0-only）授權，可自由使用、修改、散布；
不附任何擔保。授權全文見同資料夾的 LICENSE。
SPDX-License-Identifier: AGPL-3.0-only

在任何畫面上直接畫重點：自由畫筆、螢光筆、直線、箭頭、方框、圓框、文字（臺羅數字調自動轉調符）、
打勾打叉、聲調章（本調→變調）、編號章、雷射筆、聚光燈、放大鏡、框選放大、白板／四線三格。
v2.0：PDF 授課——開啟 PDF 講義翻頁上課、每頁各自畫記，標記可存回 PDF（之後再開仍可修改），
並可插入空白頁／四線三格頁／其他 PDF、旋轉、移動、刪除頁面，以及白色遮蓋（挖空答案）。
v2.1：PDF 講義中按住空白鍵拖曳＝抓手，整頁（含標記）一起移動；只點一下空白鍵仍是下一頁。
v2.2：移動標記（移動工具，或任何工具中按住 Ctrl 拖曳）；只重畫有變動的區域、背景快取，減少卡頓。
v2.3：修正「畫面定格」：對話框（是否儲存、開檔、存檔…）被壓在置頂的全螢幕畫布底下看不到，
      現在跳對話框前先暫時取消畫布置頂；全域快捷鍵改到事件迴圈外再處理。
v2.4：選取標記後拖曳四角控制點調整大小（文字、章等比例；框、線、筆跡可自由拉，Shift 鎖比例）；Delete 刪除選取的標記。
v2.5：貼上圖片（Ctrl+V 貼剪貼簿圖片，或把圖片檔拖進畫面）；圖片可移動、縮放（預設鎖比例，Shift 自由拉）、刪除，並可存進 PDF。
v2.6：工具列「貼上臺羅拼音表」一鍵貼上內建的聲母／韻母／聲調／變調總表圖（tailo_chart.png），貼上後同樣可移動縮放。
v2.7：工具列「開啟 PDF 授課」改為「宗龍的台語課」網站連結（PDF 仍可由背景選單「PDF 講義」、Ctrl+O、系統匣、拖曳開啟）；
      修正用「教育部臺灣閩南語漢字輸入法」在文字框打字時閃退：臺羅轉調、按 Enter 確定、關閉文字框都延到輸入法回呼結束後才做。
v2.8：新增「遮幕」（F5）：滑鼠以下全部遮住，往下移逐行揭示答案；滾輪改成累積滿一格才動一次，
      放大鏡調倍率與提示框只重畫局部，修正觸控板或高解析滾輪連續觸發造成的卡住。
v2.9：「貼上臺羅拼音表」預設貼在畫面左上角，高度約畫面三分之二。
v2.10：工具列「貼圖」改成選擇圖檔後貼上（可一次選多張）；剪貼簿圖片仍用 Ctrl+V 貼上。
"""
import sys
import os
import math
import time
import json
import zlib
import base64
import ctypes
import datetime
from ctypes import wintypes

from PySide6.QtCore import (Qt, QPointF, QRectF, QPoint, QTimer, QSettings, QSize,
                            QAbstractNativeEventFilter, QBuffer, QByteArray, QUrl)
from PySide6.QtGui import (QPainter, QPen, QBrush, QColor, QPainterPath, QPainterPathStroker,
                           QPixmap, QFont, QIcon, QGuiApplication, QCursor, QTransform,
                           QPolygonF, QFontMetricsF, QAction, QImage, QDesktopServices)
from PySide6.QtWidgets import (QApplication, QWidget, QLineEdit, QSystemTrayIcon, QMenu,
                               QToolButton, QGridLayout, QVBoxLayout, QHBoxLayout, QLabel,
                               QComboBox, QCheckBox, QFrame, QSizePolicy, QFileDialog,
                               QMessageBox, QInputDialog)

from tailo import convert_number_tones

APP_NAME = "台語螢幕畫筆"
VERSION = "2.5"

# 黑、黃、白主視覺
BLACK, YELLOW, WHITE, GRAY, LIGHT = "#111111", "#FFD400", "#FFFFFF", "#2A2A2A", "#F5F5F5"

HL_ALPHA = 115                      # 螢光筆透明度
WIDTHS = [2, 4, 8, 14]              # Ctrl+1~4
STAMP_SIZES = [28, 36, 48, 64]      # 打勾、聲調章等章的大小
TEXT_SIZES = [24, 32, 44, 60]       # 文字大小
HL_COLORS = [(230, 30, 40), (255, 212, 0), (30, 170, 60), (30, 100, 230), (255, 255, 255)]
SOLID_COLORS = [(230, 30, 40), (255, 212, 0), (30, 170, 60), (30, 100, 230), (17, 17, 17)]
COLOR_NAMES = ["紅", "黃", "綠", "藍", "白／黑"]

UI_FONT = "Microsoft JhengHei UI"
TEXT_FAMILIES = ["Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei"]

BG_MODES = [("live", "即時畫面"), ("frozen", "凍結畫面"), ("white", "白板"),
            ("black", "黑板"), ("lines", "四線三格"), ("grid", "方格紙"), ("pdf", "PDF 講義")]
PDF_BG = "#3A3A3A"                  # PDF 頁面外的底色
PDF_MARGIN = 12

# 工具：(代號, 名稱, 快捷鍵說明)——右手握滑鼠，快捷鍵全部放在左手區
TOOLS = [
    ("pass", "滑鼠穿透（可操作底下程式，標記保留）", "Q"),
    ("pen", "自由畫筆（實色）", "F"),
    ("eraser", "橡皮擦（擦除單個標記）", "E"),
    ("line", "直線（拖曳時按 Shift 鎖 45°）", "G"),
    ("arrow", "單向箭頭", "D"),
    ("darrow", "雙向箭頭", "Shift+D"),
    ("rect", "空心矩形（拖曳時按 Shift 正方形）", "R"),
    ("frect", "實心／半透明矩形", "Shift+R"),
    ("ellipse", "空心橢圓（拖曳時按 Shift 正圓）", "W"),
    ("fellipse", "實心／半透明橢圓", "Shift+W"),
    ("text", "文字（臺羅數字調自動轉調符）", "T"),
    ("check", "綠色打勾", "C"),
    ("cross", "紅色打叉", "X"),
    ("tone", "聲調章（本調→變調）", "V"),
    ("number", "編號章 ①②③", "Shift+V"),
    ("laser", "雷射筆（軌跡自動消失）", "A"),
    ("zoomrect", "框選放大", "F4"),
    ("move", "移動／縮放標記（點選後拖曳移動、拖四角調大小、Delete 刪除；任何工具中按住 Ctrl 拖曳也可以）", "Ctrl+拖曳"),
]

# 左手鍵盤圖：(按鍵, 單按, Shift+按鍵, 寬度倍數)
KEY_ROWS = [
    [("Esc", "結束", "", 1), ("F1", "說明", "", 1), ("F2", "聚光燈", "", 1), ("F3", "放大鏡", "", 1), ("F4", "框選放大", "回100%", 1), ("F5", "遮幕", "", 1)],
    [("1", "紅", "螢光紅", 1), ("2", "黃", "螢光黃", 1), ("3", "綠", "螢光綠", 1), ("4", "藍", "螢光藍", 1), ("5", "黑", "螢光白", 1)],
    [("Tab", "收合工具列", "", 1.4), ("Q", "滑鼠穿透", "", 1), ("W", "橢圓", "實心橢圓", 1), ("E", "橡皮擦", "全部清除", 1),
     ("R", "矩形", "實心矩形", 1), ("T", "文字", "", 1)],
    [("Caps", "", "", 1.7), ("A", "雷射筆", "", 1), ("S", "螢光筆", "", 1), ("D", "箭頭", "雙向箭頭", 1),
     ("F", "畫筆", "", 1), ("G", "直線", "", 1)],
    [("Shift", "按住＝灰字功能", "", 2.2), ("Z", "復原", "重做", 1), ("X", "打叉", "", 1), ("C", "打勾", "", 1),
     ("V", "聲調章", "編號章", 1), ("B", "白板", "四線三格", 1)],
    [("Ctrl", "", "", 1.4), ("Win", "", "", 1.2), ("Alt", "+1～4 粗細", "", 1.9)],
]
KEY_COLORS = {"1": (230, 30, 40), "2": (255, 212, 0), "3": (30, 170, 60), "4": (30, 100, 230), "5": (17, 17, 17)}
TOOL_NAMES = {t[0]: t[1] for t in TOOLS}


def qc(rgb, a=255):
    return QColor(rgb[0], rgb[1], rgb[2], a)


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ---------------------------------------------------------------- 標記資料
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
IMAGE_MAX_SIDE = 2400               # 貼上的圖片最長邊（存進 PDF 時也不會太大）
TAILO_CHART = "tailo_chart.png"     # 內建臺羅拼音總表（打包時一起放進 exe）
TAILO_CHART_X, TAILO_CHART_Y, TAILO_CHART_H = 0.024, 0.033, 0.664  # 預設位置：左上角，佔畫面高度約三分之二
COURSE_URL = "https://sites.google.com/ms.mingdao.edu.tw/tsiam"


class Shape:
    def __init__(self, kind, color, width, pts, text="", size=0.0, img=None):
        self.img = img              # kind == "image" 時的 QImage
        self.kind = kind
        self.color = QColor(color)
        self.width = float(width)
        self.pts = list(pts)
        self.text = text
        self.size = float(size)


def _arrow_head(p, a, b, w, color):
    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
    L = max(12.0, w * 3.6)
    spread = math.radians(26)
    p1 = QPointF(b.x() - L * math.cos(ang - spread), b.y() - L * math.sin(ang - spread))
    p2 = QPointF(b.x() - L * math.cos(ang + spread), b.y() - L * math.sin(ang + spread))
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([b, p1, p2]))
    p.restore()
    # 線段縮短，避免半透明時線頭露出箭頭外
    back = L * 0.6
    return QPointF(b.x() - back * math.cos(ang), b.y() - back * math.sin(ang))


def _text_font(px, bold=False):
    f = QFont()
    f.setFamilies(TEXT_FAMILIES)
    f.setPixelSize(max(1, int(round(px))))
    f.setBold(bold)
    return f


def _badge_rect(s):
    f = _text_font(s.size * 0.62, True)
    fm = QFontMetricsF(f)
    h = s.size
    w = max(h, fm.horizontalAdvance(s.text) + h * 0.55)
    c = s.pts[0]
    return QRectF(c.x() - w / 2, c.y() - h / 2, w, h), f


def pen_path(pts):
    path = QPainterPath(pts[0])
    if len(pts) < 3:
        for q in pts[1:]:
            path.lineTo(q)
        return path
    for i in range(1, len(pts) - 1):
        mid = (pts[i] + pts[i + 1]) / 2
        path.quadTo(pts[i], mid)
    path.lineTo(pts[-1])
    return path


def draw_shape(p, s):
    k = s.kind
    pen = QPen(s.color, s.width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if k == "pen":
        if len(s.pts) == 1:
            p.setPen(Qt.NoPen)
            p.setBrush(s.color)
            p.drawEllipse(s.pts[0], s.width / 2, s.width / 2)
        else:
            p.drawPath(pen_path(s.pts))
    elif k == "line":
        p.drawLine(s.pts[0], s.pts[1])
    elif k == "arrow":
        end = _arrow_head(p, s.pts[0], s.pts[1], s.width, s.color)
        p.setPen(pen)
        p.drawLine(s.pts[0], end)
    elif k == "darrow":
        e1 = _arrow_head(p, s.pts[0], s.pts[1], s.width, s.color)
        e0 = _arrow_head(p, s.pts[1], s.pts[0], s.width, s.color)
        p.setPen(pen)
        p.drawLine(e0, e1)
    elif k == "cover":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(WHITE))
        p.drawRect(QRectF(s.pts[0], s.pts[1]).normalized())
    elif k == "image":
        if s.img is not None and not s.img.isNull():
            p.save()
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(s.pts[0], s.pts[1]).normalized(), s.img)
            p.restore()
    elif k in ("rect", "frect", "ellipse", "fellipse"):
        r = QRectF(s.pts[0], s.pts[1]).normalized()
        if k.startswith("f"):
            p.setPen(Qt.NoPen)
            p.setBrush(s.color)
        if k.endswith("rect"):
            p.drawRect(r)
        else:
            p.drawEllipse(r)
    elif k == "text":
        f = _text_font(s.size)
        p.setFont(f)
        fm = QFontMetricsF(f)
        p.drawText(QPointF(s.pts[0].x(), s.pts[0].y() + fm.ascent()), s.text)
    elif k == "check":
        c, z = s.pts[0], s.size
        path = QPainterPath(QPointF(c.x() - z * 0.45, c.y() + z * 0.02))
        path.lineTo(QPointF(c.x() - z * 0.1, c.y() + z * 0.38))
        path.lineTo(QPointF(c.x() + z * 0.5, c.y() - z * 0.42))
        p.setPen(QPen(QColor(30, 170, 60), max(4.0, z / 7), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    elif k == "cross":
        c, z = s.pts[0], s.size * 0.4
        p.setPen(QPen(QColor(230, 30, 40), max(4.0, s.size / 7), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x() - z, c.y() - z), QPointF(c.x() + z, c.y() + z))
        p.drawLine(QPointF(c.x() + z, c.y() - z), QPointF(c.x() - z, c.y() + z))
    elif k == "tone":
        r, f = _badge_rect(s)
        p.setPen(QPen(QColor(YELLOW), max(2.0, s.size / 16)))
        p.setBrush(QColor(BLACK))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setFont(f)
        p.setPen(QColor(YELLOW))
        p.drawText(r, Qt.AlignCenter, s.text)
    elif k == "number":
        c, rad = s.pts[0], s.size / 2
        fill = QColor(s.color)
        fill.setAlpha(255)
        p.setPen(QPen(QColor(WHITE), max(2.0, s.size / 16)))
        p.setBrush(fill)
        p.drawEllipse(c, rad, rad)
        light = fill.lightness() > 160
        p.setPen(QColor(BLACK) if light else QColor(WHITE))
        p.setFont(_text_font(s.size * (0.56 if len(s.text) < 2 else 0.46), True))
        p.drawText(QRectF(c.x() - rad, c.y() - rad, rad * 2, rad * 2), Qt.AlignCenter, s.text)


def shape_bounds(s):
    k = s.kind
    if k == "text":
        fm = QFontMetricsF(_text_font(s.size))
        return QRectF(s.pts[0].x(), s.pts[0].y(), fm.horizontalAdvance(s.text), fm.height())
    if k == "tone":
        return _badge_rect(s)[0]
    if k in ("check", "cross", "number"):
        z = s.size / 2
        return QRectF(s.pts[0].x() - z, s.pts[0].y() - z, s.size, s.size)
    return None


UNIFORM_KINDS = ("text", "check", "cross", "tone", "number")  # 只能等比例縮放（字、章）


def shape_rect(s):
    """標記在世界座標的外框（不含線寬），選取框與縮放都以它為準。"""
    b = shape_bounds(s)
    if b is not None:
        return b
    xs, ys = [q.x() for q in s.pts], [q.y() for q in s.pts]
    return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))


def hit_test(s, pt, tol):
    b = shape_bounds(s)
    if b is not None:
        return b.adjusted(-tol, -tol, tol, tol).contains(pt)
    k = s.kind
    if k == "pen":
        path = pen_path(s.pts) if len(s.pts) > 1 else QPainterPath(s.pts[0])
        if len(s.pts) == 1:
            return math.dist((pt.x(), pt.y()), (s.pts[0].x(), s.pts[0].y())) <= s.width / 2 + tol
    elif k in ("line", "arrow", "darrow"):
        path = QPainterPath(s.pts[0])
        path.lineTo(s.pts[1])
    elif k in ("cover", "image"):
        return QRectF(s.pts[0], s.pts[1]).normalized().adjusted(-tol, -tol, tol, tol).contains(pt)
    else:
        r = QRectF(s.pts[0], s.pts[1]).normalized()
        path = QPainterPath()
        if k.endswith("rect"):
            path.addRect(r)
        else:
            path.addEllipse(r)
        if k.startswith("f") and path.contains(pt):
            return True
    st = QPainterPathStroker()
    st.setWidth(s.width + tol * 2)
    st.setCapStyle(Qt.RoundCap)
    return st.createStroke(path).contains(pt)


# ---------------------------------------------------------------- PDF 講義
MARK_TAG = "TaigiScreenPen"         # 寫進 PDF 的標記註解 subject，重開時靠它認回來
MARK_KEY = "TaigiPenMarks"          # 頁面物件上存標記原始資料（可再編輯）的自訂欄位


def image_to_b64(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return base64.b64encode(bytes(ba)).decode()


def shape_to_dict(s):
    d = {"k": s.kind, "c": s.color.name(QColor.HexArgb), "w": round(s.width, 3),
         "p": [[round(q.x(), 2), round(q.y(), 2)] for q in s.pts], "t": s.text, "z": round(s.size, 3)}
    if s.kind == "image" and s.img is not None:
        d["img"] = image_to_b64(s.img)
    return d


def shape_from_dict(d):
    img = None
    if d.get("img"):
        img = QImage()
        img.loadFromData(base64.b64decode(d["img"]))
    return Shape(d["k"], QColor(d["c"]), d.get("w", 2), [QPointF(x, y) for x, y in d["p"]],
                 d.get("t", ""), d.get("z", 0), img)


def render_overlay_png(page, shapes):
    """把標記畫成一張透明 PNG，座標對齊 PDF 未旋轉的頁面（存成圖章註解用）。"""
    m = page.derotation_matrix
    ur = page.rect * m
    k = min(4.0, 3600 / max(ur.width, ur.height))
    img = QImage(max(1, int(ur.width * k)), max(1, int(ur.height * k)), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setTransform(QTransform(m.a, m.b, m.c, m.d, m.e - ur.x0, m.f - ur.y0) * QTransform.fromScale(k, k))
    for s in shapes:
        draw_shape(p, s)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba), ur


class PdfDoc:
    """開啟中的 PDF：整份讀進記憶體（不鎖住原檔），每頁各有一組標記與復原紀錄。"""

    def __init__(self, path):
        import pymupdf
        self.fz = pymupdf
        with open(path, "rb") as fh:
            data = fh.read()
        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.needs_pass:
            raise ValueError("這份 PDF 有密碼保護，請先用其他程式解除密碼。")
        if doc.page_count == 0:
            raise ValueError("這份 PDF 沒有任何頁面。")
        self.doc = doc
        self.path = path
        self.save_path = None
        self.dirty = False
        self.cur = 0
        self.version = 0                # 頁面內容改變（旋轉、插頁…）就加一，讓畫面重新算圖
        self.marks = [[[], [], []] for _ in range(doc.page_count)]  # 每頁：[標記, 復原, 重做]
        self._load_marks(range(doc.page_count))

    @property
    def count(self):
        return self.doc.page_count

    def name(self):
        return os.path.basename(self.save_path or self.path)

    def size(self, i=None):
        r = self.doc[self.cur if i is None else i].rect
        return r.width, r.height

    def render(self, i, zoom, clip=None):
        pg = self.doc[i]
        kw = {"matrix": self.fz.Matrix(zoom, zoom), "alpha": False}
        if clip is not None:
            kw["clip"] = self.fz.Rect(clip.left(), clip.top(), clip.right(), clip.bottom())
        pix = pg.get_pixmap(**kw)
        return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()

    def _load_marks(self, pages):
        """讀回上次用本程式存進 PDF 的標記，並拿掉圖章註解（改由程式自己畫，才能繼續修改）。"""
        for i in pages:
            pg = self.doc[i]
            t, v = self.doc.xref_get_key(pg.xref, MARK_KEY)
            if t == "string" and v:
                try:
                    data = json.loads(zlib.decompress(base64.b64decode(v)).decode("utf-8"))
                    self.marks[i][0] = [shape_from_dict(d) for d in data]
                except Exception:
                    continue  # 資料壞了就保留原註解，不要動
                ours = [a.xref for a in pg.annots() if a.info.get("subject") == MARK_TAG]
                for x in ours:
                    pg.delete_annot(pg.load_annot(x))
                self.doc.xref_set_key(pg.xref, MARK_KEY, "null")

    def save(self, path):
        """標記以圖章註解寫入（任何 PDF 閱讀器都看得到、可列印），原始資料另存在頁面欄位供再編輯。"""
        fz = self.fz
        added = []
        try:
            for i, (shapes, _, _) in enumerate(self.marks):
                pg = self.doc[i]
                if shapes:
                    png, ur = render_overlay_png(pg, shapes)
                    a = pg.add_stamp_annot(ur, stamp=png)
                    a.set_info(subject=MARK_TAG, title=APP_NAME, content="台語螢幕畫筆標記")
                    a.set_flags(fz.PDF_ANNOT_IS_PRINT)
                    a.update()
                    added.append((i, a.xref))
                    raw = json.dumps([shape_to_dict(s) for s in shapes], ensure_ascii=False).encode("utf-8")
                    self.doc.xref_set_key(pg.xref, MARK_KEY, "(" + base64.b64encode(zlib.compress(raw, 9)).decode() + ")")
                else:
                    self.doc.xref_set_key(pg.xref, MARK_KEY, "null")
            tmp = path + ".taigipen.tmp"
            try:
                self.doc.save(tmp, garbage=1, deflate=True)
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        finally:
            # 記憶體中的文件恢復成「沒有圖章」，畫面才不會重複出現標記
            for i, x in added:
                pg = self.doc[i]
                pg.delete_annot(pg.load_annot(x))
                self.doc.xref_set_key(pg.xref, MARK_KEY, "null")
        self.save_path = path
        self.dirty = False

    # --- 頁面編輯
    def _changed(self):
        self.version += 1
        self.dirty = True

    def insert_blank(self, after, lines=False):
        w, h = self.size(after)
        pg = self.doc.new_page(after + 1, width=w, height=h)
        if lines:
            gap, period, x0, x1 = 22.0, 110.0, 36.0, w - 36.0
            y = 70.0
            while y + 3 * gap < h - 30:
                for n, (col, dash) in enumerate([((0.62, 0.62, 0.62), None), ((0.39, 0.71, 0.96), "[4 3] 0"),
                                                  ((0.9, 0.22, 0.21), None), ((0.62, 0.62, 0.62), None)]):
                    pg.draw_line((x0, y + n * gap), (x1, y + n * gap), color=col, width=0.9, dashes=dash)
                y += period
        self.marks.insert(after + 1, [[], [], []])
        self._changed()
        return after + 1

    def insert_pdf(self, after, path):
        src = self.fz.open(path)
        try:
            if src.needs_pass:
                raise ValueError("要插入的 PDF 有密碼保護。")
            n = src.page_count
            self.doc.insert_pdf(src, start_at=after + 1)
        finally:
            src.close()
        for k in range(n):
            self.marks.insert(after + 1 + k, [[], [], []])
        self._load_marks(range(after + 1, after + 1 + n))
        self._changed()
        return n

    def delete(self, i):
        self.doc.delete_page(i)
        del self.marks[i]
        self._changed()

    def rotate(self, i, clockwise=True):
        pg = self.doc[i]
        w, h = pg.rect.width, pg.rect.height
        pg.set_rotation((pg.rotation + (90 if clockwise else 270)) % 360)
        shapes = self.marks[i][0]
        for s in shapes:  # 標記跟著頁面轉
            s.pts = [QPointF(h - q.y(), q.x()) if clockwise else QPointF(q.y(), w - q.x()) for q in s.pts]
        self.marks[i] = [shapes, [], []]
        self._changed()

    def move(self, i, to):
        """把第 i 頁移到索引 to（0 起算）。"""
        if to == i or not (0 <= to < self.count):
            return
        self.doc.move_page(i, to if to < i else (to + 1 if to + 1 < self.count else -1))
        self.marks.insert(to, self.marks.pop(i))
        self._changed()


# ---------------------------------------------------------------- 圖示
def make_icon(draw, size=24):
    icon = QIcon()
    for color, state in ((QColor(WHITE), QIcon.Off), (QColor(BLACK), QIcon.On)):
        pm = QPixmap(size * 2, size * 2)
        pm.fill(Qt.transparent)
        pm.setDevicePixelRatio(2)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        draw(p, color, size)
        p.end()
        icon.addPixmap(pm, QIcon.Normal, state)
    return icon


def _pen(c, w=2.0):
    return QPen(c, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _icon_drawers():
    def pointer(p, c, s):
        p.setPen(_pen(c, 1.5)); p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(7, 4), QPointF(7, 19), QPointF(11, 15), QPointF(14, 21),
                                 QPointF(16, 20), QPointF(13, 14), QPointF(18, 14)]))

    def pen(p, c, s):
        p.setPen(_pen(c, 2.2))
        path = QPainterPath(QPointF(4, 17))
        path.cubicTo(QPointF(8, 5), QPointF(12, 22), QPointF(20, 7))
        p.drawPath(path)

    def eraser(p, c, s):
        p.setPen(_pen(c, 1.6)); p.save(); p.translate(12, 12); p.rotate(-35)
        p.drawRoundedRect(QRectF(-8, -4.5, 16, 9), 2, 2); p.drawLine(QPointF(-2, -4.5), QPointF(-2, 4.5))
        p.restore()

    def line(p, c, s):
        p.setPen(_pen(c, 2.2)); p.drawLine(QPointF(5, 19), QPointF(19, 5))

    def arrow(p, c, s):
        p.setPen(_pen(c, 2.2)); e = _arrow_head(p, QPointF(5, 19), QPointF(19, 5), 2.6, c)
        p.setPen(_pen(c, 2.2)); p.drawLine(QPointF(5, 19), e)

    def darrow(p, c, s):
        a, b = QPointF(5, 19), QPointF(19, 5)
        p.setPen(_pen(c, 2.2)); e1 = _arrow_head(p, a, b, 1.6, c); e0 = _arrow_head(p, b, a, 1.6, c)
        p.setPen(_pen(c, 2.2)); p.drawLine(e0, e1)

    def rect(p, c, s):
        p.setPen(_pen(c, 2)); p.drawRect(QRectF(4, 6, 16, 12))

    def frect(p, c, s):
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawRect(QRectF(4, 6, 16, 12))

    def ellipse(p, c, s):
        p.setPen(_pen(c, 2)); p.drawEllipse(QRectF(3, 6, 18, 12))

    def fellipse(p, c, s):
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawEllipse(QRectF(3, 6, 18, 12))

    def text(p, c, s):
        p.setPen(c); f = QFont("Segoe UI"); f.setPixelSize(15); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(0, 0, 24, 24), Qt.AlignCenter, "Á")

    def check(p, c, s):
        p.setPen(_pen(c, 2.6)); p.drawPolyline(QPolygonF([QPointF(5, 12), QPointF(10, 17), QPointF(19, 6)]))

    def cross(p, c, s):
        p.setPen(_pen(c, 2.6)); p.drawLine(QPointF(6, 6), QPointF(18, 18)); p.drawLine(QPointF(18, 6), QPointF(6, 18))

    def tone(p, c, s):
        p.setPen(_pen(c, 1.5)); p.drawRoundedRect(QRectF(1.5, 6, 21, 12), 6, 6)
        p.setPen(c); f = QFont("Segoe UI"); f.setPixelSize(9); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(0, 6, 24, 12), Qt.AlignCenter, "2→1")

    def number(p, c, s):
        p.setPen(_pen(c, 1.6)); p.drawEllipse(QPointF(12, 12), 8, 8)
        p.setPen(c); f = QFont("Segoe UI"); f.setPixelSize(11); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(0, 0, 24, 24), Qt.AlignCenter, "1")

    def laser(p, c, s):
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 40, 40)); p.drawEllipse(QPointF(12, 12), 4, 4)
        p.setPen(_pen(c, 1.4))
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(12 + 6.5 * math.cos(a), 12 + 6.5 * math.sin(a)),
                       QPointF(12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))

    def zoomrect(p, c, s):
        pn = _pen(c, 1.6); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawRect(QRectF(3, 5, 18, 14))
        p.setPen(_pen(c, 2)); p.drawLine(QPointF(12, 8.5), QPointF(12, 15.5)); p.drawLine(QPointF(8.5, 12), QPointF(15.5, 12))

    def spot(p, c, s):
        p.setPen(_pen(c, 1.5)); p.drawEllipse(QPointF(12, 12), 5, 5)
        for i in range(4):
            a = i * math.pi / 2 + math.pi / 4
            p.drawLine(QPointF(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)),
                       QPointF(12 + 10 * math.cos(a), 12 + 10 * math.sin(a)))

    def mag(p, c, s):
        p.setPen(_pen(c, 2)); p.drawEllipse(QPointF(10, 10), 6, 6); p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
        p.setPen(_pen(c, 1.4)); p.drawLine(QPointF(10, 7), QPointF(10, 13)); p.drawLine(QPointF(7, 10), QPointF(13, 10))

    def curtain(p, c, s):
        p.setPen(_pen(c, 1.4)); p.setBrush(Qt.NoBrush); p.drawRect(QRectF(3.5, 3.5, 17, 17))
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawRect(QRectF(3.5, 12, 17, 8.5))
        p.setPen(_pen(c, 1.8)); p.drawLine(QPointF(12, 5.5), QPointF(12, 9.5))
        p.drawLine(QPointF(9.5, 7.5), QPointF(12, 10)); p.drawLine(QPointF(14.5, 7.5), QPointF(12, 10))

    def move(p, c, s):
        p.setPen(_pen(c, 1.8)); p.drawLine(QPointF(12, 3), QPointF(12, 21)); p.drawLine(QPointF(3, 12), QPointF(21, 12))
        p.setPen(Qt.NoPen); p.setBrush(c)
        for a in range(4):
            p.save(); p.translate(12, 12); p.rotate(a * 90)
            p.drawPolygon(QPolygonF([QPointF(0, -10.5), QPointF(-3.5, -6.5), QPointF(3.5, -6.5)]))
            p.restore()

    def cover(p, c, s):
        pn = _pen(c, 1.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(2.5, 5.5, 19, 13))
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawRect(QRectF(6, 9, 12, 6))

    return dict(pass_=pointer, pen=pen, eraser=eraser, line=line, arrow=arrow, darrow=darrow,
                rect=rect, frect=frect, ellipse=ellipse, fellipse=fellipse, text=text, check=check,
                cross=cross, tone=tone, number=number, laser=laser, zoomrect=zoomrect, spot=spot, mag=mag,
                cover=cover, move=move, curtain=curtain)


def make_app_icon(size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(BLACK))
    p.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.22, size * 0.22)
    p.setPen(QPen(QColor(YELLOW), size * 0.1, Qt.SolidLine, Qt.RoundCap))
    path = QPainterPath(QPointF(size * 0.2, size * 0.72))
    path.cubicTo(QPointF(size * 0.35, size * 0.2), QPointF(size * 0.55, size * 0.95), QPointF(size * 0.8, size * 0.28))
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(WHITE))
    p.drawEllipse(QPointF(size * 0.8, size * 0.28), size * 0.08, size * 0.08)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- 狀態
class State:
    def __init__(self, settings):
        self.s = settings
        self.tool = "pen"
        self.color_idx = int(settings.value("color_idx", 0))
        self.translucent = settings.value("translucent", "false") == "true"
        self.width_idx = int(settings.value("width_idx", 1))
        self.tone_base = 2
        self.tone_sandhi = 1
        self.number = 1
        self.tailo_auto = settings.value("tailo_auto", "true") == "true"
        self.start_frozen = settings.value("start_frozen", "false") == "true"
        self.spotlight = False
        self.magnifier = False
        self.curtain = False

    def color(self):
        if self.translucent:
            return qc(HL_COLORS[self.color_idx], HL_ALPHA)
        return qc(SOLID_COLORS[self.color_idx])

    def width(self):
        w = WIDTHS[self.width_idx]
        return w * 2.5 if self.translucent else w

    def tone_text(self):
        if self.tone_sandhi:
            return f"{self.tone_base}→{self.tone_sandhi}"
        return str(self.tone_base)

    def save(self):
        self.s.setValue("color_idx", self.color_idx)
        self.s.setValue("translucent", "true" if self.translucent else "false")
        self.s.setValue("width_idx", self.width_idx)
        self.s.setValue("tailo_auto", "true" if self.tailo_auto else "false")
        self.s.setValue("start_frozen", "true" if self.start_frozen else "false")


# ---------------------------------------------------------------- 文字輸入框
class TextEditor(QLineEdit):
    def __init__(self, canvas, wpos, color, world_px):
        super().__init__(canvas)
        self.canvas = canvas
        self.wpos = wpos
        self.world_px = world_px
        self.color = QColor(color)
        self.color.setAlpha(255)
        self.done = False
        px = world_px * canvas.scale
        self.setFont(_text_font(px))
        self.setFrame(False)
        self.setStyleSheet(
            f"QLineEdit {{ background: rgba(255,255,255,28); color: {self.color.name()};"
            f" border: 2px dashed {YELLOW}; padding: 0px 2px; selection-background-color: {YELLOW};"
            f" selection-color: {BLACK}; }}")
        sp = canvas.tf().map(wpos)
        self.move(int(sp.x()) - 4, int(sp.y()) - 2)
        # 舊式輸入法（教育部臺灣閩南語漢字輸入法 TLIM2.IME）在送字的回呼中，若同時改文字或刪掉文字框會閃退，
        # 所以轉調與確定都排到事件迴圈下一輪再做
        self.textChanged.connect(lambda _t: QTimer.singleShot(0, self, self._changed))
        self.returnPressed.connect(lambda: QTimer.singleShot(0, self, self.commit))
        self._fit()

    def _fit(self):
        fm = self.fontMetrics()
        self.resize(max(80, fm.horizontalAdvance(self.text() or "臺羅") + 30), fm.height() + 10)

    def _changed(self):
        if self.done:
            return
        t = self.text()
        if self.canvas.ctl.st.tailo_auto:
            new = convert_number_tones(t)
            if new != t:
                pos = self.cursorPosition()
                newpos = len(convert_number_tones(t[:pos]))
                self.blockSignals(True)
                self.setText(new)
                self.setCursorPosition(min(newpos, len(new)))
                self.blockSignals(False)
        self._fit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.done = True
            self.canvas.close_editor(None)
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        QTimer.singleShot(0, self.commit)

    def commit(self):
        if self.done:
            return
        self.done = True
        t = self.text().strip()
        s = Shape("text", self.color, 1, [self.wpos], t, self.world_px) if t else None
        self.canvas.close_editor(s)


# ---------------------------------------------------------------- 畫布（覆蓋整個螢幕）
class Canvas(QWidget):
    def __init__(self, ctl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.ctl = ctl
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.scr = None
        self.reset()
        self.laser_timer = QTimer(self, interval=16, timeout=self._laser_tick)
        self.toast_timer = QTimer(self, singleShot=True, timeout=self._toast_end)
        self.hi_timer = QTimer(self, singleShot=True, interval=110, timeout=self._render_hi)

    # --- 狀態
    def reset(self):
        self.shapes, self.undo_stack, self.redo_stack = [], [], []
        self.cur = None
        self.bg_mode = "live"
        self.snapshot = None
        self.scale, self.off = 1.0, QPointF(0, 0)
        self.cache = None
        self.mouse = QPointF(-1000, -1000)
        self.erasing = None
        self.pan_from = None
        self.zsel = None
        self.laser_pts = []
        self.spot_r = 130
        self.mag_f = 2.0
        self._wheel_acc = 0
        self.help = False
        self.toast = ""
        self.editor = None
        # PDF 講義
        self.pdf = None
        self.stash = None           # 進 PDF 前的畫面標記（離開 PDF 時還原）
        self.fit_mode = None        # "page"／"width"／None（自己縮放過）
        self._base = None           # (key, QImage) 整頁低解析度圖
        self._hi = None             # (key, QImage, 世界座標範圍) 放大時的清晰局部圖
        self._hi_want = None
        self._last_flip = 0.0
        self.space_held = False     # 按住空白鍵＝抓手
        self.moving = None          # [標記, 起點, 目前點]（世界座標）
        self.selected = None        # 目前選取的標記（顯示選取框與四角控制點）
        self.resizing = None        # 拖曳控制點縮放中的資料
        self._hcur = False          # 游標正顯示成縮放箭頭
        self._bgc = None            # 背景快取 (key, QPixmap)：PDF／白板等不必每次重畫
        self._laser_box = QRectF()
        self.space_used = False     # 按住期間有拖曳過（放開時就不翻頁）

    def tf(self):
        return QTransform(self.scale, 0, 0, self.scale, self.off.x(), self.off.y())

    def to_world(self, p):
        return QPointF((p.x() - self.off.x()) / self.scale, (p.y() - self.off.y()) / self.scale)

    def invalidate(self):
        self.cache = None
        self.update()

    def show_toast(self, text, ms=1800):
        self.toast = text
        self.toast_timer.start(ms)
        self.update(self._toast_band())

    def _toast_end(self):
        self.toast = ""
        self.update(self._toast_band())

    def _toast_band(self):
        # 畫布是全螢幕半透明視窗，整張重畫很慢；提示框只重畫上方那一條
        return QRectF(0, 20, self.width(), 60).toAlignedRect()

    def _touch(self):
        if self.bg_mode == "pdf" and self.pdf:
            self.pdf.dirty = True

    # --- 動作紀錄
    def add_shape(self, s):
        self.shapes.append(s)
        self.undo_stack.append(("add", s))
        self.redo_stack.clear()
        self._touch()
        if self.cache is not None:
            p = QPainter(self.cache)
            p.setRenderHint(QPainter.Antialiasing)
            p.setTransform(self.tf())
            draw_shape(p, s)
            p.end()
        self.update()

    def undo(self):
        if not self.undo_stack:
            self.show_toast("沒有可以復原的步驟")
            return
        act = self.undo_stack.pop()
        self._apply(act, reverse=True)
        self.redo_stack.append(act)
        self.invalidate()

    def redo(self):
        if not self.redo_stack:
            return
        act = self.redo_stack.pop()
        self._apply(act, reverse=False)
        self.undo_stack.append(act)
        self.invalidate()

    def _apply(self, act, reverse):
        self._touch()
        kind, data = act
        if kind == "add":
            if reverse:
                self.shapes.remove(data)
            else:
                self.shapes.append(data)
        elif kind == "remove":
            if reverse:
                for i, s in reversed(data):
                    self.shapes.insert(i, s)
            else:
                for _, s in data:
                    self.shapes.remove(s)
        elif kind == "clear":
            self.shapes = list(data) if reverse else []
        elif kind == "move":
            sh, d = data
            d = -d if reverse else d
            sh.pts = [q + d for q in sh.pts]
        elif kind == "geom":
            sh, old_pts, old_size, new_pts, new_size = data
            sh.pts, sh.size = (list(old_pts), old_size) if reverse else (list(new_pts), new_size)

    def clear_all(self):
        if self.shapes:
            self.undo_stack.append(("clear", list(self.shapes)))
            self.redo_stack.clear()
            self._touch()
        self.shapes = []
        self.ctl.st.number = 1
        self.invalidate()
        self.show_toast("已清除全部標記（Ctrl+Z 可復原）")

    # --- 背景
    def set_bg(self, mode):
        if mode == "pdf":
            if self.pdf is None:
                self.ctl.sync_ui()
                QTimer.singleShot(0, self.ctl.open_pdf)  # 等下拉選單收起來再開對話框
            elif self.bg_mode != "pdf":
                self.enter_pdf(self.pdf)
            return
        if self.bg_mode == "pdf":
            self._leave_pdf()
        if mode == "frozen" and self.bg_mode != "frozen":
            self.freeze()
            return
        if mode == "live":
            self.scale, self.off = 1.0, QPointF(0, 0)
        self.bg_mode = mode
        self.invalidate()
        self.ctl.sync_ui()

    def freeze(self, then=None):
        if self.bg_mode != "live":
            if then:
                then()
            return
        self.ctl.hide_ui()
        QTimer.singleShot(160, lambda: self._grab_freeze(then))

    def _grab_freeze(self, then):
        self.snapshot = self.scr.grabWindow(0)
        self.bg_mode = "frozen"
        self.ctl.show_ui()
        self.invalidate()
        self.ctl.sync_ui()
        if then:
            then()

    def paint_background(self, p, for_output=False):
        r = QRectF(self.rect())
        m = self.bg_mode
        if m == "live":
            if not for_output:
                p.fillRect(r, QColor(0, 0, 0, 1))  # alpha 1：看不見，但接得到滑鼠
            return
        p.save()
        if m == "pdf":
            p.fillRect(r, QColor(PDF_BG))
            if self.pdf:
                self._paint_pdf(p)
            p.restore()
            return
        if m == "frozen":
            p.fillRect(r, QColor(BLACK))
            if self.snapshot:
                p.setTransform(self.tf(), True)
                p.drawPixmap(r, self.snapshot, QRectF(self.snapshot.rect()))
            p.restore()
            return
        p.fillRect(r, QColor(BLACK) if m == "black" else QColor(WHITE))
        p.setTransform(self.tf(), True)
        inv, _ = self.tf().inverted()
        wr = inv.mapRect(r)
        if m == "lines":
            gap, period = 32.0, 160.0
            y = math.floor(wr.top() / period) * period + 40
            while y < wr.bottom() + period:
                for i, (col, style) in enumerate([("#9E9E9E", Qt.SolidLine), ("#64B5F6", Qt.DashLine),
                                                  ("#E53935", Qt.SolidLine), ("#9E9E9E", Qt.SolidLine)]):
                    pen = QPen(QColor(col), 1.4, style)
                    pen.setCosmetic(True)
                    p.setPen(pen)
                    yy = y + i * gap
                    p.drawLine(QPointF(wr.left(), yy), QPointF(wr.right(), yy))
                y += period
        elif m == "grid":
            step = 40.0
            pen = QPen(QColor("#D6D6D6"), 1)
            pen.setCosmetic(True)
            p.setPen(pen)
            x = math.floor(wr.left() / step) * step
            while x < wr.right():
                p.drawLine(QPointF(x, wr.top()), QPointF(x, wr.bottom()))
                x += step
            y = math.floor(wr.top() / step) * step
            while y < wr.bottom():
                p.drawLine(QPointF(wr.left(), y), QPointF(wr.right(), y))
                y += step
        p.restore()

    # --- PDF 講義
    def enter_pdf(self, doc):
        if self.editor:
            self.editor.commit()
        if self.bg_mode != "pdf":
            self.stash = (self.shapes, self.undo_stack, self.redo_stack, self.scale, QPointF(self.off), self.bg_mode)
        self.pdf = doc
        self.bg_mode = "pdf"
        self._pdf_load()
        self._base = self._hi = None
        self.pdf_fit("page")
        self.show_toast(f"{doc.name()}　第 {doc.cur + 1} / {doc.count} 頁　空白鍵翻頁", 2200)

    def _pdf_store(self):
        if self.pdf and self.bg_mode == "pdf":
            self.pdf.marks[self.pdf.cur] = [self.shapes, self.undo_stack, self.redo_stack]

    def _pdf_load(self):
        self.selected = None
        self.shapes, self.undo_stack, self.redo_stack = self.pdf.marks[self.pdf.cur]
        self.cache = None

    def _leave_pdf(self):
        if self.editor:
            self.editor.commit()
        self._pdf_store()
        sh, un, re_, sc, off, mode = self.stash or ([], [], [], 1.0, QPointF(0, 0), "live")
        self.shapes, self.undo_stack, self.redo_stack = sh, un, re_
        self.scale, self.off = sc, off
        self.bg_mode = mode if mode != "pdf" else "live"
        self.stash = None
        self.fit_mode = None
        self.cache = None

    def close_pdf(self):
        if self.bg_mode == "pdf":
            self._leave_pdf()
        self.pdf = None
        self._base = self._hi = None
        self.invalidate()
        self.ctl.sync_ui()

    def pdf_fit(self, mode="page"):
        if not self.pdf:
            return
        w, h = self.pdf.size()
        W, H, m = self.width(), self.height(), PDF_MARGIN
        if mode == "width":
            s = (W - 2 * m) / w
            self.off = QPointF((W - w * s) / 2, m)
        else:
            s = min((W - 2 * m) / w, (H - 2 * m) / h)
            self.off = QPointF((W - w * s) / 2, (H - h * s) / 2)
        self.scale = s
        self.fit_mode = mode
        self.invalidate()
        self.ctl.sync_ui()

    def goto_page(self, i, edge="top"):
        pdf = self.pdf
        if not pdf or self.bg_mode != "pdf":
            return
        if not (0 <= i < pdf.count):
            self.show_toast("已經是第一頁" if i < 0 else "已經是最後一頁", 1000)
            return
        if self.editor:
            self.editor.commit()
        self._pdf_store()
        pdf.cur = i
        self._pdf_load()
        self._hi = None
        w, h = pdf.size()
        H, m = self.height(), PDF_MARGIN
        if self.fit_mode:
            self.pdf_fit(self.fit_mode)
            if self.fit_mode == "width" and edge == "bottom" and h * self.scale > H:
                self.off = QPointF(self.off.x(), H - h * self.scale - m)
        else:
            y = m if edge == "top" or h * self.scale <= H else H - h * self.scale - m
            self.off = QPointF(self.off.x(), y)
        self.invalidate()
        self.ctl.sync_ui()
        self.show_toast(f"第 {i + 1} / {pdf.count} 頁", 900)

    def _scroll_pdf(self, dy):
        """滾輪：整頁看得到時直接翻頁；放大後先捲動，捲到頁首／頁尾再翻頁。"""
        w, h = self.pdf.size()
        H, m = self.height(), PDF_MARGIN
        ph = h * self.scale
        now = time.time()
        flip_ok = now - self._last_flip > 0.35  # 觸控板一次會送很多事件，避免連翻好幾頁
        if ph <= H - 2 * m + 1:
            if flip_ok:
                self._last_flip = now
                self.goto_page(self.pdf.cur + (-1 if dy > 0 else 1))
            return
        top, bottom = m, H - ph - m
        y = self.off.y()
        if dy > 0 and y >= top - 0.5:
            if flip_ok and self.pdf.cur > 0:
                self._last_flip = now
                self.goto_page(self.pdf.cur - 1, edge="bottom")
            return
        if dy < 0 and y <= bottom + 0.5:
            if flip_ok and self.pdf.cur < self.pdf.count - 1:
                self._last_flip = now
                self.goto_page(self.pdf.cur + 1, edge="top")
            return
        self._last_flip = now
        self.off = QPointF(self.off.x(), max(bottom, min(top, y + dy * 1.2)))
        self.invalidate()

    def _base_zoom(self):
        w, h = self.pdf.size()
        W, H = max(1, self.width()), max(1, self.height())
        fit = min(W / w, H / h) * self.devicePixelRatioF()
        return min(fit, 3200 / max(w, h))

    def _paint_pdf(self, p):
        pdf = self.pdf
        w, h = pdf.size()
        page = QRectF(0, 0, w, h)
        p.setTransform(self.tf(), True)
        sh = 5 / self.scale
        p.fillRect(page.translated(sh, sh), QColor(0, 0, 0, 90))
        p.fillRect(page, QColor(WHITE))
        z = self._base_zoom()
        key = (id(pdf), pdf.cur, pdf.version, round(z, 3))
        if not self._base or self._base[0] != key:
            self._base = (key, pdf.render(pdf.cur, z))
        p.drawImage(page, self._base[1])
        # 放大時另外算一張清晰的局部圖（延遲一下，拖曳、連續縮放時不會卡）
        dz = self.scale * self.devicePixelRatioF()
        if dz > z * 1.15:
            vis = self.tf().inverted()[0].mapRect(QRectF(self.rect())).intersected(page)
            if vis.width() > 1 and vis.height() > 1:
                want = (id(pdf), pdf.cur, pdf.version, round(dz, 3),
                        round(vis.left()), round(vis.top()), round(vis.right()), round(vis.bottom()))
                if not self._hi or self._hi[0] != want:
                    if not self._hi_want or self._hi_want[0] != want:
                        self._hi_want = (want, vis, dz)
                        self.hi_timer.start()
        if self._hi and self._hi[0][:3] == (id(pdf), pdf.cur, pdf.version) and dz > z * 1.15:
            p.drawImage(self._hi[2], self._hi[1])

    def _render_hi(self):
        if not self.pdf or self.bg_mode != "pdf" or not self._hi_want:
            return
        want, vis, dz = self._hi_want
        self._hi_want = None
        if want[:3] != (id(self.pdf), self.pdf.cur, self.pdf.version):
            return
        dz = min(dz, math.sqrt(24e6 / max(1.0, vis.width() * vis.height())))  # 最多約 2400 萬像素
        self._hi = (want, self.pdf.render(self.pdf.cur, dz, vis), vis)
        self.update()

    # --- PDF 頁面編輯
    def _pdf_edited(self, goto=None, msg=""):
        self._base = self._hi = None
        if goto is not None:
            self.pdf.cur = goto
        self._pdf_load()
        self.pdf_fit(self.fit_mode or "page")
        if msg:
            self.show_toast(msg, 1800)

    def pdf_insert(self, kind):
        if not self._pdf_ready():
            return
        self._pdf_store()
        cur = self.pdf.cur
        if kind == "pdf":
            path, _ = self.ctl.modal(QFileDialog.getOpenFileName, self, "插入其他 PDF 的頁面（插在目前這頁後面）",
                                                  os.path.dirname(self.pdf.path), "PDF 檔 (*.pdf)")
            if not path:
                return
            try:
                n = self.pdf.insert_pdf(cur, path)
            except Exception as ex:
                self.ctl.modal(QMessageBox.warning, self, APP_NAME, f"無法插入這份 PDF：\n{ex}")
                return
            self._pdf_edited(cur + 1, f"已插入 {n} 頁（第 {cur + 2} 頁起）")
        else:
            i = self.pdf.insert_blank(cur, lines=(kind == "lines"))
            self._pdf_edited(i, f"已在後面插入{'四線三格頁' if kind == 'lines' else '空白頁'}")

    def pdf_delete(self):
        if not self._pdf_ready():
            return
        if self.pdf.count <= 1:
            self.show_toast("只剩一頁，不能刪除")
            return
        cur = self.pdf.cur
        if self.ctl.modal(QMessageBox.question, self, APP_NAME, f"確定要刪除第 {cur + 1} 頁嗎？\n（刪除後無法用復原找回；"
                                f"還沒存檔前，可以不儲存直接關閉 PDF 放棄修改）") != QMessageBox.Yes:
            return
        self._pdf_store()
        self.pdf.delete(cur)
        self._pdf_edited(min(cur, self.pdf.count - 1), f"已刪除第 {cur + 1} 頁")

    def pdf_rotate(self, clockwise=True):
        if not self._pdf_ready():
            return
        if self.editor:
            self.editor.commit()
        self._pdf_store()
        self.pdf.rotate(self.pdf.cur, clockwise)
        self._pdf_edited(None, "已向右旋轉" if clockwise else "已向左旋轉")

    def pdf_move(self, delta):
        if not self._pdf_ready():
            return
        cur, to = self.pdf.cur, self.pdf.cur + delta
        if not (0 <= to < self.pdf.count):
            self.show_toast("已經在最前面" if to < 0 else "已經在最後面")
            return
        self._pdf_store()
        self.pdf.move(cur, to)
        self._pdf_edited(to, f"這頁移到第 {to + 1} 頁")

    def pdf_jump(self):
        if not self._pdf_ready():
            return
        n, ok = self.ctl.modal(QInputDialog.getInt, self, APP_NAME, f"跳到第幾頁？（共 {self.pdf.count} 頁）",
                                    self.pdf.cur + 1, 1, self.pdf.count)
        if ok:
            self.goto_page(n - 1)

    def _pdf_ready(self):
        if not self.pdf or self.bg_mode != "pdf":
            self.show_toast("請先開啟 PDF（Ctrl+O）")
            return False
        return True

    # --- 空白鍵抓手：按住拖曳移動整頁，只點一下＝下一頁
    def space_down(self):
        self.space_held = True
        self.space_used = False
        self.setCursor(Qt.OpenHandCursor)

    def space_up(self):
        self.space_held = False
        if self.pan_from:
            self.pan_from = None
        if not self.space_used and self.bg_mode == "pdf" and self.pdf:
            self.goto_page(self.pdf.cur + 1)
        self.update_cursor()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if self.space_held:  # 按住空白鍵時跳出對話框等，避免一直卡在抓手
            self.space_held = False
            self.space_used = True
            self.update_cursor()

    # --- 拖曳 PDF 進來就開啟
    def dragEnterEvent(self, e):
        md = e.mimeData()
        exts = (".pdf",) + (IMAGE_EXTS if isinstance(self, Canvas) else ())
        if any(u.toLocalFile().lower().endswith(exts) for u in md.urls()) or (isinstance(self, Canvas) and md.hasImage()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        for u in md.urls():
            if u.toLocalFile().lower().endswith(".pdf"):
                QTimer.singleShot(0, lambda f=u.toLocalFile(): self.ctl.open_pdf(f))
                return
        if isinstance(self, Canvas):  # 浮動按鈕只收 PDF；畫布可以收圖片
            self.paste_image(md, e.position())

    # --- 貼上圖片
    def paste_image(self, md=None, at=None):
        """貼上剪貼簿（或拖進來）的圖片，放在滑鼠位置，貼好後自動選取，可直接拖四角調大小。"""
        md = md or QApplication.clipboard().mimeData()
        imgs = []
        if md.hasImage():
            im = QImage(md.imageData())
            if not im.isNull():
                imgs.append(im)
        if not imgs:
            for u in md.urls():
                f = u.toLocalFile()
                if f.lower().endswith(IMAGE_EXTS):
                    im = QImage(f)
                    if not im.isNull():
                        imgs.append(im)
        if not imgs:
            self.show_toast("剪貼簿裡沒有圖片（可以先在別處按「複製圖片」，或把圖片檔拖進來）", 2600)
            return False
        return self._place_images(imgs, at)

    def paste_tailo_chart(self):
        """貼上內建的臺羅拼音總表圖。"""
        im = QImage(resource_path(TAILO_CHART))
        if im.isNull():
            self.show_toast("找不到內建的臺羅拼音表圖檔", 2400)
            return False
        if self.editor:
            self.editor.commit()
        im = im.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        # 預設貼在畫面左上角，高度約畫面的三分之二（詹老師指定的位置）
        W, H = self.width(), self.height()
        h = H * TAILO_CHART_H
        w = h * im.width() / im.height()
        if w > W * 0.9:
            w = W * 0.9
            h = w * im.height() / im.width()
        x, y = W * TAILO_CHART_X, H * TAILO_CHART_Y
        sh = Shape("image", QColor(WHITE), 1, [self.to_world(QPointF(x, y)), self.to_world(QPointF(x + w, y + h))], img=im)
        self.add_shape(sh)
        self.selected = sh
        self.update()
        self.show_toast("已貼上臺羅拼音表：拖四角調大小、Ctrl+拖曳移動、Delete 刪除", 2400)
        return True

    def _place_images(self, imgs, at, msg="已貼上圖片：拖四角調大小、Ctrl+拖曳移動、Delete 刪除"):
        if self.editor:
            self.editor.commit()
        c = at if at is not None else (self.mouse if self.rect().contains(self.mouse.toPoint())
                                       else QPointF(self.width() / 2, self.height() / 2))
        dpr = self.devicePixelRatioF()
        last = None
        for n, im in enumerate(imgs):
            if max(im.width(), im.height()) > IMAGE_MAX_SIDE:
                im = im.scaled(IMAGE_MAX_SIDE, IMAGE_MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            im = im.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            w, h = im.width() / dpr, im.height() / dpr  # 原始大小（螢幕點），太大就縮到畫面的六成
            k = min(1.0, self.width() * 0.6 / w, self.height() * 0.6 / h)
            w, h = w * k, h * k
            sc = QPointF(c.x() + n * 24, c.y() + n * 24)
            tl, br = self.to_world(QPointF(sc.x() - w / 2, sc.y() - h / 2)), self.to_world(QPointF(sc.x() + w / 2, sc.y() + h / 2))
            last = Shape("image", QColor(WHITE), 1, [tl, br], img=im)
            self.add_shape(last)
        self.selected = last
        self.update()
        self.show_toast(msg, 2400)
        return True

    def _ensure_cache(self):
        if self.cache is not None:
            return
        dpr = self.devicePixelRatioF()
        self.cache = QPixmap(QSize(int(self.width() * dpr), int(self.height() * dpr)))
        self.cache.setDevicePixelRatio(dpr)
        self.cache.fill(Qt.transparent)
        p = QPainter(self.cache)
        p.setRenderHint(QPainter.Antialiasing)
        p.setTransform(self.tf())
        skip = self.moving[0] if self.moving else (self.resizing["s"] if self.resizing else None)
        for s in self.shapes:
            if s is not skip:
                draw_shape(p, s)
        p.end()

    # --- 繪製
    def _bg_key(self):
        pk = None
        if self.bg_mode == "pdf" and self.pdf:
            pk = (id(self.pdf), self.pdf.cur, self.pdf.version,
                  id(self._base[1]) if self._base else 0, id(self._hi[1]) if self._hi else 0)
        return (self.bg_mode, self.scale, self.off.x(), self.off.y(), self.width(), self.height(),
                self.devicePixelRatioF(), id(self.snapshot), pk)

    def _paint_bg_cached(self, p):
        """背景（PDF 頁面、凍結畫面、白板格線）畫成一張螢幕大小的圖，滑鼠移動時直接貼上，不再重新縮放。"""
        if self.bg_mode == "live":
            self.paint_background(p)
            return
        if self._bgc is None or self._bgc[0] != self._bg_key():
            dpr = self.devicePixelRatioF()
            pm = QPixmap(QSize(int(self.width() * dpr), int(self.height() * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            self.paint_background(q)
            q.end()
            self._bgc = (self._bg_key(), pm)  # 畫的過程可能剛算好頁面圖，key 要畫完再取
        p.drawPixmap(0, 0, self._bgc[1])

    def paintEvent(self, ev):
        self._ensure_cache()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self._paint_bg_cached(p)
        p.drawPixmap(0, 0, self.cache)
        if self.moving:
            p.save()
            p.setTransform(self.tf())
            p.translate(self.moving[2] - self.moving[1])
            draw_shape(p, self.moving[0])
            p.restore()
        if self.resizing:
            p.save()
            p.setTransform(self.tf())
            draw_shape(p, self.resizing["s"])
            p.restore()
        self._paint_selection(p)
        if self.cur:
            p.save()
            p.setTransform(self.tf())
            draw_shape(p, self.cur)
            p.restore()
        st = self.ctl.st
        if self.zsel:
            r = QRectF(self.zsel[0], self.zsel[1]).normalized()
            pen = QPen(QColor(YELLOW), 2, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(QColor(255, 212, 0, 40))
            p.drawRect(r)
        if self.laser_pts:
            self._paint_laser(p)
        if st.spotlight:
            path = QPainterPath()
            path.addRect(QRectF(self.rect()))
            hole = QPainterPath()
            hole.addEllipse(self.mouse, self.spot_r, self.spot_r)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 175))
            p.drawPath(path.subtracted(hole))
        if st.curtain:
            self._paint_curtain(p)
        if st.magnifier and self.rect().contains(self.mouse.toPoint()):
            self._paint_magnifier(p)
        if st.tool == "eraser" and not self.help:
            p.setPen(QPen(QColor(WHITE), 1.5))
            p.setBrush(QColor(0, 0, 0, 60))
            p.drawEllipse(self.mouse, 12, 12)
        if self.toast:
            self._paint_toast(p)
        if self.help:
            self._paint_help(p)
        p.end()

    # --- 選取與縮放
    def _sel_rect(self):
        """選取標記的螢幕外框；沒有選取（或標記已不在這頁）回傳 None。"""
        sh = self.selected
        if sh is None or not any(x is sh for x in self.shapes):
            return None
        r = shape_rect(sh)
        if self.moving and self.moving[0] is sh:
            r = r.translated(self.moving[2] - self.moving[1])
        return self.tf().mapRect(r).adjusted(-6, -6, 6, 6)

    def _handles(self):
        r = self._sel_rect()
        return [] if r is None else [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

    def _handle_at(self, pos):
        for i, c in enumerate(self._handles()):
            if abs(c.x() - pos.x()) <= 10 and abs(c.y() - pos.y()) <= 10:
                return i
        return None

    def _paint_selection(self, p):
        r = self._sel_rect()
        if r is None:
            return
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(BLACK), 3))
        p.drawRect(r)
        p.setPen(QPen(QColor(YELLOW), 1.5, Qt.DashLine))
        p.drawRect(r)
        p.setPen(QPen(QColor(BLACK), 1.5))
        p.setBrush(QColor(YELLOW))
        for c in self._handles():
            p.drawRect(QRectF(c.x() - 5, c.y() - 5, 10, 10))
        p.restore()

    def select(self, sh):
        self.selected = sh
        self.update()

    def delete_selected(self):
        sh = self.selected
        idx = next((i for i, x in enumerate(self.shapes) if x is sh), None)
        if idx is None:
            return False
        del self.shapes[idx]
        self.undo_stack.append(("remove", [(idx, sh)]))
        self.redo_stack.clear()
        self.selected = None
        self._touch()
        self.invalidate()
        return True

    def _start_resize(self, h):
        sh = self.selected
        r = shape_rect(sh)
        corners = [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]
        self.resizing = {"s": sh, "anchor": corners[(h + 2) % 4], "corner": corners[h],
                         "pts": list(sh.pts), "size": sh.size}
        self.cache = None
        self.setCursor(Qt.SizeFDiagCursor if h in (0, 2) else Qt.SizeBDiagCursor)
        self.update()

    def _do_resize(self, wp, keep_ratio):
        rz = self.resizing
        sh, a, c = rz["s"], rz["anchor"], rz["corner"]
        dx, dy = c.x() - a.x(), c.y() - a.y()
        sx = (wp.x() - a.x()) / dx if abs(dx) > 1e-6 else 1.0
        sy = (wp.y() - a.y()) / dy if abs(dy) > 1e-6 else 1.0
        if abs(dx) <= 1e-6:
            sx = sy if keep_ratio or sh.kind in UNIFORM_KINDS else 1.0
        if abs(dy) <= 1e-6:
            sy = sx if keep_ratio or sh.kind in UNIFORM_KINDS else 1.0
        sx, sy = max(0.05, sx), max(0.05, sy)  # 拖過頭不翻面，最小縮到 5%
        if sh.kind == "image":
            keep_ratio = not keep_ratio  # 圖片預設不變形，按 Shift 才自由拉
        if sh.kind in UNIFORM_KINDS or keep_ratio:
            sx = sy = max(sx, sy)
        sh.pts = [QPointF(a.x() + (q.x() - a.x()) * sx, a.y() + (q.y() - a.y()) * sy) for q in rz["pts"]]
        if sh.kind in UNIFORM_KINDS:
            sh.size = max(4.0 / self.scale, rz["size"] * sx)
        self.update()

    def _end_resize(self):
        rz, self.resizing = self.resizing, None
        sh = rz["s"]
        if sh.pts != rz["pts"] or sh.size != rz["size"]:
            self.undo_stack.append(("geom", (sh, rz["pts"], rz["size"], list(sh.pts), sh.size)))
            self.redo_stack.clear()
            self._touch()
        self.cache = None
        self.update_cursor()
        self.update()

    def _paint_laser(self, p):
        now = time.time()
        life = 0.7
        pts = [(q, t) for q, t in self.laser_pts if now - t < life]
        for i in range(1, len(pts)):
            a = 1 - (now - pts[i][1]) / life
            p.setPen(QPen(QColor(255, 30, 30, int(200 * a)), 3 + 4 * a, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(pts[i - 1][0], pts[i][0])
        if pts and now - pts[-1][1] < life:
            c = pts[-1][0]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 30, 30, 70))
            p.drawEllipse(c, 14, 14)
            p.setBrush(QColor(255, 40, 40))
            p.drawEllipse(c, 6, 6)
            p.setBrush(QColor(255, 220, 220))
            p.drawEllipse(c, 2.2, 2.2)

    def _laser_tick(self):
        now = time.time()
        self.laser_pts = [(q, t) for q, t in self.laser_pts if now - t < 0.7]
        if not self.laser_pts:
            self.laser_timer.stop()
        box = QRectF()
        for q, _ in self.laser_pts:
            box = box.united(QRectF(q.x() - 18, q.y() - 18, 36, 36))
        self.update(box.united(self._laser_box).toAlignedRect())  # 只重畫軌跡附近，不整個螢幕
        self._laser_box = box

    def _paint_magnifier(self, p):
        c, R, f = self.mouse, 120.0, self.mag_f
        p.save()
        clip = QPainterPath()
        clip.addEllipse(c, R, R)
        p.setClipPath(clip)
        p.fillRect(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R), QColor(WHITE))
        p.translate(c)
        p.scale(f, f)
        p.translate(-c)
        self.paint_background(p, for_output=True)
        p.setTransform(self.tf(), True)
        for s in self.shapes + ([self.cur] if self.cur else []):
            draw_shape(p, s)
        p.restore()
        p.setPen(QPen(QColor(YELLOW), 4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, R, R)
        p.setPen(QPen(QColor(BLACK), 1.5))
        p.drawEllipse(c, R + 2.5, R + 2.5)

    CURTAIN_GAP = 6                 # 遮幕上緣在滑鼠下方多少點

    def _paint_curtain(self, p):
        y = self.mouse.y() + self.CURTAIN_GAP
        p.fillRect(QRectF(0, y, self.width(), self.height() - y), QColor(BLACK))
        p.fillRect(QRectF(0, y, self.width(), 4), QColor(YELLOW))

    def _paint_toast(self, p):
        f = QFont(UI_FONT)
        f.setPixelSize(20)
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(self.toast) + 44
        r = QRectF((self.width() - w) / 2, 26, w, 46)
        p.setPen(QPen(QColor(BLACK), 2))
        p.setBrush(QColor(YELLOW))
        p.drawRoundedRect(r, 23, 23)
        p.setPen(QColor(BLACK))
        p.drawText(r, Qt.AlignCenter, self.toast)

    def _paint_help(self, p):
        groups = [
            ("開始／結束（任何程式中）", [("Alt+Q 或 F9", "開始／結束畫筆；穿透中按＝回到畫筆"),
                                  ("Alt+B 或 Shift+F9", "直接開白板")]),
            ("左手組合鍵", [("Alt+1～4", "粗細：極細／細／中／粗"), ("Ctrl+Z", "復原（Ctrl+Shift+Z 重做）"),
                       ("Ctrl+S", "存成圖片（圖片\\台語畫筆）"), ("Ctrl+C", "複製畫面到剪貼簿"),
                       ("Ctrl+P", "列印"), ("Ctrl+V", "貼上圖片（也可把圖片檔拖進畫面）")]),
            ("滑鼠（右手）", [("滾輪", "放大縮小；放大鏡調倍率；聚光燈調大小"),
                         ("右鍵拖曳", "移動放大後的畫面"), ("拖曳＋Shift", "直線鎖 45°、正方形、正圓"),
                         ("Ctrl＋拖曳標記", "移動標記（文字、筆跡、章都可以）"),
                         ("拖曳選取框四角", "調整大小（Shift 鎖比例）；Delete 刪除")]),
            ("台語", [("文字 T", "tai5-gi2 自動變 tâi-gí"), ("聲調章 V", "按數字選本調、Shift+數字選變調"),
                    ("注音輸入法", "請先按 Shift 切英數再打臺羅")]),
            ("PDF 授課", [("Ctrl+O", "開啟 PDF（也可把 PDF 拖進畫面）"),
                        ("空白鍵／PgDn", "下一頁（Shift+空白、PgUp 上一頁）"),
                        ("按住空白鍵拖曳", "抓手：整頁連同標記一起移動"),
                        ("滾輪", "整頁時翻頁；放大後捲動，捲到底翻頁"),
                        ("Ctrl+S", "標記存回 PDF（Ctrl+Shift+S 另存）")]),
        ]
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor(0, 0, 0, 150))
        pw, ph = min(1180, W - 30), min(700, H - 30)
        panel = QRectF((W - pw) / 2, (H - ph) / 2, pw, ph)
        p.setPen(QPen(QColor(YELLOW), 3))
        p.setBrush(QColor(17, 17, 17, 245))
        p.drawRoundedRect(panel, 14, 14)
        tf = QFont(UI_FONT)
        tf.setPixelSize(21)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(QColor(YELLOW))
        p.drawText(QRectF(panel.left(), panel.top() + 10, pw, 32), Qt.AlignCenter,
                   "左手快捷鍵　按任意鍵或點一下關閉")
        # 左：鍵盤圖
        kw = pw * 0.56
        u = min(86.0, (kw - 30) / 7.4)
        ch = u * 0.74
        x0, y0 = panel.left() + 22, panel.top() + 56
        nf, lf, sf = QFont(UI_FONT), QFont(UI_FONT), QFont(UI_FONT)
        nf.setPixelSize(max(10, int(u * 0.16))); nf.setBold(True)
        lf.setPixelSize(max(10, int(u * 0.165))); lf.setBold(True)
        sf.setPixelSize(max(9, int(u * 0.135)))
        for ri, row in enumerate(KEY_ROWS):
            x = x0 + (0 if ri < 2 else 0)
            y = y0 + ri * (ch + 7) + (8 if ri >= 1 else 0)
            for key, main, shifted, mult in row:
                r = QRectF(x, y, u * mult - 6, ch)
                blank = not main
                p.setPen(QPen(QColor("#555555" if blank else "#777777"), 1.2))
                p.setBrush(QColor("#1C1C1C" if blank else GRAY))
                p.drawRoundedRect(r, 7, 7)
                if key in KEY_COLORS:
                    c = KEY_COLORS[key]
                    p.setPen(QPen(QColor(WHITE), 1) if key == "5" else Qt.NoPen)
                    p.setBrush(qc(c))
                    p.drawRoundedRect(QRectF(r.left() + 6, r.bottom() - 6, r.width() - 12, 3.5), 1.5, 1.5)
                p.setFont(nf)
                p.setPen(QColor(YELLOW if not blank else "#777777"))
                p.drawText(QRectF(r.left() + 6, r.top() + 3, r.width() - 8, 16), Qt.AlignLeft | Qt.AlignTop, key)
                if main:
                    p.setFont(lf)
                    p.setPen(QColor(WHITE))
                    p.drawText(QRectF(r.left() + 2, r.top() + ch * 0.32, r.width() - 4, ch * 0.34), Qt.AlignCenter, main)
                if shifted:
                    p.setFont(sf)
                    p.setPen(QColor("#BDBDBD"))
                    p.drawText(QRectF(r.left() + 2, r.top() + ch * (0.58 if key in KEY_COLORS else 0.64), r.width() - 4, ch * 0.3), Qt.AlignCenter, "⇧" + shifted)
                x += u * mult
        p.setFont(sf)
        p.setPen(QColor("#BDBDBD"))
        p.drawText(QRectF(x0, y0 + 6 * (ch + 7) + 10, kw, 20), Qt.AlignLeft,
                   "白字＝直接按　灰字⇧＝按住 Shift（左手小指）再按　黃字＝鍵名")
        # 右：組合鍵與說明
        hf, bf, kf = QFont(UI_FONT), QFont(UI_FONT), QFont(UI_FONT)
        hf.setPixelSize(16); hf.setBold(True)
        bf.setPixelSize(13)
        kf.setPixelSize(13); kf.setBold(True)
        lh = 20
        x, y = panel.left() + kw + 30, y0
        colw = panel.right() - x - 16
        for title, rows in groups:
            p.setFont(hf); p.setPen(QColor(YELLOW))
            p.drawText(QPointF(x, y + 14), title)
            y += 24
            for k, v in rows:
                p.setFont(kf); p.setPen(QColor(WHITE))
                p.drawText(QRectF(x, y, 132, lh), Qt.AlignLeft | Qt.AlignVCenter, k)
                p.setFont(bf); p.setPen(QColor(LIGHT))
                p.drawText(QRectF(x + 134, y, colw - 134, lh), Qt.AlignLeft | Qt.AlignVCenter, v)
                y += lh
            y += 8
        p.setFont(bf)
        p.setPen(QColor("#9E9E9E"))
        p.drawText(QRectF(panel.left(), panel.bottom() - 28, pw, 20), Qt.AlignCenter,
                   f"{APP_NAME} v{VERSION}　臺中明道中學 詹宗龍 製")

    # --- 滑鼠
    def mousePressEvent(self, e):
        pos = e.position()
        self.mouse = pos
        if self.help:
            self.help = False
            self.update()
            return
        if self.editor:
            self.editor.commit()  # 先收下文字，這一下照常執行
        self.ctl.raise_ui()
        if self.space_held and e.button() == Qt.LeftButton and self.bg_mode == "pdf":
            self.space_used = True
            self.pan_from = (pos, QPointF(self.off))
            self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button() == Qt.LeftButton:
            h = self._handle_at(pos)
            if h is not None:  # 拖曳選取框四角＝調整大小（任何工具都可以）
                self._start_resize(h)
                return
        if e.button() == Qt.LeftButton and (self.ctl.st.tool == "move" or e.modifiers() & Qt.ControlModifier):
            wp = self.to_world(pos)
            hit = self.shape_at(wp)
            if hit is not None:
                self.selected = hit
                self.moving = [hit, wp, wp]
                self.cache = None  # 快取裡先拿掉這個標記，拖曳時另外畫
                self.setCursor(Qt.ClosedHandCursor)
                self.update()
                return
            if self.ctl.st.tool == "move":
                self.select(None)
                return
        if e.button() == Qt.LeftButton and self.selected is not None:
            self.select(None)  # 點別處＝取消選取，這一下照常畫
        if e.button() in (Qt.RightButton, Qt.MiddleButton):
            if self.bg_mode != "live":
                self.pan_from = (pos, QPointF(self.off))
                self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button() != Qt.LeftButton:
            return
        st = self.ctl.st
        wp = self.to_world(pos)
        t = st.tool
        if t == "pen":
            self.cur = Shape("pen", st.color(), st.width() / self.scale, [wp])
        elif t in ("line", "arrow", "darrow", "rect", "frect", "ellipse", "fellipse"):
            self.cur = Shape(t, st.color(), st.width() / self.scale, [wp, wp])
        elif t == "cover":
            self.cur = Shape("cover", QColor(WHITE), 1, [wp, wp])
        elif t == "eraser":
            self.erasing = []
            self._erase_at(wp)
        elif t == "text":
            self.open_editor(wp)
        elif t in ("check", "cross"):
            self.add_shape(Shape(t, st.color(), 1, [wp], "", STAMP_SIZES[st.width_idx] / self.scale))
        elif t == "tone":
            self.add_shape(Shape("tone", st.color(), 1, [wp], st.tone_text(), STAMP_SIZES[st.width_idx] / self.scale))
        elif t == "number":
            self.add_shape(Shape("number", st.color(), 1, [wp], str(st.number), STAMP_SIZES[st.width_idx] / self.scale))
            st.number += 1
            self.ctl.sync_ui()
        elif t == "laser":
            self.laser_pts.append((pos, time.time()))
            self.laser_timer.start()
        elif t == "zoomrect":
            self.zsel = [pos, pos]
        self.update()

    def _screen_box(self, pts, pad_world=0.0, pad_px=4.0):
        """世界座標的點 → 螢幕上的外框（加邊界），用來只重畫有變動的地方。"""
        tf = self.tf()
        sp = [tf.map(q) for q in pts]
        xs, ys = [q.x() for q in sp], [q.y() for q in sp]
        pad = pad_world * self.scale + pad_px
        return QRectF(min(xs) - pad, min(ys) - pad, max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)

    def _shape_box(self, sh, delta=QPointF(0, 0)):
        b = shape_bounds(sh)
        pts = [b.topLeft(), b.bottomRight()] if b is not None else sh.pts
        return self._screen_box([q + delta for q in pts], sh.width * 4 + sh.size * 0.3, 24)

    def shape_at(self, wp):
        tol = 10 / self.scale
        for sh in reversed(self.shapes):
            if hit_test(sh, wp, tol):
                return sh
        return None

    def mouseMoveEvent(self, e):
        pos = e.position()
        old_mouse, self.mouse = self.mouse, pos
        st = self.ctl.st
        if self.pan_from:
            start, off0 = self.pan_from
            self.off = off0 + (pos - start)
            self.fit_mode = None
            self.invalidate()
            return
        if self.resizing:
            self._do_resize(self.to_world(pos), bool(e.modifiers() & Qt.ShiftModifier))
            return
        dirty = QRectF()
        full = st.spotlight or self.help
        if not (self.moving or self.cur or self.erasing is not None or self.zsel or self.space_held):
            h = self._handle_at(pos)  # 游標停在控制點上就顯示縮放箭頭
            if h is not None:
                self.setCursor(Qt.SizeFDiagCursor if h in (0, 2) else Qt.SizeBDiagCursor)
                self._hcur = True
                return
            if self._hcur:
                self._hcur = False
                self.update_cursor()
        if self.moving:
            sh, a, b = self.moving
            wp = self.to_world(pos)
            dirty = self._shape_box(sh, b - a).united(self._shape_box(sh, wp - a))
            self.moving[2] = wp
        elif self.cur:
            wp = self.to_world(pos)
            c = self.cur
            if c.kind == "pen":
                last = c.pts[-1]
                if (wp - last).manhattanLength() * self.scale >= 1.5:
                    c.pts.append(wp)
                    dirty = self._screen_box(c.pts[-4:], c.width)  # 平滑曲線只牽動最後幾段
            else:
                before = self._screen_box(c.pts, c.width * 4, 24)
                c.pts[1] = self._constrain(c.pts[0], wp, e.modifiers() & Qt.ShiftModifier)
                dirty = before.united(self._screen_box(c.pts, c.width * 4, 24))
        elif self.erasing is not None:
            self._erase_at(self.to_world(pos))
        elif self.zsel:
            dirty = QRectF(self.zsel[0], self.zsel[1]).normalized().adjusted(-4, -4, 4, 4)
            self.zsel[1] = pos
            dirty = dirty.united(QRectF(self.zsel[0], self.zsel[1]).normalized().adjusted(-4, -4, 4, 4))
        elif st.tool == "move" and not self.space_held:
            self.setCursor(Qt.OpenHandCursor if self.shape_at(self.to_world(pos)) is not None else Qt.SizeAllCursor)
        if st.tool == "eraser":
            for c in (old_mouse, pos):
                dirty = dirty.united(QRectF(c.x() - 16, c.y() - 16, 32, 32))
        if st.magnifier:
            for c in (old_mouse, pos):
                dirty = dirty.united(QRectF(c.x() - 128, c.y() - 128, 256, 256))
        if st.curtain and old_mouse.y() != pos.y():
            y0, y1 = sorted((old_mouse.y(), pos.y()))
            dirty = dirty.united(QRectF(0, y0 + self.CURTAIN_GAP - 2, self.width(), y1 - y0 + 10))
        if st.tool == "laser":
            self.laser_pts.append((pos, time.time()))
            if not self.laser_timer.isActive():
                self.laser_timer.start()
        if full:
            self.update()
        elif not dirty.isEmpty():
            self.update(dirty.toAlignedRect())

    def _constrain(self, a, b, shift):
        if not shift:
            return b
        d = b - a
        if self.cur.kind in ("line", "arrow", "darrow"):
            ang = round(math.atan2(d.y(), d.x()) / (math.pi / 4)) * (math.pi / 4)
            L = math.hypot(d.x(), d.y())
            return QPointF(a.x() + L * math.cos(ang), a.y() + L * math.sin(ang))
        m = max(abs(d.x()), abs(d.y()))
        return QPointF(a.x() + math.copysign(m, d.x() or 1), a.y() + math.copysign(m, d.y() or 1))

    def mouseReleaseEvent(self, e):
        if self.resizing:
            self._end_resize()
            return
        if self.moving:
            sh, a, b = self.moving
            self.moving = None
            d = b - a
            if d.manhattanLength() * self.scale > 0.5:
                sh.pts = [q + d for q in sh.pts]
                self.undo_stack.append(("move", (sh, d)))
                self.redo_stack.clear()
                self._touch()
            self.cache = None
            self.update_cursor()
            self.update()
            return
        if self.pan_from:
            self.pan_from = None
            self.update_cursor()
            return
        if self.cur:
            s, self.cur = self.cur, None
            ok = True
            if s.kind != "pen":
                d = (s.pts[1] - s.pts[0]) * self.scale
                ok = math.hypot(d.x(), d.y()) > 3
            if ok:
                self.add_shape(s)
        if self.erasing is not None:
            if self.erasing:
                self.undo_stack.append(("remove", self.erasing))
                self.redo_stack.clear()
            self.erasing = None
        if self.zsel:
            r = QRectF(self.zsel[0], self.zsel[1]).normalized()
            self.zsel = None
            if r.width() > 12 and r.height() > 12:
                self.zoom_to_rect(r)
        self.update()

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if not dy:
            return
        st = self.ctl.st
        if (self.bg_mode == "pdf" and self.pdf and not e.modifiers() & Qt.ControlModifier
                and not st.spotlight and not st.magnifier):
            self._scroll_pdf(dy)
            return
        # 觸控板、高解析滾輪一格會拆成很多個小事件；累積滿一格（120）才動一次，否則會一口氣連跳到底並卡住
        if self._wheel_acc and (self._wheel_acc > 0) != (dy > 0):
            self._wheel_acc = 0
        self._wheel_acc += dy
        if abs(self._wheel_acc) < 120:
            return
        self._wheel_acc = 0
        up = dy > 0
        if e.modifiers() & Qt.ControlModifier or (not st.spotlight and not st.magnifier and self.bg_mode != "live"):
            self.zoom_at(e.position(), 1.2 if up else 1 / 1.2)
        elif st.magnifier:
            self.mag_f = min(6.0, max(1.5, self.mag_f + (0.5 if up else -0.5)))
            c = self.mouse
            self.update(QRectF(c.x() - 128, c.y() - 128, 256, 256).toAlignedRect())
            self.show_toast(f"放大鏡 {self.mag_f:.1f} 倍", 900)
        elif st.spotlight:
            self.spot_r = min(600, max(40, self.spot_r + (20 if up else -20)))
            self.update()

    def _erase_at(self, wp):
        tol = 10 / self.scale
        for i in range(len(self.shapes) - 1, -1, -1):
            s = self.shapes[i]
            if hit_test(s, wp, tol):
                self.erasing.append((i, s))  # 復原時倒序插回，位置就會完全一致
                del self.shapes[i]
                self._touch()
                self.invalidate()

    # --- 縮放
    def zoom_at(self, pos, factor):
        def go():
            ns = min(8.0, max(0.25, self.scale * factor))
            f = ns / self.scale
            self.off = QPointF(pos.x() - (pos.x() - self.off.x()) * f, pos.y() - (pos.y() - self.off.y()) * f)
            self.scale = ns
            self.fit_mode = None
            self.invalidate()
            self.ctl.sync_ui()
        if self.bg_mode == "live":
            self.freeze(go)
        else:
            go()

    def zoom_reset(self):
        if self.bg_mode == "pdf" and self.pdf:
            self.pdf_fit("page")
            return
        self.scale, self.off = 1.0, QPointF(0, 0)
        self.invalidate()
        self.ctl.sync_ui()

    def zoom_to_rect(self, r):
        def go():
            wr = self.tf().inverted()[0].mapRect(r)
            ns = min(8.0, min(self.width() / wr.width(), self.height() / wr.height()))
            c = wr.center()
            self.scale = ns
            self.off = QPointF(self.width() / 2 - c.x() * ns, self.height() / 2 - c.y() * ns)
            self.fit_mode = None
            self.invalidate()
            self.ctl.sync_ui()
        if self.bg_mode == "live":
            self.freeze(go)
        else:
            go()

    # --- 文字
    def open_editor(self, wp):
        st = self.ctl.st
        self.editor = TextEditor(self, wp, st.color(), TEXT_SIZES[st.width_idx] / self.scale)
        self.editor.show()
        self.editor.setFocus()

    def close_editor(self, shape):
        ed, self.editor = self.editor, None
        if ed:
            QGuiApplication.inputMethod().commit()  # 先讓輸入法結束組字，再收掉文字框
            ed.hide()
            ed.deleteLater()
        if shape:
            self.add_shape(shape)
        self.setFocus()

    # --- 游標
    def update_cursor(self):
        t = self.ctl.st.tool
        if self.space_held:
            self.setCursor(Qt.OpenHandCursor)
        elif t == "move":
            self.setCursor(Qt.SizeAllCursor)
        elif t == "text":
            self.setCursor(Qt.IBeamCursor)
        elif t in ("laser", "eraser"):
            self.setCursor(Qt.BlankCursor)
        else:
            self.setCursor(Qt.CrossCursor)

    # --- 輸出
    def composite(self, cb):
        def render(grab):
            dpr = self.devicePixelRatioF()
            pm = QPixmap(QSize(int(self.width() * dpr), int(self.height() * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(QColor(WHITE))
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            if grab is not None:
                p.drawPixmap(QRectF(self.rect()), grab, QRectF(grab.rect()))
            else:
                self.paint_background(p, for_output=True)
            p.setTransform(self.tf())
            for s in self.shapes:
                draw_shape(p, s)
            p.end()
            cb(pm)

        if self.bg_mode == "live":
            self.ctl.hide_ui()

            def grab_then():
                g = self.scr.grabWindow(0)
                self.ctl.show_ui()
                render(g)
            QTimer.singleShot(160, grab_then)
        else:
            render(None)

    def copy_image(self):
        def done(pm):
            QApplication.clipboard().setImage(pm.toImage())
            self.show_toast("已複製畫面到剪貼簿")
        self.composite(done)

    def save_image(self):
        def done(pm):
            pics = os.path.join(os.path.expanduser("~"), "Pictures", "台語畫筆")
            os.makedirs(pics, exist_ok=True)
            fn = os.path.join(pics, datetime.datetime.now().strftime("台語畫筆_%Y%m%d_%H%M%S.png"))
            pm.save(fn, "PNG")
            self.ctl.last_saved = fn
            self.show_toast("已存檔：圖片\\台語畫筆\\" + os.path.basename(fn), 2600)
        self.composite(done)

    def print_image(self):
        def done(pm):
            from PySide6.QtPrintSupport import QPrinter, QPrintDialog
            from PySide6.QtGui import QPageLayout
            printer = QPrinter(QPrinter.HighResolution)
            printer.setPageOrientation(QPageLayout.Landscape)
            dlg = QPrintDialog(printer, self)
            dlg.setWindowTitle("列印目前畫面")
            if self.ctl.modal(dlg.exec):
                p = QPainter(printer)
                page = QRectF(p.viewport())
                img = pm.toImage()
                sz = QSizeF_scaled(img.width(), img.height(), page.width(), page.height())
                p.drawImage(QRectF(page.left(), page.top(), sz[0], sz[1]), img)
                p.end()
                self.show_toast("已送出列印")
        self.composite(done)

    # --- 鍵盤
    def focusNextPrevChild(self, nxt):
        return False  # Tab 留給「收合工具列」

    def keyPressEvent(self, e):
        if not self.ctl.handle_key(e):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if not self.ctl.handle_key_release(e):
            super().keyReleaseEvent(e)


def QSizeF_scaled(w, h, maxw, maxh):
    k = min(maxw / w, maxh / h)
    return w * k, h * k


# ---------------------------------------------------------------- 工具列
QSS = f"""
QFrame#panel {{ background: {BLACK}; border: 2px solid {YELLOW}; border-radius: 12px; }}
QLabel {{ color: {WHITE}; font-family: "{UI_FONT}"; font-size: 12px; background: transparent; border: none; }}
QLabel#title {{ color: {YELLOW}; font-weight: bold; font-size: 14px; }}
QLabel#sec {{ color: #BDBDBD; font-size: 11px; }}
QToolButton {{ background: {GRAY}; color: {WHITE}; border: 1px solid {GRAY}; border-radius: 7px;
    font-family: "{UI_FONT}"; font-size: 12px; }}
QToolButton:hover {{ border: 1px solid {YELLOW}; }}
QToolButton:checked {{ background: {YELLOW}; color: {BLACK}; border: 1px solid {YELLOW}; }}
QToolButton#close {{ background: transparent; color: {YELLOW}; font-size: 16px; font-weight: bold; border: none; }}
QToolButton#close:hover {{ color: {WHITE}; }}
QComboBox {{ background: {GRAY}; color: {WHITE}; border: 1px solid #555; border-radius: 6px; padding: 2px 6px;
    font-family: "{UI_FONT}"; font-size: 12px; }}
QComboBox QAbstractItemView {{ background: {GRAY}; color: {WHITE}; selection-background-color: {YELLOW};
    selection-color: {BLACK}; }}
QCheckBox {{ color: {WHITE}; font-family: "{UI_FONT}"; font-size: 12px; spacing: 5px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {YELLOW}; border-radius: 3px; background: {GRAY}; }}
QCheckBox::indicator:checked {{ background: {YELLOW}; }}
QToolButton::menu-indicator {{ image: none; width: 0px; }}
"""
MENU_QSS = (f"QMenu {{ background:{BLACK}; color:{WHITE}; border:1px solid {YELLOW}; font-family:'{UI_FONT}'; font-size:13px; }}"
            f"QMenu::item {{ padding:6px 22px; }} QMenu::item:selected {{ background:{YELLOW}; color:{BLACK}; }}"
            f"QMenu::item:disabled {{ color:#777777; }}"
            f"QMenu::separator {{ height:1px; background:#444; margin:4px 8px; }}")


class Floating(QWidget):
    """可拖曳的工具列外框（屬於畫布視窗，永遠在畫布上面）。"""

    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        self.panel = QFrame(self)
        self.panel.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.panel)
        self._drag = None

    def start_drag(self, e):
        self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start_drag(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)
            self.moved()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def moved(self):
        pass

    def focusNextPrevChild(self, nxt):
        return False

    def keyPressEvent(self, e):
        owner = self.parentWidget()
        if not owner.ctl.handle_key(e):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        owner = self.parentWidget()
        if not owner.ctl.handle_key_release(e):
            super().keyReleaseEvent(e)


class Toolbar(Floating):
    def __init__(self, ctl, owner):
        super().__init__(owner)
        self.ctl = ctl
        st = ctl.st
        icons = _icon_drawers()
        lay = QVBoxLayout(self.panel)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(5)

        # 標題（拖曳把手）
        head = QHBoxLayout()
        title = QLabel("✎ 台語畫筆")
        title.setObjectName("title")
        title.setToolTip("按住這裡可以拖曳工具列")
        title.setCursor(Qt.SizeAllCursor)
        head.addWidget(title, 1)
        self.bfold = QToolButton(objectName="close", text="▴")
        self.bfold.setToolTip("收合／展開工具列（Tab）")
        self.bfold.clicked.connect(self.toggle_fold)
        head.addWidget(self.bfold)
        bclose = QToolButton(objectName="close", text="✕")
        bclose.setToolTip("結束畫筆（Esc、Alt+Q 或 F9）")
        bclose.clicked.connect(ctl.deactivate)
        head.addWidget(bclose)
        lay.addLayout(head)

        # 收合時隱藏的本體
        self.body = QWidget()
        outer_lay = lay
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        outer_lay.addWidget(self.body)

        # 粗細
        row = QHBoxLayout()
        row.setSpacing(4)
        self.width_btns = []
        for i, nm in enumerate(["極細", "細", "中", "粗"]):
            b = QToolButton(checkable=True)
            b.setFixedSize(26, 24)
            b.setIcon(make_icon(lambda p, c, s, d=[3, 5, 8, 11][i]: (p.setPen(Qt.NoPen), p.setBrush(c),
                                                                    p.drawEllipse(QPointF(12, 12), d / 2, d / 2))))
            b.setToolTip(f"粗細：{nm}（Alt+{i + 1}）")
            b.clicked.connect(lambda _=False, i=i: self.ctl.set_width(i))
            row.addWidget(b)
            self.width_btns.append(b)
        lay.addLayout(row)

        # 顏色
        self.color_btns = {}
        for trans, label in ((True, "螢光"), (False, "實色")):
            row = QHBoxLayout()
            row.setSpacing(3)
            for i in range(5):
                rgb = (HL_COLORS if trans else SOLID_COLORS)[i]
                b = QToolButton(checkable=True)
                b.setFixedSize(20, 20)
                bg = f"rgba({rgb[0]},{rgb[1]},{rgb[2]},{HL_ALPHA / 255:.2f})" if trans else f"rgb{rgb}"
                b.setStyleSheet(
                    f"QToolButton {{ background: {bg}; border: 2px solid #555; border-radius: {10 if trans else 4}px; }}"
                    f"QToolButton:checked {{ border: 3px solid {WHITE}; }}"
                    f"QToolButton:hover {{ border: 2px solid {YELLOW}; }}")
                name = COLOR_NAMES[i].split("／")[0 if trans else -1]
                key = f"{'Shift+' if trans else ''}{i + 1}"
                b.setToolTip(f"{label}・{name}（{key}）")
                b.clicked.connect(lambda _=False, i=i, t=trans: self.ctl.set_color(i, t))
                row.addWidget(b)
                self.color_btns[(trans, i)] = b
            lay.addLayout(row)

        # 工具
        grid = QGridLayout()
        grid.setSpacing(4)
        self.tool_btns = {}
        items = [t[0] for t in TOOLS] + ["spot", "mag", "curtain"]
        for n, key in enumerate(items):
            b = QToolButton(checkable=True)
            b.setFixedSize(34, 32)
            b.setIconSize(QSize(22, 22))
            b.setIcon(make_icon(icons["pass_" if key == "pass" else key]))
            if key == "spot":
                b.setToolTip("聚光燈（F2）：只亮滑鼠周圍，滾輪調大小")
                b.clicked.connect(lambda _=False: self.ctl.toggle_spotlight())
            elif key == "mag":
                b.setToolTip("放大鏡（F3）：滾輪調倍率")
                b.clicked.connect(lambda _=False: self.ctl.toggle_magnifier())
            elif key == "curtain":
                b.setToolTip("遮幕（F5）：滑鼠以下全部遮住，往下移逐行揭示答案；可以照常畫")
                b.clicked.connect(lambda _=False: self.ctl.toggle_curtain())
            else:
                tip = dict((t[0], f"{t[1]}（{t[2]}）") for t in TOOLS)[key]
                b.setToolTip(tip)
                b.clicked.connect(lambda _=False, k=key: self.ctl.set_tool(k))
            grid.addWidget(b, n // 3, n % 3)
            self.tool_btns[key] = b
        lay.addLayout(grid)

        self.tailo_cb = QCheckBox("臺羅自動調符")
        self.tailo_cb.setToolTip("文字工具打 tai5-gi2 會自動變成 tâi-gí")
        self.tailo_cb.toggled.connect(self.ctl.set_tailo)
        lay.addWidget(self.tailo_cb)

        self.bg_combo = QComboBox()
        for _, nm in BG_MODES:
            self.bg_combo.addItem(nm)
        self.bg_combo.setToolTip("背景：即時／凍結畫面／白板（B）／黑板／四線三格（Shift+B）／方格紙")
        self.bg_combo.activated.connect(lambda i: self.ctl.canvas.set_bg(BG_MODES[i][0]))
        lay.addWidget(self.bg_combo)

        row = QHBoxLayout()
        row.setSpacing(4)
        for txt, tip, fn in (("－", "縮小（Ctrl+－）", lambda: self.ctl.zoom(1 / 1.25)),
                             ("100%", "回到 100%（Ctrl+0）", lambda: self.ctl.canvas.zoom_reset()),
                             ("＋", "放大（Ctrl+＋）", lambda: self.ctl.zoom(1.25))):
            b = QToolButton(text=txt)
            b.setFixedHeight(26)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b, 2 if txt == "100%" else 1)
            if txt == "100%":
                self.zoom_btn = b
        lay.addLayout(row)

        grid = QGridLayout()
        grid.setSpacing(4)
        acts = [("復原", "Z", lambda: self.ctl.canvas.undo()),
                ("重做", "Shift+Z", lambda: self.ctl.canvas.redo()),
                ("清除", "Shift+E", lambda: self.ctl.canvas.clear_all()),
                ("複製", "Ctrl+C", lambda: self.ctl.canvas.copy_image()),
                ("存檔", "Ctrl+S", lambda: self.ctl.canvas.save_image()),
                ("列印", "Ctrl+P", lambda: self.ctl.canvas.print_image()),
                ]
        for n, (txt, key, fn) in enumerate(acts):
            b = QToolButton(text=txt)
            b.setFixedSize(34, 26)
            b.setToolTip(f"{txt}（{key}）")
            b.clicked.connect(fn)
            grid.addWidget(b, n // 3, n % 3)
        bpaste = QToolButton(text="貼圖")
        bpaste.setFixedSize(34, 26)
        bpaste.setToolTip("選擇圖檔貼上（可一次選多張）；剪貼簿的圖片請按 Ctrl+V，也可以把圖片檔拖進畫面")
        bpaste.clicked.connect(lambda: self.ctl.paste_image_file())
        grid.addWidget(bpaste, 2, 0)
        bhelp = QToolButton(text="說明 F1")
        bhelp.setFixedHeight(26)
        bhelp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        bhelp.clicked.connect(self.ctl.toggle_help)
        grid.addWidget(bhelp, 2, 1, 1, 2)
        btailo = QToolButton(text="貼上臺羅拼音表")
        btailo.setFixedHeight(26)
        btailo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        btailo.setToolTip("貼上聲母／韻母／聲調／變調總表圖，可拖四角調大小、Ctrl+拖曳移動、Delete 刪除")
        btailo.clicked.connect(lambda: self.ctl.canvas.paste_tailo_chart())
        grid.addWidget(btailo, 3, 0, 1, 3)

        # PDF 授課：還沒開 PDF 只顯示一顆「開啟 PDF」，開了之後換成翻頁與編輯區
        self.open_btn = QToolButton(text="宗龍的台語課")
        self.open_btn.setFixedHeight(26)
        self.open_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.open_btn.setToolTip("開啟「宗龍的台語課」網站（自動切到滑鼠穿透，標記保留）；PDF 講義請用背景選單或 Ctrl+O")
        self.open_btn.clicked.connect(lambda: self.ctl.open_course_site())
        grid.addWidget(self.open_btn, 4, 0, 1, 3)  # 跟「貼上臺羅拼音表」同寬
        lay.addLayout(grid)
        self.pdf_box = QWidget()
        pl = QVBoxLayout(self.pdf_box)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(4)
        bprev = QToolButton(text="◀")
        bprev.setFixedSize(26, 26)
        bprev.setToolTip("上一頁（PgUp、Shift+空白鍵）")
        bprev.clicked.connect(lambda: self.ctl.canvas.goto_page(self.ctl.canvas.pdf.cur - 1, "bottom"))
        self.page_btn = QToolButton(text="1 / 1")
        self.page_btn.setFixedHeight(26)
        self.page_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.page_btn.setToolTip("點一下輸入頁碼跳頁")
        self.page_btn.clicked.connect(lambda: self.ctl.canvas.pdf_jump())
        bnext = QToolButton(text="▶")
        bnext.setFixedSize(26, 26)
        bnext.setToolTip("下一頁（PgDn、空白鍵）")
        bnext.clicked.connect(lambda: self.ctl.canvas.goto_page(self.ctl.canvas.pdf.cur + 1))
        for b in (bprev, self.page_btn, bnext):
            row.addWidget(b)
        pl.addLayout(row)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.cover_btn = QToolButton(checkable=True)
        self.cover_btn.setFixedSize(34, 26)
        self.cover_btn.setIconSize(QSize(22, 22))
        self.cover_btn.setIcon(make_icon(icons["cover"]))
        self.cover_btn.setToolTip("遮蓋：拖曳畫白色方塊蓋掉原有內容（例如挖空答案）")
        self.cover_btn.clicked.connect(lambda: self.ctl.set_tool("cover"))
        grid.addWidget(self.cover_btn, 0, 0)
        for n, (txt, tip, fn) in enumerate((("整頁", "整頁顯示（Ctrl+0）", lambda: self.ctl.canvas.pdf_fit("page")),
                                             ("頁寬", "符合頁寬", lambda: self.ctl.canvas.pdf_fit("width")))):
            b = QToolButton(text=txt)
            b.setFixedSize(34, 26)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            grid.addWidget(b, 0, n + 1)
        for n, (txt, tip, fn) in enumerate((("開啟", "開啟另一份 PDF（Ctrl+O）", lambda: self.ctl.open_pdf()),
                                             ("儲存", "標記與頁面修改存成 PDF（Ctrl+S；另存新檔 Ctrl+Shift+S）",
                                              lambda: self.ctl.save_pdf()))):
            b = QToolButton(text=txt)
            b.setFixedSize(34, 26)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            grid.addWidget(b, 1, n)
        bpage = QToolButton(text="頁面")
        bpage.setFixedSize(34, 26)
        bpage.setToolTip("插入、旋轉、移動、刪除頁面")
        bpage.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(bpage)
        menu.setStyleSheet(MENU_QSS)
        cv = lambda: self.ctl.canvas
        for item in (("在後面插入空白頁", lambda: cv().pdf_insert("blank")),
                        ("在後面插入四線三格頁", lambda: cv().pdf_insert("lines")),
                        ("在後面插入其他 PDF…", lambda: cv().pdf_insert("pdf")),
                        None,
                        ("向右旋轉 90°", lambda: cv().pdf_rotate(True)),
                        ("向左旋轉 90°", lambda: cv().pdf_rotate(False)),
                        ("這頁往前移", lambda: cv().pdf_move(-1)),
                        ("這頁往後移", lambda: cv().pdf_move(1)),
                        ("刪除這頁…", lambda: cv().pdf_delete()),
                        None,
                        ("另存新檔…（Ctrl+Shift+S）", lambda: self.ctl.save_pdf(True)),
                        ("關閉 PDF", lambda: self.ctl.close_pdf())):
            if item is None:
                menu.addSeparator()
                continue
            a = menu.addAction(item[0])
            a.triggered.connect(item[1])
        bpage.setMenu(menu)
        grid.addWidget(bpage, 1, 2)
        pl.addLayout(grid)
        lay.addWidget(self.pdf_box)
        self.pdf_box.hide()

        title.mousePressEvent = self.start_drag_from_child
        title.mouseMoveEvent = self.mouseMoveEvent
        title.mouseReleaseEvent = self.mouseReleaseEvent

    def start_drag_from_child(self, e):
        if e.button() == Qt.LeftButton:
            self.start_drag(e)

    def moved(self):
        self.ctl.place_tone_panel()

    def set_folded(self, folded):
        right = self.x() + self.width()
        self.body.setVisible(not folded)
        self.bfold.setText("▾" if folded else "▴")
        self.panel.adjustSize()
        self.adjustSize()
        if self.isVisible():
            self.move(right - self.width(), self.y())  # 以右邊為準，收合後仍貼在原位置
        self.ctl.settings.setValue("toolbar_folded", "true" if folded else "false")
        self.ctl.sync_ui()

    def toggle_fold(self):
        self.set_folded(self.body.isVisible())

    def sync(self):
        st, cv = self.ctl.st, self.ctl.canvas
        for i, b in enumerate(self.width_btns):
            b.setChecked(i == st.width_idx)
        for (t, i), b in self.color_btns.items():
            b.setChecked(t == st.translucent and i == st.color_idx)
        for k, b in self.tool_btns.items():
            if k == "spot":
                b.setChecked(st.spotlight)
            elif k == "mag":
                b.setChecked(st.magnifier)
            elif k == "curtain":
                b.setChecked(st.curtain)
            else:
                b.setChecked(k == st.tool)
        self.tailo_cb.blockSignals(True)
        self.tailo_cb.setChecked(st.tailo_auto)
        self.tailo_cb.blockSignals(False)
        self.bg_combo.setCurrentIndex([m for m, _ in BG_MODES].index(cv.bg_mode))
        self.zoom_btn.setText(f"{round(cv.scale * 100)}%")
        self.cover_btn.setChecked(st.tool == "cover")
        in_pdf = bool(cv.pdf) and cv.bg_mode == "pdf"
        if in_pdf:
            self.page_btn.setText(f"{cv.pdf.cur + 1} / {cv.pdf.count}")
        if self.pdf_box.isHidden() == in_pdf:
            self.pdf_box.setHidden(not in_pdf)
            self.open_btn.setHidden(in_pdf)
            if not self.body.isHidden():
                for w in (self.pdf_box, self.body, self.panel, self):
                    w.layout().activate()
                self.panel.adjustSize()
                self.adjustSize()
                if self.isVisible():  # 變高後別超出螢幕
                    geo = self.screen().availableGeometry()
                    self.move(self.x(), max(geo.top() + 4, min(self.y(), geo.bottom() - self.height() - 4)))


class TonePanel(Floating):
    def __init__(self, ctl, owner):
        super().__init__(owner)
        self.ctl = ctl
        lay = QVBoxLayout(self.panel)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(4)
        t = QLabel("聲調章")
        t.setObjectName("title")
        lay.addWidget(t)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(f"background:{BLACK}; color:{YELLOW}; border:2px solid {YELLOW};"
                                   f" border-radius: 12px; font-size: 16px; font-weight: bold; padding: 2px;")
        lay.addWidget(self.preview)
        self.base_btns, self.sandhi_btns = {}, {}
        for label, store, target in (("本調", self.base_btns, "base"), ("變調", self.sandhi_btns, "sandhi")):
            sec = QLabel(label)
            sec.setObjectName("sec")
            lay.addWidget(sec)
            grid = QGridLayout()
            grid.setSpacing(3)
            vals = list(range(1, 10)) + ([0] if target == "sandhi" else [])
            for n, v in enumerate(vals):
                b = QToolButton(text=str(v) if v else "無", checkable=True)
                b.setFixedSize(30, 24)
                b.setToolTip("不標變調" if v == 0 else f"第 {v} 聲")
                b.clicked.connect(lambda _=False, v=v, tg=target: self.ctl.set_tone(tg, v))
                if v == 0:
                    grid.addWidget(b, 3, 0, 1, 3)
                    b.setFixedSize(96, 22)
                else:
                    grid.addWidget(b, n // 3, n % 3)
                store[v] = b
            lay.addLayout(grid)

    def sync(self):
        st = self.ctl.st
        for v, b in self.base_btns.items():
            b.setChecked(v == st.tone_base)
        for v, b in self.sandhi_btns.items():
            b.setChecked(v == st.tone_sandhi)
        self.preview.setText(st.tone_text())


# ---------------------------------------------------------------- 浮動啟動鈕
class Launcher(QWidget):
    def __init__(self, ctl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.ctl = ctl
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(56, 56)
        self.setToolTip(f"{APP_NAME}：點一下開始畫（Alt+Q）\n把 PDF 拖到這裡＝用 PDF 授課\n右鍵：更多選項")
        self.setAcceptDrops(True)
        self._press = None
        self._moved = False
        self.icon = make_app_icon(128)

    def dragEnterEvent(self, e):
        Canvas.dragEnterEvent(self, e)

    def dropEvent(self, e):
        Canvas.dropEvent(self, e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(YELLOW), 2))
        p.setBrush(QColor(BLACK))
        p.drawEllipse(QRectF(3, 3, 50, 50))
        self.icon.paint(p, 12, 12, 32, 32)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._press is not None:
            self.move(e.globalPosition().toPoint() - self._press)
            self._moved = True

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if not self._moved:
                self.ctl.activate(screen=self.screen())
            else:
                self.ctl.settings.setValue("launcher_pos", self.pos())
            self._press = None
        elif e.button() == Qt.RightButton:
            self.ctl.menu.popup(e.globalPosition().toPoint())


# ---------------------------------------------------------------- 全域快捷鍵（Windows）
WM_HOTKEY = 0x0312
MOD_ALT, MOD_SHIFT, MOD_NOREPEAT = 0x0001, 0x0004, 0x4000
VK_F9 = 0x78
WM_OPEN_REQUEST = 0x8000 + 0x2A    # WM_APP＋：已在執行時，第二次開啟的 PDF 交給第一個程式
IPC_TITLE = "TaigiScreenPen_IPC_v2"
HWND_TOPMOST, HWND_NOTOPMOST = wintypes.HWND(-1), wintypes.HWND(-2)


def open_request_file():
    d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "TaigiScreenPen")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "open_request.txt")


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
                if msg.message == WM_OPEN_REQUEST:
                    QTimer.singleShot(0, lambda: self.cb(-1))
                    return True, 0
        except Exception:
            pass
        return False, 0


# ---------------------------------------------------------------- 主控
class Controller:
    def __init__(self, app):
        self.app = app
        self.settings = QSettings("Mingdao", "TaigiScreenPen")
        self.st = State(self.settings)
        self.active = False
        self.last_saved = None
        self.canvas = Canvas(self)
        self.toolbar = Toolbar(self, self.canvas)
        self.tone_panel = TonePanel(self, self.canvas)
        self._build_tray()
        self.launcher = Launcher(self)
        self._place_launcher()
        if self.settings.value("show_launcher", "true") == "true":
            self.launcher.show()
        self._register_hotkeys()

    # --- 系統匣
    def _build_tray(self):
        self.menu = QMenu()
        self.menu.setStyleSheet(MENU_QSS)
        a = self.menu.addAction("開始畫筆（Alt+Q 或 F9）")
        a.triggered.connect(lambda: self.activate())
        a = self.menu.addAction("開白板（Alt+B 或 Shift+F9）")
        a.triggered.connect(lambda: self.activate(bg="white"))
        a = self.menu.addAction("用 PDF 授課…（Ctrl+O）")
        a.triggered.connect(lambda: self.open_pdf())
        self.menu.addSeparator()
        self.act_frozen = QAction("開始時先凍結畫面", self.menu, checkable=True)
        self.act_frozen.setChecked(self.st.start_frozen)
        self.act_frozen.toggled.connect(self._set_start_frozen)
        self.menu.addAction(self.act_frozen)
        self.act_launcher = QAction("顯示浮動按鈕", self.menu, checkable=True)
        self.act_launcher.setChecked(self.settings.value("show_launcher", "true") == "true")
        self.act_launcher.toggled.connect(self._set_launcher)
        self.menu.addAction(self.act_launcher)
        a = self.menu.addAction("開啟存檔資料夾")
        a.triggered.connect(self._open_pics)
        a = self.menu.addAction("快捷鍵說明")
        a.triggered.connect(lambda: (self.activate(), self.toggle_help()))
        self.menu.addSeparator()
        a = self.menu.addAction("結束程式")
        a.triggered.connect(self.quit)
        self.tray = QSystemTrayIcon(make_app_icon(64))
        self.tray.setToolTip(f"{APP_NAME}：按 Alt+Q 或 F9 開始畫")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda r: self.activate() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()

    def _set_start_frozen(self, on):
        self.st.start_frozen = on
        self.st.save()

    def _set_launcher(self, on):
        self.settings.setValue("show_launcher", "true" if on else "false")
        self.launcher.setVisible(on and not self.active)

    def _open_pics(self):
        pics = os.path.join(os.path.expanduser("~"), "Pictures", "台語畫筆")
        os.makedirs(pics, exist_ok=True)
        os.startfile(pics)

    def _place_launcher(self):
        pos = self.settings.value("launcher_pos")
        geo = QGuiApplication.primaryScreen().availableGeometry()
        if isinstance(pos, QPoint) and any(s.availableGeometry().contains(pos) for s in QGuiApplication.screens()):
            self.launcher.move(pos)
        else:
            self.launcher.move(geo.right() - 80, geo.bottom() - 90)

    def _register_hotkeys(self):
        self.hk_widget = QWidget()
        self.hk_widget.setWindowTitle(IPC_TITLE)
        hwnd = int(self.hk_widget.winId())
        self.hk_filter = HotkeyFilter(self._on_hotkey)
        self.app.installNativeEventFilter(self.hk_filter)
        user32 = ctypes.windll.user32
        ok1 = user32.RegisterHotKey(hwnd, 1, MOD_NOREPEAT, VK_F9)
        user32.RegisterHotKey(hwnd, 2, MOD_SHIFT | MOD_NOREPEAT, VK_F9)
        ok3 = user32.RegisterHotKey(hwnd, 3, MOD_ALT | MOD_NOREPEAT, 0x51)  # Alt+Q：左手拇指＋無名指
        user32.RegisterHotKey(hwnd, 4, MOD_ALT | MOD_NOREPEAT, 0x42)        # Alt+B：白板
        if not (ok1 or ok3):
            self.tray.showMessage(APP_NAME, "Alt+Q 與 F9 都被其他程式佔用，請用浮動按鈕或系統匣圖示開始。",
                                  QSystemTrayIcon.Warning, 4000)

    def _on_hotkey(self, hid):
        if hid == -1:  # 另一個程式轉來的「開啟 PDF」
            try:
                with open(open_request_file(), encoding="utf-8") as fh:
                    path = fh.read().strip()
                os.remove(open_request_file())
            except OSError:
                return
            if path:
                QTimer.singleShot(0, lambda: self.open_pdf(path))
            return
        board = hid in (2, 4)
        if not self.active:
            self.activate(bg="white" if board else None)
        elif board:
            self.toggle_board("white")
        elif self.st.tool == "pass":
            self.set_tool("pen")  # 穿透中按開關鍵＝回到畫筆
        else:
            self.deactivate()

    # --- 開始／結束
    def activate(self, screen=None, bg=None):
        if self.active:
            if bg:
                self.canvas.set_bg(bg)
            return
        scr = screen or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        cv = self.canvas
        cv.reset()
        cv.scr = scr
        self.st.number = 1
        if self.st.tool == "pass":
            self.st.tool = "pen"
        if bg:
            cv.bg_mode = bg
        elif self.st.start_frozen:
            cv.snapshot = scr.grabWindow(0)
            cv.bg_mode = "frozen"
        cv.setWindowFlag(Qt.WindowTransparentForInput, False)
        cv.setGeometry(scr.geometry())
        self.active = True
        self.launcher.hide()
        cv.show()
        cv.raise_()
        cv.activateWindow()
        cv.setFocus()
        self._place_toolbar()
        self.toolbar.show()
        self.sync_ui()
        cv.update_cursor()
        cv.show_toast("畫筆開始　F1 看左手快捷鍵　Esc 結束", 1600)

    # --- 對話框
    def modal(self, fn, *a, **kw):
        """跳出對話框前先暫時取消畫布、工具列的「永遠在最上層」，否則對話框會被壓在全螢幕畫布底下，
        看不到也點不到，整個畫面就像當掉（v2.2 以前的「畫面定格」）。關閉後再恢復置頂。"""
        wins = [w for w in (self.canvas, self.toolbar, self.tone_panel) if w.isVisible()]
        sw = ctypes.windll.user32.SetWindowPos
        sw.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        flags = 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        for w in wins:
            sw(int(w.winId()), HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        try:
            return fn(*a, **kw)
        finally:
            for w in wins:
                if w.isVisible():
                    sw(int(w.winId()), HWND_TOPMOST, 0, 0, 0, 0, flags)
            if self.active and self.canvas.isVisible():
                self.canvas.raise_()
                self.canvas.activateWindow()
                self.canvas.setFocus()

    def paste_image_file(self):
        """「貼圖」鈕：選擇圖檔（可多選）貼在畫面中央，貼好後自動選取。"""
        cv = self.canvas
        start = self.settings.value("img_dir", os.path.join(os.path.expanduser("~"), "Pictures"))
        pats = " ".join("*" + e for e in IMAGE_EXTS)
        paths, _ = self.modal(QFileDialog.getOpenFileNames, cv if self.active else None, "選擇要貼上的圖片", start,
                              f"圖片檔 ({pats})")
        if not paths:
            return
        self.settings.setValue("img_dir", os.path.dirname(paths[0]))
        imgs = [im for im in (QImage(f) for f in paths) if not im.isNull()]
        if not imgs:
            cv.show_toast("這些檔案無法當成圖片開啟", 2400)
            return
        cv._place_images(imgs, QPointF(cv.width() / 2, cv.height() / 2))

    # --- PDF 講義
    def open_pdf(self, path=None):
        cv = self.canvas
        if cv.pdf and not self.confirm_close_pdf():
            return
        if not path:
            start = self.settings.value("pdf_dir", os.path.join(os.path.expanduser("~"), "Documents"))
            path, _ = self.modal(QFileDialog.getOpenFileName, cv if self.active else None, "開啟 PDF 講義", start, "PDF 檔 (*.pdf)")
            if not path:
                return
        try:
            doc = PdfDoc(path)
        except Exception as ex:
            self.modal(QMessageBox.warning, cv if self.active else None, APP_NAME, f"無法開啟這份 PDF：\n{path}\n\n{ex}")
            return
        self.settings.setValue("pdf_dir", os.path.dirname(path))
        if cv.pdf:
            cv.close_pdf()
        if not self.active:
            self.activate()
        elif self.st.tool == "pass":
            self.set_tool("pen")  # 穿透中不能畫 PDF，先回到畫筆
        cv.enter_pdf(doc)
        cv.raise_()
        cv.activateWindow()
        cv.setFocus()
        cv.update_cursor()

    def save_pdf(self, save_as=False):
        cv = self.canvas
        pdf = cv.pdf
        if not pdf:
            cv.show_toast("目前沒有開啟 PDF")
            return False
        if cv.editor:
            cv.editor.commit()
        cv._pdf_store()
        target = None if save_as else pdf.save_path
        if not target:
            base, _ = os.path.splitext(pdf.path)
            default = base if base.endswith("_台語畫筆") else base + "_台語畫筆"
            target, _ = self.modal(QFileDialog.getSaveFileName, cv, "儲存 PDF（含標記與頁面修改）", default + ".pdf", "PDF 檔 (*.pdf)")
            if not target:
                return False
            if not target.lower().endswith(".pdf"):
                target += ".pdf"
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            pdf.save(target)
        except PermissionError:
            QApplication.restoreOverrideCursor()
            self.modal(QMessageBox.warning, cv, APP_NAME, f"無法寫入：\n{target}\n\n這個檔案可能正被其他程式開著（例如 Edge、Acrobat），"
                                              "請先關掉那個程式再存，或改用「另存新檔」換一個檔名。")
            return False
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            self.modal(QMessageBox.warning, cv, APP_NAME, f"儲存失敗：\n{ex}")
            return False
        QApplication.restoreOverrideCursor()
        cv.show_toast("已儲存 PDF：" + os.path.basename(target), 2600)
        return True

    def confirm_close_pdf(self):
        """PDF 有未存的修改時詢問；回傳 False 表示使用者按了取消。"""
        cv = self.canvas
        if not cv.pdf:
            return True
        if cv.editor:
            cv.editor.commit()
        if not cv.pdf.dirty:
            return True
        box = QMessageBox(QMessageBox.Question, APP_NAME,
                          f"「{cv.pdf.name()}」的標記或頁面修改還沒儲存，要存成 PDF 嗎？", parent=cv)
        b_save = box.addButton("儲存", QMessageBox.AcceptRole)
        b_drop = box.addButton("不儲存", QMessageBox.DestructiveRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(b_save)
        self.modal(box.exec)
        if box.clickedButton() is b_save:
            return self.save_pdf()
        return box.clickedButton() is b_drop

    def close_pdf(self):
        if self.confirm_close_pdf():
            self.canvas.close_pdf()

    def open_course_site(self):
        """開「宗龍的台語課」網站：先切到滑鼠穿透，瀏覽器才不會被畫布蓋住、也能直接操作。"""
        if self.st.tool != "pass":
            self.set_tool("pass")
        QDesktopServices.openUrl(QUrl(COURSE_URL))

    def deactivate(self):
        if not self.active:
            return True
        if self.canvas.editor:
            self.canvas.editor.commit()
        if not self.confirm_close_pdf():
            return False
        self.active = False
        self.settings.setValue("toolbar_pos", self.toolbar.pos())
        self.st.save()
        self.st.spotlight = self.st.magnifier = self.st.curtain = False
        self.tone_panel.hide()
        self.toolbar.hide()
        self.canvas.hide()
        self.canvas.reset()
        if self.settings.value("show_launcher", "true") == "true":
            self.launcher.show()
        return True

    def quit(self):
        if not self.deactivate():
            return
        try:
            ctypes.windll.user32.UnregisterHotKey(int(self.hk_widget.winId()), 1)
            ctypes.windll.user32.UnregisterHotKey(int(self.hk_widget.winId()), 2)
        except Exception:
            pass
        self.tray.hide()
        self.app.quit()

    def _place_toolbar(self):
        tb = self.toolbar
        folded = self.settings.value("toolbar_folded", "false") == "true"
        tb.body.setVisible(not folded)
        tb.bfold.setText("▾" if folded else "▴")
        tb.panel.adjustSize()
        tb.adjustSize()
        geo = self.canvas.scr.availableGeometry()
        pos = self.settings.value("toolbar_pos")
        if isinstance(pos, QPoint) and geo.contains(pos) and geo.contains(pos + QPoint(tb.width() - 1, 40)):
            tb.move(pos)
        else:
            tb.move(geo.right() - tb.width() - 12, geo.top() + max(8, (geo.height() - tb.height()) // 2))

    def place_tone_panel(self):
        if not self.tone_panel.isVisible():
            return
        tb, tp = self.toolbar, self.tone_panel
        tp.adjustSize()
        geo = self.canvas.scr.availableGeometry() if self.canvas.scr else tb.screen().availableGeometry()
        btn = tb.tool_btns["tone"]
        y = btn.mapToGlobal(QPoint(0, 0)).y() - 40
        y = max(geo.top() + 4, min(y, geo.bottom() - tp.height() - 4))
        x = tb.x() - tp.width() - 6
        if x < geo.left():
            x = tb.x() + tb.width() + 6
        tp.move(x, y)

    def hide_ui(self):
        self.toolbar.hide()
        self.tone_panel.hide()
        self.canvas.hide()

    def show_ui(self):
        if not self.active:
            return
        self.canvas.show()
        self.canvas.raise_()
        self.canvas.activateWindow()
        self.canvas.setFocus()
        self.toolbar.show()
        self.sync_ui()

    def raise_ui(self):
        self.toolbar.raise_()
        if self.tone_panel.isVisible():
            self.tone_panel.raise_()

    def sync_ui(self):
        self.toolbar.sync()
        self.tone_panel.sync()
        want = self.active and self.st.tool == "tone" and self.toolbar.isVisible() and self.toolbar.body.isVisible()
        if want and not self.tone_panel.isVisible():
            self.tone_panel.show()
            self.place_tone_panel()
        elif not want:
            self.tone_panel.hide()

    # --- 設定
    def set_tool(self, t):
        cv = self.canvas
        if cv.editor:
            cv.editor.commit()
        was_pass = self.st.tool == "pass"
        if t != "move" and cv.selected is not None:
            cv.select(None)
        if t == "pass" and cv.bg_mode != "live":
            cv.set_bg("live")
            cv.show_toast("滑鼠穿透只能在「即時畫面」使用，已切回即時畫面")
        self.st.tool = t
        if (t == "pass") != was_pass:
            cv.setWindowFlag(Qt.WindowTransparentForInput, t == "pass")
            cv.show()
            if t != "pass":
                cv.raise_()
                cv.activateWindow()
                cv.setFocus()
            self.toolbar.show()
            self.toolbar.raise_()
            self.toolbar.update()
        if t == "pass":
            cv.show_toast("滑鼠穿透中：可以操作底下的程式，標記會留著", 2200)
        cv.update_cursor()
        self.sync_ui()
        cv.update()

    def set_color(self, i, translucent):
        self.st.color_idx, self.st.translucent = i, translucent
        if self.st.tool in ("eraser", "laser", "zoomrect", "pass", "check", "cross", "tone", "cover", "move"):
            self.set_tool("pen")
        self.sync_ui()

    def set_width(self, i):
        self.st.width_idx = i
        self.sync_ui()

    def set_tailo(self, on):
        self.st.tailo_auto = on
        self.st.save()

    def set_tone(self, which, v):
        if which == "base":
            self.st.tone_base = v
        else:
            self.st.tone_sandhi = v
        if self.st.tool != "tone":
            self.set_tool("tone")
        self.sync_ui()

    def toggle_spotlight(self):
        self.st.spotlight = not self.st.spotlight
        if self.st.spotlight:
            self.st.magnifier = False
        self.sync_ui()
        self.canvas.update()

    def toggle_curtain(self):
        self.st.curtain = not self.st.curtain
        self.sync_ui()
        self.canvas.update()

    def toggle_magnifier(self):
        if self.st.magnifier:
            self.st.magnifier = False
            self.sync_ui()
            self.canvas.update()
            return

        def on():
            self.st.magnifier = True
            self.st.spotlight = False
            self.sync_ui()
            self.canvas.update()
        self.canvas.freeze(on)

    def toggle_help(self):
        self.canvas.help = not self.canvas.help
        self.canvas.update()

    def zoom(self, f):
        cv = self.canvas
        cv.zoom_at(QPointF(cv.width() / 2, cv.height() / 2), f)

    def toggle_board(self, kind="white"):
        cv = self.canvas
        if cv.bg_mode == kind:
            cv.set_bg(getattr(self, "_board_prev", None) or "live")
        else:
            if cv.bg_mode not in ("white", "black", "lines", "grid"):
                self._board_prev = cv.bg_mode
            cv.set_bg(kind)

    def set_pen(self, highlighter):
        """F＝實色畫筆、S＝螢光筆（同一個顏色）。"""
        self.st.translucent = highlighter
        self.set_tool("pen")
        self.st.save()

    # --- 鍵盤
    def handle_key_release(self, e):
        cv = self.canvas
        if e.nativeVirtualKey() == 0x20 and not e.isAutoRepeat() and cv.space_held:
            cv.space_up()
            return True
        return False

    def handle_key(self, e):
        cv = self.canvas
        vk = e.nativeVirtualKey()
        m = e.modifiers()
        ctrl, alt, shift = bool(m & Qt.ControlModifier), bool(m & Qt.AltModifier), bool(m & Qt.ShiftModifier)
        if cv.help:
            cv.help = False
            cv.update()
            return True
        if vk == 0x1B:  # Esc
            if cv.zsel or cv.cur:
                cv.zsel = cv.cur = None
                cv.update()
            elif cv.selected is not None:
                cv.select(None)
            else:
                self.deactivate()
            return True
        if vk == 0x70:  # F1
            self.toggle_help()
            return True
        center = cv.mouse if cv.rect().contains(cv.mouse.toPoint()) else QPointF(cv.width() / 2, cv.height() / 2)
        in_pdf = bool(cv.pdf) and cv.bg_mode == "pdf"
        if vk == 0x2E and not ctrl and not alt and cv.selected is not None:  # Delete：刪除選取的標記
            cv.delete_selected()
            return True
        if in_pdf and not ctrl and not alt and vk == 0x20 and not shift:
            if not e.isAutoRepeat() and not cv.space_held:
                cv.space_down()  # 放開時沒拖曳過才翻頁（見 handle_key_release）
            return True
        if in_pdf and not ctrl and not alt:  # PDF 翻頁（簡報筆的上下頁鍵也是 PgUp／PgDn）
            nav = {0x20: -1 if shift else 1, 0x22: 1, 0x21: -1, 0x27: 1, 0x25: -1, 0x28: 1, 0x26: -1}
            if vk in nav:
                d = nav[vk]
                cv.goto_page(cv.pdf.cur + d, "top" if d > 0 else "bottom")
                return True
            if vk in (0x24, 0x23):
                cv.goto_page(0 if vk == 0x24 else cv.pdf.count - 1)
                return True
        if ctrl and not alt:  # Ctrl 組合：小指按 Ctrl
            if vk in (0x5A, 0x08):
                cv.redo() if shift else cv.undo()
            elif vk == 0x59:
                cv.redo()
            elif vk == 0x2E:
                cv.clear_all()
            elif vk == 0x43:
                cv.copy_image()
            elif vk == 0x56:
                cv.paste_image()
            elif vk == 0x4F:
                QTimer.singleShot(0, self.open_pdf)
            elif vk == 0x53 and cv.pdf:
                QTimer.singleShot(0, lambda: self.save_pdf(shift))
            elif vk == 0x53:
                cv.save_image()
            elif vk == 0x50:
                cv.print_image()
            elif vk in (0x30, 0x60):
                cv.zoom_reset()
            elif vk in (0xBB, 0x6B):
                cv.zoom_at(center, 1.25)
            elif vk in (0xBD, 0x6D):
                cv.zoom_at(center, 0.8)
            else:
                return False
            return True
        if alt and not ctrl:  # Alt 組合：拇指按 Alt
            if 0x31 <= vk <= 0x34:
                self.set_width(vk - 0x31)
            elif vk == 0x51:
                self._on_hotkey(3)
            elif vk == 0x42:
                self._on_hotkey(4)
            else:
                return False
            return True
        if ctrl or alt:
            return False
        # 單鍵（可加 Shift）：全部在左手區
        if self.st.tool == "tone" and 0x31 <= vk <= 0x39:
            self.set_tone("sandhi" if shift else "base", vk - 0x30)
        elif 0x31 <= vk <= 0x35:
            self.set_color(vk - 0x31, shift)
        elif vk == 0x09:
            self.toolbar.toggle_fold()
        elif vk == 0x71:
            self.toggle_spotlight()
        elif vk == 0x72:
            self.toggle_magnifier()
        elif vk == 0x74:
            self.toggle_curtain()
        elif vk == 0x73:
            cv.zoom_reset() if shift else self.set_tool("zoomrect")
        elif vk == 0x51:
            self.set_tool("pass")
        elif vk == 0x57:
            self.set_tool("fellipse" if shift else "ellipse")
        elif vk == 0x45:
            cv.clear_all() if shift else self.set_tool("eraser")
        elif vk == 0x52:
            self.set_tool("frect" if shift else "rect")
        elif vk == 0x54:
            self.set_tool("text")
        elif vk == 0x41:
            self.set_tool("laser")
        elif vk == 0x53:
            self.set_pen(True)
        elif vk == 0x44:
            self.set_tool("darrow" if shift else "arrow")
        elif vk == 0x46:
            self.set_pen(False)
        elif vk == 0x47:
            self.set_tool("line")
        elif vk == 0x5A:
            cv.redo() if shift else cv.undo()
        elif vk == 0x58:
            self.set_tool("cross")
        elif vk == 0x43:
            self.set_tool("check")
        elif vk == 0x56:
            self.set_tool("number" if shift else "tone")
        elif vk == 0x42:
            self.toggle_board("lines" if shift else "white")
        elif vk == 0x6B:
            self.zoom(1.25)
        elif vk == 0x6D:
            self.zoom(0.8)
        else:
            return False
        return True

def single_instance():
    ctypes.windll.kernel32.CreateMutexW(None, False, "Mingdao_TaigiScreenPen_SingleInstance")
    return ctypes.windll.kernel32.GetLastError() != 183


def install_error_log():
    import traceback
    log_dir = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "TaigiScreenPen")
    os.makedirs(log_dir, exist_ok=True)
    log = os.path.join(log_dir, "error.log")

    def hook(et, ev, tb):
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(datetime.datetime.now().isoformat() + "\n" + "".join(traceback.format_exception(et, ev, tb)) + "\n")
    sys.excepthook = hook


def main():
    install_error_log()
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mingdao.TaigiScreenPen")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(make_app_icon(64))
    pdf_arg = next((a for a in sys.argv[1:] if a.lower().endswith(".pdf") and os.path.isfile(a)), None)
    if not single_instance():
        hwnd = ctypes.windll.user32.FindWindowW(None, IPC_TITLE)
        if pdf_arg and hwnd:  # 用「開啟檔案」叫出時，把 PDF 交給已在執行的程式
            with open(open_request_file(), "w", encoding="utf-8") as fh:
                fh.write(os.path.abspath(pdf_arg))
            ctypes.windll.user32.PostMessageW(hwnd, WM_OPEN_REQUEST, 0, 0)
            return 0
        extra = "" if hwnd else "\n\n（若執行中的是舊版，請先在系統匣圖示按右鍵「結束程式」，再開新版。）"
        QMessageBox.information(None, APP_NAME, f"{APP_NAME}已經在執行中。\n請按 Alt+Q（或 F9）或點右下角系統匣圖示開始畫。{extra}")
        return 0
    ctl = Controller(app)
    app._ctl = ctl
    if pdf_arg:
        QTimer.singleShot(300, lambda: ctl.open_pdf(os.path.abspath(pdf_arg)))
    elif "--activate" in sys.argv:
        QTimer.singleShot(300, lambda: ctl.activate())
    elif "--quiet" not in sys.argv:
        ctl.tray.showMessage(APP_NAME, "已在背景待命：按 Alt+Q（或 F9）開始畫，Alt+B 開白板。", QSystemTrayIcon.Information, 3500)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
