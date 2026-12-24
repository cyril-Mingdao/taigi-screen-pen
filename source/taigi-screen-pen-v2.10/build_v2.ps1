# 台語螢幕畫筆 v2（PDF 授課版）：建置環境並打包成單一 exe
# pymupdf 2.x 會順便裝「版面分析」(onnx 模型)，授課用不到又會讓 exe 開 PDF 失敗，打包時排除
# 著作權所有 (c) 2026 詹宗龍（臺中明道中學）
# SPDX-License-Identifier: AGPL-3.0-only
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    python -m venv .venv
}
.venv\Scripts\python -m pip install -q PySide6-Essentials pyinstaller pymupdf
if (-not (Test-Path icon.ico)) {
    .venv\Scripts\python -c "from PySide6.QtWidgets import QApplication; import taigi_pen_v2 as t; a=QApplication([]); t.make_app_icon(256).pixmap(256,256).save('icon.ico')"
}
.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed `
    --name TaigiScreenPenV2 --icon icon.ico `
    --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick `
    --exclude-module tkinter `
    --add-data "tailo_chart.png;." `
    --exclude-module pymupdf.layout --exclude-module pymupdf4llm --exclude-module onnxruntime `
    --exclude-module numpy --exclude-module networkx --exclude-module yaml --exclude-module tabulate `
    taigi_pen_v2.py
if ($LASTEXITCODE -ne 0) { Write-Host "打包失敗"; exit 1 }
Move-Item -Force dist\TaigiScreenPenV2.exe "dist\台語螢幕畫筆v2.exe"
Write-Host "完成：dist\台語螢幕畫筆v2.exe"
