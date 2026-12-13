# 洛伊剪貼簿 啪啦本舖（clip-bridge）

作者：**啪啦本舖洛伊（[Palahonpo.com/clip](https://palahonpo.com/clip/)）**

> **⚠️ 免費防盜賣聲明**：本工具由 **啪啦本舖洛伊（[https://palahonpo.com/clip/](https://palahonpo.com/clip/)）** 免費開源製作，**僅供個人免費使用，嚴禁任何形式的商業販售、打包轉賣、收費代裝或移除作者署名**！如果您是花錢買來的，代表您遇到不肖盜賣商，請立即要求退款並認明唯一官方網站 **palahonpo.com**。

讓 **iPhone / Android 手機和 Windows 電腦共用剪貼簿**。在手機上按一下，電腦會自動判斷這次要把手機複製的送到電腦，還是把電腦複製的拿回手機；傳反了 1 分鐘內再按一次就立刻反過來！

- **點開就能用**：提供 Windows 一鍵安裝包，**免裝 Python、免買網址、免註冊帳號**。
- **文字保留格式**：手機複製的粗體、項目清單、顏色、超連結，貼進 Word、Notion、Gmail 還是原本的樣子。
- **圖片雙向互傳**：支援 iPhone HEIC 照片、截圖與透明 PNG；電腦複製的圖片還能直接存進 iPhone「照片」相簿。
- **自動保護隱私**：完全開源、資料不經過開發者伺服器、不記錄剪貼簿內容、遇到密碼管理器自動拒傳（詳見 [隱私與防毒驗證說明](SECURITY.md)）。

> **English summary.** clip-bridge syncs the clipboard between iPhone/Android and Windows PC with one tap. Includes a zero-config Windows installer with 3 switchable connection modes (instant free Quick Tunnel, same-Wi-Fi LAN mode, and custom-domain Cloudflare Tunnel), rich-text formatting preservation, two-way image sync (including HEIC), and smart direction auto-detection.

---

## 新手最簡單用法（3 步開始用！）

1. 到右側 **Releases** 頁面下載 **`LoyClip-Palahonpo-Setup.exe`**（一鍵安裝檔，裝好後程式名稱為「洛伊剪貼簿 啪啦本舖」；喜歡免安裝也可下載 `LoyClip-Palahonpo-Portable.zip`）。
   - *小提醒*：第一次執行如果 Windows 跳出藍色視窗「Windows 已保護您的電腦」，點「**其他資訊**」→「**仍要執行**」即可（我們沒花錢買付費簽章，安全與防毒驗證請看 [SECURITY.md](SECURITY.md)）。
2. 點兩下「下一步 → 完成」裝好後，瀏覽器會自動打開設定頁，等約 5～10 秒會自動亮綠燈並出現 **QR 條碼**。
3. **用手機相機掃條碼**打開手機設定頁：
   - **最簡單（Android / iPhone 通用）**：直接點「**這支手機改用網頁版**」，按一下大按鈕就互傳成功！（還可加入手機主畫面）
   - **iPhone 一鍵安裝現成捷徑（動作按鈕／背面輕點）**：掃完條碼後在手機設定頁直接點按鈕安裝現成的兩個空白捷徑（① [電腦送回 先安裝](https://www.icloud.com/shortcuts/b16bd4d6868f41a083b4151a730e6b48) → ② [洛伊剪貼簿](https://www.icloud.com/shortcuts/20a79932e239460ea190fef7e5082408)），貼上你的網址與金鑰就完成！（喜歡自己手動拼也能看 [docs/phone-setup.md](docs/phone-setup.md)）

> 關掉設定網頁後程式還是會在右下角系統匣默默運作；想再打開條碼設定頁時，**直接再點兩下桌面圖示**就會自動彈出來！

---

## 三種連線方式：哪一種最好用？

電腦設定頁上方可以直接點選切換，不用開指令視窗：

| 模式 | 最適合誰 | 優點 | 唯一限制 |
|---|---|---|---|
| **免費臨時連線（預設）** | **純新手、Android、不想設定的人** | 免買網址、免辦帳號、4G/5G 跟 Wi-Fi 都能連，開網頁版最方便 | 重開電腦後會換新條碼，手機重掃一下就好（約 2 秒） |
| **家裡同 Wi-Fi 模式** | **沒買網址、想綁 iPhone 動作按鈕／背面輕點的人** | 免費、**重開電腦網址不會換**，設一次捷徑就能一直按 | 手機與電腦需連同一個 Wi-Fi；第一次切換若跳防火牆請點「允許存取」 |
| **綁定自己的網址（進階）** | **自己有買網址放在 Cloudflare 的人** | **最完美滿血版**：網址永久固定、4G/5G 與 Wi-Fi 全通、網頁版跟捷徑都免重掃 | 需要一個自己的網域（在設定頁輸入網域按一鍵設定就會自動帶你登入綁定） |

---

## 方向怎麼自動判斷？

電腦會記住上一次兩邊同步的指紋（只存雜湊值，不存原文），並即時感應你在電腦按下複製的時間：

- **只有手機有新複製** → `手機 → 電腦`
- **只有電腦有新複製**（或手機剪貼簿是空的）→ `電腦 → 手機`
- **兩邊都有新複製**：電腦是在 **25 秒內**剛複製的就 `電腦 → 手機`，超過 25 秒就 `手機 → 電腦`
- **電腦是密碼管理器複製的密碼、或是空的／非圖片檔案** → 一律保護不外傳
- **猜錯了怎麼辦？** 1 分鐘內再按一次就會立刻反過來，把電腦原本的剪貼簿完整還原！
- 也可以在右下角咖啡色圖示按右鍵 →「一鍵同步的方向」改成固定單一方向。

---

## 隱私與安全證明

完整檢查方式與防毒掃描說明請看 **[SECURITY.md](SECURITY.md)**：
- 100% 公開原始碼，可自行檢視或重新編譯。
- 剪貼簿內容只在你的手機與這台電腦之間傳送，不經過任何開發者伺服器。
- 紀錄檔只記方向與字數／尺寸，絕不寫剪貼簿原文。
- 每台電腦獨立產生隨機金鑰，猜錯 10 次自動封鎖 15 分鐘；條碼 10 分鐘自動失效。

---

## 給開發者：從原始碼執行或自行打包

### 直接從原始碼執行（Windows 10 / 11 + Python 3.10+）

1. Clone 或下載本專案資料夾。
2. 點兩下 `install.bat` 建立 `.venv` 並安裝套件。
3. 點兩下 `start.bat` 啟動（瀏覽器會自動開啟設定頁，可在頁面上直接選擇三種模式；若尚未安裝 `cloudflared.exe`，切換到 Cloudflare 模式時程式會自動下載官方版本）。

### 自行編譯一鍵安裝包與綠色懶人包

```powershell
# 在專案根目錄執行，會自動建立獨立打包環境並輸出到 dist\
.\build_release.ps1
```

若本機有安裝 [Inno Setup 6](https://jrsoftware.org/isinfo.php)，腳本會同時產出 `dist\LoyClip-Palahonpo-Setup.exe` 與 `dist\LoyClip-Palahonpo-Portable.zip`，並自動計算 `dist\SHA256SUMS.txt`。

### 離線自動化測試與檔案結構

- 測試自動判斷、圖片壓縮比對與相簿規則：
  ```powershell
  python -X utf8 tests/test_sync.py
  python -X utf8 tests/test_album.py
  ```
- API 協定文件：[docs/api.md](docs/api.md)
- 手機端詳細設定：[docs/phone-setup.md](docs/phone-setup.md)
- 檔案架構：`app.py`（系統匣、三模式管理與即時剪貼簿監聽）、`bridge.py`（HTTP 服務與自動判斷規則）、`pages.py`（電腦設定頁、手機配對頁、手機網頁版）、`tunnel.py`（免費臨時通道、自有網域通道與一鍵綁定）、`richtext.py`（RTF/HTML 格式保留）、`images.py`（圖片轉正與 HEIC 支援）、`clipboard_win.py`（Windows 剪貼簿與即時事件監聽）。

## 授權與反轉賣條款

本專案採用 **啪啦本舖非商業開源授權（個人免費使用・須保留署名・嚴禁商業販售與轉賣）**，詳見 [LICENSE](LICENSE)。商業合作請聯繫 `roi@palahonpo.com`。預編譯安裝包之第三方元件與授權見 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
