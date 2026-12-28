# 螢幕錄影 單機版 v4 原始碼

© 2026 詹宗龍（臺中明道中學）。依 GPL-3.0-only 授權，全文見 [LICENSE](LICENSE)。

打包：`powershell -ExecutionPolicy Bypass -File build.ps1`（套件版本見 `requirements.txt`）

使用的開源元件與原始碼：

- [PySide6／Qt](https://code.qt.io/cgit/pyside/pyside-setup.git/)：LGPL-3.0
- [PyAV](https://github.com/PyAV-Org/PyAV)：BSD-3-Clause
- [PyAV 內附的 FFmpeg 編譯設定](https://github.com/PyAV-Org/pyav-ffmpeg)：含下列 GPL 元件
- [FFmpeg](https://ffmpeg.org/)：LGPL／GPL
- [x264](https://code.videolan.org/videolan/x264)：GPL-2.0-or-later
- [x265](https://bitbucket.org/multicoreware/x265_git)：GPL-2.0-or-later
- [SoundCard](https://github.com/bastibe/SoundCard)：BSD-3-Clause
- [NumPy](https://github.com/numpy/numpy)：BSD-3-Clause
- [PyInstaller](https://github.com/pyinstaller/pyinstaller)：GPL-2.0（含打包例外條款）
