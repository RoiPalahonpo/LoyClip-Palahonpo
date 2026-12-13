# 隱私安全與防毒驗證說明

作者：**啪啦本舖洛伊（[Palahonpo.com/clip](https://palahonpo.com/clip/)）**

> 本工具完全免費開源、僅供個人非商業使用，嚴禁轉賣或冒名收費。官方唯一網站：[https://palahonpo.com/clip/](https://palahonpo.com/clip/)。

下載網路上的免費小工具，大家最擔心的就是「會不會偷看我的剪貼簿？」和「會不會有毒？」。這份文件用最直接、可自己檢查的方式說明這個程式怎麼運作，以及你可以怎麼親自驗證。

---

## 1. 為什麼不會竊取你的個資或剪貼簿？

1. **完全開源、沒有黑箱**
   - 每一行程式碼都公開在這個 GitHub 倉庫裡，任何人都能直接打開檢查，也可以不下載安裝包、自己從原始碼執行或重新打包（見 `build_release.ps1`）。
   - GitHub Releases 上的安裝檔由 GitHub 官方雲端自動化流程（[`docs/release-workflow.yml`](docs/release-workflow.yml)）直接從公開原始碼與官方 `cloudflared` 建置產出，建置紀錄完全公開可查。

2. **資料不經過開發者伺服器（點對點直連你的電腦）**
   - **免費臨時連線**與**綁定自己的網址**：只會透過 Cloudflare 官方原版通道程式（`cloudflared.exe`）直接把你手機的請求轉進你自己的電腦，中間不經過開發者任何伺服器。
   - **家裡同 Wi-Fi 模式**：流量完全不出家裡的路由器，連外網都不會連。
   - **零追蹤、零廣告、零回報**：程式碼裡沒有任何 Google Analytics、遙測、自動上傳或背景回報機制，也不會偷偷連線到 `palahonpo.com`（畫面上只有給人點擊的純文字官網超連結）。

3. **不記錄剪貼簿內容、自動保護密碼**
   - 本機紀錄檔（`logs/clip-bridge.log`）只會寫下時間、傳輸方向、字數或圖片尺寸（例如「手機 → 電腦：16 字」），**完全不寫剪貼簿原文，也不寫網址**。
   - 如果你用 1Password、Bitwarden、KeePass 等密碼管理器複製密碼，程式會偵測系統的防監看標記，**直接拒絕傳送**。
   - 通知預覽若偵測到看起來像密碼／金鑰的英數符號字串，只會顯示字數、不顯示內容。

4. **你的金鑰只有你自己有**
   - 第一次啟動時，程式會在你的電腦本機隨機產生一組 256 位元獨立金鑰（存在 `.clip_key`），每個人都完全不一樣。
   - 每次傳送都必須在請求標頭帶對這組金鑰；同一個來源 10 分鐘內猜錯 10 次會直接封鎖 15 分鐘。
   - 配對用的條碼（QR）10 分鐘後自動失效；電腦設定頁只限本機（`127.0.0.1`）開啟，外面連不到。

---

## 2. 懂程式的朋友：30 秒自己檢查程式碼

你可以直接在原始碼資料夾執行以下檢查，確認所有對外連線網址都在明處：

```powershell
# 搜尋所有 .py 檔裡的網址（只會有官方 cloudflared 下載位址、範例網址與純文字官網連結）
Select-String -Path *.py -Pattern "https?://"
```

你也可以在執行時打開 Windows「資源監視器 → 網路」或抓包工具檢查：
- **家裡同 Wi-Fi 模式**：對外網路連線數為 0，只有你手機的區網 IP 連進來。
- **免費臨時連線／自有網域**：只有 `cloudflared.exe` 與 Cloudflare 節點建立加密連線。

---

## 3. 防毒掃描與檔案完整性驗證

### 為什麼第一次執行會跳 Windows 藍色提醒視窗？
個人開源免費工具沒有花錢向微軟購買昂貴的企業數位簽章憑證（一年需數萬元），因此 Windows SmartScreen 看到新上架的 `.exe` 預設都會跳出「Windows 已保護您的電腦（不明的發行者）」提示。
- 若確認是從本官方 GitHub Releases 下載，點「**其他資訊**」→「**仍要執行**」即可。
- 還是不放心的話，你可以直接用 [VirusTotal](https://www.virustotal.com/) 把安裝檔掃一遍，或是下載原始碼用自己的 Python 直接執行 `app.py`（完全不碰任何 `.exe`）。

### 核對檔案指紋（SHA-256）與官方 `cloudflared.exe`
每次發布在 GitHub Releases 都會附上 `SHA256SUMS.txt`。下載後可在 PowerShell 執行下面指令比對指紋是否完全一致：

```powershell
Get-FileHash ".\LoyClip-Palahonpo-Setup.exe" -Algorithm SHA256
Get-FileHash ".\LoyClip-Palahonpo-Portable.zip" -Algorithm SHA256
```

隨附的 `cloudflared.exe` 為 Cloudflare 官方原版未修改檔案，可把它的 SHA-256 與 [Cloudflare cloudflared 官方 Releases](https://github.com/cloudflare/cloudflared/releases) 逐字比對。

### 本版防毒掃描紀錄
> 每次正式釋出前，都會在本機與 GitHub Actions 環境以 **Windows Defender** 進行完整掃描，並於 GitHub Release 頁面附上當次檔案的 **SHA-256 指紋**與 **VirusTotal 掃描報告連結**。

---

## 4. 回報安全問題或 Bug

若發現任何安全漏洞或使用問題，歡迎直接在 GitHub 開 Issue，或寄信至 `roi@palahonpo.com`／透過 [Palahonpo.com](https://palahonpo.com) 聯繫 **啪啦本舖洛伊**。
