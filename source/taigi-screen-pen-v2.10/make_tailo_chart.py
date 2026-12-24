# -*- coding: utf-8 -*-
"""
由 tailo_chart_orig.png 產生 tailo_chart.png（台語螢幕畫筆「貼上臺羅拼音表」用圖）：
左欄「合唇音、舌尖音…」由橫躺改成直排正寫；羅馬字的調符（´ ` ^ ¯ ̍）改成紅色。
著作權所有 (c) 2026 詹宗龍（臺中明道中學）
本程式是自由軟體，依 GNU Affero 通用公共授權條款 第 3 版（AGPL-3.0-only）授權，可自由使用、修改、散布；
不附任何擔保。授權全文見同資料夾的 LICENSE。
SPDX-License-Identifier: AGPL-3.0-only
用法：python make_tailo_chart.py（需要 Pillow、numpy、scipy）
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
RED = np.array([230, 0, 18], float)
FONT = r"C:\Windows\Fonts\msjhbd.ttc"

# 左欄發音部位：(上框線下緣, 下框線上緣, 文字)；欄位 x 4～100
LABELS = [(5, 217, "合唇音"), (220, 433, "舌尖音"), (436, 649, "舌根音"),
          (652, 864, "舌齒音"), (867, 1080, "喉音")]
LABEL_X = (4, 101)

# 調符所在範圍（原圖像素座標 x0, y0, x1, y1），範圍內與之相交的筆畫整個改紅
MARKS = [
    (405, 1164, 416, 1175),     # 虎 hóo 的 ´
    (671, 1164, 683, 1175),     # 豹 pà 的 `
    (1149, 1165, 1169, 1176),   # 猴 kâu 的 ^
    (1416, 1182, 1429, 1185),   # 象 tshiūnn 的 ¯
    (1650, 1165, 1656, 1177),   # 鹿 lo̍k 的 ̍
    (370, 1290, 401, 1317),     # á
    (608, 1290, 638, 1317),     # à
    (1107, 1295, 1155, 1318),   # â
    (1360, 1306, 1403, 1314),   # ā
    (1611, 1238, 1615, 1249),   # a̍h
    (1609, 1299, 1613, 1309),   # a̍p
    (1617, 1360, 1621, 1370),   # a̍t
    (1612, 1420, 1616, 1430),   # a̍k
]


def redden_marks(a):
    lum = a.mean(2)
    for x0, y0, x1, y1 in MARKS:
        wx0, wy0, wx1, wy1 = x0 - 4, y0 - 4, x1 + 4, y1 + 4
        win = lum[wy0:wy1, wx0:wx1]
        lab, _ = ndimage.label(win < 200)
        ids = set(np.unique(lab[4:-4, 4:-4])) - {0}
        sel = ndimage.binary_dilation(np.isin(lab, list(ids)), iterations=1)
        bg = a[wy0, wx0].astype(float)          # 範圍角落＝底色（白或淺黃）
        bgl = bg.mean()
        t = np.clip((bgl - win) / max(bgl, 1), 0, 1)[..., None]
        out = (1 - t) * bg + t * RED
        blk = a[wy0:wy1, wx0:wx1]
        blk[sel] = out[sel]


def upright_labels(im):
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, 64)
    x0, x1 = LABEL_X
    for top, bot, text in LABELS:
        bg = im.getpixel((x0 + 4, top + 4))
        d.rectangle((x0, top, x1 - 1, bot), fill=bg)
        step = 68
        y = (top + bot) / 2 - step * len(text) / 2
        for ch in text:
            d.text(((x0 + x1) / 2, y + step / 2), ch, font=font, fill=(0, 0, 0), anchor="mm")
            y += step


def main():
    im = Image.open(os.path.join(HERE, "tailo_chart_orig.png")).convert("RGB")
    a = np.array(im)
    redden_marks(a)
    im = Image.fromarray(a)
    upright_labels(im)
    im.save(os.path.join(HERE, "tailo_chart.png"))
    print("完成：tailo_chart.png")


if __name__ == "__main__":
    main()
