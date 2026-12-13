# 第三方套件與隨附元件授權說明

clip-bridge 原始碼採用 **MIT 授權**（見 [LICENSE](LICENSE)）。

## 原始碼相依套件

| 套件 | 用途 | 授權 |
|---|---|---|
| [pystray](https://github.com/moses-palmer/pystray) | Windows 系統匣圖示與選單 | LGPL-3.0 |
| [Pillow](https://github.com/python-pillow/Pillow) | 圖片轉換與程式圖示繪製 | MIT-CMU（HPND） |
| [qrcode](https://github.com/lincolnloop/python-qrcode) | 產生手機配對條碼（QR） | BSD |
| [pillow-heif](https://github.com/bigcat88/pillow_heif)（選用） | 讀取 iPhone 相機的 HEIC 照片 | 原始碼 BSD-3-Clause；Windows 預編譯套件內含 libheif、libde265（LGPL-3.0）與 x265（GPL-2.0） |
| six、colorama | 上述套件的相依套件 | MIT、BSD |

## 隨附於 Windows 一鍵安裝包／綠色懶人包的第三方元件

| 元件 | 來源 | 授權 |
|---|---|---|
| [cloudflared.exe](https://github.com/cloudflare/cloudflared) | Cloudflare 官方 Windows 64 位元原版執行檔（未修改） | Apache-2.0 |
| Python 執行環境 | [Python Software Foundation](https://www.python.org/) | PSF-2.0 |

## 預編譯安裝包授權聲明

- 本倉庫的 clip-bridge 原始碼本身以 MIT 授權公開；你可以自由依 MIT 條款使用、修改或重新散布原始碼。
- 為完整支援 iPhone HEIC 照片，預編譯的 Windows 一鍵安裝包（`clip-bridge-Setup.exe`）與綠色懶人包（`clip-bridge-portable-win64.zip`）內含上述 `pillow-heif`（含 GPL-2.0 的 x265）、`pystray`（LGPL-3.0）與官方原版 `cloudflared.exe`（Apache-2.0）。因此**預編譯安裝包整體依 GPL-2.0 授權散布**；本專案完整公開原始碼與一鍵建置腳本（`build_release.ps1`），任何人皆可檢視、替換 `pystray` 或移除 `pillow-heif` 後自行重新編譯。
