# 螢幕錄影 v3：建置環境並打包成單一 exe（雙擊即可使用，不需安裝）
# 著作權所有 (c) 2026 詹宗龍（臺中明道中學）
# SPDX-License-Identifier: GPL-3.0-only
Set-Location $PSScriptRoot
$venv = Join-Path $PSScriptRoot "..\.venv"
if (-not (Test-Path $venv)) {
    python -m venv $venv
}
$py = Join-Path $venv "Scripts\python.exe"
& $py -m pip install -q PySide6-Essentials av numpy soundcard pyinstaller
& $py -c "from PySide6.QtWidgets import QApplication; import screen_recorder as s; a=QApplication([]); s.app_icon(256).pixmap(256,256).save('icon.ico')"
& $py -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name ScreenRecorderV3 --icon icon.ico `
    --collect-data soundcard `
    --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtPdf --exclude-module PySide6.QtSvg --exclude-module PySide6.QtOpenGL `
    --exclude-module tkinter --exclude-module PIL `
    screen_recorder.py
if ($LASTEXITCODE -ne 0) { Write-Host "打包失敗"; exit 1 }
Move-Item -Force dist\ScreenRecorderV3.exe "dist\螢幕錄影v3.exe"
Write-Host "完成：dist\螢幕錄影v3.exe"
